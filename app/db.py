"""Kho dữ liệu của website: tài khoản và phiên đăng nhập.

Dùng SQLite cho đơn giản: một tệp duy nhất trong thư mục dữ liệu, dễ sao lưu.
(Hồ sơ, nhật ký thao tác, dữ liệu trường nằm ở kho.db, xem app/kho/csdl.py.)
"""
import os
import sqlite3
import secrets
import time
from contextlib import contextmanager

THU_MUC_DU_LIEU = os.environ.get("THU_MUC_DU_LIEU", "/data")
DUONG_DAN_DB = os.path.join(THU_MUC_DU_LIEU, "web.sqlite3")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tai_khoan (
    id INTEGER PRIMARY KEY,
    ten_dang_nhap TEXT UNIQUE NOT NULL,
    ho_ten TEXT NOT NULL,
    mat_khau_bam TEXT NOT NULL,
    vai_tro TEXT NOT NULL DEFAULT 'giao_vien',  -- 'giao_vien', 'bgh' hoặc 'quan_tri' (xem phan_quyen.py)
    to_chuyen_mon TEXT NOT NULL DEFAULT '',
    hoat_dong INTEGER NOT NULL DEFAULT 1       -- 0 = đã khóa, không đăng nhập được
);
CREATE TABLE IF NOT EXISTS phien (
    ma TEXT PRIMARY KEY,            -- chuỗi ngẫu nhiên, nằm trong cookie
    tk_id INTEGER NOT NULL,
    tao_luc REAL NOT NULL           -- quá 8 giờ thì hết hạn
);
"""


@contextmanager
def ket_noi():
    os.makedirs(THU_MUC_DU_LIEU, exist_ok=True)
    conn = sqlite3.connect(DUONG_DAN_DB, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def khoi_tao():
    with ket_noi() as c:
        c.executescript(SCHEMA)
        # Nâng cấp cơ sở dữ liệu cũ (trước GĐ1 chỉ có 'quan_tri' và 'can_bo')
        cot = {r["name"] for r in c.execute("PRAGMA table_info(tai_khoan)")}
        if "to_chuyen_mon" not in cot:
            c.execute("ALTER TABLE tai_khoan ADD COLUMN to_chuyen_mon TEXT NOT NULL DEFAULT ''")
        if "hoat_dong" not in cot:
            c.execute("ALTER TABLE tai_khoan ADD COLUMN hoat_dong INTEGER NOT NULL DEFAULT 1")
        c.execute("UPDATE tai_khoan SET vai_tro='bgh' WHERE vai_tro='can_bo'")  # cán bộ quản lý = BGH


# ---------- phiên đăng nhập (lưu ở máy chủ để đăng xuất là hết hiệu lực ngay) ----------

PHIEN_TOI_DA = 8 * 3600


def tao_phien(tk_id: int) -> str:
    ma = secrets.token_urlsafe(32)
    with ket_noi() as c:
        c.execute("DELETE FROM phien WHERE tao_luc < ?", (time.time() - PHIEN_TOI_DA,))
        c.execute("INSERT INTO phien (ma, tk_id, tao_luc) VALUES (?,?,?)", (ma, tk_id, time.time()))
    return ma


def tk_cua_phien(ma: str):
    """id tài khoản của phiên còn hạn, hoặc None (đã đăng xuất, hết hạn, hoặc không có)."""
    if not ma:
        return None
    with ket_noi() as c:
        r = c.execute("SELECT tk_id FROM phien WHERE ma=? AND tao_luc >= ?",
                      (ma, time.time() - PHIEN_TOI_DA)).fetchone()
    return r["tk_id"] if r else None


def xoa_phien(ma: str):
    if ma:
        with ket_noi() as c:
            c.execute("DELETE FROM phien WHERE ma=?", (ma,))


# ---------- Tài khoản ----------

def tim_tai_khoan(ten_dang_nhap: str):
    with ket_noi() as c:
        return c.execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap=?", (ten_dang_nhap,)).fetchone()


def lay_tai_khoan(tk_id: int):
    with ket_noi() as c:
        return c.execute("SELECT * FROM tai_khoan WHERE id=?", (tk_id,)).fetchone()


def danh_sach_tai_khoan():
    with ket_noi() as c:
        return c.execute("SELECT * FROM tai_khoan ORDER BY hoat_dong DESC, vai_tro, ho_ten").fetchall()


def so_quan_tri_hoat_dong() -> int:
    with ket_noi() as c:
        return c.execute("SELECT COUNT(*) FROM tai_khoan WHERE vai_tro='quan_tri' AND hoat_dong=1").fetchone()[0]


def tao_tai_khoan(ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro, to_chuyen_mon="") -> bool:
    """Thêm tài khoản mới. Trả về False nếu tên đăng nhập đã có (không ghi đè)."""
    with ket_noi() as c:
        try:
            c.execute("INSERT INTO tai_khoan (ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro, to_chuyen_mon)"
                      " VALUES (?,?,?,?,?)", (ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro, to_chuyen_mon))
            return True
        except sqlite3.IntegrityError:
            return False


def sua_tai_khoan(tk_id: int, **truong):
    cot = ", ".join(f"{k}=?" for k in truong)
    with ket_noi() as c:
        c.execute(f"UPDATE tai_khoan SET {cot} WHERE id=?", (*truong.values(), tk_id))


def luu_tai_khoan(ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro="giao_vien"):
    with ket_noi() as c:
        c.execute(
            "INSERT INTO tai_khoan (ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro) VALUES (?,?,?,?)"
            " ON CONFLICT(ten_dang_nhap) DO UPDATE SET ho_ten=excluded.ho_ten,"
            " mat_khau_bam=excluded.mat_khau_bam, vai_tro=excluded.vai_tro, hoat_dong=1",
            (ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro),
        )
