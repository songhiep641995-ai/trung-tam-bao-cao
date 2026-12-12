"""Bảng đối chiếu tên học sinh ↔ mã, chỉ nằm trên máy trường, khóa bằng mật khẩu.

- Mã ngẫu nhiên kiểu HS-7K3Q (4 ký tự, bỏ các ký tự dễ nhầm 0/O, 1/I/L). Không ghép từ lớp, năm sinh
  hay tên, không dùng mã định danh của Bộ, nên nhìn mã không đoán được là ai.
- Mỗi em giữ MỘT mã suốt thời gian học ở trường: nạp lại danh sách năm sau, em nào cùng họ tên +
  ngày sinh thì giữ mã cũ; em mới được cấp mã mới; em đã ra trường vẫn giữ trong bảng (hồ sơ cũ còn mã đó).
- Tệp bang-ma.enc: mã hóa Fernet (AES + HMAC) bằng khóa suy ra từ mật khẩu (scrypt, có muối).
  Quên mật khẩu = không mở lại được bảng. BGH nên giữ mật khẩu + một bản sao lưu tệp ở USB.
"""
import base64
import csv
import io
import json
import os
import secrets
from datetime import datetime

from .chu import chuan, gon
from .tim_ten import doc_ngay

KY_TU = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
SCRYPT_N = 2 ** 15


class SaiMatKhau(Exception):
    pass


def _khoa(mat_khau: str, muoi: bytes, n: int) -> bytes:
    import hashlib
    k = hashlib.scrypt(mat_khau.encode("utf-8"), salt=muoi, n=n, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
    return base64.urlsafe_b64encode(k)


class BangMa:
    def __init__(self, duong_dan: str):
        self.duong_dan = duong_dan
        self.hs: list[dict] = []
        self.bo_qua: list[str] = []      # tên không cần che (giáo viên, cán bộ…)
        self._fernet = None
        self._muoi = None

    # ---------- mở / lưu ----------
    def da_co(self) -> bool:
        return os.path.exists(self.duong_dan)

    def tao_moi(self, mat_khau: str):
        if len(mat_khau) < 8:
            raise ValueError("Mật khẩu cần ít nhất 8 ký tự")
        self._dat_khoa(mat_khau)
        self.hs, self.bo_qua = [], []
        self.luu()

    def _dat_khoa(self, mat_khau: str):
        from cryptography.fernet import Fernet
        self._muoi = secrets.token_bytes(16)
        self._fernet = Fernet(_khoa(mat_khau, self._muoi, SCRYPT_N))

    def mo(self, mat_khau: str):
        from cryptography.fernet import Fernet, InvalidToken
        with open(self.duong_dan, encoding="utf-8") as f:
            vo = json.load(f)
        muoi = base64.b64decode(vo["muoi"])
        fer = Fernet(_khoa(mat_khau, muoi, vo.get("n", SCRYPT_N)))
        try:
            ruot = json.loads(fer.decrypt(vo["du_lieu"].encode()))
        except InvalidToken:
            raise SaiMatKhau("Sai mật khẩu")
        self._fernet, self._muoi = fer, muoi
        self.hs, self.bo_qua = ruot.get("hs", []), ruot.get("bo_qua", [])

    def luu(self):
        ruot = json.dumps({"hs": self.hs, "bo_qua": self.bo_qua}, ensure_ascii=False).encode()
        vo = {"loai": "bang-ma-che-ten", "phien_ban": 1, "n": SCRYPT_N,
              "muoi": base64.b64encode(self._muoi).decode(), "du_lieu": self._fernet.encrypt(ruot).decode()}
        os.makedirs(os.path.dirname(os.path.abspath(self.duong_dan)), exist_ok=True)
        tam = self.duong_dan + ".tam"
        with open(tam, "w", encoding="utf-8") as f:
            json.dump(vo, f)
        os.replace(tam, self.duong_dan)          # ghi trọn rồi mới thay, mất điện giữa chừng không hỏng bảng

    def doi_mat_khau(self, moi: str):
        if len(moi) < 8:
            raise ValueError("Mật khẩu cần ít nhất 8 ký tự")
        self._dat_khoa(moi)
        self.luu()

    def khoa(self):
        self._fernet = None
        self.hs, self.bo_qua = [], []

    @property
    def dang_mo(self):
        return self._fernet is not None

    # ---------- cấp mã ----------
    def _ma_moi(self, da_dung: set) -> str:
        while True:
            ma = "HS-" + "".join(secrets.choice(KY_TU) for _ in range(4))
            if ma not in da_dung and not ma[3:].isdigit():   # luôn có chữ cái, khác hẳn mã cũ HS-0001
                da_dung.add(ma)
                return ma

    def nap_danh_sach(self, du_lieu: bytes, ten_tep: str) -> dict:
        """Nạp Excel/CSV. Trả {'moi': n, 'giu_ma': n, 'tong': n, 'bo_qua_dong': n}."""
        dong_moi, bo_dong = doc_danh_sach(du_lieu, ten_tep)
        da_dung = {h["ma"] for h in self.hs}
        theo_ten_ngay = {(chuan(h["ten"]), h.get("ngay_sinh", "")): h for h in self.hs}
        theo_ten = {}
        for h in self.hs:
            theo_ten.setdefault(chuan(h["ten"]), []).append(h)
        moi = giu = 0
        nam = datetime.now().year
        for d in dong_moi:
            cu = theo_ten_ngay.get((chuan(d["ten"]), d["ngay_sinh"]))
            if cu is None and not d["ngay_sinh"]:
                ung = theo_ten.get(chuan(d["ten"]), [])
                cu = ung[0] if len(ung) == 1 else None
            if cu:
                cu.update(ten=d["ten"], lop=d["lop"] or cu.get("lop", ""), nam_cap_nhat=nam)
                if d["ngay_sinh"]:
                    cu["ngay_sinh"] = d["ngay_sinh"]
                giu += 1
            else:
                h = {"ma": self._ma_moi(da_dung), **d, "nam_cap_nhat": nam}
                self.hs.append(h)
                theo_ten_ngay[(chuan(h["ten"]), h["ngay_sinh"])] = h
                theo_ten.setdefault(chuan(h["ten"]), []).append(h)
                moi += 1
        self.luu()
        return {"moi": moi, "giu_ma": giu, "tong": len(self.hs), "bo_qua_dong": bo_dong}

    def trung_ten(self) -> list[list[dict]]:
        nhom = {}
        for h in self.hs:
            nhom.setdefault(chuan(h["ten"]), []).append(h)
        return [v for v in nhom.values() if len(v) > 1]

    def tra(self, hoi: str) -> list[dict]:
        hoi = gon(hoi)
        if not hoi:
            return []
        if hoi.upper().startswith("HS-"):
            return [h for h in self.hs if h["ma"] == hoi.upper()]
        c = chuan(hoi)
        return [h for h in self.hs if c in chuan(h["ten"])]

    def xuat_csv(self) -> bytes:
        """Bản rõ để BGH in cất tủ (chỉ tải xuống khi cần, không lưu trên máy)."""
        b = io.StringIO()
        w = csv.writer(b)
        w.writerow(["Mã", "Họ và tên", "Ngày sinh", "Lớp"])
        for h in sorted(self.hs, key=lambda x: (x.get("lop", ""), x["ten"])):
            w.writerow([h["ma"], h["ten"], h.get("ngay_sinh", ""), h.get("lop", "")])
        return ("﻿" + b.getvalue()).encode("utf-8")


# ---------- đọc tệp danh sách ----------

def _cac_dong(du_lieu: bytes, ten_tep: str) -> list[list]:
    if ten_tep.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(du_lieu), read_only=True, data_only=True)
        dong = []
        for ws in wb.worksheets:
            dong += [list(r) for r in ws.iter_rows(values_only=True)]
        return dong
    for ma in ("utf-8-sig", "cp1258", "cp1252"):
        try:
            chu = du_lieu.decode(ma)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("Không đọc được bảng mã của tệp CSV")
    return list(csv.reader(io.StringIO(chu), delimiter=";" if chu.count(";") > chu.count(",") else ","))


