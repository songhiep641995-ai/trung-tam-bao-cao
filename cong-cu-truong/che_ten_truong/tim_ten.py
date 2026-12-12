"""Tìm tên học sinh trong một đoạn chữ và quyết định thay bằng mã nào.

Quy tắc (cố ý chặt, thà báo "cần xem lại" còn hơn đoán sai):
- Chỉ thay khi gặp ĐỦ họ và tên như trong danh sách (hoa/thường, có dấu/không dấu đều được).
  Chỉ gọi tên riêng ("em An") thì không thay được vì quá dễ nhầm; công cụ sẽ không tự đoán.
- Hai em trùng họ tên: tìm ngày sinh (hoặc lớp) nằm cùng dòng/hàng để biết là em nào.
  Không phân biệt được thì vẫn che, nhưng ghi "HS-????" và báo "cần xem lại".
- Ngày sinh của em vừa tìm thấy, nếu nằm cùng dòng/hàng, cũng bị che thành "**/**/****".
- Ảnh scan (OCR) cho phép sai nhẹ 1–2 chữ cái vì máy đọc chữ hay nhầm dấu/chữ.
- Cụm 2–4 chữ viết hoa bắt đầu bằng họ phổ biến (Nguyễn, Trần…) mà không có trong danh sách
  thì đưa vào mục "cần xem lại" (có thể là học sinh chưa có trong danh sách, hoặc tên giáo viên).
"""
import difflib
import re
from dataclasses import dataclass, field

from .chu import chuan, chuan_vi_tri

MA_TRUNG = "HS-????"
CHE_NGAY = "**/**/****"

HO_PHO_BIEN = set(chuan(x) for x in (
    "Nguyễn Trần Lê Phạm Hoàng Huỳnh Phan Vũ Võ Đặng Bùi Đỗ Hồ Ngô Dương Lý Đinh Trịnh Đoàn Mai Lâm "
    "Lương Cao Tạ Chu Hà Tống Quách Thái Lưu Kiều Văn Châu Đào Triệu Mạc Lục Từ Khổng Thân Tô Trương "
    "Vương Doãn Âu Diệp Giang Hứa Kim Nông Lò Phùng Tăng Ông Hầu Cù Kha").split())

_NGAY = re.compile(r"(?<!\d)(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4})(?!\d)")
_TU = re.compile(r"\w+", re.UNICODE)


def doc_ngay(s) -> str:
    """Nhiều kiểu ngày -> 'dd/mm/yyyy' (hoặc '' nếu không phải ngày)."""
    if s is None or s == "":
        return ""
    if hasattr(s, "strftime"):
        return s.strftime("%d/%m/%Y")
    m = _NGAY.search(str(s))
    if not m:
        return ""
    d, mth, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= d <= 31 and 1 <= mth <= 12):
        return ""
    return f"{d:02d}/{mth:02d}/{y}"


@dataclass
class Khop:
    bat_dau: int
    ket_thuc: int
    thay: str              # chữ thay vào: mã HS, MA_TRUNG hoặc CHE_NGAY
    hs: dict | None = None
    loai: str = "ten"      # ten | ngay


@dataclass
class KetQuaDoan:
    chu_moi: str
    khops: list = field(default_factory=list)

    @property
    def so_ten(self):
        return sum(1 for k in self.khops if k.loai == "ten")


