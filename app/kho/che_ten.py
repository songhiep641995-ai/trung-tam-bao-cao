"""GĐ7 – bảo vệ tên học sinh hai lớp trước khi gửi bất cứ chữ nào cho AI (Google gói miễn phí được dùng dữ liệu).

Lớp 1 – giả danh: tên học sinh trong chữ gửi đi được thay bằng mã "HS-0001". AI chỉ thấy mã.
         Câu trả lời của AI có mã thì website đổi lại thành tên trước khi hiện cho người có quyền.
Lớp 2 – mã hóa: bảng đối chiếu tên ↔ mã lưu trong /data/kho/hoc-sinh.enc, mã hóa Fernet (AES-128-CBC + HMAC).
         Khóa ở biến môi trường KHOA_HS (trong .env trên VPS, không nằm trong mã nguồn hay cơ sở dữ liệu).
         Chưa đặt KHOA_HS thì tạm suy ra từ KHOA_PHIEN (chạy được ngay; nên đặt khóa riêng, BGH giữ bản sao).

Danh sách nạp từ Excel/CSV có cột "Họ và tên" (hoặc "Họ tên"), cột "Lớp" nếu có.
"""
import base64
import csv
import hashlib
import io
import json
import os
import re
import threading

from .chu import bo_dau, chuan
from . import csdl

_KHOA_LOCK = threading.Lock()
_BO_NHO = {"mtime": None, "ds": [], "mau": None}


def _tep():
    return os.path.join(csdl.THU_MUC_KHO, "hoc-sinh.enc")


def _fernet():
    from cryptography.fernet import Fernet
    khoa = os.environ.get("KHOA_HS")
    if not khoa:
        goc = os.environ.get("KHOA_PHIEN", "chay-thu-chua-dat-khoa")
        khoa = base64.urlsafe_b64encode(hashlib.sha256(("hoc-sinh:" + goc).encode()).digest())
    return Fernet(khoa)


# ---------- đọc danh sách ----------

def _cac_dong(du_lieu: bytes, ten_tep: str) -> list[list[str]]:
    if ten_tep.lower().endswith(".xlsx"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(du_lieu), read_only=True, data_only=True)
        dong = []
        for ws in wb.worksheets:
            dong += [[("" if v is None else str(v)) for v in r] for r in ws.iter_rows(values_only=True)]
        return dong
    for ma in ("utf-8-sig", "cp1258"):
        try:
            chu = du_lieu.decode(ma)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("Không đọc được bảng mã của tệp CSV")
    return list(csv.reader(io.StringIO(chu), delimiter=";" if chu.count(";") > chu.count(",") else ","))


def nap_danh_sach(du_lieu: bytes, ten_tep: str) -> int:
    """Đọc tệp, tìm cột họ tên + lớp, cấp mã HS-0001..., lưu mã hóa. Trả số học sinh."""
    dong = _cac_dong(du_lieu, ten_tep)
    cot_ten = cot_lop = None
    bat_dau = 0
    for i, d in enumerate(dong[:30]):
        tieu = [bo_dau(chuan(x)) for x in d]
        for j, t in enumerate(tieu):
            if cot_ten is None and ("ho va ten" in t or "ho ten" in t or t in ("ten hoc sinh", "hoc sinh")):
                cot_ten = j
            if cot_lop is None and t in ("lop", "lop hoc"):
                cot_lop = j
        if cot_ten is not None:
            bat_dau = i + 1
            break
    if cot_ten is None:
        raise ValueError('Không thấy cột "Họ và tên" trong tệp')
    ds, da_co = [], set()
    for d in dong[bat_dau:]:
        if cot_ten >= len(d):
            continue
        ten = chuan(d[cot_ten])
        if len(ten.split()) < 2 or any(ch.isdigit() for ch in ten):   # bỏ dòng trống, dòng tổng
            continue
        lop = chuan(d[cot_lop]) if cot_lop is not None and cot_lop < len(d) else ""
        if (ten, lop) in da_co:
            continue
        da_co.add((ten, lop))
        ds.append({"ma": f"HS-{len(ds) + 1:04d}", "ten": ten, "lop": lop})
    if not ds:
        raise ValueError("Tệp không có tên học sinh nào")
    with _KHOA_LOCK:
        os.makedirs(csdl.THU_MUC_KHO, exist_ok=True)
        with open(_tep(), "wb") as f:
            f.write(_fernet().encrypt(json.dumps(ds, ensure_ascii=False).encode()))
        _BO_NHO["mtime"] = None
    return len(ds)


def xoa_danh_sach():
    with _KHOA_LOCK:
        if os.path.exists(_tep()):
            os.remove(_tep())
        _BO_NHO.update(mtime=None, ds=[], mau=None)


def danh_sach() -> list[dict]:
    """Giải mã (có nhớ tạm trong bộ nhớ, đọc lại khi tệp đổi)."""
    p = _tep()
    if not os.path.exists(p):
        return []
    mt = os.path.getmtime(p)
    with _KHOA_LOCK:
        if _BO_NHO["mtime"] != mt:
            with open(p, "rb") as f:
                ds = json.loads(_fernet().decrypt(f.read()))
            # tên dài trước để "Nguyễn Văn An Bình" không bị che thành "HS-x Bình"
            ds_sap = sorted(ds, key=lambda x: -len(x["ten"]))
            mau = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(bo_dau(x["ten"])) for x in ds_sap) + r")(?![a-z0-9])") \
                if ds_sap else None
            _BO_NHO.update(mtime=mt, ds=ds, mau=mau, theo_ten={bo_dau(x["ten"]): x["ma"] for x in ds},
                           theo_ma={x["ma"]: x["ten"] for x in ds})
        return _BO_NHO["ds"]


# ---------- che / mở ----------

def che(chu: str) -> str:
    """Thay tên học sinh (có dấu hay không dấu, hoa hay thường) bằng mã HS-xxxx."""
    if not chu or not danh_sach() or not _BO_NHO["mau"]:
        return chu
    import unicodedata
    goc = unicodedata.normalize("NFC", chu)
    khong_dau = bo_dau(goc)
    if len(khong_dau) != len(goc):           # hiếm: ký tự lạ làm lệch vị trí, che trên bản không dấu cho chắc
        goc = khong_dau
    ra, i = [], 0
    for m in _BO_NHO["mau"].finditer(khong_dau):
        ra += [goc[i:m.start()], _BO_NHO["theo_ten"][m.group(1)]]
        i = m.end()
    ra.append(goc[i:])
    return "".join(ra)


def mo(chu: str) -> str:
    """Đổi mã HS-xxxx trong câu trả lời của AI lại thành tên (chỉ dùng để hiện cho người có quyền)."""
    if not chu or "HS-" not in chu or not danh_sach():
        return chu
    return re.sub(r"HS-\d{4}", lambda m: _BO_NHO["theo_ma"].get(m.group(0), m.group(0)), chu)


def an_ten(ten: str) -> str:
    """Hiện trên trang quản trị: 'Nguyễn Văn An' -> 'Nguyễn V. A.'"""
    p = ten.split()
    return p[0] + " " + " ".join(x[0] + "." for x in p[1:]) if len(p) > 1 else ten[0] + "."
