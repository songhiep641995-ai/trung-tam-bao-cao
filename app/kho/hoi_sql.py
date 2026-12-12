"""Bé Mây hiểu câu hỏi dữ liệu trường bằng AI (GĐ10), không cần dạy từng câu.

  1. AI nhận: tên bảng, tên cột, các GIÁ TRỊ có thể chọn (chức vụ, dân tộc, tên lớp...) và câu hỏi.
     AI KHÔNG nhận dòng dữ liệu nào, không thấy tên giáo viên trong bảng, không bao giờ có tên học sinh
     (máy chủ không có tên học sinh).
  2. AI viết MỘT câu SQL chỉ đọc (SELECT) + mẫu câu trả lời.
  3. Chương trình kiểm: chỉ SELECT, chỉ 3 bảng dữ liệu trường, đúng năm học; chạy trên kết nối chỉ đọc,
     có giới hạn thời gian; rồi tự điền con số vào câu trả lời (AI không thấy kết quả).
  4. Câu đã hỏi (cùng cách viết) thì dùng lại SQL đã lưu, trả lời ngay.
"""
import json
import os
import re
import sqlite3
import time

from . import ai, du_lieu_truong as dlt
from .chu import bo_dau
from .csdl import DUONG_DAN_DB, ket_noi

BANG_DUOC = {"dl_hoc_sinh", "dl_giao_vien", "dl_lop"}
CAM = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|"
                 r"load_extension|sqlite_master|sqlite_schema|trigger)\b", re.I)
MO_TA_BANG = {
    "dl_hoc_sinh": "học sinh (mỗi dòng 1 em; KHÔNG có họ tên, chỉ mã HS)",
    "dl_giao_vien": "cán bộ, giáo viên, nhân viên (mỗi dòng 1 người). ngay_sinh dạng 'YYYY-MM' (chỉ tháng/năm)",
    "dl_lop": "lớp học (mỗi dòng 1 lớp; gvcn = họ tên giáo viên chủ nhiệm)",
}
COT_KHONG_GUI_GIA_TRI = {"ma", "ho_ten", "gvcn", "ngay_sinh", "stt"}   # tên người / mã: không gửi giá trị cho AI

SCHEMA = """
CREATE TABLE IF NOT EXISTS hoi_sql (
    khoa TEXT PRIMARY KEY, cau TEXT, nam_hoc TEXT, sql TEXT, mau TEXT, tieu_de TEXT,
    mo_hinh TEXT, luc REAL, lan_dung INTEGER DEFAULT 0
);
"""

LOI_NHAC = """Bạn là trợ lý dữ liệu của một trường tiểu học. Viết MỘT câu SQLite SELECT trả lời câu hỏi.
Quy tắc:
- Chỉ dùng các bảng/cột dưới đây. Luôn lọc nam_hoc = '{nam_hoc}' cho mọi bảng dùng tới.
- So khớp chữ: dùng giá trị đúng như danh sách cho sẵn (phân biệt dấu). Khi câu hỏi nêu tên người
  (vd "cô Hiền", "thầy Hùng") thì dùng ho_ten LIKE '%Hiền%' hoặc gvcn LIKE '%Hiền%' (lấy chữ từ câu hỏi).
- "Giáo viên" thường là người có vi_tri là giáo viên; "cán bộ quản lý" xem vi_tri/chuc_vu; chọn theo giá trị có thật.
- Câu hỏi "bao nhiêu" -> SELECT COUNT(*). Câu hỏi "tên gì/là ai/những ai/liệt kê" -> trả về cột ho_ten (và cột liên quan).
  Nếu vừa hỏi số vừa hỏi tên, trả danh sách tên (chương trình tự đếm số dòng).
- Không dùng LIMIT nhỏ hơn 200.
{cau_truoc}
Bảng:
{luoc_do}

Câu hỏi: "{cau}"

Trả về đúng một JSON:
{{"sql": "<câu SELECT>", "kieu": "so" | "danh_sach", "mau": "<câu trả lời tiếng Việt, dùng {{so}} cho con số, vd 'Trường có {{so}} hiệu trưởng nữ.'>", "tieu_de": ["<tên cột hiển thị>", ...]}}
Nếu không trả lời được từ các bảng này: {{"khong_duoc": true, "ly_do": "<ngắn gọn, nói thiếu cột/dữ liệu gì>"}}"""


