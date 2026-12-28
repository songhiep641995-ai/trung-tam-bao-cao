"""GĐ16 – Soát trước khi nộp: đọc chéo một bộ hồ sơ sắp nộp và chỉ ra chỗ cần xem.

Một BỘ gồm văn bản sẽ nộp (vai 'nop') và minh chứng kèm theo (vai 'mc', giữ tên thư mục con).
  1. Đọc      Lấy chữ từng tệp mới. Bản quét đọc bằng Tesseract trên máy chủ, KHÔNG gửi ảnh cho AI.
  2. Chương trình soát (0 đồng): chỗ mẫu chưa điền, số lệch với Dữ liệu trường, ảnh/tệp trùng, minh chứng năm học cũ,
              tên học sinh chưa che.
  3. AI đọc chéo (tùy chọn): số/ngày lệch giữa các văn bản, câu viết rộng hơn minh chứng, tồn tại bị bỏ sót...
              Mọi câu AI trích phải có NGUYÊN VĂN trong tệp, không có thì chương trình bỏ. Tên học sinh nhận ra được trong
              bản quét bị che trước khi gửi AI. Mức "phải sửa / nên xem / gợi ý" do chương trình xếp, không do AI.
  4. Soát lại Thay tệp rồi soát lại: chỉ đọc tệp mới; chỗ nào lời sai không còn trong bản mới thì tự ghi "đã sửa".
Web không sửa văn bản của trường và không kết luận Đạt / Không đạt.

Bảng (kho.db): soat_bo, soat_tep, soat_cho. Tệp nằm riêng ở <kho>/soat/<bộ>/, không vào Kho hồ sơ; xóa bộ là xóa hết.
"""
import hashlib
import io
import json
import os
import re
import shutil
import threading
import time
import traceback

from . import ai, csdl, dat_ten, doc_hieu, lay_chu, nhan_tep, ocr, the_thuc
from . import tu_danh_gia as tdg
from .chu import bo_dau, chuan

SCHEMA = """
CREATE TABLE IF NOT EXISTS soat_bo (
    id INTEGER PRIMARY KEY, ten TEXT NOT NULL, nam_hoc TEXT NOT NULL,
    trang_thai TEXT NOT NULL DEFAULT 'cho',   -- cho (đang chọn tệp) | ban | xong
    buoc TEXT, loi TEXT, ghi_chu TEXT, dung_ai INTEGER NOT NULL DEFAULT 1, lan INTEGER NOT NULL DEFAULT 0,
    usd REAL DEFAULT 0, lan_goi INTEGER DEFAULT 0, mo_hinh TEXT, nguoi TEXT, tao_luc REAL, soat_luc REAL
);
CREATE TABLE IF NOT EXISTS soat_tep (
    id INTEGER PRIMARY KEY, bo_id INTEGER NOT NULL,
    vai TEXT NOT NULL,                 -- nop | mc
    muc TEXT NOT NULL DEFAULT '',      -- mục minh chứng: tên thư mục con ("MC-04 ...")
    ten TEXT NOT NULL, duoi TEXT NOT NULL, duong_dan TEXT NOT NULL, sha TEXT NOT NULL, co_byte INTEGER,
    so_ten INTEGER NOT NULL DEFAULT 0, -- số chỗ có tên học sinh mà máy trường đã che trước khi gửi
    chu TEXT,                          -- JSON [[trang, chữ]]; NULL = chưa đọc
    ghi_chu TEXT, la_anh INTEGER NOT NULL DEFAULT 0, van_tay TEXT, thong_tin TEXT,
    ai_lan INTEGER NOT NULL DEFAULT 0, -- lần soát gần nhất AI đã đọc bản này (0 = chưa)
    lan INTEGER NOT NULL DEFAULT 1     -- lần soát đầu tiên có bản này
);
CREATE INDEX IF NOT EXISTS soat_tep_bo ON soat_tep(bo_id);
CREATE TABLE IF NOT EXISTS soat_cho (
    id INTEGER PRIMARY KEY, bo_id INTEGER NOT NULL, khoa TEXT NOT NULL,
    muc TEXT NOT NULL,                 -- sua | xem | goi_y
    loai TEXT NOT NULL, nguon TEXT NOT NULL,   -- ct (chương trình) | ai
    ten TEXT NOT NULL, chi_tiet TEXT,
    noi TEXT NOT NULL,                 -- JSON [{tep, trang, trich, gia_tri}]
    de_nghi TEXT,                      -- JSON {tep, cu, moi}
    trang_thai TEXT NOT NULL DEFAULT 'mo',     -- mo | ghi (đưa vào danh sách sửa) | bo_qua | da_sua
    nguoi TEXT, lan INTEGER NOT NULL DEFAULT 1,
    UNIQUE (bo_id, khoa)
);
"""
MUC = {"sua": "Phải sửa trước khi nộp", "xem": "Nên xem lại", "goi_y": "Gợi ý"}
ANH = (".jpg", ".jpeg", ".png", ".tif", ".tiff")
TEP_TOI_DA = 400
DUNG_LUONG_TOI_DA = 600 * 1024 * 1024
NOP_GUI_AI = 40000          # ký tự văn bản sẽ nộp gửi kèm mỗi lần gọi
MC_MOT_LO = 60000           # ký tự minh chứng mỗi lần gọi
MC_MOT_TEP = 12000          # một minh chứng dài hơn thì gửi phần đầu và phần cuối
DONG_MOT_VAN_BAN = 50       # ước tính để báo trước khi soát (đo lại bằng tiền thật ghi ở soat_bo.usd)


def khoi_tao():
    with csdl.ket_noi() as c:
        c.executescript(SCHEMA)
        c.execute("UPDATE soat_bo SET trang_thai=CASE WHEN lan>0 THEN 'xong' ELSE 'cho' END, buoc=NULL, "
                  "loi='Máy chủ khởi động lại khi đang soát. Bấm soát lại.' WHERE trang_thai='ban'")


# ---------- bộ hồ sơ và tệp ----------

def tao(ten: str, nam_hoc: str, nguoi: str) -> int:
    ten = tdg.gon(ten)[:120]
    if not ten:
        raise ValueError("Đặt tên cho bộ hồ sơ, vd: Trường học xanh.")
    if not re.fullmatch(r"20\d\d-20\d\d", nam_hoc or ""):
        raise ValueError("Năm học phải có dạng 2026-2027.")
    with csdl.ket_noi() as c:
        return c.execute("INSERT INTO soat_bo (ten, nam_hoc, nguoi, tao_luc) VALUES (?,?,?,?)",
                         (ten, nam_hoc, nguoi, time.time())).lastrowid


def lay(bo_id: int) -> dict | None:
    with csdl.ket_noi() as c:
        r = c.execute("SELECT * FROM soat_bo WHERE id=?", (bo_id,)).fetchone()
    return dict(r) if r else None


def danh_sach() -> list[dict]:
    with csdl.ket_noi() as c:
        ds = [dict(r) for r in c.execute("SELECT * FROM soat_bo ORDER BY COALESCE(soat_luc, tao_luc) DESC LIMIT 50")]
        for b in ds:
            b["dem"] = {r["muc"]: r["n"] for r in c.execute(
                "SELECT muc, COUNT(*) n FROM soat_cho WHERE bo_id=? AND trang_thai IN ('mo','ghi') GROUP BY muc", (b["id"],))}
    return ds


