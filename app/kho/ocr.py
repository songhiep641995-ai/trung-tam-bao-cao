"""GĐ6 – đọc chữ trong ảnh và PDF scan bằng Tesseract (tiếng Việt), chạy ngay trên VPS, không gửi ra ngoài.

Cần cài trong container: apt-get install -y tesseract-ocr tesseract-ocr-vie  (xem README, mục Triển khai).
Chưa cài thì hồ sơ ảnh giữ trạng thái "Chờ đọc ảnh (OCR)", cài xong thợ nạp tự đọc lại.
"""
import os
import shutil

TRANG_TOI_DA = int(os.environ.get("OCR_TRANG_TOI_DA", "60"))   # PDF scan dài quá thì chỉ đọc chừng này trang
NGON_NGU = os.environ.get("OCR_NGON_NGU", "vie")


def co_ocr() -> bool:
    if not shutil.which("tesseract"):
        return False
    try:
        import pytesseract  # noqa: F401
        return True
    except ImportError:
        return False


def _doc(anh) -> str:
    import pytesseract
    anh = anh.convert("L")                       # ảnh xám đọc ổn định hơn
    if max(anh.size) < 1500:                     # ảnh nhỏ: phóng to cho Tesseract dễ đọc
        k = 1500 / max(anh.size)
        anh = anh.resize((int(anh.width * k), int(anh.height * k)))
    return pytesseract.image_to_string(anh, lang=NGON_NGU, config="--psm 3")


def doc_anh(duong_dan: str) -> list:
    from PIL import Image, ImageOps
    with Image.open(duong_dan) as anh:
        anh = ImageOps.exif_transpose(anh)       # ảnh chụp điện thoại bị xoay
        return [(1, _sach(_doc(anh)))]


def doc_pdf(duong_dan: str, trang_da_co: set) -> list:
    """Chỉ đọc các trang chưa có chữ (trang scan). Trả [(số trang, chữ)]."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(duong_dan)
    ra = []
    try:
        for i in range(min(len(pdf), TRANG_TOI_DA)):
            if (i + 1) in trang_da_co:
                continue
            anh = pdf[i].render(scale=300 / 72).to_pil()
            chu = _sach(_doc(anh))
            if chu:
                ra.append((i + 1, chu))
    finally:
        pdf.close()
    return ra


def _sach(chu: str) -> str:
    from .chu import chuan
    return "\n".join(chuan(d) for d in (chu or "").splitlines() if chuan(d))