def khoi_tao():
    with ket_noi() as c:
        c.executescript(SCHEMA)


def luoc_do(nam_hoc: str) -> str:
    dong = []
    with ket_noi() as c:
        for bang in sorted(BANG_DUOC):
            cot = [r[1] for r in c.execute(f"PRAGMA table_info({bang})")]
            phan = []
            for k in cot:
                if k == "nam_hoc":
                    continue
                if k in COT_KHONG_GUI_GIA_TRI:
                    phan.append(k)
                    continue
                gt = [r[0] for r in c.execute(
                    f"SELECT DISTINCT {k} FROM {bang} WHERE nam_hoc = ? AND {k} IS NOT NULL AND {k} != '' LIMIT 41", (nam_hoc,))]
                vi_du = ", ".join(f"'{g}'" for g in gt[:40]) + (" …" if len(gt) > 40 else "")
                phan.append(f"{k} [{vi_du or 'trống'}]")
            dong.append(f"- {bang}: {MO_TA_BANG[bang]}\n  cột: " + "; ".join(phan))
    return "\n".join(dong)


def kiem_sql(sql: str, nam_hoc: str) -> str:
    """Chỉ cho phép một câu SELECT trên 3 bảng dữ liệu trường. Sai thì báo lỗi, không chạy."""
    s = (sql or "").strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", s):
        raise ValueError("không phải câu SELECT")
    if ";" in s or "--" in s or "/*" in s:
        raise ValueError("có nhiều câu lệnh hoặc chú thích")
    if CAM.search(s):
        raise ValueError("có lệnh không được phép")
    bang = {b.lower() for b in re.findall(r"(?i)\b(?:from|join)\s+([a-z_][a-z0-9_]*)", s)}
    cte = {b.lower() for b in re.findall(r"(?i)\b([a-z_][a-z0-9_]*)\s+as\s*\(", s)}
    if not bang or not (bang - cte) <= BANG_DUOC:
        raise ValueError(f"dùng bảng không được phép: {', '.join(sorted(bang - cte - BANG_DUOC))}")
    if nam_hoc not in s:
        raise ValueError("thiếu điều kiện năm học")
    return s


def chay_sql(sql: str, gioi_han: int = 200) -> tuple[list[str], list[tuple]]:
    """Chạy trên kết nối CHỈ ĐỌC, tối đa ~2 giây."""
    conn = sqlite3.connect(f"file:{DUONG_DAN_DB}?mode=ro", uri=True, timeout=5)
    try:
        conn.execute("PRAGMA query_only = 1")
        het = time.time() + 2
        conn.set_progress_handler(lambda: 1 if time.time() > het else 0, 10000)
        cur = conn.execute(sql)
        cot = [d[0] for d in cur.description or []]
        return cot, cur.fetchmany(gioi_han)
    finally:
        conn.close()


def _khoa(cau: str, nam_hoc: str) -> str:
    return nam_hoc + "|" + re.sub(r"[^a-z0-9/ ]", "", bo_dau(cau).lower()).strip()


def _lay_luu(khoa: str):
    with ket_noi() as c:
        r = c.execute("SELECT * FROM hoi_sql WHERE khoa = ?", (khoa,)).fetchone()
        if r:
            c.execute("UPDATE hoi_sql SET lan_dung = lan_dung + 1 WHERE khoa = ?", (khoa,))
        return dict(r) if r else None


def _luu(khoa, cau, nam_hoc, sql, mau, tieu_de, mo_hinh):
    with ket_noi() as c:
        c.execute("INSERT OR REPLACE INTO hoi_sql (khoa, cau, nam_hoc, sql, mau, tieu_de, mo_hinh, luc) VALUES (?,?,?,?,?,?,?,?)",
                  (khoa, cau, nam_hoc, sql, mau, json.dumps(tieu_de, ensure_ascii=False), mo_hinh, time.time()))


