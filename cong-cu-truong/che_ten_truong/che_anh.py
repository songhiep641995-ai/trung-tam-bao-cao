"""Che tên trên ảnh scan / ảnh chụp: đọc chữ bằng Tesseract (tiếng Việt) NGAY TRÊN MÁY TRƯỜNG,
tìm tên học sinh, tô kín ô chữ đó và ghi mã HS lên trên. Ảnh không gửi đi đâu để đọc.

Ảnh ra được làm sạch thông tin kèm theo (EXIF: vị trí GPS, máy chụp…).
"""
import os
import shutil
import sys

from .chung import DAU_DA_CHE, BaoCao

DUOI_ANH = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp")


def tim_tesseract() -> str | None:
    """Ưu tiên bản Tesseract đóng gói sẵn cạnh CheTen.exe, rồi bản cài ở Program Files, rồi PATH."""
    goc = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(__file__))
    for p in (os.environ.get("TESSERACT", ""),
              os.path.join(goc, "tesseract", "tesseract.exe"),
              r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if p and os.path.isfile(p):
            td = os.path.join(os.path.dirname(p), "tessdata")
            if os.path.isdir(td) and not os.environ.get("TESSDATA_PREFIX"):
                os.environ["TESSDATA_PREFIX"] = td
            return p
    return shutil.which("tesseract")


def co_ocr() -> bool:
    p = tim_tesseract()
    if not p:
        return False
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = p
    try:
        return "vie" in pytesseract.get_languages(config="")
    except Exception:
        return False


def _font(co: int):
    from PIL import ImageFont
    for ten in ("arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(ten, co)
        except OSError:
            continue
    return ImageFont.load_default(size=co)


def _cac_dong(anh):
    """OCR -> [{'tu': [chữ], 'hop': [(x0,y0,x1,y1)]}] theo từng dòng Tesseract tìm được."""
    import pytesseract
    xam = anh.convert("L")
    k = 1.0
    if max(xam.size) < 1800:                       # ảnh nhỏ: phóng to cho dễ đọc
        k = 1800 / max(xam.size)
        xam = xam.resize((int(xam.width * k), int(xam.height * k)))
    d = pytesseract.image_to_data(xam, lang="vie", config="--psm 3", output_type=pytesseract.Output.DICT)
    dong = {}
    for i, chu in enumerate(d["text"]):
        chu = (chu or "").strip()
        if not chu:
            continue
        khoa = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        x, y, w, h = (d[t][i] / k for t in ("left", "top", "width", "height"))
        dong.setdefault(khoa, {"tu": [], "hop": []})
        dong[khoa]["tu"].append(chu)
        dong[khoa]["hop"].append((x, y, x + w, y + h))
    return list(dong.values())


def ngu_canh_hang(cac_dong):
    """Bảng scan: Tesseract hay tách mỗi ô thành một dòng riêng. Gom các dòng nằm cùng độ cao
    thành 'hàng' để thấy được ngày sinh / lớp ở ô bên cạnh tên."""
    ra = []
    tam = [((min(h[1] for h in d["hop"]) + max(h[3] for h in d["hop"])) / 2,
            max(h[3] for h in d["hop"]) - min(h[1] for h in d["hop"])) for d in cac_dong]
    for (y, cao) in tam:
        cung = [" ".join(d["tu"]) for d, (y2, _) in zip(cac_dong, tam) if abs(y2 - y) <= max(cao, 8) * 0.6]
        ra.append(" | ".join(cung))
    return ra


def hs_ca_trang(bo, cac_dong, mo_ho=False):
    """Các em có tên trên trang: ngày sinh của các em này bị che ở BẤT CỨ dòng nào trên trang."""
    ra = []
    for d in cac_dong:
        for _, _, _, k in bo.tim_trong_dong(d["tu"], mo_ho=mo_ho):
            if k.hs and k.hs not in ra:
                ra.append(k.hs)
    return ra


def che_tren_anh(bo, anh, bc: BaoCao, mo_ho=True):
    """Che trực tiếp trên ảnh PIL (RGB). Trả chữ đã che (để tìm tên nghi)."""
    from PIL import ImageDraw
    cac_dong = _cac_dong(anh)
    ve = ImageDraw.Draw(anh)
    chu_ra = []
    hs_trang = hs_ca_trang(bo, cac_dong, mo_ho)    # phiếu: ngày sinh thường nằm dòng khác với tên
    for d, nc in zip(cac_dong, ngu_canh_hang(cac_dong)):
        tim = bo.tim_trong_dong(d["tu"], nc, mo_ho=mo_ho, hs_them=bo.hs_trong(nc) + hs_trang)
        tu = list(d["tu"])
        for a, b, thay, k in tim:
            x0 = min(h[0] for h in d["hop"][a:b]) - 3
            y0 = min(h[1] for h in d["hop"][a:b]) - 3
            x1 = max(h[2] for h in d["hop"][a:b]) + 3
            y1 = max(h[3] for h in d["hop"][a:b]) + 3
            ve.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))
            co = max(10, int((y1 - y0) * 0.75))
            f = _font(co)
            rong = ve.textlength(thay, font=f)
            ve.text((x0 + max(2, (x1 - x0 - rong) / 2), y0 + (y1 - y0 - co) / 2 - 1), thay, fill=(255, 255, 255), font=f)
            bc.ghi([k])
            tu[a] = thay
            for j in range(a + 1, b):
                tu[j] = ""
        chu_ra.append(" ".join(t for t in tu if t))
    return "\n".join(chu_ra)


def che(bo, vao: str, ra: str) -> BaoCao:
    from PIL import Image, ImageOps, ImageSequence
    bc = BaoCao()
    if not co_ocr():
        raise RuntimeError("Máy chưa có Tesseract tiếng Việt nên chưa đọc được ảnh (xem Cài đặt)")
    with Image.open(vao) as goc:
        khung = [ImageOps.exif_transpose(k.copy()).convert("RGB") for k in ImageSequence.Iterator(goc)]
        dang = (goc.format or "PNG").upper()
    chu = [che_tren_anh(bo, k, bc) for k in khung]
    bc.them_nghi(bo.nghi_ten("\n".join(chu)))
    _luu(khung, ra, dang)
    return bc


def _luu(khung, ra, dang):
    """Lưu lại, KHÔNG kèm EXIF; ghi dấu 'đã che' vào chú thích tệp."""
    duoi = os.path.splitext(ra)[1].lower()
    if duoi in (".jpg", ".jpeg"):
        khung[0].save(ra, "JPEG", quality=90, comment=DAU_DA_CHE.encode())
    elif duoi == ".png":
        from PIL import PngImagePlugin
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", DAU_DA_CHE)
        khung[0].save(ra, "PNG", pnginfo=info)
    elif duoi in (".tif", ".tiff"):
        khung[0].save(ra, "TIFF", save_all=len(khung) > 1, append_images=khung[1:], compression="tiff_deflate")
    else:
        khung[0].save(ra, dang if dang in ("BMP", "WEBP") else "PNG")
