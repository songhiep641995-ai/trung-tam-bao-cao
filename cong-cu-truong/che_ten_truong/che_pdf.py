"""Che tên trong PDF.

- Trang có chữ (PDF xuất từ Word…): tìm tên trên lớp chữ, dùng "redaction" để XÓA HẲN chữ gốc
  (không phải chỉ phủ ô đen lên trên, vì phủ thì vẫn bôi đen chọn chữ/copy ra được), ghi mã vào chỗ đó.
- Trang scan (chỉ là ảnh): chụp trang thành ảnh 200 dpi, đọc bằng Tesseract tại máy, tô tên như ảnh scan.
"""
import io

import pymupdf

from .che_anh import che_tren_anh, co_ocr, hs_ca_trang, ngu_canh_hang
from .chung import DAU_DA_CHE, BaoCao

DPI_SCAN = 200


def _trang_chu(bo, trang, bc):
    tu = trang.get_text("words")
    dong = {}
    for x0, y0, x1, y1, w, kh, dg, _ in tu:
        dong.setdefault((kh, dg), {"tu": [], "hop": []})
        dong[(kh, dg)]["tu"].append(w)
        dong[(kh, dg)]["hop"].append((x0, y0, x1, y1))
    cac_dong = list(dong.values())
    chu_ra, co_che = [], False
    hs_trang = hs_ca_trang(bo, cac_dong)
    for d, nc in zip(cac_dong, ngu_canh_hang(cac_dong)):
        t = list(d["tu"])
        for a, b, thay, k in bo.tim_trong_dong(d["tu"], nc, mo_ho=False, hs_them=bo.hs_trong(nc) + hs_trang):
            hop = d["hop"][a:b]
            r = pymupdf.Rect(min(h[0] for h in hop), min(h[1] for h in hop), max(h[2] for h in hop), max(h[3] for h in hop))
            co = max(4, min(r.height * 0.72, r.width / (len(thay) * 0.62)))
            trang.add_redact_annot(r, text=thay, fontname="helv", fontsize=co, align=pymupdf.TEXT_ALIGN_CENTER,
                                   fill=(0, 0, 0), text_color=(1, 1, 1))
            bc.ghi([k])
            co_che = True
            t[a] = thay
            for j in range(a + 1, b):
                t[j] = ""
        chu_ra.append(" ".join(x for x in t if x))
    if co_che:
        trang.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    return "\n".join(chu_ra)


def che(bo, vao: str, ra: str) -> BaoCao:
    from PIL import Image
    bc = BaoCao()
    goc = pymupdf.open(vao)
    if goc.needs_pass:
        raise RuntimeError("PDF có mật khẩu, hãy bỏ mật khẩu rồi che lại")
    loai = []
    for trang in goc:
        so_tu = len(trang.get_text("words"))
        loai.append("scan" if so_tu < 5 and trang.get_images() else "chu")
    if "scan" in loai and not co_ocr():
        raise RuntimeError("PDF có trang scan nhưng máy chưa có Tesseract tiếng Việt (xem Cài đặt)")
    chu_ra, anh_chen = [], 0
    for i, trang in enumerate(goc):
        if loai[i] == "chu":
            if trang.get_images():
                anh_chen += 1
            chu_ra.append(_trang_chu(bo, trang, bc))
    ket = pymupdf.open()
    for i, trang in enumerate(goc):
        if loai[i] == "chu":
            ket.insert_pdf(goc, from_page=i, to_page=i)
            continue
        pix = trang.get_pixmap(dpi=DPI_SCAN)
        anh = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        chu_ra.append(che_tren_anh(bo, anh, bc))
        b = io.BytesIO()
        anh.save(b, "JPEG", quality=85)
        moi = ket.new_page(width=trang.rect.width, height=trang.rect.height)
        moi.insert_image(moi.rect, stream=b.getvalue())
    if anh_chen:
        bc.ghi_chu.append(f"{anh_chen} trang có ảnh chèn giữa chữ: công cụ chưa che chữ nằm trong ảnh chèn, hãy xem lại")
    ket.set_metadata({"keywords": DAU_DA_CHE, "title": "", "author": "", "subject": "", "creator": "", "producer": ""})
    ket.del_xml_metadata()
    ket.save(ra, garbage=4, deflate=True)
    ket.close()
    goc.close()
    bc.them_nghi(bo.nghi_ten("\n".join(chu_ra)))
    return bc
