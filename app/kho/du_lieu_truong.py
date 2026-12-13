"""Dữ liệu trường: học sinh, giáo viên, lớp theo từng năm học (để Bé Mây đếm, thống kê).

Nguyên tắc bảo vệ (BGH yêu cầu):
  - Học sinh: máy chủ KHÔNG nhận họ tên, ngày sinh đầy đủ, mã định danh Bộ, số định danh cá nhân.
    Trình duyệt ở máy trường tách các cột đó vào bảng mã (mã hóa, nằm trên máy trường),
    chỉ gửi lên mã HS (HS-XXXX) + các cột thống kê.
  - Giáo viên: giữ họ tên (anh đã chọn); KHÔNG nhận điện thoại, mã định danh, ngày sinh đầy đủ (chỉ năm sinh).
  - Máy chủ kiểm lại: cột nào không nằm trong danh sách cho phép thì từ chối cả lần nạp.
Mỗi lần nạp một bảng của một năm học sẽ THAY TOÀN BỘ bảng đó của năm học ấy (nạp lại là cập nhật).
"""
import re
import time
import unicodedata

from .chu import bo_dau
from .csdl import ket_noi

# Cột được phép lên máy chủ (tên cột trong CSDL -> tên hiển thị)
COT_HS = {
    "ma": "Mã HS", "khoi": "Khối", "lop": "Lớp", "gioi_tinh": "Giới tính", "dan_toc": "Dân tộc",
    "trang_thai": "Trạng thái", "nam_sinh": "Năm sinh", "ma_dia_phuong": "Mã địa phương",
    "phuong_xa": "Phường/xã",
}
COT_GV = {
    "ho_ten": "Họ tên", "gioi_tinh": "Giới tính", "nam_sinh": "Năm sinh", "ngay_sinh": "Tháng/năm sinh", "trang_thai": "Trạng thái",
    "dan_toc": "Dân tộc", "vi_tri": "Vị trí việc làm", "chuc_vu": "Nhóm chức vụ",
    "hop_dong": "Hình thức hợp đồng", "trinh_do": "Trình độ CMNV", "mon_day": "Môn dạy",
}
COT_LOP = {
    "ten_lop": "Tên lớp", "khoi": "Khối", "gvcn": "GVCN", "nn1": "Ngoại ngữ 1", "nn2": "Ngoại ngữ 2",
    "lop_ghep": "Lớp ghép", "ghep_vao": "Ghép vào lớp", "ban_tru": "Bán trú",
    "so_buoi": "Số buổi/tuần", "giai_the": "Lớp giải thể", "diem_truong": "Điểm trường",
}
BANG = {"hoc_sinh": COT_HS, "giao_vien": COT_GV, "lop": COT_LOP}
TEN_BANG = {"hoc_sinh": "Học sinh", "giao_vien": "Giáo viên", "lop": "Lớp"}

