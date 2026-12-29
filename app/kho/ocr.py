"""GĐ6 – đọc chữ trong ảnh và PDF scan bằng Tesseract (tiếng Việt), chạy ngay trên VPS, không gửi ra ngoài.

Cần cài trong container: apt-get install -y tesseract-ocr tesseract-ocr-vie  (xem README, mục Triển khai).
Chưa cài thì hồ sơ ảnh giữ trạng thái "Chờ đọc ảnh (OCR)", cài xong thợ nạp tự đọc lại.

23/12: (1) bộ chữ Việt TỐT NHẤT của Tesseract (tessdata_best, 12 MB) tự tải một lần về /data/kho/tessdata;
gói apt chỉ có bản rút gọn 0,5 MB, đọc sai dấu nhiều hơn. (2) Từ điển sửa dấu của trường (tu_dien_ocr.py).
(3) Quản trị bật "Haiku đọc trang quét" ở Cài đặt AI: mỗi trang quét gửi ảnh cho Claude chép nguyên văn
(~0,001 USD/trang); lỗi hay hết tiền thì tự quay về Tesseract cho trang đó.
"""
import io
import os
import re
import shutil
import threading
import time
import urllib.request

# Mỗi lần đọc dùng 1 luồng. Để Tesseract tự mở nhiều luồng thì hai bản quét đọc cùng lúc tranh nhau lõi máy, một trang từ 2 giây thành hơn 60 giây.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

TRANG_TOI_DA = int(os.environ.get("OCR_TRANG_TOI_DA", "60"))   # PDF scan dài quá thì chỉ đọc chừng này trang
NGON_NGU = os.environ.get("OCR_NGON_NGU", "vie")
BO_CHU_TOT_URL = os.environ.get("OCR_BO_CHU_URL",
                                "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/vie.traineddata")
CANH_DAI_AI = 1568          # cạnh dài ảnh gửi Claude (Claude tự thu nhỏ ảnh lớn hơn cỡ này)


def thu_muc_bo_chu() -> str:
    from .csdl import THU_MUC_KHO
    return os.path.join(THU_MUC_KHO, "tessdata")


def co_bo_chu_tot() -> bool:
    p = os.path.join(thu_muc_bo_chu(), f"{NGON_NGU}.traineddata")
    return os.path.exists(p) and os.path.getsize(p) > 5_000_000


def tai_bo_chu_tot() -> bool:
    """Tải bộ chữ tessdata_best một lần (12 MB). Lỗi mạng thì vẫn dùng bản rút gọn của gói apt."""
    if os.environ.get("OCR_BO_CHU", "tot") != "tot" or co_bo_chu_tot():
        return co_bo_chu_tot()
    try:
        os.makedirs(thu_muc_bo_chu(), exist_ok=True)
        dich = os.path.join(thu_muc_bo_chu(), f"{NGON_NGU}.traineddata")
        with urllib.request.urlopen(BO_CHU_TOT_URL, timeout=120) as r:
            du_lieu = r.read()
        if len(du_lieu) < 5_000_000:
            raise ValueError(f"tệp quá nhỏ ({len(du_lieu)} byte)")
        with open(dich + ".tam", "wb") as f:
            f.write(du_lieu)
        os.replace(dich + ".tam", dich)
        print(f"[ocr] đã tải bộ chữ Tesseract tốt nhất ({len(du_lieu) // 1_000_000} MB)", flush=True)
        return True
    except Exception as e:
        print(f"[ocr] chưa tải được bộ chữ tốt nhất, dùng bản rút gọn: {type(e).__name__}: {e}", flush=True)
        return False


def khoi_dong_bo_chu():
    threading.Thread(target=tai_bo_chu_tot, daemon=True, name="tai-bo-chu").start()


def _cau_hinh(psm: int) -> str:
    return f"--psm {psm}" + (f" --tessdata-dir {thu_muc_bo_chu()}" if co_bo_chu_tot() else "")


def ai_doc_trang_bat() -> bool:
    """Quản trị đã bật "Haiku đọc trang quét" và đang có khóa Claude."""
    from . import ai
    return bool(ai.cai_dat().get("ocr_ai_bat")) and ai.dung_claude()


def co_ocr() -> bool:
    if not shutil.which("tesseract"):
        return False
    try:
        import pytesseract  # noqa: F401
        return True
    except ImportError:
        return False


