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


def so_lieu_co_san() -> list[tuple[str, str]]:
    """Các tệp số liệu .csv đã có trong những việc trước (bỏ trùng nội dung), để giao việc mới không cần tải lại."""
    import hashlib
    goc = os.path.join(THU_MUC_DU_LIEU, "viec")
    da_co, ra = set(), []
    if not os.path.isdir(goc):
        return ra
    for vid in sorted((d for d in os.listdir(goc) if d.isdigit()), key=int):
        dv = os.path.join(goc, vid, "dau-vao")
        if not os.path.isdir(dv):
            continue
        for ten in sorted(os.listdir(dv)):
            if not ten.lower().endswith(".csv"):
                continue
            with open(os.path.join(dv, ten), "rb") as f:
                h = hashlib.sha1(f.read()).hexdigest()
            if h not in da_co:
                da_co.add(h)
                ra.append((f"{vid}/{ten}", vid))
    return ra


def chep_so_lieu(viec_id: int, khoa: str) -> str:
    """Chép một tệp số liệu có sẵn (khóa dạng '<việc>/<tên tệp>') vào dau-vao/ của việc mới."""
    vid, _, ten = khoa.partition("/")
    if not vid.isdigit() or ten != ten_an_toan(ten) or not ten.lower().endswith(".csv"):
        raise ValueError("Số liệu có sẵn không hợp lệ")
    nguon = os.path.join(thu_muc(int(vid)), "dau-vao", ten)
    if not os.path.isfile(nguon):
        raise ValueError("Không tìm thấy số liệu có sẵn đã chọn")
    with open(nguon, "rb") as f:
        return luu_dau_vao(viec_id, ten, f.read())


def luu_yeu_cau(viec_id: int, tieu_de: str, loi_dan: str):
    """Ghi lời yêu cầu ra tệp để chương trình lap_bao_cao.py đọc (báo cáo lọc/trích không có mẫu)."""
    p = os.path.join(thu_muc(viec_id), "yeu-cau.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"{tieu_de}\n{loi_dan}\n".strip() + "\n")
    os.chmod(p, 0o666)


def them_tra_loi(viec_id: int, noi_dung: str):
    """Câu trả lời của cán bộ được ghi thêm vào yeu-cau.txt để lần chạy lại hiểu rõ yêu cầu hơn."""
    p = os.path.join(thu_muc(viec_id), "yeu-cau.txt")
    if os.path.exists(p):
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"Cán bộ trả lời câu hỏi của AI: {noi_dung}\n")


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


def _cac_tep(viec_id: int, goc: str) -> list[str]:
    ds = [os.path.join(thu_muc(viec_id), goc + d) for d in DUOI_BAN_NHAP]
    return [p for p in ds if os.path.isfile(p)]


def _tim(viec_id: int, goc: str) -> str | None:
    """Tìm <goc>.docx / <goc>.xlsx; có cả hai thì lấy tệp mới ghi nhất."""
    ds = _cac_tep(viec_id, goc)
    return max(ds, key=os.path.getmtime) if ds else None


def loai_that(p: str) -> str:
    """Đoán loại theo NỘI DUNG (AI đôi khi đặt nhầm đuôi): '.xlsx' hoặc '.docx'."""
    import zipfile
    try:
        with zipfile.ZipFile(p) as z:
            ten = z.namelist()
    except (OSError, zipfile.BadZipFile):
        return os.path.splitext(p)[1].lower()
    if "xl/workbook.xml" in ten:
        return ".xlsx"
    if "word/document.xml" in ten:
        return ".docx"
    return os.path.splitext(p)[1].lower()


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
    cac = _cac_tep(viec_id, "ban-nhap")
    if cac:
        ls = os.path.join(d, "lich-su")
        os.makedirs(ls, exist_ok=True)
        n = len({t.split(".")[0].split("-")[2] for t in os.listdir(ls) if t.count("-") >= 2}) + 1
        for i, nhap in enumerate(sorted(cac, key=os.path.getmtime, reverse=True)):
            phu = "" if i == 0 else f"-phu{i}"
            shutil.move(nhap, os.path.join(ls, f"ban-nhap-v{n}{phu}{loai_that(nhap)}"))
    for ten in ("tien-do.txt", "ket-qua.json"):
        p = os.path.join(d, ten)
        if os.path.isfile(p):
            os.remove(p)


def duyet(viec_id: int):
    nhap = _tim(viec_id, "ban-nhap")
    if not nhap:
        raise FileNotFoundError("Chưa có bản nháp")
    for cu in _cac_tep(viec_id, "ban-duyet"):
        os.remove(cu)
    shutil.copy2(nhap, os.path.join(thu_muc(viec_id), "ban-duyet" + loai_that(nhap)))


def xem_truoc_html(viec_id: int) -> str:
    p = _tim(viec_id, "ban-nhap")
    if not p:
        return "<p><i>Chưa có bản nháp.</i></p>"
    if loai_that(p) == ".xlsx":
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