def cac_tep(bo_id: int, day_du: bool = False) -> list[dict]:
    cot = "*" if day_du else "id, bo_id, vai, muc, ten, duoi, co_byte, so_ten, ghi_chu, la_anh, lan, duong_dan, chu IS NOT NULL AS da_doc"
    with csdl.ket_noi() as c:
        ds = [dict(r) for r in c.execute(f"SELECT {cot} FROM soat_tep WHERE bo_id=? ORDER BY vai DESC, muc, ten, id", (bo_id,))]
    if day_du:
        for t in ds:
            t["trang"] = json.loads(t["chu"]) if t["chu"] else []
            t["van"] = "\n".join(x for _, x in t["trang"])
            t["tt"] = json.loads(t["thong_tin"]) if t["thong_tin"] else {}
    return ds


def lay_tep(bo_id: int, tep_id: int) -> dict | None:
    with csdl.ket_noi() as c:
        r = c.execute("SELECT * FROM soat_tep WHERE id=? AND bo_id=?", (tep_id, bo_id)).fetchone()
    return dict(r) if r else None


def _khong_ban(bo_id: int) -> dict:
    b = lay(bo_id)
    if not b:
        raise ValueError("Không thấy bộ hồ sơ này.")
    if b["trang_thai"] == "ban":
        raise ValueError("Web đang soát bộ này, chờ xong rồi đổi tệp.")
    return b


def _muc_cua(duong: str) -> str:
    """'Minh chung/MC-04 Ve sinh/MC-04.2/anh.jpg' → 'MC-04.2': thư mục con sâu nhất; bỏ thư mục ngoài cùng nếu có thư mục con."""
    phan = [tdg.gon(p) for p in (duong or "").replace("\\", "/").split("/")[:-1] if p.strip(" .")]
    if len(phan) > 1:
        phan = phan[1:]
    return phan[-1][:90] if phan else ""


def them_tep(bo_id: int, vai: str, ten: str, du_lieu: bytes, duong: str = "", so_ten: int = 0, thay: int = 0,
             chu: list | None = None) -> int:
    """thay: số của tệp cũ được thay (giữ nguyên số tệp để biết chỗ nào đã sửa). chu: chữ có sẵn (lấy từ Kho hồ sơ)."""
    b = _khong_ban(bo_id)
    ten = nhan_tep.ten_sach(ten)
    duoi = nhan_tep.kiem_tra(ten, du_lieu)
    cu = lay_tep(bo_id, thay) if thay else None
    if thay and not cu:
        raise ValueError("Không thấy tệp cần thay.")
    vai = cu["vai"] if cu else vai
    if vai not in ("nop", "mc"):
        raise ValueError("Không rõ tệp thuộc phần nào.")
    muc = cu["muc"] if cu else _muc_cua(duong) if vai == "mc" else ""
    with csdl.ket_noi() as c:
        so, tong = c.execute("SELECT COUNT(*), COALESCE(SUM(co_byte),0) FROM soat_tep WHERE bo_id=?", (bo_id,)).fetchone()
    if not cu and so >= TEP_TOI_DA:
        raise ValueError(f"Mỗi bộ tối đa {TEP_TOI_DA} tệp.")
    if tong + len(du_lieu) > DUNG_LUONG_TOI_DA:
        raise ValueError("Bộ hồ sơ quá 600 MB.")
    thu_muc = csdl.duong_dan_that(f"soat/{bo_id}")
    os.makedirs(thu_muc, exist_ok=True)
    sha = hashlib.sha256(du_lieu).hexdigest()
    duong_dan = f"soat/{bo_id}/{time.time_ns()}{duoi}"
    with open(csdl.duong_dan_that(duong_dan), "wb") as f:
        f.write(du_lieu)
    gt = dict(ten=ten, duoi=duoi, duong_dan=duong_dan, sha=sha, co_byte=len(du_lieu), so_ten=max(0, int(so_ten or 0)),
              chu=json.dumps(chu, ensure_ascii=False) if chu else None, ghi_chu=None, la_anh=0, van_tay=None, thong_tin=None,
              ai_lan=0, lan=b["lan"] + 1)
    with csdl.ket_noi() as c:
        if cu:
            c.execute(f"UPDATE soat_tep SET {', '.join(k + '=?' for k in gt)} WHERE id=?", (*gt.values(), cu["id"]))
            tep_id = cu["id"]
        else:
            gt.update(bo_id=bo_id, vai=vai, muc=muc)
            tep_id = c.execute(f"INSERT INTO soat_tep ({', '.join(gt)}) VALUES ({', '.join('?' * len(gt))})", tuple(gt.values())).lastrowid
    if cu:
        _xoa_tep_dia(cu["duong_dan"])
    return tep_id


def them_tu_kho(bo_id: int, vai: str, ho_so_id: int) -> int:
    h = csdl.lay(ho_so_id)
    p = csdl.duong_dan_that(h["duong_dan"]) if h else ""
    if not h or not os.path.isfile(p):
        raise ValueError("Không mở được hồ sơ này trong kho.")
    with open(p, "rb") as f:
        du_lieu = f.read()
    with csdl.ket_noi() as c:
        doan = [[r["trang"], r["noi_dung"]] for r in c.execute("SELECT trang, noi_dung FROM doan WHERE ho_so_id=? ORDER BY thu_tu", (ho_so_id,))]
    ten = re.sub(r"[/\\]", "-", h["ten_hien_thi"] or os.path.splitext(h["ten_goc"])[0])[:150] + h["duoi"]
    # Word đọc lại từ tệp gốc (đoạn trong kho có phần gối nhau); bản quét thì dùng chữ kho đã đọc, khỏi đọc lại
    la_quet = h["duoi"] in ANH or (h["duoi"] == ".pdf" and bool(h["ghi_chu"]))
    return them_tep(bo_id, vai, ten, du_lieu, chu=doan if la_quet and doan else None)


def _xoa_tep_dia(duong_dan: str):
    try:
        os.remove(csdl.duong_dan_that(duong_dan))
    except OSError:
        pass


def bo_tep(bo_id: int, tep_id: int) -> str:
    _khong_ban(bo_id)
    t = lay_tep(bo_id, tep_id)
    if not t:
        raise ValueError("Không thấy tệp này.")
    with csdl.ket_noi() as c:
        c.execute("DELETE FROM soat_tep WHERE id=?", (tep_id,))
    _xoa_tep_dia(t["duong_dan"])
    return f"Đã bỏ {t['ten']} khỏi bộ."


def xoa(bo_id: int) -> None:
    _khong_ban(bo_id)
    with csdl.ket_noi() as c:
        for bang in ("soat_cho", "soat_tep"):
            c.execute(f"DELETE FROM {bang} WHERE bo_id=?", (bo_id,))
        c.execute("DELETE FROM soat_bo WHERE id=?", (bo_id,))
    shutil.rmtree(csdl.duong_dan_that(f"soat/{bo_id}"), ignore_errors=True)


# ---------- 1. Đọc tệp ----------

def _van_tay(anh) -> str:
    """Dấu vân tay hình ảnh 256 bit (so sáng tối ô cạnh nhau). '' khi ảnh gần như một màu."""
    from PIL import ImageStat
    x = anh.convert("L")
    if ImageStat.Stat(x).stddev[0] < 6:
        return ""
    d = x.resize((17, 16)).tobytes()
    return "%064x" % int("".join("1" if d[r * 17 + c] > d[r * 17 + c + 1] else "0" for r in range(16) for c in range(16)), 2)


def _la_giay(anh) -> bool:
    """Ảnh chụp/quét giấy tờ (nền sáng chiếm quá nửa, ít màu) thì mới đọc chữ; ảnh hoạt động thì không."""
    x = anh.convert("RGB").resize((64, 64))
    b3 = x.tobytes()
    px = [b3[i:i + 3] for i in range(0, len(b3), 3)]
    return sum(1 for r, g, b in px if min(r, g, b) > 150 and max(r, g, b) - min(r, g, b) < 45) > len(px) * 0.55


def _ocr_trang(anh) -> str:
    return ocr._sach(ocr._doc(anh))         # luôn Tesseract: bản quét có thể có tên học sinh nên không gửi ảnh cho AI


