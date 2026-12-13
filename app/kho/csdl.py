"""Cơ sở dữ liệu của kho: /data/kho/kho.db (SQLite, tách riêng với web.sqlite3 của phần báo cáo).

Bảng:
  ho_so             mỗi hồ sơ một dòng: tên gốc, người nộp, số hiệu, tên đặt lại, trạng thái nạp...
  doan              chữ của hồ sơ cắt thành đoạn khoảng 800 ký tự (kèm số trang)
  doan_tim          chỉ mục tìm toàn văn FTS5 của các đoạn (đã bỏ dấu)
  ho_so_tim         chỉ mục FTS5 của tên hồ sơ (số hiệu, tiêu đề, năm học, tên tệp gốc)
  o_bang            từng ô số trong Excel, giữ nguyên giá trị gốc (để "Lấy số liệu" về sau)
  nhat_ky_thao_tac  ai nộp, sửa, tải hồ sơ nào, lúc nào
  nhat_ky_hoi       ai hỏi kho câu gì, kết luận, mất bao lâu (để đo và cải thiện)
  hoi_ai            câu trả lời của Gemma đã có, hỏi lặp thì dùng lại
Tệp: /data/kho/moi/ (vừa nhận, chờ nạp) và /data/kho/goc/<năm học>/<loại>/ (bản gốc đã đặt tên).
"""
import os
import sqlite3
import time
from contextlib import contextmanager

from ..db import THU_MUC_DU_LIEU
from .chu import bo_dau

THU_MUC_KHO = os.path.join(THU_MUC_DU_LIEU, "kho")
DUONG_DAN_DB = os.path.join(THU_MUC_KHO, "kho.db")

