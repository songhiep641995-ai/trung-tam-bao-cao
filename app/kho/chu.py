"""Xử lý chữ tiếng Việt dùng chung: bỏ dấu để tìm kiếm, tạo tên tệp không dấu."""
import re
import unicodedata


def bo_dau(s: str) -> str:
    """'Báo cáo Sơ kết ĐĐ' -> 'bao cao so ket dd' (chữ thường, không dấu, đ -> d)."""
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.lower()


def bo_dau_giu_hoa(s: str) -> str:
    """Như bo_dau nhưng giữ chữ hoa: 'Kế hoạch' -> 'Ke hoach'."""
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def slug(s: str, toi_da: int = 100) -> str:
    """'Kế hoạch tổ chức Ngày sách, năm học 2026-2027' -> 'Ke-hoach-to-chuc-Ngay-sach-nam-hoc-2026-2027'."""
    s = bo_dau_giu_hoa(s)
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")
    if len(s) > toi_da:
        s = s[:toi_da].rsplit("-", 1)[0]
    return s or "Ho-so"


def chuan(s: str) -> str:
    """Gom khoảng trắng thừa, chuẩn Unicode dựng sẵn (NFC) để so sánh ổn định."""
    return re.sub(r"[ \t ]+", " ", unicodedata.normalize("NFC", s or "")).strip()