def _doc_tep(t: dict) -> dict:
    p, ghi_chu, trang, them = csdl.duong_dan_that(t["duong_dan"]), "", [], {}
    if t["duoi"] in ANH:
        from PIL import Image, ImageOps
        with Image.open(p) as goc:
            anh = ImageOps.exif_transpose(goc).convert("RGB")
        them = {"van_tay": _van_tay(anh), "la_anh": 1}
        if _la_giay(anh):
            if ocr.co_ocr():
                chu = _ocr_trang(anh)
                if len(chu) >= 100:
                    trang, them["la_anh"] = [[1, chu]], 0
            else:
                ghi_chu = "Máy chủ chưa có bộ đọc ảnh, chưa đọc được chữ trong ảnh này."
    elif t["chu"]:
        trang = json.loads(t["chu"])
    else:
        kq = lay_chu.lay(p, t["duoi"])
        trang, ghi_chu = [list(x) for x in kq.trang], "" if kq.can_ocr else kq.ghi_chu
        if kq.can_ocr and ocr.co_ocr():
            import pypdfium2 as pdfium
            pdf, co = pdfium.PdfDocument(p), {s for s, _ in trang}
            try:
                for i in range(min(len(pdf), ocr.TRANG_TOI_DA)):
                    if i + 1 not in co:
                        chu = _ocr_trang(pdf[i].render(scale=300 / 72).to_pil())
                        if chu:
                            trang.append([i + 1, chu])
                if len(pdf) > ocr.TRANG_TOI_DA:
                    ghi_chu = f"Tệp {len(pdf)} trang, chỉ đọc {ocr.TRANG_TOI_DA} trang đầu."
            finally:
                pdf.close()
            trang.sort(key=lambda x: x[0] or 0)
        elif kq.can_ocr:
            ghi_chu = "Bản quét, máy chủ chưa có bộ đọc ảnh nên chưa đọc được chữ."
        if not trang and not ghi_chu:
            ghi_chu = "Không đọc được chữ nào trong tệp."
    van = "\n".join(x for _, x in trang)
    tt = dat_ten.doc(van, t["ten"]) if van else {}
    return {"chu": json.dumps(trang, ensure_ascii=False), "ghi_chu": ghi_chu or None, **them,
            "thong_tin": json.dumps({k: tt.get(k) for k in ("so_hieu", "loai", "ngay", "nam_hoc")}, ensure_ascii=False)}


def _doc_tat_ca(bo_id: int):
    ds = [t for t in cac_tep(bo_id, True) if t["thong_tin"] is None]
    for i, t in enumerate(ds, 1):
        _buoc(bo_id, f"Đang đọc tệp {i}/{len(ds)}…")
        try:
            kq = _doc_tep(t)
        except Exception as e:
            print(f"[soat] tệp {t['id']} đọc lỗi: {type(e).__name__}: {e}", flush=True)
            kq = {"chu": "[]", "thong_tin": "{}", "ghi_chu": "Tệp hỏng hoặc có mật khẩu, web không đọc được."}
        with csdl.ket_noi() as c:
            c.execute(f"UPDATE soat_tep SET {', '.join(k + '=?' for k in kq)} WHERE id=?", (*kq.values(), t["id"]))


def ten_ngan(t: dict) -> str:
    """Tên gọi ngắn để hiện ở cột "Nằm ở": số hiệu, mã mục MC-04.2, hoặc tên tệp."""
    tt = t.get("tt") or (json.loads(t["thong_tin"]) if t.get("thong_tin") else {})
    so = tt.get("so_hieu")
    m = re.match(r"\s*(MC[\s.-]*\d+(?:[.\-]\d+)*)", t["ten"], re.I) or re.match(r"\s*(MC[\s.-]*\d+(?:[.\-]\d+)*)", t["muc"] or "", re.I)
    ma = re.sub(r"\s+", "-", m.group(1).strip()).upper() if m else ""
    if t["vai"] == "mc" and ma:
        return ma + (f" ({so})" if so else "")
    return so or os.path.splitext(t["ten"])[0][:60]


# ---------- 2. Chương trình soát ----------

# Bản quét hay đọc nhầm dấu ] thành | hoặc }: chỉ nhận dấu đóng nhầm khi trong ngoặc có dấu ba chấm, vì | cũng là vạch kẻ bảng
RE_NGOAC = re.compile(r"\[([^\[\]]{3,240})\]|\[([^\[\]|}]{3,240}(?:\.{3}|…)\s*)[|}]")
RE_CHAM = re.compile(r"(?:[.…_]\s?){6,}")
RE_LOP = r"(?:[1-5]\s?/\s?\d{1,2}|[1-5][A-H]\d?|[1-5]\.\d{1,2})"
_HO = ("Nguyễn Trần Lê Phạm Hoàng Huỳnh Phan Vũ Võ Đặng Bùi Đỗ Hồ Ngô Dương Lý Đinh Trịnh Đoàn Mai Lâm Lương Cao Tạ Chu Hà Tống Quách "
       "Thái Lưu Kiều Văn Châu Đào Triệu Mạc Lục Từ Khổng Thân Tô Trương Vương Doãn Âu Diệp Giang Hứa Kim Nông Phùng Tăng").split()
_TU_HOA = r"[A-ZĐÀ-Ỹ][A-Za-zĐđÀ-ỹ]*"
RE_TEN_NGUOI = re.compile(rf"(?<!\w)((?:{'|'.join(_HO + [h.upper() for h in _HO])})(?:[ \t]+{_TU_HOA}){{1,4}})(?!\w)")


def _ten_can_bo(nam_hoc: str) -> set[str]:
    with csdl.ket_noi() as c:
        ds = [r[0] for r in c.execute("SELECT ho_ten FROM dl_giao_vien WHERE nam_hoc=?", (nam_hoc,))] + \
             [r[0] for r in c.execute("SELECT gvcn FROM dl_lop WHERE nam_hoc=?", (nam_hoc,))]
    return {bo_dau(tdg.gon(x)) for x in ds if x}


def tim_ten_hs(chu: str, can_bo: set[str]) -> list[tuple[int, int]]:
    """Vị trí các cụm giống tên học sinh: họ tên đứng cùng dòng với tên lớp, hoặc sau chữ "em"/"học sinh"; bỏ tên cán bộ trong Dữ liệu trường."""
    ra, vt = [], 0
    for dong in chu.split("\n"):
        co_lop = re.search(rf"(?<![\w/.,]){RE_LOP}(?![\w/]|[.,]\d)", dong)
        for m in the_thuc.cac_ten(RE_TEN_NGUOI, dong):
            truoc = bo_dau(dong[max(0, m.start() - 14):m.start()])
            if re.search(r"\b(thay|co|gv|gvcn|gvpt|ong|ba|dong chi|d/c|lop truong duong)\W*$", truoc) or bo_dau(tdg.gon(m.group(1))) in can_bo:
                continue
            if co_lop and re.search(r"\b(gvcn|chu nhiem|phu trach|giao vien)\b", bo_dau(dong)) and not re.search(r"\b(em|hoc sinh|hs)\b", truoc):
                continue
            if co_lop or re.search(r"\b(em|hoc sinh|hs)\W*$", truoc):
                ra.append((vt + m.start(1), vt + m.end(1)))
        vt += len(dong) + 1
    return ra


def che_hs(chu: str, can_bo: set[str]) -> str:
    for a, b in reversed(tim_ten_hs(chu, can_bo)):
        chu = chu[:a] + "HS-????" + chu[b:]
    return chu


