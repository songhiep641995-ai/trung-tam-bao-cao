"""Che tên trong PowerPoint (.pptx): khung chữ, bảng, nhóm hình, ghi chú của trang."""
from pptx import Presentation

from .chung import DAU_DA_CHE, BaoCao, che_doan


def _hinh(bo, hinh, bc, chu_ra):
    if hinh.shape_type == 6:                       # nhóm hình
        for h in hinh.shapes:
            _hinh(bo, h, bc, chu_ra)
        return
    if getattr(hinh, "has_text_frame", False) and hinh.has_text_frame:
        for p in hinh.text_frame.paragraphs:
            chu_ra.append(che_doan(bo, p.runs, bc))
    if getattr(hinh, "has_table", False) and hinh.has_table:
        for hang in hinh.table.rows:
            ngu_canh = " | ".join(o.text for o in hang.cells)
            hs_hang = bo.hs_trong(ngu_canh)
            for o in hang.cells:
                for p in o.text_frame.paragraphs:
                    chu_ra.append(che_doan(bo, p.runs, bc, ngu_canh, hs_hang))
    if hinh.shape_type == 13:
        bc.ghi_chu.append("Có ảnh chèn trong trang chiếu: công cụ chưa che chữ nằm trong ảnh chèn, hãy xem lại")


def che(bo, vao: str, ra: str) -> BaoCao:
    bc = BaoCao()
    pr = Presentation(vao)
    chu_ra = []
    for trang in pr.slides:
        for h in trang.shapes:
            _hinh(bo, h, bc, chu_ra)
        if trang.has_notes_slide:
            for p in trang.notes_slide.notes_text_frame.paragraphs:
                chu_ra.append(che_doan(bo, p.runs, bc))
    pr.core_properties.keywords = DAU_DA_CHE
    pr.save(ra)
    bc.ghi_chu = list(dict.fromkeys(bc.ghi_chu))
    bc.them_nghi(bo.nghi_ten("\n".join(chu_ra)))
    return bc