def _dien(mau: str, so) -> str:
    mau = (mau or "").strip() or "Kết quả: {so}."
    return mau.replace("{so}", str(so)) if "{so}" in mau else f"{mau} ({so})"


def tra_loi(cau: str, nam_hoc: str, truoc: str = "", dung_ai: bool = True) -> dict:
    """{trang_thai: xong|can_ai|ai_ban|khong_hieu|loi_sql, ...}. Kết quả do chương trình đọc từ CSDL."""
    t0 = time.perf_counter()
    cau_day_du = f"{truoc} → {cau}" if truoc else cau
    khoa = _khoa(cau_day_du, nam_hoc)
    luu = _lay_luu(khoa)
    tt = {}
    if luu:
        sql, mau, tieu_de, mo_hinh = luu["sql"], luu["mau"], json.loads(luu["tieu_de"] or "[]"), luu["mo_hinh"]
        kieu = "danh_sach" if tieu_de and not re.search(r"(?i)^\s*select\s+count\(", sql) else "so"
    else:
        if not dung_ai:
            return {"trang_thai": "can_ai", "nam_hoc": nam_hoc}
        loi_nhac = LOI_NHAC.format(
            nam_hoc=nam_hoc, luoc_do=luoc_do(nam_hoc), cau=cau.replace('"', "'"),
            cau_truoc=f'- Câu hỏi ngay trước của người dùng (để hiểu "đó", "họ", "vậy"): "{truoc}"' if truoc else "")
        try:
            van_ban, tt = ai.goi(loi_nhac, phu=os.environ.get("KHO_MO_HINH_PHU_DU_LIEU"))
            j = ai.lay_json(van_ban)
        except ai.LoiAI as e:
            return {"trang_thai": "ai_ban", "nam_hoc": nam_hoc, "loi": str(e)}
        if j.get("khong_duoc") or not j.get("sql"):
            return {"trang_thai": "khong_hieu", "nam_hoc": nam_hoc, "ly_do": str(j.get("ly_do", ""))[:200]}
        sql, mau, kieu = j["sql"], str(j.get("mau", "")), j.get("kieu", "so")
        tieu_de = [str(x) for x in (j.get("tieu_de") or [])][:8] if kieu == "danh_sach" else []
        mo_hinh = tt.get("mo_hinh")
    try:
        sql = kiem_sql(sql, nam_hoc)
        cot, hang = chay_sql(sql)
    except (ValueError, sqlite3.Error) as e:
        return {"trang_thai": "loi_sql", "nam_hoc": nam_hoc, "ly_do": str(e)[:200], "sql": sql}
    if kieu == "danh_sach" or len(cot) > 1 or len(hang) > 1:
        so = len(hang)
        bang = {"tieu_de": tieu_de if len(tieu_de) == len(cot) else cot, "hang": [[("" if v is None else str(v)) for v in h] for h in hang]}
        cau_tl = _dien(mau, so)
    else:
        so = hang[0][0] if hang else 0
        bang = None
        cau_tl = _dien(mau, so)
    if not luu:
        _luu(khoa, cau_day_du, nam_hoc, sql, mau, tieu_de, mo_hinh)
    lan = dlt.tong_quan(nam_hoc)
    nguon = ", ".join(f"danh sách {dlt.TEN_BANG[b].lower()}" for b in dlt.BANG if f"dl_{b}" in sql and lan.get(b))
    return {"trang_thai": "xong", "nam_hoc": nam_hoc, "cau_tra_loi": cau_tl, "bang_kq": bang, "sql": sql,
            "nguon": f"{nguon[:1].upper() + nguon[1:]} năm học {nam_hoc}" if nguon else f"Dữ liệu trường năm học {nam_hoc}",
            "cach": "da_luu" if luu else "ai", "mo_hinh": mo_hinh, "ms": round((time.perf_counter() - t0) * 1000)}