def _noi(t: dict, trich: str = "", gia_tri: str = "", trang=None) -> dict:
    if trang is None and trich:
        trang = next((s for s, x in t["trang"] if tdg.co_nguyen_van(trich, x)), None)
    return {"tep": t["id"], "trang": trang, "trich": tdg.gon(trich)[:400], "gia_tri": str(gia_tri)[:60]}


def _quanh(chu: str, a: int, b: int, rong: int = 90) -> str:
    """Câu chứa đoạn [a, b): cắt ở dấu chấm hoặc xuống dòng, không dài quá."""
    dau = max(chu.rfind(". ", 0, a) + 2 if chu.rfind(". ", 0, a) >= 0 else 0, chu.rfind("\n", 0, a) + 1, a - rong)
    cuoi = min([x for x in (chu.find(". ", b), chu.find("\n", b), b + rong) if x >= 0] + [len(chu)])
    if dau == a - rong:
        dau = chu.find(" ", dau, a) + 1 or dau
    if cuoi == b + rong and cuoi < len(chu):
        cuoi = max(b, chu.rfind(" ", b, cuoi))
    return tdg.gon(chu[dau:cuoi])


def _cho(khoa, muc, loai, ten, chi_tiet, noi, de_nghi=None, nguon="ct") -> dict:
    return {"khoa": khoa[:200], "muc": muc, "loai": loai, "nguon": nguon, "ten": ten[:140], "chi_tiet": (chi_tiet or "")[:500], "noi": noi, "de_nghi": de_nghi}


def soat_cho_trong(ds: list[dict]) -> list[dict]:
    ra = []
    for t in ds:
        if t["vai"] != "nop":
            continue
        for so, chu in t["trang"]:
            for m in RE_NGOAC.finditer(chu):
                trong = tdg.gon(m.group(1) or m.group(2))
                if re.fullmatch(r"[\d\s,;–-]+|HS-.*|x|X|v", trong) or not re.search(r"\w{2}", trong):
                    continue
                ra.append(_cho(f"trong:{t['id']}:{bo_dau(trong)[:90]}", "sua", "cho_trong", "Chỗ mẫu chưa điền",
                               f"Còn nguyên ngoặc vuông của mẫu: [{trong}]", [_noi(t, _quanh(chu, m.start(), m.end()), f"[{trong}]"[:60], so)]))
        cham = [(so, _quanh(chu, m.start(), m.end(), 60)) for so, chu in t["trang"] for m in RE_CHAM.finditer(chu)
                if not re.search(r"\.{3,}\s*\d+\s*$", chu[m.start():m.end() + 6].split("\n")[0])]      # bỏ mục lục "......... 12"
        if cham:
            ra.append(_cho(f"cham:{t['id']}", "xem", "cho_trong", f"Còn {len(cham)} chỗ để dấu chấm",
                           "Dòng chấm của mẫu chưa điền, hoặc chừa để viết tay.", [_noi(t, x, "", s) for s, x in cham[:6]]))
    return ra


def _so(s: str) -> int:
    return int(re.sub(r"[.\s]", "", s))


def so_truong(nam_hoc: str) -> dict[str, int]:
    """Số đang có ở Dữ liệu trường, chỉ tính người còn ở trường."""
    con = "bo_dau(COALESCE({b}.trang_thai,'')) NOT LIKE '%nghi%' AND bo_dau(COALESCE({b}.trang_thai,'')) NOT LIKE '%chuyen di%' " \
          "AND bo_dau(COALESCE({b}.trang_thai,'')) NOT LIKE '%thoi%'"
    with csdl.ket_noi() as c:
        c.create_function("bo_dau", 1, bo_dau)
        dem = lambda sql: c.execute(sql, (nam_hoc,)).fetchone()[0]
        ra = {"hoc_sinh": dem(f"SELECT COUNT(*) FROM dl_hoc_sinh h WHERE nam_hoc=? AND {con.format(b='h')}"),
              "lop": dem("SELECT COUNT(*) FROM dl_lop WHERE nam_hoc=? AND bo_dau(COALESCE(giai_the,'')) IN ('','khong','-','0')"),
              "giao_vien": dem(f"SELECT COUNT(*) FROM dl_giao_vien g WHERE nam_hoc=? AND bo_dau(vi_tri)='giao vien' AND {con.format(b='g')}")}
        ra["tren_chuan"] = dem(f"SELECT COUNT(*) FROM dl_giao_vien g WHERE nam_hoc=? AND bo_dau(vi_tri)='giao vien' AND {con.format(b='g')} "
                               "AND (bo_dau(trinh_do) LIKE '%thac s%' OR bo_dau(trinh_do) LIKE '%tien s%')")
        if not dem("SELECT COUNT(*) FROM dl_giao_vien WHERE nam_hoc=? AND COALESCE(trinh_do,'')<>''"):
            ra["tren_chuan"] = 0
    return {k: v for k, v in ra.items() if v}


_SO = r"(?<![\d/.,])(\d{1,3}(?:\.\d{3})+|\d{1,4})"
SO_SANH = [("hoc_sinh", "Số học sinh", re.compile(_SO + r"\s*(?:em\s+)?(?:học sinh|HS)\b", re.I), 0.1),
           ("lop", "Số lớp", re.compile(_SO + r"\s*lớp\b", re.I), 0.15),
           ("giao_vien", "Số giáo viên", re.compile(r"(?<![\d.,])(?:\d+\s*/\s*)?(\d{1,3})\s*(?:giáo viên|GV)\b", re.I), 0.1),
           ("tren_chuan", "Giáo viên trên chuẩn", re.compile(r"trên chuẩn\s*(?:là|có|đạt|:)?\s*(\d{1,3})(?=\s*/|\s*(?:giáo viên|GV|người|đồng chí))", re.I), None),
           ("tren_chuan", "Giáo viên trên chuẩn", re.compile(r"(?<![\d/.,])(\d{1,3})(?:\s*/\s*\d+)?\s*(?:giáo viên|GV)?\s*(?:có trình độ\s*|đạt\s*)?trên chuẩn", re.I), None)]
# Số của một nhóm, một hoạt động thì không so với tổng của trường
RE_MOT_PHAN = re.compile(r"tham gia|tham dự|bán trú|nữ|nam\b|khối|đạt giải|dân tộc|khuyết tật|khó khăn|đăng ký|học bơi|năm (?:học )?trước|được khen|"
                         r"hoàn thành|vắng|khám|tiêm|đội viên|lượt", re.I)


def soat_so_truong(ds: list[dict], nam_hoc: str) -> list[dict]:
    that, ra = so_truong(nam_hoc), {}
    for t in ds:
        if t["vai"] != "nop":
            continue
        for so_trang, chu in t["trang"]:
            for loai, ten, mau, bien in SO_SANH:
                if loai not in that:
                    continue
                for m in mau.finditer(chu):
                    v, dung = _so(m.group(1)), that[loai]
                    cau = _quanh(chu, m.start(), m.end())
                    gan = chu[max(0, m.start() - 45):m.end() + 40]
                    if v == dung or (bien is not None and (abs(v - dung) > max(1, dung * bien) or RE_MOT_PHAN.search(gan))):
                        continue
                    k = f"so:{t['id']}:{loai}:{v}"
                    if k not in ra:
                        ra[k] = _cho(k, "sua" if loai == "hoc_sinh" else "xem", "so_truong", f"{ten} lệch: {m.group(1)} và {dung}",
                                     f"Dữ liệu trường năm học {nam_hoc} đang có {dung}.", [_noi(t, cau, m.group(1), so_trang)])
    # Cùng một loại số mà văn bản khác ghi đúng thì chỉ ra luôn, để người xem thấy hai văn bản lệch nhau
    for k, x in ra.items():
        loai = k.split(":")[2]
        for t in ds:
            if t["vai"] != "nop" or t["id"] == x["noi"][0]["tep"]:
                continue
            for so_trang, chu in t["trang"]:
                m = next((m for l, _, mau, _ in SO_SANH if l == loai for m in mau.finditer(chu) if _so(m.group(1)) == that[loai]), None)
                if m:
                    x["noi"].append(_noi(t, _quanh(chu, m.start(), m.end()), m.group(1), so_trang))
                    break
    return list(ra.values())