class BoTimTen:
    def __init__(self, ds_hs: list[dict], bo_qua=()):
        self.ds = ds_hs
        self.theo_ten: dict[str, list[dict]] = {}
        for hs in ds_hs:
            self.theo_ten.setdefault(chuan(hs["ten"]), []).append(hs)
        ten = sorted(self.theo_ten, key=len, reverse=True)      # tên dài trước: "nguyen van an binh" trước "nguyen van an"
        self.mau = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(t) for t in ten) + r")(?![a-z0-9])") if ten else None
        self.theo_so_tu: dict[int, list[str]] = {}
        for t in ten:
            self.theo_so_tu.setdefault(len(t.split()), []).append(t)
        self.bo_qua = set(chuan(x) for x in bo_qua if chuan(x))

    # ---------- chọn em nào khi trùng tên ----------
    def _chon(self, ung_vien: list[dict], ngu_canh: str):
        if len(ung_vien) == 1:
            return ung_vien[0]
        ngay = {doc_ngay(m.group(0)) for m in _NGAY.finditer(ngu_canh or "")}
        theo_ngay = [h for h in ung_vien if h.get("ngay_sinh") and h["ngay_sinh"] in ngay]
        if len(theo_ngay) == 1:
            return theo_ngay[0]
        nc = " " + chuan(ngu_canh) + " "
        theo_lop = [h for h in ung_vien if h.get("lop") and f" {chuan(h['lop'])} " in nc]
        if len(theo_lop) == 1:
            return theo_lop[0]
        return None

    # ---------- tìm trong chữ liền ----------
    def tim_ten(self, chu: str, ngu_canh: str | None = None) -> list[Khop]:
        if not chu or not self.mau:
            return []
        norm, vt = chuan_vi_tri(chu)
        ra = []
        for m in self.mau.finditer(norm):
            hs = self._chon(self.theo_ten[m.group(1)], ngu_canh if ngu_canh is not None else chu)
            ra.append(Khop(vt[m.start()], vt[m.end() - 1] + 1, hs["ma"] if hs else MA_TRUNG, hs))
        return ra

    def tim_ngay_sinh(self, chu: str, cac_hs) -> list[Khop]:
        can = {h["ngay_sinh"]: h for h in cac_hs if h and h.get("ngay_sinh")}
        if not can or not chu:
            return []
        return [Khop(m.start(), m.end(), CHE_NGAY, can[doc_ngay(m.group(0))], "ngay")
                for m in _NGAY.finditer(chu) if doc_ngay(m.group(0)) in can]

    def thay_the(self, chu: str, ngu_canh: str | None = None, hs_them=()) -> KetQuaDoan:
        """Che tên + ngày sinh của các em tìm thấy (và của hs_them: các em có mặt cùng hàng bảng)."""
        if not chu:
            return KetQuaDoan(chu or "")
        ten = self.tim_ten(chu, ngu_canh)
        cac_hs = [k.hs for k in ten if k.hs] + [h for h in hs_them if h]
        khops = sorted(ten + self.tim_ngay_sinh(chu, cac_hs), key=lambda k: k.bat_dau)
        gon, cuoi = [], -1
        for k in khops:                       # bỏ chỗ chồng lấn
            if k.bat_dau >= cuoi:
                gon.append(k)
                cuoi = k.ket_thuc
        moi, i = [], 0
        for k in gon:
            moi += [chu[i:k.bat_dau], k.thay]
            i = k.ket_thuc
        moi.append(chu[i:])
        return KetQuaDoan("".join(moi), gon)

    def hs_trong(self, chu: str) -> list[dict]:
        return [k.hs for k in self.tim_ten(chu) if k.hs]

    # ---------- tìm theo từng chữ (PDF, ảnh OCR): trả khoảng chữ cần tô ----------
    def tim_trong_dong(self, tu: list[str], ngu_canh: str | None = None, mo_ho=False, hs_them=()):
        """tu: các chữ của 1 dòng theo thứ tự. Trả [(chỉ số đầu, chỉ số cuối + 1, chữ thay, Khop)]."""
        dong, vi_tri = "", []
        for i, w in enumerate(tu):
            if dong:
                dong += " "
            vi_tri.append((len(dong), len(dong) + len(w)))
            dong += w

        def ve_tu(a, b):
            ds = [i for i, (x, y) in enumerate(vi_tri) if x < b and y > a]
            return (ds[0], ds[-1] + 1) if ds else None

        ra, phu = [], set()
        kq = self.thay_the(dong, ngu_canh if ngu_canh is not None else dong, hs_them)
        for k in kq.khops:
            r = ve_tu(k.bat_dau, k.ket_thuc)
            if r and not phu.intersection(range(*r)):
                ra.append((r[0], r[1], k.thay, k))
                phu.update(range(*r))
        if mo_ho:
            ra += self._mo_ho(tu, phu, ngu_canh if ngu_canh is not None else dong)
        return sorted(ra, key=lambda x: x[0])

    def _mo_ho(self, tu, phu, ngu_canh):
        """OCR hay đọc sai 1–2 chữ cái: so gần đúng từng cụm k chữ với tên có k chữ."""
        ra = []
        tu_chuan = [chuan(w) for w in tu]
        for k, cac_ten in sorted(self.theo_so_tu.items(), reverse=True):
            for i in range(0, len(tu) - k + 1):
                if phu.intersection(range(i, i + k)) or not all(tu_chuan[i:i + k]):
                    continue
                cum = " ".join(tu_chuan[i:i + k])
                if cum.split()[0] not in HO_PHO_BIEN and not any(cum[:3] == t[:3] for t in cac_ten):
                    continue
                gan = difflib.get_close_matches(cum, cac_ten, n=1, cutoff=0.86)
                if not gan:
                    continue
                hs = self._chon(self.theo_ten[gan[0]], ngu_canh)
                ra.append((i, i + k, hs["ma"] if hs else MA_TRUNG, Khop(0, 0, hs["ma"] if hs else MA_TRUNG, hs)))
                phu.update(range(i, i + k))
        return ra

    # ---------- nghi là tên người nhưng không có trong danh sách ----------
    def nghi_ten(self, chu: str) -> list[str]:
        ra, nhom = [], []

        def dong_nhom():
            if 2 <= len(nhom) <= 4:
                cum = " ".join(nhom)
                c = chuan(cum)
                if c.split()[0] in HO_PHO_BIEN and c not in self.bo_qua and c not in self.theo_ten:
                    ra.append(cum)
            nhom.clear()

        cuoi = None
        for m in _TU.finditer(chu or ""):
            w = m.group(0)
            lien = cuoi is not None and chu[cuoi:m.start()].strip(" ") == ""
            if w[0].isupper() and len(w) > 1:
                if not lien:
                    dong_nhom()
                nhom.append(w)
            else:
                dong_nhom()
            cuoi = m.end()
        dong_nhom()
        return ra