def doc_danh_sach(du_lieu: bytes, ten_tep: str):
    """Tìm hàng tiêu đề trong 30 hàng đầu. Hiểu các kiểu: 'Họ và tên' một cột, hoặc 'Họ đệm' + 'Tên'
    hai cột (kiểu xuất từ phần mềm quản lý trường). Trả ([{ten, ngay_sinh, lop}], số dòng bỏ qua)."""
    if not ten_tep.lower().endswith((".xlsx", ".xlsm", ".csv", ".txt")):
        raise ValueError("Chỉ nhận Excel .xlsx hoặc .csv (tệp .xls cũ: mở bằng Excel, Lưu thành .xlsx)")
    dong = _cac_dong(du_lieu, ten_tep)
    cot = {}
    bat_dau = None
    for i, d in enumerate(dong[:30]):
        tieu = [chuan("" if x is None else str(x)) for x in d]
        c = {}
        for j, t in enumerate(tieu):
            if "ho va ten" in t or t in ("ho ten", "ten hoc sinh", "hoc sinh", "ho ten hoc sinh"):
                c.setdefault("ten", j)
            elif t in ("ho dem", "ho va dem", "ho va ten dem", "ho"):
                c.setdefault("ho", j)
            elif t == "ten":
                c.setdefault("ten_rieng", j)
            elif "ngay sinh" in t or t in ("ngay thang nam sinh", "ns"):
                c.setdefault("ngay", j)
            elif t in ("lop", "lop hoc", "ten lop"):
                c.setdefault("lop", j)
        if "ten" in c or ("ho" in c and "ten_rieng" in c):
            cot, bat_dau = c, i + 1
            break
    if bat_dau is None:
        raise ValueError('Không thấy cột "Họ và tên" (hoặc "Họ đệm" + "Tên") trong 30 hàng đầu của tệp')

    def o(d, k):
        j = cot.get(k)
        return d[j] if j is not None and j < len(d) else None

    ra, bo, da = [], 0, set()
    for d in dong[bat_dau:]:
        ten = gon(o(d, "ten")) if "ten" in cot else gon(f"{o(d, 'ho') or ''} {o(d, 'ten_rieng') or ''}")
        if len(ten.split()) < 2 or any(ch.isdigit() for ch in ten):    # dòng trống, dòng tổng cộng…
            if ten:
                bo += 1
            continue
        ngay = doc_ngay(o(d, "ngay"))
        lop = gon(o(d, "lop"))
        if (chuan(ten), ngay, lop) in da:
            continue
        da.add((chuan(ten), ngay, lop))
        ra.append({"ten": ten, "ngay_sinh": ngay, "lop": lop})
    if not ra:
        raise ValueError("Tệp không có tên học sinh nào")
    return ra, bo
