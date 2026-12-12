"""Xử lý chữ tiếng Việt: bỏ dấu từng ký tự mà vẫn nhớ vị trí gốc, để thay đúng chỗ trong tệp."""
import re
import unicodedata


def bo_dau_1(ch: str) -> str:
    """Một ký tự -> chữ thường không dấu ('Ễ' -> 'e', 'đ' -> 'd'). Dấu rời (tổ hợp) -> ''."""
    if ch in "đĐ":
        return "d"
    return "".join(c for c in unicodedata.normalize("NFD", ch) if unicodedata.category(c) != "Mn").lower()


def chuan_vi_tri(s: str):
    """Trả (chữ chuẩn, vị trí gốc của từng ký tự chuẩn).

    Chữ chuẩn: thường, không dấu, mọi dấu câu thành 1 khoảng trắng.
    'NGUYỄN  Văn-An' -> ('nguyen van an', [0, 1, ...]).
    """
    ra, vt = [], []
    for i, ch in enumerate(s or ""):
        for c in bo_dau_1(ch):
            if not c.isalnum():
                c = " "
            if c == " " and (not ra or ra[-1] == " "):
                continue
            ra.append(c)
            vt.append(i)
    if ra and ra[-1] == " ":
        ra.pop()
        vt.pop()
    return "".join(ra), vt


def chuan(s: str) -> str:
    return chuan_vi_tri(s)[0]


def gon(s: str) -> str:
    """Gom khoảng trắng thừa, chuẩn Unicode dựng sẵn (NFC)."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(s or ""))).strip()