def _doc(anh) -> str:
    import pytesseract
    anh = anh.convert("L")                       # ảnh xám đọc ổn định hơn
    if max(anh.size) < 1500:                     # ảnh nhỏ: phóng to cho Tesseract dễ đọc
        k = 1500 / max(anh.size)
        anh = anh.resize((int(anh.width * k), int(anh.height * k)))
    return pytesseract.image_to_string(anh, lang=NGON_NGU, config=_cau_hinh(3))


def _jpeg_cho_ai(anh) -> bytes:
    anh = anh.convert("L")
    if max(anh.size) > CANH_DAI_AI:
        anh = anh.copy()
        anh.thumbnail((CANH_DAI_AI, CANH_DAI_AI))
    b = io.BytesIO()
    anh.save(b, "JPEG", quality=88)
    return b.getvalue()


def _doc_trang(anh, so_trang: int, ho_so_id=None, thong_ke: dict | None = None) -> str:
    """Một trang quét: Claude chép (khi quản trị bật), lỗi thì Tesseract. Trả chữ đã làm sạch."""
    tk = thong_ke if thong_ke is not None else {}
    if ai_doc_trang_bat():
        from . import ai
        try:
            chu, dung = ai.chep_trang_anh(_jpeg_cho_ai(anh))
            ghi_tien(ho_so_id, so_trang, dung)
            if chu:
                tk.setdefault("trang_ai", set()).add(so_trang)
                return _sach(chu)
        except Exception as e:
            print(f"[ocr-ai] hồ sơ {ho_so_id} trang {so_trang}: AI không chép được ({type(e).__name__}), "
                  f"dùng Tesseract", flush=True)
            tk["loi_ai"] = tk.get("loi_ai", 0) + 1
    tk.setdefault("trang_tess", set()).add(so_trang)
    return _sach(_doc(anh))


def doc_anh(duong_dan: str, ho_so_id=None, thong_ke: dict | None = None) -> list:
    from PIL import Image, ImageOps
    with Image.open(duong_dan) as anh:
        anh = ImageOps.exif_transpose(anh)       # ảnh chụp điện thoại bị xoay
        return [(1, _doc_trang(anh, 1, ho_so_id, thong_ke))]