TRANG_THAI = {
    "cho_nap": "Chờ nạp",
    "dang_nap": "Đang nạp",
    "xong": "Đã vào kho",
    "cho_ocr": "Chờ đọc ảnh (OCR)",
    "loi": "Bị lỗi",
}
PHAM_VI = {"rieng": "Riêng (tôi và BGH)", "chung": "Chung (mọi giáo viên)"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS ho_so (
    id INTEGER PRIMARY KEY,
    ten_goc TEXT NOT NULL,            -- tên tệp lúc nộp
    duoi TEXT NOT NULL,               -- .docx, .pdf ...
    sha256 TEXT UNIQUE NOT NULL,      -- dấu vân tay, để bỏ tệp trùng
    co_byte INTEGER NOT NULL,
    nguon TEXT NOT NULL,              -- tai_len | link | drive
    link TEXT,
    nguoi_nop INTEGER NOT NULL,
    ten_nguoi_nop TEXT NOT NULL,
    to_chuyen_mon TEXT NOT NULL DEFAULT '',
    pham_vi TEXT NOT NULL DEFAULT 'rieng',
    trang_thai TEXT NOT NULL DEFAULT 'cho_nap',
    loi TEXT,
    ghi_chu TEXT,                     -- vd: định dạng cũ chưa đọc được nội dung
    so_hieu TEXT, loai TEXT, co_quan TEXT, ngay TEXT, nam_hoc TEXT,
    tieu_de TEXT,                     -- tiêu đề chương trình đọc được (hoặc người sửa)
    da_sua_tay INTEGER NOT NULL DEFAULT 0,  -- 1 = người đã sửa số hiệu/tiêu đề/năm học, nạp lại không ghi đè
    ten_hien_thi TEXT,                -- 460/KH-ĐĐ Kế hoạch ...
    ten_luu TEXT,                     -- 460-KH-ĐĐ Ke-hoach-...  (không có đuôi)
    duong_dan TEXT NOT NULL,          -- tương đối trong /data/kho
    mo_dau TEXT,                      -- vài trăm ký tự đầu, để xem nhanh
    so_trang INTEGER, so_doan INTEGER, so_ky_tu INTEGER,
    an INTEGER NOT NULL DEFAULT 0,
    tom_tat TEXT,
    nap_luc REAL NOT NULL,
    cap_nhat_luc REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ho_so_nguoi_nop ON ho_so(nguoi_nop);
CREATE INDEX IF NOT EXISTS ho_so_trang_thai ON ho_so(trang_thai);
CREATE TABLE IF NOT EXISTS doan (
    id INTEGER PRIMARY KEY,
    ho_so_id INTEGER NOT NULL,
    thu_tu INTEGER NOT NULL,
    trang INTEGER,
    noi_dung TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS doan_ho_so ON doan(ho_so_id);
CREATE VIRTUAL TABLE IF NOT EXISTS doan_tim USING fts5(chu, tokenize="unicode61 remove_diacritics 2");
CREATE VIRTUAL TABLE IF NOT EXISTS ho_so_tim USING fts5(chu, tokenize="unicode61 remove_diacritics 2");
CREATE TABLE IF NOT EXISTS o_bang (
    ho_so_id INTEGER NOT NULL,
    trang_tinh TEXT NOT NULL, hang INTEGER NOT NULL, cot TEXT NOT NULL,
    tieu_de_hang TEXT, tieu_de_cot TEXT,
    gia_tri TEXT NOT NULL             -- đúng như trong tệp, không làm tròn (vd 87,35%)
);
CREATE INDEX IF NOT EXISTS o_bang_ho_so ON o_bang(ho_so_id);
CREATE TABLE IF NOT EXISTS nhat_ky_thao_tac (
    id INTEGER PRIMARY KEY,
    luc REAL NOT NULL,
    tk_id INTEGER, ten TEXT,
    hanh_dong TEXT NOT NULL,          -- nop, trung, sua, tai, nap_loi ...
    ho_so_id INTEGER,
    chi_tiet TEXT
);
CREATE TABLE IF NOT EXISTS nhat_ky_hoi (
    id INTEGER PRIMARY KEY,
    luc REAL NOT NULL,
    tk_id INTEGER, ten TEXT,
    cau TEXT NOT NULL,                -- câu người dùng gõ
    ket_luan TEXT NOT NULL,           -- co | gan_giong | khong
    so_ung_vien INTEGER, ho_so_dau INTEGER,
    ms INTEGER                        -- thời gian trả lời (mili giây)
);
-- GĐ5: câu trả lời của Gemma, nhớ lại để hỏi lặp không phải gọi AI lần nữa
CREATE TABLE IF NOT EXISTS hoi_ai (
    khoa TEXT PRIMARY KEY,            -- câu hỏi (bỏ dấu) + danh sách hồ sơ ứng viên
    luc REAL NOT NULL,
    cau TEXT,
    ket_qua TEXT NOT NULL,            -- JSON: ket_luan, dung, gan, nhan_xet
    mo_hinh TEXT, token_vao INTEGER, token_ra INTEGER, ms INTEGER
);
-- GĐ9: tệp Drive đã lấy về (để lần sau chỉ tải tệp mới hoặc đã sửa)
CREATE TABLE IF NOT EXISTS drive_tep (
    id TEXT PRIMARY KEY, ten TEXT, duong TEXT, phien_ban TEXT, ho_so_id INTEGER, luc REAL
);
"""


@contextmanager
def ket_noi():
    os.makedirs(THU_MUC_KHO, exist_ok=True)
    conn = sqlite3.connect(DUONG_DAN_DB, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def khoi_tao():
    for d in ("moi", "goc"):
        os.makedirs(os.path.join(THU_MUC_KHO, d), exist_ok=True)
    with ket_noi() as c:
        c.execute("PRAGMA journal_mode=WAL")   # website đọc trong lúc thợ nạp ghi
        c.executescript(SCHEMA)
        cot = {r[1] for r in c.execute("PRAGMA table_info(nhat_ky_hoi)")}
        for ten, kieu in (("ai", "TEXT"), ("ai_ms", "INTEGER"), ("ai_mo_hinh", "TEXT")):   # GĐ5: kết luận của Gemma
            if ten not in cot:
                c.execute(f"ALTER TABLE nhat_ky_hoi ADD COLUMN {ten} {kieu}")


def duong_dan_that(tuong_doi: str) -> str:
    return os.path.join(THU_MUC_KHO, tuong_doi)


# ---------- hồ sơ ----------

def tim_theo_sha(sha: str):
    with ket_noi() as c:
        return c.execute("SELECT * FROM ho_so WHERE sha256=?", (sha,)).fetchone()


def them_ho_so(**truong) -> int:
    now = time.time()
    truong.update(nap_luc=now, cap_nhat_luc=now)
    cot = ", ".join(truong)
    with ket_noi() as c:
        cur = c.execute(f"INSERT INTO ho_so ({cot}) VALUES ({','.join('?' * len(truong))})", tuple(truong.values()))
        return cur.lastrowid


def cap_nhat(ho_so_id: int, **truong):
    truong["cap_nhat_luc"] = time.time()
    cot = ", ".join(f"{k}=?" for k in truong)
    with ket_noi() as c:
        c.execute(f"UPDATE ho_so SET {cot} WHERE id=?", (*truong.values(), ho_so_id))


def lay(ho_so_id: int):
    with ket_noi() as c:
        return c.execute("SELECT * FROM ho_so WHERE id=?", (ho_so_id,)).fetchone()


def cua_nguoi(tk_id: int):
    with ket_noi() as c:
        return c.execute("SELECT * FROM ho_so WHERE nguoi_nop=? ORDER BY nap_luc DESC", (tk_id,)).fetchall()


def lay_viec_cho_nap():
    with ket_noi() as c:
        return c.execute("SELECT id FROM ho_so WHERE trang_thai='cho_nap' ORDER BY id LIMIT 1").fetchone()


def lay_viec_cho_ocr():
    """GĐ6: hồ sơ ảnh nộp trước khi có OCR, giờ đọc lại."""
    with ket_noi() as c:
        return c.execute("SELECT id FROM ho_so WHERE trang_thai='cho_ocr' ORDER BY id LIMIT 1").fetchone()


def dat_lai_dang_nap():
    """Lúc khởi động: hồ sơ đang nạp dở (máy tắt giữa chừng) thì nạp lại."""
    with ket_noi() as c:
        c.execute("UPDATE ho_so SET trang_thai='cho_nap' WHERE trang_thai='dang_nap'")


def chu_ten(h) -> str:
    """Chuỗi dùng để tìm theo tên: số hiệu, tiêu đề, năm học, tên tệp gốc (đã bỏ dấu)."""
    phan = [h["so_hieu"], h["tieu_de"], h["nam_hoc"] and f"nam hoc {h['nam_hoc']}", h["ten_goc"], h["ten_luu"]]
    return bo_dau(" ".join(p for p in phan if p))


def ghi_ten_tim(c, ho_so_id: int):
    h = c.execute("SELECT * FROM ho_so WHERE id=?", (ho_so_id,)).fetchone()
    c.execute("DELETE FROM ho_so_tim WHERE rowid=?", (ho_so_id,))
    c.execute("INSERT INTO ho_so_tim(rowid, chu) VALUES (?,?)", (ho_so_id, chu_ten(h)))


def ghi_chi_muc(ho_so_id: int, doan: list[tuple[int | None, str]], o: list[tuple], **truong):
    """Xóa chỉ mục cũ của hồ sơ rồi ghi mới (đoạn chữ, ô Excel, tên) trong MỘT giao dịch."""
    truong["cap_nhat_luc"] = time.time()
    with ket_noi() as c:
        cu = [r[0] for r in c.execute("SELECT id FROM doan WHERE ho_so_id=?", (ho_so_id,))]
        c.executemany("DELETE FROM doan_tim WHERE rowid=?", [(i,) for i in cu])
        c.execute("DELETE FROM doan WHERE ho_so_id=?", (ho_so_id,))
        c.execute("DELETE FROM o_bang WHERE ho_so_id=?", (ho_so_id,))
        for i, (trang, noi_dung) in enumerate(doan):
            cur = c.execute("INSERT INTO doan (ho_so_id, thu_tu, trang, noi_dung) VALUES (?,?,?,?)",
                            (ho_so_id, i, trang, noi_dung))
            c.execute("INSERT INTO doan_tim(rowid, chu) VALUES (?,?)", (cur.lastrowid, bo_dau(noi_dung)))
        c.executemany("INSERT INTO o_bang (ho_so_id, trang_tinh, hang, cot, tieu_de_hang, tieu_de_cot, gia_tri)"
                      " VALUES (?,?,?,?,?,?,?)", [(ho_so_id, *x) for x in o])
        cot = ", ".join(f"{k}=?" for k in truong)
        c.execute(f"UPDATE ho_so SET {cot} WHERE id=?", (*truong.values(), ho_so_id))
        ghi_ten_tim(c, ho_so_id)


def cap_nhat_ten(ho_so_id: int, **truong):
    """Đổi tên / số hiệu / năm học và cập nhật chỉ mục tên trong một giao dịch."""
    truong["cap_nhat_luc"] = time.time()
    cot = ", ".join(f"{k}=?" for k in truong)
    with ket_noi() as c:
        c.execute(f"UPDATE ho_so SET {cot} WHERE id=?", (*truong.values(), ho_so_id))
        ghi_ten_tim(c, ho_so_id)


def so_o_bang(ho_so_id: int) -> int:
    with ket_noi() as c:
        return c.execute("SELECT COUNT(*) FROM o_bang WHERE ho_so_id=?", (ho_so_id,)).fetchone()[0]


def vai_o_bang(ho_so_id: int, n: int = 8):
    with ket_noi() as c:
        return c.execute("SELECT * FROM o_bang WHERE ho_so_id=? LIMIT ?", (ho_so_id, n)).fetchall()


# ---------- nhật ký ----------

def ghi_thao_tac(tk, hanh_dong: str, ho_so_id: int | None = None, chi_tiet: str = ""):
    with ket_noi() as c:
        c.execute("INSERT INTO nhat_ky_thao_tac (luc, tk_id, ten, hanh_dong, ho_so_id, chi_tiet) VALUES (?,?,?,?,?,?)",
                  (time.time(), tk["id"] if tk else None, tk["ho_ten"] if tk else "Hệ thống", hanh_dong, ho_so_id,
                   chi_tiet[:500]))


def nhat_ky_cua(ho_so_id: int):
    with ket_noi() as c:
        return c.execute("SELECT * FROM nhat_ky_thao_tac WHERE ho_so_id=? ORDER BY luc", (ho_so_id,)).fetchall()


# ---------- quản lý kho (GĐ3) ----------

TRANG_MOT_LAN = 20


def _cau_tim(tim: str) -> str | None:
    """'sơ kết thư viện' -> '"so"* "ket"* "thu"* "vien"*' (mỗi từ phải có, cho phép gõ dở)."""
    import re
    tu = re.findall(r"[a-z0-9]+", bo_dau(tim))
    return " ".join(f'"{t}"*' for t in tu[:12]) or None


def danh_sach(loc: dict, trang: int = 1):
    """Danh sách hồ sơ toàn trường theo bộ lọc. Trả về (các dòng, tổng số)."""
    dk, ts = ["1=1"], []
    cau = _cau_tim(loc.get("tim", ""))
    if cau:
        dk.append("h.id IN (SELECT rowid FROM ho_so_tim WHERE ho_so_tim MATCH ?)")
        ts.append(cau)
    for khoa, cot in (("nguoi_nop", "h.nguoi_nop"), ("to", "h.to_chuyen_mon"), ("nam_hoc", "h.nam_hoc"),
                      ("loai", "h.loai"), ("trang_thai", "h.trang_thai"), ("pham_vi", "h.pham_vi")):
        v = loc.get(khoa)
        if v == "__trong__":
            dk.append(f"({cot} IS NULL OR {cot}='')")
        elif v:
            dk.append(f"{cot}=?")
            ts.append(v)
    if loc.get("co_anh"):       # chỉ hồ sơ đã gắn ảnh minh chứng từ website trường (bảng của ghep_anh.py)
        dk.append("h.id IN (SELECT ho_so_id FROM ghep_anh WHERE trang_thai IN ('tu_dong','xac_nhan'))")
    if loc.get("an") in ("0", "1"):
        dk.append("h.an=?")
        ts.append(int(loc["an"]))
    where = " AND ".join(dk)
    with ket_noi() as c:
        tong = c.execute(f"SELECT COUNT(*) FROM ho_so h WHERE {where}", ts).fetchone()[0]
        dong = c.execute(f"SELECT h.* FROM ho_so h WHERE {where} ORDER BY h.nap_luc DESC, h.id DESC LIMIT ? OFFSET ?",
                         (*ts, TRANG_MOT_LAN, (max(trang, 1) - 1) * TRANG_MOT_LAN)).fetchall()
    return dong, tong


def gia_tri_loc():
    """Các giá trị có trong kho, để làm danh sách chọn ở bộ lọc."""
    with ket_noi() as c:
        lay_cot = lambda cot: [r[0] for r in c.execute(
            f"SELECT DISTINCT {cot} FROM ho_so WHERE {cot} IS NOT NULL AND {cot}!='' ORDER BY {cot}")]
        return {"nam_hoc": lay_cot("nam_hoc")[::-1], "loai": lay_cot("loai"), "to": lay_cot("to_chuyen_mon"),
                "nguoi": c.execute("SELECT DISTINCT nguoi_nop, ten_nguoi_nop FROM ho_so ORDER BY ten_nguoi_nop").fetchall()}


def dem_tong_quan():
    tuan_truoc = time.time() - 7 * 86400
    with ket_noi() as c:
        r = c.execute("SELECT COUNT(*), SUM(nap_luc>=?), SUM(trang_thai IN ('cho_nap','dang_nap','cho_ocr')),"
                      " SUM(trang_thai='loi'), SUM(an) FROM ho_so", (tuan_truoc,)).fetchone()
    return {"tong": r[0] or 0, "moi_tuan": r[1] or 0, "dang_cho": r[2] or 0, "loi": r[3] or 0, "an": r[4] or 0}


def xoa(ho_so_id: int) -> str | None:
    """Xóa hồ sơ khỏi kho: bỏ chỉ mục, chuyển tệp gốc vào /data/kho/thung-rac/ (quản trị còn lấy lại được)."""
    import shutil
    h = lay(ho_so_id)
    if not h:
        return None
    thung_rac = os.path.join(THU_MUC_KHO, "thung-rac")
    os.makedirs(thung_rac, exist_ok=True)
    nguon = duong_dan_that(h["duong_dan"])
    dich = os.path.join(thung_rac, f"{ho_so_id}-{os.path.basename(nguon)}")
    if os.path.isfile(nguon):
        shutil.move(nguon, dich)
    with ket_noi() as c:
        cu = [r[0] for r in c.execute("SELECT id FROM doan WHERE ho_so_id=?", (ho_so_id,))]
        c.executemany("DELETE FROM doan_tim WHERE rowid=?", [(i,) for i in cu])
        c.execute("DELETE FROM doan WHERE ho_so_id=?", (ho_so_id,))
        c.execute("DELETE FROM o_bang WHERE ho_so_id=?", (ho_so_id,))
        c.execute("DELETE FROM ho_so_tim WHERE rowid=?", (ho_so_id,))
        c.execute("DELETE FROM ho_so WHERE id=?", (ho_so_id,))
    return h["ten_hien_thi"] or h["ten_goc"]


def nhat_ky_gan_day(n: int = 200, hanh_dong: str = ""):
    sql, ts = "SELECT * FROM nhat_ky_thao_tac", []
    if hanh_dong:
        sql += " WHERE hanh_dong=?"
        ts.append(hanh_dong)
    with ket_noi() as c:
        return c.execute(sql + " ORDER BY luc DESC LIMIT ?", (*ts, n)).fetchall()