# Cột có thể dùng để lọc/nhóm khi đếm (không có cột nào định danh được một em)
COT_DEM = {
    "hoc_sinh": ["khoi", "lop", "gioi_tinh", "dan_toc", "trang_thai", "nam_sinh", "ma_dia_phuong", "phuong_xa"],
    "giao_vien": ["gioi_tinh", "nam_sinh", "trang_thai", "dan_toc", "vi_tri", "chuc_vu", "hop_dong", "trinh_do", "mon_day"],
    "lop": ["khoi", "nn1", "nn2", "lop_ghep", "ban_tru", "so_buoi", "giai_the", "diem_truong"],
}
NHOM_NHO = 5          # nhóm dưới 5 em: chỉ BGH/quản trị thấy con số
MA_HS = re.compile(r"^HS-[2-9A-HJKMNP-Z]{4,6}$")
NAM_HOC = re.compile(r"^20\d\d-20\d\d$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS dl_hoc_sinh (
    nam_hoc TEXT NOT NULL, ma TEXT NOT NULL, khoi TEXT, lop TEXT, gioi_tinh TEXT, dan_toc TEXT,
    trang_thai TEXT, nam_sinh TEXT, ma_dia_phuong TEXT, phuong_xa TEXT,
    PRIMARY KEY (nam_hoc, ma)
);
CREATE TABLE IF NOT EXISTS dl_giao_vien (
    nam_hoc TEXT NOT NULL, stt INTEGER NOT NULL, ho_ten TEXT, gioi_tinh TEXT, nam_sinh TEXT, trang_thai TEXT,
    dan_toc TEXT, vi_tri TEXT, chuc_vu TEXT, hop_dong TEXT, trinh_do TEXT, mon_day TEXT,
    PRIMARY KEY (nam_hoc, stt)
);
CREATE TABLE IF NOT EXISTS dl_lop (
    nam_hoc TEXT NOT NULL, ten_lop TEXT NOT NULL, khoi TEXT, gvcn TEXT, nn1 TEXT, nn2 TEXT, lop_ghep TEXT,
    ghep_vao TEXT, ban_tru TEXT, so_buoi TEXT, giai_the TEXT, diem_truong TEXT,
    PRIMARY KEY (nam_hoc, ten_lop)
);
-- ngay_sinh của GV: dạng 1980-01 (tháng/năm), để lọc "sinh trước tháng 5/1980"
CREATE TABLE IF NOT EXISTS dl_lan_nap (
    nam_hoc TEXT NOT NULL, bang TEXT NOT NULL, so_dong INTEGER, nguoi TEXT, luc REAL,
    PRIMARY KEY (nam_hoc, bang)
);
"""


class LoiNap(ValueError):
    pass


def khoi_tao():
    with ket_noi() as c:
        c.executescript(SCHEMA)
        if "ngay_sinh" not in {r[1] for r in c.execute("PRAGMA table_info(dl_giao_vien)")}:
            c.execute("ALTER TABLE dl_giao_vien ADD COLUMN ngay_sinh TEXT")


def _gon(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[:120]


def kiem_tra(bang: str, nam_hoc: str, dong: list) -> list[dict]:
    """Kiểm từng dòng trước khi ghi. Sai một chỗ là từ chối cả lần nạp (không ghi nửa chừng)."""
    if bang not in BANG:
        raise LoiNap("Không rõ bảng dữ liệu.")
    if not NAM_HOC.match(nam_hoc or ""):
        raise LoiNap("Năm học phải có dạng 2026-2027.")
    if not isinstance(dong, list) or not dong:
        raise LoiNap("Không có dòng nào để nạp.")
    if len(dong) > 5000:
        raise LoiNap("Quá 5.000 dòng, kiểm lại tệp.")
    cho_phep = BANG[bang]
    ra = []
    for i, d in enumerate(dong, 1):
        if not isinstance(d, dict):
            raise LoiNap(f"Dòng {i} sai định dạng.")
        la = set(d) - set(cho_phep)
        if la:
            # Ví dụ trình duyệt cũ lỡ gửi "ho_ten" của học sinh: từ chối, không lưu gì
            raise LoiNap(f"Máy chủ không nhận cột: {', '.join(sorted(la))}.")
        x = {k: _gon(d.get(k)) for k in cho_phep}
        if bang == "hoc_sinh":
            if not MA_HS.match(x["ma"]):
                raise LoiNap(f"Dòng {i}: mã HS không hợp lệ ({x['ma'] or 'trống'}).")
            if x["nam_sinh"] and not re.fullmatch(r"(19|20)\d\d", x["nam_sinh"]):
                raise LoiNap(f"Dòng {i}: năm sinh chỉ được 4 chữ số.")
        elif bang == "lop" and not x["ten_lop"]:
            raise LoiNap(f"Dòng {i}: thiếu tên lớp.")
        elif bang == "giao_vien":
            if not x["ho_ten"]:
                raise LoiNap(f"Dòng {i}: thiếu họ tên giáo viên.")
            if x["nam_sinh"] and not re.fullmatch(r"(19|20)\d\d", x["nam_sinh"]):
                raise LoiNap(f"Dòng {i}: năm sinh chỉ được 4 chữ số.")
            if x["ngay_sinh"] and not re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", x["ngay_sinh"]):
                raise LoiNap(f"Dòng {i}: ngày sinh giáo viên chỉ gửi tháng/năm (dạng 1980-01).")
            x["stt"] = i
        ra.append(x)
    khoa = "ma" if bang == "hoc_sinh" else "ten_lop" if bang == "lop" else None
    if khoa:
        thay = {}
        for x in ra:
            if x[khoa] in thay:
                raise LoiNap(f"Trùng {cho_phep[khoa].lower()}: {x[khoa]}.")
            thay[x[khoa]] = 1
    return ra


def nap(bang: str, nam_hoc: str, dong: list, nguoi: str = "") -> int:
    ra = kiem_tra(bang, nam_hoc, dong)
    cot = list(ra[0])
    with ket_noi() as c:
        c.execute(f"DELETE FROM dl_{bang} WHERE nam_hoc = ?", (nam_hoc,))
        c.executemany(
            f"INSERT INTO dl_{bang} (nam_hoc, {', '.join(cot)}) VALUES (?, {', '.join('?' * len(cot))})",
            [(nam_hoc, *[x[k] for k in cot]) for x in ra])
        c.execute("INSERT OR REPLACE INTO dl_lan_nap VALUES (?, ?, ?, ?, ?)",
                  (nam_hoc, bang, len(ra), nguoi, time.time()))
    return len(ra)


def xoa(bang: str, nam_hoc: str):
    if bang not in BANG:
        raise LoiNap("Không rõ bảng dữ liệu.")
    with ket_noi() as c:
        c.execute(f"DELETE FROM dl_{bang} WHERE nam_hoc = ?", (nam_hoc,))
        c.execute("DELETE FROM dl_lan_nap WHERE nam_hoc = ? AND bang = ?", (nam_hoc, bang))


def cac_nam_hoc() -> list[str]:
    with ket_noi() as c:
        return [r[0] for r in c.execute("SELECT DISTINCT nam_hoc FROM dl_lan_nap ORDER BY nam_hoc DESC")]


def tong_quan(nam_hoc: str) -> dict:
    with ket_noi() as c:
        lan = {r["bang"]: dict(r) for r in c.execute("SELECT * FROM dl_lan_nap WHERE nam_hoc = ?", (nam_hoc,))}
    return {b: lan.get(b) for b in BANG}


def danh_sach(bang: str, nam_hoc: str, trang: int = 1, mot_trang: int = 30, loc: dict | None = None):
    if bang not in BANG:
        raise LoiNap("Không rõ bảng dữ liệu.")
    dk, ts = _dieu_kien(bang, loc or {})
    sap = {"hoc_sinh": "lop, ma", "giao_vien": "stt", "lop": "khoi, ten_lop"}[bang]
    with ket_noi() as c:
        c.create_function("so_khop", 1, _so_khop, deterministic=True)
        tong = c.execute(f"SELECT COUNT(*) FROM dl_{bang} WHERE nam_hoc = ?{dk}", (nam_hoc, *ts)).fetchone()[0]
        hang = c.execute(f"SELECT * FROM dl_{bang} WHERE nam_hoc = ?{dk} ORDER BY {sap} LIMIT ? OFFSET ?",
                         (nam_hoc, *ts, mot_trang, (max(trang, 1) - 1) * mot_trang)).fetchall()
    return {"tong": tong, "hang": [dict(h) for h in hang]}


def chuan_i(s: str) -> str:
    """'quản lý' và 'quản lí' coi như một (y cuối âm tiết sau phụ âm = i)."""
    s = unicodedata.normalize("NFC", s or "")
    return re.sub(r"(?<=[bcdđghklmnpqrstvx])([yýỳỷỹỵ])(?!\w)",
                  lambda m: "iíìỉĩị"["yýỳỷỹỵ".index(m.group(1))], s, flags=re.I)


def _so_khop(v: str) -> str:
    return bo_dau(chuan_i(v or "")).lower().replace(" ", "")


KHONG_CO = ("", "khong", "-", "0", "x0")
COT_TEN = {"giao_vien": {"ho_ten"}, "lop": {"gvcn", "ten_lop"}, "hoc_sinh": set()}


def _dieu_kien(bang: str, loc: dict):
    """loc: {cot: giá trị | [các giá trị] | {"co": True} | {"chua": "thuy lan"} | {"truoc"/"sau": "1980-05"}}.
    Chỉ nhận cột trong COT_DEM (+ cột tên/ngày sinh khi cần tra). So khớp không phân biệt hoa/thường,
    dấu, khoảng trắng, i/y ("3a" = "3A", "Nu" = "Nữ", "quản lí" = "quản lý")."""
    hop_le = set(COT_DEM[bang]) | COT_TEN[bang] | ({"ngay_sinh"} if bang == "giao_vien" else set())
    dk, ts = "", []
    for cot, gt in loc.items():
        if cot not in hop_le:
            raise LoiNap(f"Không lọc được theo cột {cot}.")
        if isinstance(gt, dict):
            if gt.get("co"):
                dk += f" AND so_khop({cot}) NOT IN ({', '.join('?' * len(KHONG_CO))})"
                ts += list(KHONG_CO)
            elif gt.get("chua"):
                dk += f" AND so_khop({cot}) LIKE ?"
                ts.append("%" + _so_khop(gt["chua"]) + "%")
            for k, dau in (("truoc", "<"), ("sau", ">")):
                if gt.get(k):
                    # ngày sinh GV dạng 1980-01; dòng cũ chỉ có năm thì so theo năm
                    dk += f" AND COALESCE(NULLIF(ngay_sinh, ''), nam_sinh) {dau} ?" if cot == "ngay_sinh" else f" AND {cot} {dau} ?"
                    ts.append(str(gt[k]))
            continue
        gt = gt if isinstance(gt, list) else [gt]
        gt = [_so_khop(str(g)) for g in gt if str(g).strip()][:50]
        if not gt:
            continue
        dk += f" AND so_khop({cot}) IN ({', '.join('?' * len(gt))})"
        ts += gt
    return dk, ts


def ds_giao_vien(nam_hoc: str, loc: dict | None = None, gioi_han: int = 50) -> list[dict]:
    dk, ts = _dieu_kien("giao_vien", loc or {})
    with ket_noi() as c:
        c.create_function("so_khop", 1, _so_khop, deterministic=True)
        return [dict(r) for r in c.execute(
            f"SELECT ho_ten, ngay_sinh, nam_sinh, chuc_vu, vi_tri, mon_day FROM dl_giao_vien WHERE nam_hoc = ?{dk} ORDER BY stt LIMIT ?",
            (nam_hoc, *ts, gioi_han))]


def tim_lop_cua_gv(nam_hoc: str, manh_ten: str) -> list[dict]:
    """Lớp có GVCN chứa mảnh tên ('Thúy Lan' khớp 'Nguyễn Thị Thúy Lan')."""
    return danh_sach("lop", nam_hoc, 1, 50, {"gvcn": {"chua": manh_ten}})["hang"]


def dem(bang: str, nam_hoc: str, loc: dict | None = None, nhom: list | None = None, an_nhom_nho: bool = False):
    """Đếm bằng chương trình (AI không thấy dữ liệu). Trả {tong, nhom: [{gia_tri..., so}], an: số nhóm bị ẩn}.
    an_nhom_nho=True: nhóm có 1–4 em hiện "dưới 5" (dành cho người không phải BGH/quản trị)."""
    if bang not in BANG:
        raise LoiNap("Không rõ bảng dữ liệu.")
    nhom = [n for n in (nhom or []) if n]
    for n in nhom:
        if n not in COT_DEM[bang] and not (bang == "lop" and n == "ten_lop"):
            raise LoiNap(f"Không nhóm được theo cột {n}.")
    dk, ts = _dieu_kien(bang, loc or {})
    with ket_noi() as c:
        c.create_function("so_khop", 1, _so_khop, deterministic=True)
        tong = c.execute(f"SELECT COUNT(*) FROM dl_{bang} WHERE nam_hoc = ?{dk}", (nam_hoc, *ts)).fetchone()[0]
        hang = []
        if nhom:
            cot = ", ".join(nhom)
            hang = [dict(r) for r in c.execute(
                f"SELECT {cot}, COUNT(*) AS so FROM dl_{bang} WHERE nam_hoc = ?{dk} GROUP BY {cot} ORDER BY {cot}",
                (nam_hoc, *ts))]
    an = 0
    if an_nhom_nho and bang == "hoc_sinh":
        for h in hang:
            if 0 < h["so"] < NHOM_NHO:
                h["so"], an = None, an + 1
        if 0 < tong < NHOM_NHO:
            tong, an = None, an + 1
    return {"tong": tong, "nhom": hang, "an": an}


def ma_hs(nam_hoc: str, loc: dict | None = None, gioi_han: int = 200) -> list[dict]:
    """Danh sách mã HS khớp điều kiện (máy có bảng mã sẽ tự đổi mã thành tên)."""
    dk, ts = _dieu_kien("hoc_sinh", loc or {})
    with ket_noi() as c:
        c.create_function("so_khop", 1, _so_khop, deterministic=True)
        return [dict(r) for r in c.execute(
            f"SELECT ma, lop FROM dl_hoc_sinh WHERE nam_hoc = ?{dk} ORDER BY lop, ma LIMIT ?",
            (nam_hoc, *ts, gioi_han))]


def gia_tri(bang: str, nam_hoc: str) -> dict:
    """Các giá trị đang có của từng cột đếm được (để AI chỉ chọn trong đó, không bịa)."""
    with ket_noi() as c:
        return {cot: [r[0] for r in c.execute(
            f"SELECT DISTINCT {cot} FROM dl_{bang} WHERE nam_hoc = ? AND {cot} != '' ORDER BY {cot} LIMIT 60",
            (nam_hoc,))] for cot in COT_DEM[bang]}
