"""Quản lý thư mục tệp của từng việc: /data/viec/<id>/

  dau-vao/          tệp cán bộ tải lên
  tien-do.txt       Hermes ghi bước đang làm
  ban-nhap.docx     bản nháp mới nhất (hoặc ban-nhap.xlsx khi mẫu là Excel)
  ket-qua.json      ô lệch + nguồn số liệu
  lich-su/          các bản nháp cũ (v1, v2, ...)
  ban-duyet.docx    bản đã duyệt (cùng đuôi với bản nháp)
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


DUOI_BAN_NHAP = (".docx", ".xlsx")


def _tim(viec_id: int, goc: str) -> str | None:
    """Tìm <goc>.docx hoặc <goc>.xlsx trong thư mục việc."""
    for duoi in DUOI_BAN_NHAP:
        p = os.path.join(thu_muc(viec_id), goc + duoi)
        if os.path.isfile(p):
            return p
    return None


def co_ban_nhap(viec_id: int) -> bool:
    return _tim(viec_id, "ban-nhap") is not None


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
    nhap = _tim(viec_id, "ban-nhap")
    if nhap:
        ls = os.path.join(d, "lich-su")
        os.makedirs(ls, exist_ok=True)
        n = len(os.listdir(ls)) + 1
        duoi = os.path.splitext(nhap)[1]
        shutil.move(nhap, os.path.join(ls, f"ban-nhap-v{n}{duoi}"))
    for ten in ("tien-do.txt", "ket-qua.json"):
        p = os.path.join(d, ten)
        if os.path.isfile(p):
            os.remove(p)


def duyet(viec_id: int):
    nhap = _tim(viec_id, "ban-nhap")
    if not nhap:
        raise FileNotFoundError("Chưa có bản nháp")
    duoi = os.path.splitext(nhap)[1]
    shutil.copy2(nhap, os.path.join(thu_muc(viec_id), "ban-duyet" + duoi))


def xem_truoc_html(viec_id: int) -> str:
    p = _tim(viec_id, "ban-nhap")
    if not p:
        return "<p><i>Chưa có bản nháp.</i></p>"
    if p.endswith(".xlsx"):
        return _bang_excel_html(p)
    import mammoth
    with open(p, "rb") as f:
        return mammoth.convert_to_html(f).value  # mammoth tự thoát ký tự HTML


def _gia_tri_hien(o) -> str:
    v = o.value
    if v is None:
        return ""
    fmt = o.number_format or ""
    if isinstance(v, (int, float)) and "%" in fmt:
        so_le = len(fmt.split(".")[1].rstrip("%")) if "." in fmt else 0
        return f"{v * 100:.{so_le}f}%".replace(".", ",")
    if isinstance(v, float):
        return f"{v:g}".replace(".", ",")
    return str(v)


def _bang_excel_html(p: str) -> str:
    """Hiển thị trang tính đầu tiên thành bảng HTML (đã thoát ký tự)."""
    from html import escape
    import openpyxl
    wb = openpyxl.load_workbook(p)
    ws = wb.active
    gop = {}   # ô đầu vùng gộp -> (số hàng, số cột); các ô còn lại bị ẩn
    an = set()
    for vung in ws.merged_cells.ranges:
        gop[(vung.min_row, vung.min_col)] = (vung.max_row - vung.min_row + 1, vung.max_col - vung.min_col + 1)
        for r in range(vung.min_row, vung.max_row + 1):
            for c in range(vung.min_col, vung.max_col + 1):
                if (r, c) != (vung.min_row, vung.min_col):
                    an.add((r, c))
    dong = [f'<p><b>Trang tính: {escape(ws.title)}</b></p><div class="bang-excel"><table>']
    for r in range(1, ws.max_row + 1):
        o_hang = []
        for c in range(1, ws.max_column + 1):
            if (r, c) in an:
                continue
            thuoc_tinh = ""
            if (r, c) in gop:
                h, w = gop[(r, c)]
                thuoc_tinh = (f' rowspan="{h}"' if h > 1 else "") + (f' colspan="{w}"' if w > 1 else "")
            o_hang.append(f"<td{thuoc_tinh}>{escape(_gia_tri_hien(ws.cell(r, c)))}</td>")
        dong.append("<tr>" + "".join(o_hang) + "</tr>")
    dong.append("</table></div>")
    return "".join(dong)


def duong_dan_tai(viec_id: int, loai: str) -> str | None:
    goc = {"nhap": "ban-nhap", "duyet": "ban-duyet"}.get(loai)
    if not goc:
        return None
    return _tim(viec_id, goc)