def _khac(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _nhom_giong(ds: list[dict]) -> list[list[dict]]:
    """Gom các tệp giống nhau: trùng nội dung, hoặc (với ảnh) nhìn giống nhau dù khác cỡ, khác độ nén."""
    nhom: list[list[dict]] = []
    for t in ds:
        for n in nhom:
            if any(t["sha"] == x["sha"] or (t["van_tay"] and x["van_tay"] and t["la_anh"] and x["la_anh"] and _khac(t["van_tay"], x["van_tay"]) <= 12) for x in n):
                n.append(t)
                break
        else:
            nhom.append([t])
    return nhom


def soat_trung(ds: list[dict]) -> list[dict]:
    ra, theo_muc = [], {}
    anh = [t for t in ds if t["la_anh"]]
    for t in anh:
        theo_muc.setdefault(t["muc"], []).append(t)
    co = [(muc, cac, nhom, trung) for muc, cac in theo_muc.items() for nhom in [_nhom_giong(cac)] for trung in [[n for n in nhom if len(n) > 1]] if trung]
    if len(co) > 3:                 # nhiều mục cùng có ảnh trùng: gộp một dòng cho bảng gọn
        cac_nhom = [n for x in co for n in x[3]]
        ra.append(_cho("anh:*", "goi_y", "trung", f"Ảnh trùng ở {len(co)} mục", f"{sum(len(n) - 1 for n in cac_nhom)} ảnh lặp lại trong cùng một mục.",
                       [{**_noi(t), "nhom": i} for i, n in enumerate(cac_nhom, 1) for t in n]))
    else:
        for muc, cac, nhom, trung in co:
            ra.append(_cho(f"anh:{muc}", "goi_y", "trung", f"Ảnh trùng: {ten_muc(muc) or 'ảnh minh chứng'}",
                           f"{len(cac)} ảnh, {len(nhom)} ảnh khác nhau.", [{**_noi(t), "nhom": i} for i, n in enumerate(trung, 1) for t in n]))
    cheo = [n for n in _nhom_giong(anh) if len({t["muc"] for t in n}) > 1]
    if cheo:
        cac_muc = sorted({ten_muc(t["muc"]) or "ngoài thư mục" for n in cheo for t in n})
        ra.append(_cho("anh-cheo", "goi_y", "trung", "Một ảnh dùng cho nhiều mục", f"{len(cheo)} ảnh lặp lại ở: {', '.join(cac_muc)}.",
                       [{**_noi(t), "nhom": i} for i, n in enumerate(cheo, 1) for t in n]))
    van_ban = [n for n in _nhom_giong([t for t in ds if not t["la_anh"]]) if len(n) > 1]
    for n in van_ban:
        ra.append(_cho(f"tep:{n[0]['sha'][:20]}", "goi_y", "trung", "Hai tệp giống hệt nhau", ", ".join(t["ten"] for t in n[:4]), [_noi(t) for t in n]))
    return ra


def ten_muc(muc: str) -> str:
    m = re.match(r"\s*(MC[\s.-]*\d+(?:[.\-]\d+)*)", muc or "", re.I)
    return re.sub(r"\s+", "-", m.group(1).strip()).upper() if m else (muc or "")[:50]


def soat_nam_cu(ds: list[dict], nam_hoc: str) -> list[dict]:
    theo = {}
    for t in ds:
        n = t["tt"].get("nam_hoc")
        if t["vai"] == "mc" and n and re.fullmatch(r"20\d\d-20\d\d", n) and n < nam_hoc and t["tt"].get("loai") not in ("TT", "NĐ", "L", "CV", "HD"):
            theo.setdefault(t["muc"], []).append(t)
    ra = []
    for muc, cac in theo.items():
        nam = ", ".join(sorted({t["tt"]["nam_hoc"] for t in cac}))
        co_chu = sum(1 for t in ds if t["muc"] == muc and t["vai"] == "mc" and t["trang"])
        ra.append(_cho(f"cu:{muc}", "xem", "nam_cu", "Minh chứng của năm học trước",
                       (f"Cả {len(cac)} văn bản" if len(cac) == co_chu > 1 else f"{len(cac)} văn bản") + f" thuộc năm học {nam}: "
                       + ", ".join(t["ten"] for t in cac[:3]) + ("…" if len(cac) > 3 else "."),
                       [_noi(t, gia_tri=t["tt"]["nam_hoc"]) for t in cac[:20]]))
    return ra


def soat_ten_hs(ds: list[dict], can_bo: set[str]) -> list[dict]:
    """Không ghi tên ra màn hình hay CSDL, chỉ ghi số chỗ và trang."""
    ra = []
    for t in ds:
        if t["so_ten"]:
            ra.append(_cho(f"hs:{t['id']}", "sua", "ten_hs", "Tên học sinh chưa che",
                           f"Bản gốc có {t['so_ten']} chỗ ghi tên học sinh. Bản trên web đã che, bản sẽ nộp thì chưa.", [_noi(t)]))
            continue
        trang = [(s, len(tim_ten_hs(chu, can_bo))) for s, chu in t["trang"]]
        trang = [(s, n) for s, n in trang if n]
        if trang:
            ra.append(_cho(f"hs:{t['id']}", "sua", "ten_hs", "Tên học sinh chưa che",
                           f"Có khoảng {sum(n for _, n in trang)} chỗ giống họ tên học sinh kèm lớp.", [_noi(t, trang=s) for s, _ in trang[:6]]))
    return ra


def chuong_trinh_soat(ds: list[dict], nam_hoc: str) -> list[dict]:
    return soat_cho_trong(ds) + soat_so_truong(ds, nam_hoc) + soat_ten_hs(ds, _ten_can_bo(nam_hoc)) + soat_nam_cu(ds, nam_hoc) + soat_trung(ds)


# ---------- 3. AI đọc chéo ----------

LOI_NHAC = the_thuc.CHO_AI + """

Bạn giúp trường tiểu học SOÁT HỒ SƠ TRƯỚC KHI NỘP: đọc chéo các văn bản, chỉ ra chỗ cần sửa hoặc cần xem lại. Bộ hồ sơ: {ten}, năm học {nam_hoc}.

VĂN BẢN SẼ NỘP
{nop}

MINH CHỨNG
{mc}

ĐÃ BÁO RỒI, đừng nêu lại:
{da_bao}

Tìm các loại sau:
- "lech": CÙNG một sự việc mà hai chỗ ghi khác nhau về con số hoặc ngày (hai văn bản, hoặc hai chỗ trong một văn bản). Phải chắc là cùng một sự việc, cùng thời điểm.
- "rong": văn bản sẽ nộp khẳng định rộng hơn điều minh chứng ghi (vd báo cáo nói cả trường, minh chứng chỉ có một người).
- "sot": minh chứng ghi một tồn tại, hạn chế mà văn bản sẽ nộp không nhắc đến.
- "thieu": minh chứng không đủ hoặc để lẫn (vd thiếu một tháng, tài liệu của mục khác).
- "ten_tep": tên tệp nói một văn bản, nội dung là văn bản khác.

Quy tắc:
- "trich": chép NGUYÊN VĂN một đoạn ngắn (5–30 chữ) có thật trong tệp, không sửa lỗi chính tả, không thêm dấu ba chấm. "gia_tri": con số hoặc ngày nằm trong đoạn trích.
- "lech" cần đúng 2 trích, mỗi trích có "gia_tri" khác nhau; "rong" cần 2 trích (văn bản sẽ nộp trước, minh chứng sau); loại khác cần ít nhất 1 trích.
- "de_nghi": chỉ khi biết rõ câu đúng. "cu" chép nguyên văn từ văn bản SẼ NỘP, "moi" là câu thay. Không chắc thì bỏ trống. Không bịa số liệu.
- Chữ đọc từ bản quét có thể sai vài ký tự: đừng báo lỗi chính tả, đừng báo lệch do đọc nhầm một chữ.
- Không kết luận Đạt hay Không đạt. "HS-????" là tên học sinh đã che, bỏ qua.
- Chỉ nêu chỗ đáng xem, nhiều nhất 12 chỗ. Không có thì trả danh sách rỗng.
- "ten": tên lỗi, 3–9 từ, có con số nếu là lệch số (vd "Ngày kiểm tra lệch: 13/11 và 05/11"). "chi_tiet": một câu giải thích đơn giản.

Chỉ trả về MỘT JSON: {{"cho": [{{"loai": "lech", "ten": "...", "chi_tiet": "...", "trich": [{{"tep": "T1", "trich": "...", "gia_tri": "..."}}], "de_nghi": {{"tep": "T1", "cu": "...", "moi": "..."}}}}]}}"""

LOI_NHAC_SOT = """Bạn KIỂM LẠI CHỖ BỎ SÓT trong hồ sơ của trường tiểu học. Mỗi mục dưới đây là một tồn tại ghi trong minh chứng mà lần trước văn bản sẽ nộp không nhắc đến.

{muc}

VĂN BẢN SẼ NỘP (bản mới)
{nop}

Mục nào bản mới ĐÃ nhắc đến thì trả số mục và chép NGUYÊN VĂN đoạn nhắc đến (5–40 chữ). Mục chưa nhắc thì không trả.
Chỉ trả về MỘT JSON: {{"da_nhac": [{{"so": 1, "trich": "..."}}]}}"""


def _cat(van: str, toi_da: int) -> str:
    return van if len(van) <= toi_da else van[:toi_da * 3 // 4] + "\n(… lược phần giữa …)\n" + van[-toi_da // 4:]


def _khoi(t: dict, can_bo: set[str], toi_da: int) -> str:
    ten = f"{t['ten']}" + (f", mục {t['muc']}" if t["muc"] else "")
    return f"[T{t['id']}] {ten}\n{_cat(che_hs(t['van'], can_bo), toi_da)}\n"


def _cac_lo(mc: list[dict]) -> list[list[dict]]:
    lo, co = [[]], 0
    for t in mc:
        n = min(len(t["van"]), MC_MOT_TEP)
        if lo[-1] and co + n > MC_MOT_LO:
            lo.append([])
            co = 0
        lo[-1].append(t)
        co += n
    return lo


def _so_trong(s: str) -> set[str]:
    return {re.sub(r"(?<!\d)0+(?=\d)", "", x) for x in re.findall(r"\d+(?:[.,/\-]\d+)*", s or "")}


def _kiem(j: dict, theo_id: dict[int, dict], can_bo: set[str], lan: int) -> dict | None:
    """Chương trình kiểm một chỗ AI nêu. Sai lời trích, thiếu trích, hai giá trị giống nhau: bỏ."""
    loai = j.get("loai")
    if loai not in ("lech", "rong", "sot", "thieu", "ten_tep") or not isinstance(j.get("trich"), list):
        return None
    noi = []
    for x in j["trich"][:3]:
        if not isinstance(x, dict):
            return None
        m = re.search(r"\d+", str(x.get("tep", "")))
        t = theo_id.get(int(m.group())) if m else None
        trich, gt = tdg.gon(x.get("trich")), tdg.gon(x.get("gia_tri"))
        if not t or len(trich) < 6 or len(trich) > 400 or not tdg.co_nguyen_van(trich, che_hs(t["van"], can_bo)):
            return None
        if gt and tdg._so_sanh(gt) not in tdg._so_sanh(trich):
            gt = ""
        noi.append({**_noi(t, trich, gt), "vai": t["vai"]})
    if not noi or (loai in ("lech", "rong") and len(noi) < 2):
        return None
    if loai == "lech":
        a, b = noi[0]["gia_tri"], noi[1]["gia_tri"]
        if not a or not b or not _so_trong(a) or _so_trong(a) == _so_trong(b):
            return None
    if loai == "rong" and not any(n["vai"] == "nop" for n in noi):
        return None
    ten, chi_tiet = tdg.gon(j.get("ten")), tdg.gon(j.get("chi_tiet"))
    if len(ten) < 4 or re.search(r"(?:kết luận|đánh giá|tiêu chí|trường)[^.]{0,40}\b(?:không đạt|chưa đạt|đạt)\b(?! chuẩn)", f"{ten}. {chi_tiet}", re.I):
        return None
    dn, de_nghi = j.get("de_nghi"), None
    if isinstance(dn, dict) and dn.get("cu") and dn.get("moi"):
        m = re.search(r"\d+", str(dn.get("tep", "")))
        t = theo_id.get(int(m.group())) if m else None
        cu, moi = tdg.gon(dn["cu"])[:500], tdg.gon(dn["moi"])[:500]
        cho_phep = _so_trong(cu + " " + " ".join(n["trich"] for n in noi))      # câu đề nghị không được có số lạ
        if t and t["vai"] == "nop" and cu != moi and tdg.co_nguyen_van(cu, t["van"]) and _so_trong(moi) <= cho_phep:
            de_nghi = {"tep": t["id"], "cu": cu, "moi": moi}
    muc = "goi_y" if loai == "ten_tep" else "sua" if loai == "lech" and any(n.pop("vai", "") == "nop" for n in list(noi)) else "xem"
    for n in noi:
        n.pop("vai", None)
    khoa = "ai:" + loai + ":" + hashlib.sha1("|".join(sorted(f"{n['tep']}:{tdg._so_sanh(n['trich'])}" for n in noi)).encode()).hexdigest()[:24]
    return _cho(khoa, muc, loai, ten, chi_tiet, noi, de_nghi, "ai")


def _trung_y(a: dict, cac: list[dict]) -> bool:
    """AI nêu lại chỗ đã có: cùng tệp và cùng cặp giá trị, hoặc trích chồng lên nhau ở cùng một loại."""
    gt = {(n["tep"], *sorted(_so_trong(n["gia_tri"]))) for n in a["noi"] if n["gia_tri"]}
    for b in cac:
        gb = {(n["tep"], *sorted(_so_trong(n["gia_tri"]))) for n in b["noi"] if n["gia_tri"]}
        if a["loai"] == "lech" and gt and (gt == gb or (b["loai"] == "so_truong" and gb & gt)):
            return True
        if a["loai"] == b["loai"] and a["nguon"] == b["nguon"] and all(
                any(n["tep"] == m["tep"] and (tdg._so_sanh(n["trich"]) in tdg._so_sanh(m["trich"]) or tdg._so_sanh(m["trich"]) in tdg._so_sanh(n["trich"]))
                    for m in b["noi"]) for n in a["noi"]):
            return True
    return False


def _goi(bo_id: int, loi_nhac: str, toi_da: int) -> dict:
    van_ban, tt = ai.goi(loi_nhac, toi_da=toi_da)
    usd = ((tt.get("token_vao") or 0) * doc_hieu.GIA_VAO + (tt.get("token_ra") or 0) * doc_hieu.GIA_RA) / 1e6 if tt.get("nguon") == "claude" else 0.0
    with csdl.ket_noi() as c:
        c.execute("UPDATE soat_bo SET usd=usd+?, lan_goi=lan_goi+1, mo_hinh=? WHERE id=?", (usd, tt.get("mo_hinh"), bo_id))
    print(f"[soat] bộ {bo_id}: {tt.get('mo_hinh')} {tt.get('token_vao')}+{tt.get('token_ra')} token", flush=True)
    if tt.get("bi_cat"):
        raise ai.LoiAI("AI trả lời dài quá mức cho phép nên bị cắt giữa chừng")
    return ai.lay_json(van_ban)


def ai_soat(bo: dict, ds: list[dict], da_co: list[dict], lan: int) -> tuple[list[dict], str]:
    """Trả (các chỗ mới, lời báo nếu có phần AI chưa đọc được). Lỗi ở một lô không làm mất kết quả các lô khác."""
    can_bo = _ten_can_bo(bo["nam_hoc"])
    nop = [t for t in ds if t["vai"] == "nop" and t["van"]]
    mc = [t for t in ds if t["vai"] == "mc" and t["van"]]
    if not nop and not mc:
        return [], ""
    if not any(not t["ai_lan"] for t in nop):       # văn bản sẽ nộp không đổi: chỉ đọc minh chứng mới
        mc = [t for t in mc if not t["ai_lan"]]
        if not mc:
            return [], ""
    theo_id, ra, hong = {t["id"]: t for t in ds}, [], 0
    chu_nop = "\n".join(_khoi(t, can_bo, NOP_GUI_AI // max(1, len(nop))) for t in nop) or "(không có)"
    lo = _cac_lo(mc)
    for i, cac in enumerate(lo, 1):
        _buoc(bo["id"], f"AI đang đọc chéo phần {i}/{len(lo)}…")
        bao = [f"- {x['ten']}. {x['chi_tiet']}" for x in da_co + ra][-60:]
        try:
            j = _goi(bo["id"], LOI_NHAC.format(ten=bo["ten"], nam_hoc=bo["nam_hoc"], nop=chu_nop, da_bao="\n".join(bao) or "(chưa có)",
                                               mc="\n".join(_khoi(t, can_bo, MC_MOT_TEP) for t in cac) or "(không có, chỉ đọc chéo các văn bản sẽ nộp)"), tdg.TOI_DA)
        except Exception as e:
            print(f"[soat] bộ {bo['id']} phần {i} lỗi: {type(e).__name__}: {e}", flush=True)
            hong += 1
            with csdl.ket_noi() as c:           # lần sau chỉ đọc lại đúng phần hỏng
                c.executemany("UPDATE soat_tep SET ai_lan=0 WHERE id=?", [(t["id"],) for t in cac])
            continue
        tho = j.get("cho") if isinstance(j.get("cho"), list) else []
        moi = [x for x in (_kiem(y, theo_id, can_bo, lan) for y in tho if isinstance(y, dict)) if x]
        print(f"[soat] bộ {bo['id']} phần {i}: AI nêu {len(tho)} chỗ, giữ {len(moi)} chỗ có lời trích thật", flush=True)
        for x in moi:
            if not _trung_y(x, da_co + ra):
                ra.append(x)
        with csdl.ket_noi() as c:
            c.executemany("UPDATE soat_tep SET ai_lan=? WHERE id=?", [(lan, t["id"]) for t in cac])
    if not hong or mc:
        with csdl.ket_noi() as c:
            c.executemany("UPDATE soat_tep SET ai_lan=? WHERE id=?", [(lan, t["id"]) for t in nop])
    return ra, f"AI chưa đọc được {hong}/{len(lo)} phần. Bấm soát lại để đọc tiếp phần đó." if hong else ""


# ---------- 4. Soát, soát lại ----------

def _con(n: dict, van: str) -> bool:
    """Lời trích còn trong bản mới không. Bản quét đọc lại có thể khác vài chữ: chấp nhận giống 80% nếu giá trị sai vẫn còn đó."""
    if tdg.co_nguyen_van(n["trich"], van):
        return True
    tu = re.findall(r"[\w/.,\-]+", tdg._so_sanh(n["trich"]))
    if len(tu) < 4:
        return False
    bai, can = re.findall(r"[\w/.,\-]+", tdg._so_sanh(van)), set(tu)
    gt = {x.strip(".,") for x in re.findall(r"[\w/.,\-]+", tdg._so_sanh(n["gia_tri"]))}
    for i in range(0, max(1, len(bai) - len(tu) + 1)):
        khuc = bai[i:i + len(tu)]
        if len(can & set(khuc)) >= 0.8 * len(can) and gt <= {x.strip(".,") for x in khuc}:
            return True
    return False


def _kiem_sot(bo: dict, sot: list[dict], nop: list[dict]) -> set[int]:
    """Các chỗ "bỏ sót" mà bản mới đã nhắc đến (AI chỉ ra, chương trình kiểm lời trích)."""
    can_bo = _ten_can_bo(bo["nam_hoc"])
    try:
        j = _goi(bo["id"], LOI_NHAC_SOT.format(muc="\n".join(f"{i}. {x['ten']}: {x['noi'][0]['trich']}" for i, x in enumerate(sot, 1)),
                                               nop="\n".join(_khoi(t, can_bo, NOP_GUI_AI // max(1, len(nop))) for t in nop)), 2000)
    except Exception as e:
        print(f"[soat] kiểm chỗ bỏ sót lỗi: {type(e).__name__}", flush=True)
        return set()
    ra = set()
    for x in j.get("da_nhac") or []:
        if isinstance(x, dict) and str(x.get("so", "")).isdigit() and 1 <= int(x["so"]) <= len(sot) and len(tdg.gon(x.get("trich"))) >= 10 \
                and any(tdg.co_nguyen_van(x["trich"], t["van"]) for t in nop):
            ra.add(sot[int(x["so"]) - 1]["id"])
    return ra


def _ghi(bo_id: int, x: dict, lan: int):
    with csdl.ket_noi() as c:
        c.execute("""INSERT INTO soat_cho (bo_id, khoa, muc, loai, nguon, ten, chi_tiet, noi, de_nghi, lan) VALUES (?,?,?,?,?,?,?,?,?,?)
                     ON CONFLICT(bo_id, khoa) DO UPDATE SET muc=excluded.muc, ten=excluded.ten, chi_tiet=excluded.chi_tiet, noi=excluded.noi,
                     de_nghi=COALESCE(excluded.de_nghi, de_nghi), trang_thai=CASE trang_thai WHEN 'da_sua' THEN 'mo' ELSE trang_thai END""",
                  (bo_id, x["khoa"], x["muc"], x["loai"], x["nguon"], x["ten"], x["chi_tiet"], json.dumps(x["noi"], ensure_ascii=False),
                   json.dumps(x["de_nghi"], ensure_ascii=False) if x["de_nghi"] else None, lan))


def _soat(bo_id: int):
    bo = lay(bo_id)
    lan = bo["lan"] + 1
    try:
        _doc_tat_ca(bo_id)
        _buoc(bo_id, "Chương trình đang soát…")
        ds = cac_tep(bo_id, True)
        theo_id = {t["id"]: t for t in ds}
        ct = chuong_trinh_soat(ds, bo["nam_hoc"])
        cu = cac_cho(bo_id)
        het = {x["id"] for x in cu if x["nguon"] == "ct" and x["khoa"] not in {y["khoa"] for y in ct}}
        # Chỗ AI nêu lần trước: lời trích trong tệp vừa thay không còn nữa (hoặc tệp đã bỏ) thì coi là đã sửa
        for x in cu:
            if x["nguon"] == "ai" and any(n["tep"] not in theo_id or (theo_id[n["tep"]]["lan"] == lan and not _con(n, theo_id[n["tep"]]["van"])) for n in x["noi"]):
                het.add(x["id"])
        nop = [t for t in ds if t["vai"] == "nop" and t["van"]]
        co_ai = bo["dung_ai"] and ai.co_ai()
        sot = [x for x in cu if x["loai"] == "sot" and x["id"] not in het and x["trang_thai"] in ("mo", "ghi")]
        if co_ai and sot and any(t["lan"] == lan for t in nop):
            het |= _kiem_sot(bo, sot, nop)
        for x in ct:
            _ghi(bo_id, x, lan)
        with csdl.ket_noi() as c:
            c.executemany("UPDATE soat_cho SET trang_thai='da_sua' WHERE id=? AND trang_thai IN ('mo','ghi')", [(i,) for i in het])
        loi = ""
        if co_ai:
            moi, loi = ai_soat(bo, ds, [x for x in cac_cho(bo_id) if x["trang_thai"] != "da_sua" or x["loai"] == "sot"], lan)
            for x in moi:
                _ghi(bo_id, x, lan)
        elif bo["dung_ai"]:
            loi = "Chưa bật AI nên mới có phần chương trình soát. Quản trị dán khóa ở trang Cài đặt AI."
        chua = [t for t in ds if t["ghi_chu"]]
        ghi_chu = f"{len(chua)} tệp web chưa đọc được hoặc đọc chưa đủ: " + "; ".join(f"{t['ten']} ({t['ghi_chu'].rstrip('.')})" for t in chua[:5]) \
            + ("…" if len(chua) > 5 else ".") if chua else None
        dai = [t["ten"] for t in ds if co_ai and len(t["van"]) > (MC_MOT_TEP if t["vai"] == "mc" else NOP_GUI_AI // max(1, len(nop)))]
        if dai:
            ghi_chu = ((ghi_chu + " ") if ghi_chu else "") + f"AI chỉ đọc phần đầu và phần cuối của {len(dai)} tệp dài: " + ", ".join(dai[:4]) + ("…" if len(dai) > 4 else ".")
        with csdl.ket_noi() as c:
            c.execute("UPDATE soat_bo SET trang_thai='xong', buoc=NULL, loi=?, ghi_chu=?, lan=?, soat_luc=? WHERE id=?",
                      (loi or None, ghi_chu, lan, time.time(), bo_id))
    except Exception as e:
        traceback.print_exc()
        with csdl.ket_noi() as c:
            c.execute("UPDATE soat_bo SET trang_thai=?, buoc=NULL, loi=? WHERE id=?",
                      ("xong" if bo["lan"] else "cho", f"Có lỗi khi soát ({type(e).__name__}). Bấm soát lại.", bo_id))


def _buoc(bo_id: int, chu: str):
    with csdl.ket_noi() as c:
        c.execute("UPDATE soat_bo SET buoc=? WHERE id=?", (chu, bo_id))


def bat_dau(bo_id: int, dung_ai: bool = True, chay_nen: bool = True):
    _khong_ban(bo_id)
    if not any(t["vai"] == "nop" for t in cac_tep(bo_id)):
        raise ValueError("Chọn ít nhất một văn bản sẽ nộp.")
    with csdl.ket_noi() as c:        # khóa bằng chính câu UPDATE: hai người bấm cùng lúc thì chỉ một lần chạy
        if not c.execute("UPDATE soat_bo SET trang_thai='ban', buoc='Đang đọc tệp…', loi=NULL, dung_ai=? WHERE id=? AND trang_thai<>'ban'",
                         (int(dung_ai), bo_id)).rowcount:
            raise ValueError("Web đang soát bộ này.")
    if chay_nen:
        threading.Thread(target=_soat, args=(bo_id,), daemon=True).start()
    else:
        _soat(bo_id)


# ---------- kết quả ----------

def cac_cho(bo_id: int) -> list[dict]:
    tt = {"sua": 0, "xem": 1, "goi_y": 2}
    with csdl.ket_noi() as c:
        ds = [dict(r) for r in c.execute("SELECT * FROM soat_cho WHERE bo_id=? ORDER BY id", (bo_id,))]
        tep = {r["id"]: dict(r) for r in c.execute("SELECT id, vai, muc, ten, duoi, thong_tin FROM soat_tep WHERE bo_id=?", (bo_id,))}
    for x in ds:
        x["noi"], x["de_nghi"] = json.loads(x["noi"]), json.loads(x["de_nghi"]) if x["de_nghi"] else None
        for n in x["noi"]:
            n["t"] = tep.get(n["tep"])
            n["ten_ngan"] = ten_ngan(n["t"]) if n["t"] else "tệp đã bỏ"
        x["o_dau"] = list(dict.fromkeys(ten_muc(n["t"]["muc"]) if x["loai"] in ("trung", "nam_cu") and n["t"] and n["t"]["muc"] else n["ten_ngan"] for n in x["noi"]))
    ds.sort(key=lambda x: (tt[x["muc"]], x["id"]))
    return ds


def dem(ds: list[dict]) -> dict:
    con = [x for x in ds if x["trang_thai"] in ("mo", "ghi")]
    return {"tong": len(ds), "da_sua": sum(x["trang_thai"] == "da_sua" for x in ds), "bo_qua": sum(x["trang_thai"] == "bo_qua" for x in ds),
            **{m: sum(x["muc"] == m for x in con) for m in MUC}}


def quyet(bo_id: int, cho_id: int, viec: str, nguoi: str) -> str:
    """viec: ghi | bo_qua | da_sua | mo."""
    if viec not in ("ghi", "bo_qua", "da_sua", "mo"):
        raise ValueError("Việc không hợp lệ.")
    with csdl.ket_noi() as c:
        if not c.execute("UPDATE soat_cho SET trang_thai=?, nguoi=? WHERE id=? AND bo_id=?", (viec, nguoi, cho_id, bo_id)).rowcount:
            raise ValueError("Không thấy chỗ này.")
    return {"ghi": "Đã ghi vào danh sách sửa.", "bo_qua": "Đã bỏ qua, lần soát sau không báo lại.", "da_sua": "Đã đánh dấu là đã sửa.", "mo": "Đã mở lại."}[viec]


def tao_word(bo_id: int) -> tuple[str, bytes]:
    bo, ds = lay(bo_id), [x for x in cac_cho(bo_id) if x["trang_thai"] in ("mo", "ghi")]
    d = tdg._doc_moi()
    d.add_paragraph().add_run(f"Danh sách chỗ cần sửa trước khi nộp: {bo['ten']}").bold = True
    d.add_paragraph(f"Năm học {bo['nam_hoc']}. Soát lần {bo['lan']}, {time.strftime('%d/%m/%Y', time.gmtime((bo['soat_luc'] or time.time()) + 7 * 3600))}. "
                    "Web chỉ nêu chỗ cần xem, không kết luận Đạt hay Không đạt.")
    hang = []
    for i, x in enumerate(ds, 1):
        o = [("", x["ten"]), ("", x["chi_tiet"] or "")] + [(f"{n['ten_ngan']}{f', trang {n['trang']}' if n['trang'] else ''}: ", f"“{n['trich']}”") for n in x["noi"][:4] if n["trich"]]
        if x["de_nghi"]:
            o.append(("Đề nghị sửa thành: ", x["de_nghi"]["moi"]))
        hang.append([str(i), o, MUC[x["muc"]] + (" (đã ghi vào danh sách sửa)" if x["trang_thai"] == "ghi" else ""), ", ".join(x["o_dau"][:4]), ""])
    tdg._bang(d, ["TT", "Chỗ cần xem", "Mức", "Nằm ở", "Người sửa"], hang or [["", "Không còn chỗ nào", "", "", ""]], [1, 8, 2.8, 2.7, 2])
    b = io.BytesIO()
    d.save(b)
    return re.sub(r'[\\/:*?"<>|]+', "-", f"Danh sách cần sửa - {bo['ten']}.docx"), b.getvalue()
