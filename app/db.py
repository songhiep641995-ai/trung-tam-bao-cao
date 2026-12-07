"""Kho dữ liệu của website: tài khoản, việc (job), nhật ký.

Dùng SQLite cho đơn giản: một tệp duy nhất trong thư mục dữ liệu, dễ sao lưu.
Mỗi việc là một lần "giao cho Hermes lập một báo cáo".
"""
import json
import os
import sqlite3
import time
from contextlib import contextmanager

THU_MUC_DU_LIEU = os.environ.get("THU_MUC_DU_LIEU", "/data")
DUONG_DAN_DB = os.path.join(THU_MUC_DU_LIEU, "web.sqlite3")

# Trạng thái của một việc, theo đúng thứ tự trong quy trình
TRANG_THAI = {
    "cho_chay": "Chờ Hermes nhận",
    "dang_chay": "Hermes đang làm",
    "can_hoi": "Hermes cần anh/chị trả lời",
    "cho_duyet": "Chờ duyệt",
    "tra_lai": "Đã trả lại, Hermes đang sửa",
    "da_duyet": "Đã duyệt",
    "loi": "Bị lỗi",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS tai_khoan (
    id INTEGER PRIMARY KEY,
    ten_dang_nhap TEXT UNIQUE NOT NULL,
    ho_ten TEXT NOT NULL,
    mat_khau_bam TEXT NOT NULL,
    vai_tro TEXT NOT NULL DEFAULT 'can_bo'   -- 'quan_tri' hoặc 'can_bo'
);
CREATE TABLE IF NOT EXISTS viec (
    id INTEGER PRIMARY KEY,
    tieu_de TEXT NOT NULL,
    ky_so_lieu TEXT,                -- ví dụ "Năm học 2026-2027" hoặc "Tháng 12/2026"
    loi_dan TEXT,
    tep_dau_vao TEXT NOT NULL DEFAULT '[]',   -- danh sách tên tệp (JSON)
    trang_thai TEXT NOT NULL DEFAULT 'cho_chay',
    buoc_hien_tai TEXT,
    cau_hoi TEXT,                   -- câu Hermes đang hỏi cán bộ
    hoi_thoai TEXT NOT NULL DEFAULT '[]',     -- lịch sử trao đổi với Hermes (JSON)
    nguoi_tao INTEGER NOT NULL,
    nguoi_duyet INTEGER,
    ghi_chu_duyet TEXT,
    tao_luc REAL NOT NULL,
    cap_nhat_luc REAL NOT NULL,
    duyet_luc REAL
);
CREATE TABLE IF NOT EXISTS nhat_ky (
    id INTEGER PRIMARY KEY,
    viec_id INTEGER NOT NULL,
    luc REAL NOT NULL,
    ai TEXT NOT NULL,               -- tên người, hoặc "Hermes", hoặc "Hệ thống"
    noi_dung TEXT NOT NULL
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


def ghi_nhat_ky(viec_id: int, ai: str, noi_dung: str):
    with ket_noi() as c:
        c.execute(
            "INSERT INTO nhat_ky (viec_id, luc, ai, noi_dung) VALUES (?,?,?,?)",
            (viec_id, time.time(), ai, noi_dung),
        )


def tao_viec(tieu_de, ky_so_lieu, loi_dan, tep, nguoi_tao) -> int:
    now = time.time()
    with ket_noi() as c:
        cur = c.execute(
            "INSERT INTO viec (tieu_de, ky_so_lieu, loi_dan, tep_dau_vao, nguoi_tao, tao_luc, cap_nhat_luc)"
            " VALUES (?,?,?,?,?,?,?)",
            (tieu_de, ky_so_lieu, loi_dan, json.dumps(tep, ensure_ascii=False), nguoi_tao, now, now),
        )
        return cur.lastrowid


def cap_nhat_viec(viec_id: int, **truong):
    truong["cap_nhat_luc"] = time.time()
    cot = ", ".join(f"{k}=?" for k in truong)
    with ket_noi() as c:
        c.execute(f"UPDATE viec SET {cot} WHERE id=?", (*truong.values(), viec_id))


def lay_viec(viec_id: int):
    with ket_noi() as c:
        return c.execute(
            "SELECT v.*, t.ho_ten AS ten_nguoi_tao, d.ho_ten AS ten_nguoi_duyet FROM viec v"
            " JOIN tai_khoan t ON t.id=v.nguoi_tao LEFT JOIN tai_khoan d ON d.id=v.nguoi_duyet"
            " WHERE v.id=?",
            (viec_id,),
        ).fetchone()


def danh_sach_viec(trang_thai: list[str] | None = None, tim: str = ""):
    sql = ("SELECT v.*, t.ho_ten AS ten_nguoi_tao FROM viec v JOIN tai_khoan t ON t.id=v.nguoi_tao WHERE 1=1")
    tham_so = []
    if trang_thai:
        sql += f" AND v.trang_thai IN ({','.join('?' * len(trang_thai))})"
        tham_so += trang_thai
    if tim:
        sql += " AND (v.tieu_de LIKE ? OR v.ky_so_lieu LIKE ?)"
        tham_so += [f"%{tim}%", f"%{tim}%"]
    sql += " ORDER BY v.cap_nhat_luc DESC"
    with ket_noi() as c:
        return c.execute(sql, tham_so).fetchall()


def nhat_ky_cua(viec_id: int):
    with ket_noi() as c:
        return c.execute("SELECT * FROM nhat_ky WHERE viec_id=? ORDER BY luc", (viec_id,)).fetchall()


# ---------- Tài khoản ----------

def tim_tai_khoan(ten_dang_nhap: str):
    with ket_noi() as c:
        return c.execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap=?", (ten_dang_nhap,)).fetchone()


def lay_tai_khoan(tk_id: int):
    with ket_noi() as c:
        return c.execute("SELECT * FROM tai_khoan WHERE id=?", (tk_id,)).fetchone()


def luu_tai_khoan(ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro="can_bo"):
    with ket_noi() as c:
        c.execute(
            "INSERT INTO tai_khoan (ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro) VALUES (?,?,?,?)"
            " ON CONFLICT(ten_dang_nhap) DO UPDATE SET ho_ten=excluded.ho_ten,"
            " mat_khau_bam=excluded.mat_khau_bam, vai_tro=excluded.vai_tro",
            (ten_dang_nhap, ho_ten, mat_khau_bam, vai_tro),
        )


def lay_viec_can_chay():
    """Việc đang chờ Hermes: mới giao, hoặc vừa được trả lời / trả lại."""
    with ket_noi() as c:
        return c.execute(
            "SELECT id FROM viec WHERE trang_thai IN ('cho_chay','tra_lai') ORDER BY cap_nhat_luc LIMIT 1"
        ).fetchone()
