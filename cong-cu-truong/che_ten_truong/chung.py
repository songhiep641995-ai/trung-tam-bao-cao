"""Phần dùng chung khi che các loại tệp."""
from dataclasses import dataclass, field

DAU_DA_CHE = "da-che-ten-tai-truong"     # ghi vào thuộc tính tệp để web nhận ra "Đã che tại trường"


@dataclass
class BaoCao:
    so_ten: int = 0
    so_ngay: int = 0
    trung_ten: int = 0                 # chỗ ghi HS-???? (trùng tên không phân biệt được)
    nghi: list = field(default_factory=list)
    ghi_chu: list = field(default_factory=list)

    def ghi(self, kq_khops):
        for k in kq_khops:
            if k.loai == "ngay":
                self.so_ngay += 1
            else:
                self.so_ten += 1
                if k.hs is None:
                    self.trung_ten += 1

    def them_nghi(self, cac):
        for x in cac:
            if x not in self.nghi:
                self.nghi.append(x)


def thay_trong_runs(runs, khops):
    """Thay chữ trên đoạn văn bị chia thành nhiều 'run' (mỗi run một kiểu chữ) mà giữ định dạng.
    khops: vị trí trên chữ ghép của mọi run. Chữ thay đặt vào run chứa đầu tên; các run sau mất phần bị che."""
    chu = [r.text or "" for r in runs]
    bien = []
    vt = 0
    for c in chu:
        bien.append((vt, vt + len(c)))
        vt += len(c)
    for k in sorted(khops, key=lambda k: -k.bat_dau):
        dau = True
        for i, (a, b) in enumerate(bien):
            if b <= k.bat_dau or a >= k.ket_thuc:
                continue
            x, y = max(k.bat_dau, a) - a, min(k.ket_thuc, b) - a
            chu[i] = chu[i][:x] + (k.thay if dau else "") + chu[i][y:]
            dau = False
    for r, c in zip(runs, chu):
        if (r.text or "") != c:
            r.text = c


def che_doan(bo, runs, bao_cao, ngu_canh=None, hs_them=()):
    """Che một đoạn văn (danh sách run). Trả chữ sau khi che (để tìm tên nghi)."""
    chu = "".join(r.text or "" for r in runs)
    if not chu.strip():
        return ""
    kq = bo.thay_the(chu, ngu_canh, hs_them)
    if kq.khops:
        thay_trong_runs(runs, kq.khops)
        bao_cao.ghi(kq.khops)
    return kq.chu_moi