def doc_pdf(duong_dan: str, trang_da_co: set, ho_so_id=None, thong_ke: dict | None = None) -> list:
    """Chỉ đọc các trang chưa có chữ (trang scan). Trả [(số trang, chữ)]."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(duong_dan)
    ra = []
    try:
        for i in range(min(len(pdf), TRANG_TOI_DA)):
            if (i + 1) in trang_da_co:
                continue
            anh = pdf[i].render(scale=300 / 72).to_pil()
            chu = _doc_trang(anh, i + 1, ho_so_id, thong_ke)
            if chu:
                ra.append((i + 1, chu))
    finally:
        pdf.close()
    return ra


def _sach(chu: str) -> str:
    from .chu import chuan
    from .tu_dien_ocr import sua_theo_cai_dat
    return sua_theo_cai_dat(sua_chu_ocr("\n".join(chuan(d) for d in (chu or "").splitlines() if chuan(d))))


# ---------- Sửa lỗi đọc nhầm hay gặp của bản quét (18/12, can-sua mục 14–15) ----------

# Tesseract đọc số La Mã in đậm thành chữ khác: II → "H", III → "IH"/"Ill"... (vd "05 giải H, 05 giải IH").
LA_MA_SAI = {
    "II": ("H", "Il", "lI", "ll", "1I", "I1", "Ⅱ", "IⅠ"),
    "III": ("IH", "HI", "Ill", "lll", "IIl", "lIl", "lII", "IlI", "1II", "I1I", "II1", "Hl", "lH", "1H", "H1", "Ⅲ"),
    "IV": ("lV", "1V", "Iv", "lv", "Ⅳ"),
    "VI": ("Vl", "V1"),
}
_SAI_SANG_DUNG = {sai: dung for dung, ds in LA_MA_SAI.items() for sai in ds}
_TU_SAI = "|".join(sorted(map(re.escape, _SAI_SANG_DUNG), key=len, reverse=True))
# Chỉ sửa khi đứng sau từ thường đi với số La Mã, để không đụng chữ "H" bình thường.
RE_LA_MA_SAU_TU = re.compile(
    rf"\b(giải|Giải|GIẢI|hạng|Hạng|HẠNG|phần|Phần|PHẦN|mục|Mục|MỤC|chương|Chương|CHƯƠNG|đợt|Đợt|ĐỢT|"
    rf"kỳ|Kỳ|KỲ|kì|Kì|KÌ|khóa|Khóa|khoá|Khoá|giai đoạn|Giai đoạn|GIAI ĐOẠN|tập|Tập|loại|Loại)(\s+)({_TU_SAI})(?=$|[\s,.;:)\]–-])")
# Đề mục đầu dòng: "H. NỘI DUNG", "IH. TỔ CHỨC THỰC HIỆN"
RE_LA_MA_DAU_DONG = re.compile(rf"^({_TU_SAI})(\s*[.)]\s+)(\S+\s+\S+)", re.M)
# "ngày l6 tháng II năm 2026": chữ số trong ngày tháng bị đọc thành chữ cái.
_CHU_THANH_SO = str.maketrans({"l": "1", "I": "1", "|": "1", "L": "1", "i": "1", "]": "1", "[": "1", "Ï": "1", "ï": "1",
                               "í": "1", "!": "1", "O": "0", "o": "0", "§": "8", "T": "7", "S": "5"})
_C = r"[0-9lIL|i\]\[Ïïí!Oo§TS]"     # một chữ số có thể bị đọc thành các ký tự này
# "tháng 1] năm", "tháng Ï Ï năm" (bộ chữ tốt nhất hay tách hai số 1 viết sát nhau)
RE_NGAY_OCR = re.compile(rf"(ngày\s+)({_C}(?: ?{_C})?)(\s+tháng\s+)({_C}(?: ?{_C})?)(\s+năm\s+)([0-9lIL|Oo§]{{4}})", re.I)


def _so_ngay(t: str, toi_da: int = 31) -> str:
    s = t.replace(" ", "").translate(_CHU_THANH_SO)
    return s if s.isdigit() and 1 <= int(s) <= toi_da else t


def sua_chu_ocr(chu: str) -> str:
    """Sửa các lỗi đọc nhầm chắc chắn của OCR: số La Mã sau "giải/hạng/phần..." và ở đầu đề mục, chữ số trong ngày tháng.
    Không đoán gì khác: chữ nào không chắc thì giữ nguyên."""
    if not chu:
        return chu
    chu = chu.replace("Ð", "Đ")   # Tesseract hay trả chữ Ð (Iceland, U+00D0) thay cho Đ (U+0110): "QĐÐ"
    chu = re.sub(r"Đ{3,}", "ĐĐ", chu)
    chu = RE_LA_MA_SAU_TU.sub(lambda m: m.group(1) + m.group(2) + _SAI_SANG_DUNG[m.group(3)], chu)
    # đề mục La Mã luôn viết HOA cả hai từ đầu ("II. NỘI DUNG"); "H. Nam" (tên viết tắt) thì giữ nguyên
    chu = RE_LA_MA_DAU_DONG.sub(lambda m: (_SAI_SANG_DUNG[m.group(1)] if m.group(3).isupper() else m.group(1))
                                + m.group(2) + m.group(3), chu)
    return RE_NGAY_OCR.sub(lambda m: m.group(1) + _so_ngay(m.group(2)) + m.group(3) + _so_ngay(m.group(4), 12)
                           + m.group(5) + _so_ngay(m.group(6), 2100), chu)


# ---------- Góc trên bên trái trang đầu: nơi DUY NHẤT ghi số hiệu (NĐ 30/2020) ----------

GOC_RONG, GOC_CAO = 0.55, 0.25     # phần trang được cắt: 55% bề ngang, 25% chiều cao tính từ góc trên trái


def anh_goc_trai(duong_dan: str, duoi: str):
    """Ảnh góc trên bên trái trang 1 (tên cơ quan, "Số: .../KH-ĐĐ"), phân giải cao để đọc số viết tay."""
    from PIL import Image, ImageOps
    if duoi == ".pdf":
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(duong_dan)
        try:
            anh = pdf[0].render(scale=400 / 72).to_pil()
        finally:
            pdf.close()
    else:
        with Image.open(duong_dan) as a:
            anh = ImageOps.exif_transpose(a).copy()
    anh = anh.convert("L")
    return anh.crop((0, 0, int(anh.width * GOC_RONG), int(anh.height * GOC_CAO)))


def doc_goc_trai(duong_dan: str, duoi: str) -> tuple[str, bytes]:
    """Đọc riêng góc số hiệu (đọc cả trang thì Tesseract hay nhầm số viết tay, vd 469 → 462).
    Trả (chữ, ảnh PNG của góc) – ảnh dùng khi cần nhờ AI đọc số viết tay."""
    import pytesseract
    anh = anh_goc_trai(duong_dan, duoi)
    chu = _sach(pytesseract.image_to_string(anh, lang=NGON_NGU, config=_cau_hinh(6)))
    nho = anh.copy()
    nho.thumbnail((1000, 1000))
    b = io.BytesIO()
    nho.save(b, "PNG", optimize=True)
    return chu, b.getvalue()


# ---------- Sổ tiền AI đọc trang quét (bảng ocr_ai trong kho.db) ----------

_BANG_TIEN = ("CREATE TABLE IF NOT EXISTS ocr_ai (ho_so_id INTEGER, trang INTEGER, mo_hinh TEXT, "
              "token_vao INTEGER, token_ra INTEGER, usd REAL, luc REAL)")


def tong_tien() -> float:
    """Tổng USD đã trả cho AI đọc trang quét; chưa đọc trang nào thì 0."""
    from . import csdl
    with csdl.ket_noi() as c:
        c.execute(_BANG_TIEN)
        return c.execute("SELECT COALESCE(SUM(usd),0) FROM ocr_ai").fetchone()[0]


def ghi_tien(ho_so_id, so_trang: int, dung: dict) -> None:
    from . import csdl
    try:
        with csdl.ket_noi() as c:
            c.execute(_BANG_TIEN)
            c.execute("INSERT INTO ocr_ai VALUES (?,?,?,?,?,?,?)", (ho_so_id, so_trang, dung.get("mo_hinh"),
                      dung.get("token_vao"), dung.get("token_ra"), dung.get("usd"), time.time()))
    except Exception:
        pass
    print(f"[ocr-ai] hồ sơ {ho_so_id} trang {so_trang}: {dung.get('token_vao')}+{dung.get('token_ra')} token, "
          f"{dung.get('usd', 0):.5f} USD", flush=True)


# ---------- Đọc lại hồ sơ quét đã có trong kho (trang Cài đặt AI) ----------

# Ước tính một trang A4 quét: ảnh ~2.300 token + lời dặn ~300 vào; chữ chép ra ~1.400 token (đo thử 12/2026).
TOKEN_VAO_MOT_TRANG, TOKEN_RA_MOT_TRANG = 2600, 1400


def ho_so_quet() -> list[dict]:
    """Hồ sơ trong kho có chữ đọc từ ảnh (bằng OCR hoặc AI)."""
    from . import csdl
    with csdl.ket_noi() as c:
        return [dict(r) for r in c.execute(
            "SELECT id, so_trang, ghi_chu FROM ho_so WHERE trang_thai='xong' AND "
            "(ghi_chu LIKE 'Chữ đọc từ ảnh%' OR ghi_chu LIKE 'Đã thử đọc ảnh%') ORDER BY id")]


def bao_gia_doc_lai() -> dict:
    """Ước tính tiền nhờ AI chép lại mọi trang quét đang có (chương trình đếm, không gọi AI)."""
    from . import ai, csdl
    hs = ho_so_quet()
    trang = sum(min(h["so_trang"] or 1, TRANG_TOI_DA) for h in hs)
    usd = trang * (TOKEN_VAO_MOT_TRANG * ai.GIA_VAO + TOKEN_RA_MOT_TRANG * ai.GIA_RA) / 1e6
    da = (0, 0.0)
    try:
        with csdl.ket_noi() as c:
            da = c.execute("SELECT COUNT(*), COALESCE(SUM(usd),0) FROM ocr_ai").fetchone()
    except Exception:
        pass
    return {"ho_so": len(hs), "trang": trang, "usd": usd, "usd_cao": usd * 2,
            "da_ai": sum(1 for h in hs if (h["ghi_chu"] or "").startswith("Chữ đọc từ ảnh bằng AI")),
            "da_trang": da[0], "da_tieu": da[1], "bo_chu_tot": co_bo_chu_tot()}


def doc_lai_ho_so_quet() -> int:
    """Xếp lại hàng nạp mọi hồ sơ quét: thợ nạp đọc lại ảnh (AI nếu bật, không thì Tesseract tốt + từ điển),
    đặt lại tên (trừ hồ sơ người đã sửa tay) rồi xếp hàng đọc hiểu lại."""
    from . import csdl
    hs = ho_so_quet()
    for h in hs:
        csdl.cap_nhat(h["id"], trang_thai="cho_nap")
    return len(hs)
