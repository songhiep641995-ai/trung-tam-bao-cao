"""Quản lý thư mục tệp của từng việc: /data/viec/<id>/

  dau-vao/          tệp cán bộ tải lên
  tien-do.txt       Hermes ghi bước đang làm
  ban-nhap.docx     bản nháp mới nhất
  ket-qua.json      ô lệch + nguồn số liệu
  lich-su/          các bản nháp cũ (v1, v2, ...)
  ban-duyet.docx    bản đã duyệt (chỉ có sau khi duyệt)
"""
import json
import os
import re
import shutil

from .db import THU_MUC_DU_LIEU
from . import hermes

DUOI_CHO_PHEP = {".docx", ".doc", ".xlsx", ".xls", ".pdf", ".csv", ".txt", ".md", ".png", ".jpg", ".jpeg"}
CO_TOI_DA = 30 * 1024 * 1024  # 30 MB mỗi tệp


def thu_muc(viec_id: int) -> str:
    return os.path.join(THU_MUC_DU_LIEU, "viec", str(int(viec_id)))


def tao_thu_muc(duong_dan: str):
    """Tạo thư mục mà cả website lẫn Hermes (chạy bằng người dùng khác) đều ghi được."""
    os.makedirs(duong_dan, exist_ok=True)
    os.chmod(duong_dan, 0o777)


def thu_muc_hermes(viec_id: int) -> str:
    return f"{hermes.HERMES_THU_MUC_VIEC}/{int(viec_id)}"


def ten_an_toan(ten: str) -> str:
    ten = os.path.basename(ten or "tep")
    ten = re.sub(r"[^\w.\- ]", "_", ten, flags=re.UNICODE).strip() or "tep"
    return ten[:120]


def luu_dau_vao(viec_id: int, ten: str, du_lieu: bytes) -> str:
    ten = ten_an_toan(ten)
    if os.path.splitext(ten)[1].lower() not in DUOI_CHO_PHEP:
        raise ValueError(f"Không nhận loại tệp này: {ten}")
    if len(du_lieu) > CO_TOI_DA:
        raise ValueError(f"Tệp quá lớn (tối đa 30 MB): {ten}")
    tao_thu_muc(thu_muc(viec_id))
    d = os.path.join(thu_muc(viec_id), "dau-vao")
    tao_thu_muc(d)
    with open(os.path.join(d, ten), "wb") as f:
        f.write(du_lieu)
    return ten


def tien_do(viec_id: int):
    """Trả về (số bước, tên bước, mô tả) Hermes vừa ghi, hoặc None."""
    p = os.path.join(thu_muc(viec_id), "tien-do.txt")
    try:
        with open(p, encoding="utf-8") as f:
            dong = f.read().strip().splitlines()[-1]
        so, ten, mo_ta = (dong.split("|", 2) + ["", ""])[:3]
        return int(so), ten, mo_ta
    except (OSError, ValueError, IndexError):
        return None


def co_ban_nhap(viec_id: int) -> bool:
    return os.path.isfile(os.path.join(thu_muc(viec_id), "ban-nhap.docx"))


def ket_qua(viec_id: int) -> dict:
    try:
        with open(os.path.join(thu_muc(viec_id), "ket-qua.json"), encoding="utf-8") as f:
            kq = json.load(f)
    except (OSError, ValueError):
        kq = {}
    return {"o_lech": kq.get("o_lech") or [], "nguon": kq.get("nguon") or [], "ghi_chu": kq.get("ghi_chu") or ""}


def cat_ban_cu(viec_id: int):
    d = thu_muc(viec_id)
    tao_thu_muc(d)
    nhap = os.path.join(d, "ban-nhap.docx")
    if os.path.isfile(nhap):
        ls = os.path.join(d, "lich-su")
        os.makedirs(ls, exist_ok=True)
        n = len(os.listdir(ls)) + 1
        shutil.move(nhap, os.path.join(ls, f"ban-nhap-v{n}.docx"))
    for ten in ("tien-do.txt", "ket-qua.json"):
        p = os.path.join(d, ten)
        if os.path.isfile(p):
            os.remove(p)


def duyet(viec_id: int):
    d = thu_muc(viec_id)
    shutil.copy2(os.path.join(d, "ban-nhap.docx"), os.path.join(d, "ban-duyet.docx"))


def xem_truoc_html(viec_id: int) -> str:
    import mammoth
    p = os.path.join(thu_muc(viec_id), "ban-nhap.docx")
    if not os.path.isfile(p):
        return "<p><i>Chưa có bản nháp.</i></p>"
    with open(p, "rb") as f:
        return mammoth.convert_to_html(f).value  # mammoth tự thoát ký tự HTML


def duong_dan_tai(viec_id: int, loai: str) -> str | None:
    ten = {"nhap": "ban-nhap.docx", "duyet": "ban-duyet.docx"}.get(loai)
    if not ten:
        return None
    p = os.path.join(thu_muc(viec_id), ten)
    return p if os.path.isfile(p) else None
