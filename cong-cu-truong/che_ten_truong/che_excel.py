"""Che tên trong Excel (.xlsx): từng ô chữ; ô ngày sinh cùng hàng với tên cũng bị che."""
import openpyxl

from .chung import DAU_DA_CHE, BaoCao
from .tim_ten import CHE_NGAY, doc_ngay


def _chu_o(v):
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m/%Y")
    return str(v)


def che(bo, vao: str, ra: str) -> BaoCao:
    bc = BaoCao()
    wb = openpyxl.load_workbook(vao)              # giữ công thức, định dạng
    chu_ra = []
    for ws in wb.worksheets:
        for hang in ws.iter_rows():
            ngu_canh = " | ".join(_chu_o(o.value) for o in hang)
            if not ngu_canh.strip(" |"):
                continue
            hs_hang = bo.hs_trong(ngu_canh)
            ngay_can_che = {h["ngay_sinh"] for h in hs_hang if h.get("ngay_sinh")}
            for o in hang:
                v = o.value
                if hasattr(v, "strftime"):
                    if doc_ngay(v) in ngay_can_che:
                        o.value = CHE_NGAY
                        bc.so_ngay += 1
                    continue
                if not isinstance(v, str) or v.startswith("="):
                    continue
                kq = bo.thay_the(v, ngu_canh, hs_hang)
                if kq.khops:
                    o.value = kq.chu_moi
                    bc.ghi(kq.khops)
                chu_ra.append(kq.chu_moi)
            chu_ra.append("\n")
        kq = bo.thay_the(ws.title)
        if kq.khops:
            ws.title = kq.chu_moi[:31]
            bc.ghi(kq.khops)
    wb.properties.keywords = DAU_DA_CHE
    wb.save(ra)
    bc.them_nghi(bo.nghi_ten(" ; ".join(chu_ra)))
    return bc
