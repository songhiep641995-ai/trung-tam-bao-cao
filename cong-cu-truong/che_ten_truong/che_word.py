"""Che tên trong Word (.docx): thân bài, bảng (cả bảng lồng), đầu trang/chân trang."""
from docx import Document

from .chung import DAU_DA_CHE, BaoCao, che_doan


def _bang(bo, bang, bao_cao, chu_ra, hs_tl):
    for hang in bang.rows:
        o_hang, da = [], set()
        for o in hang.cells:                       # ô gộp lặp lại nhiều lần trong hàng
            if id(o._tc) not in da:
                da.add(id(o._tc))
                o_hang.append(o)
        ngu_canh = " | ".join(o.text for o in o_hang)
        hs_hang = bo.hs_trong(ngu_canh) + hs_tl
        for o in o_hang:
            for p in o.paragraphs:
                chu_ra.append(che_doan(bo, p.runs, bao_cao, ngu_canh, hs_hang))
            for b in o.tables:
                _bang(bo, b, bao_cao, chu_ra, hs_tl)


def _khoi(bo, khoi, bao_cao, chu_ra, hs_tl):
    for p in khoi.paragraphs:
        chu_ra.append(che_doan(bo, p.runs, bao_cao, hs_them=hs_tl))
    for b in khoi.tables:
        _bang(bo, b, bao_cao, chu_ra, hs_tl)


def _cac_khoi(tl):
    ra = [tl]
    for s in tl.sections:
        for k in (s.header, s.footer, s.first_page_header, s.first_page_footer):
            if k is not None and not k.is_linked_to_previous:
                ra.append(k)
    return ra


def _chu_khoi(khoi):
    x = [p.text for p in khoi.paragraphs]
    for b in khoi.tables:
        for h in b.rows:
            for o in h.cells:
                x.append(_chu_khoi(o))
    return "\n".join(x)


def che(bo, vao: str, ra: str) -> BaoCao:
    bc = BaoCao()
    tl = Document(vao)
    chu_ra = []
    khoi = _cac_khoi(tl)
    # em có tên ở đâu đó trong tài liệu -> ngày sinh của em bị che ở mọi chỗ (không chỉ cùng hàng)
    hs_tl = [k.hs for k in bo.tim_ten("\n".join(_chu_khoi(k) for k in khoi)) if k.hs]
    for k in khoi:
        _khoi(bo, k, bc, chu_ra, hs_tl)
    if tl.inline_shapes:
        bc.ghi_chu.append(f"Tệp có {len(tl.inline_shapes)} ảnh chèn trong bài: công cụ chưa che chữ nằm trong ảnh chèn, hãy xem lại")
    tl.core_properties.keywords = DAU_DA_CHE
    tl.core_properties.comments = ""
    tl.save(ra)
    bc.them_nghi(bo.nghi_ten("\n".join(chu_ra)))
    return bc
