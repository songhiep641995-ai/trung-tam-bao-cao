"""GĐ6 – đọc chữ trong ảnh và PDF scan bằng Tesseract (tiếng Việt), chạy ngay trên VPS, không gửi ra ngoài.

Cần cài trong container: apt-get install -y tesseract-ocr tesseract-ocr-vie  (xem README, mục Triển khai).
Chưa cài thì hồ sơ ảnh giữ trạng thái "Chờ đọc ảnh (OCR)", cài xong thợ nạp tự đọc lại.
"""
import io
import os
import re
import shutil

TRANG_TOI_DA = int(os.environ.get("OCR_TRANG_TOI_DA", "60"))   # PDF scan dài quá thì chỉ đọc chừng này trang
NGON_NGU = os.environ.get("OCR_NGON_NGU", "vie")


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
    return pytesseract.image_to_string(anh, lang=NGON_NGU, config="--psm 3")


def doc_anh(duong_dan: str) -> list:
    from PIL import Image, ImageOps
    with Image.open(duong_dan) as anh:
        anh = ImageOps.exif_transpose(anh)       # ảnh chụp điện thoại bị xoay
        return [(1, _sach(_doc(anh)))]


def doc_pdf(duong_dan: str, trang_da_co: set) -> list:
    """Chỉ đọc các trang chưa có chữ (trang scan). Trả [(số trang, chữ)]."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(duong_dan)
    ra = []
    try:
        for i in range(min(len(pdf), TRANG_TOI_DA)):
            if (i + 1) in trang_da_co:
                continue
            anh = pdf[i].render(scale=300 / 72).to_pil()
            chu = _sach(_doc(anh))
            if chu:
                ra.append((i + 1, chu))
    finally:
        pdf.close()
    return ra


def _sach(chu: str) -> str:
    from .chu import chuan
    return sua_chu_ocr("\n".join(chuan(d) for d in (chu or "").splitlines() if chuan(d)))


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
_CHU_THANH_SO = str.maketrans({"l": "1", "I": "1", "|": "1", "L": "1", "i": "1", "O": "0", "o": "0", "§": "8", "T": "7", "S": "5"})
RE_NGAY_OCR = re.compile(r"(ngày\s+)([0-9lIL|iOo§TS]{1,2})(\s+tháng\s+)([0-9lIL|iOo§TS]{1,2})(\s+năm\s+)([0-9lIL|Oo§]{4})", re.I)


def _so_ngay(t: str) -> str:
    s = t.translate(_CHU_THANH_SO)
    return s if s.isdigit() else t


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
    return RE_NGAY_OCR.sub(lambda m: m.group(1) + _so_ngay(m.group(2)) + m.group(3) + _so_ngay(m.group(4))
                           + m.group(5) + _so_ngay(m.group(6)), chu)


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
    chu = _sach(pytesseract.image_to_string(anh, lang=NGON_NGU, config="--psm 6"))
    nho = anh.copy()
    nho.thumbnail((1000, 1000))
    b = io.BytesIO()
    nho.save(b, "PNG", optimize=True)
    return chu, b.getvalue()
