"""Khâu 2 – lấy chữ từ tệp.

Trả về KetQua:
  trang   danh sách (số trang hoặc None, chữ). Word: một khối; PDF: từng trang; Excel: từng trang tính;
          PowerPoint: từng trang chiếu.
  o       các ô SỐ trong Excel: (trang tính, hàng, cột, tiêu đề hàng, tiêu đề cột, giá trị gốc).
          Giá trị giữ đúng như tệp: 0.8735 định dạng 0.00% thành "87,35%", không làm tròn.
  can_ocr True khi tệp là ảnh hoặc PDF scan (chữ nằm trong ảnh, chờ GĐ6 đọc bằng OCR).
  ghi_chu điều cần báo người dùng (vd: định dạng cũ chưa đọc được).
"""
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser

from .chu import chuan

O_TOI_DA = 200_000   # số ô Excel tối đa lưu cho một tệp


@dataclass
class KetQua:
    trang: list = field(default_factory=list)
    o: list = field(default_factory=list)
    can_ocr: bool = False
    ghi_chu: str = ""
    so_trang: int = 0
    goi_y_tieu_de: str = ""   # tiêu đề trang web, tiêu đề trang chiếu đầu, dòng tiêu đề bảng Excel

    @property
    def chu(self) -> str:
        return "\n".join(t for _, t in self.trang)


def lay(duong_dan: str, duoi: str) -> KetQua:
    ham = {".docx": _docx, ".xlsx": _xlsx, ".pptx": _pptx, ".pdf": _pdf,
           ".txt": _chu, ".md": _chu, ".csv": _chu, ".html": _html, ".htm": _html}.get(duoi)
    if duoi in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
        return KetQua(can_ocr=True, ghi_chu="Ảnh: chữ trong ảnh sẽ được đọc ở giai đoạn OCR.")
    if duoi in (".doc", ".xls", ".ppt"):
        return KetQua(ghi_chu=f"Định dạng cũ {duoi}: kho giữ bản gốc và tìm được theo tên, "
                              f"chưa đọc được nội dung. Lưu lại thành {duoi}x để kho đọc được.")
    if not ham:
        return KetQua(ghi_chu="Loại tệp chưa đọc được nội dung.")
    with open(duong_dan, "rb") as f:
        return ham(f.read())


# ---------- Word ----------

def _docx(du_lieu: bytes) -> KetQua:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(io.BytesIO(du_lieu))
    dong = []

    def bang(t):
        for hang in t.rows:
            o_da_gap, cac_o = set(), []
            for o in hang.cells:
                if id(o._tc) in o_da_gap:      # ô gộp lặp lại
                    continue
                o_da_gap.add(id(o._tc))
                chu = chuan(" ".join(p.text for p in o.paragraphs))
                if chu:
                    cac_o.append(chu)
            if cac_o:
                dong.append(" | ".join(cac_o) if len(cac_o) > 1 else cac_o[0])

    for phan in doc.sections[:1]:
        for p in phan.header.paragraphs:
            if chuan(p.text):
                dong.append(chuan(p.text))
    for khoi in doc.element.body.iterchildren():
        if khoi.tag.endswith("}p"):
            chu = chuan(Paragraph(khoi, doc).text)
            if chu:
                dong.append(chu)
        elif khoi.tag.endswith("}tbl"):
            bang(Table(khoi, doc))
    return KetQua(trang=[(None, "\n".join(dong))] if dong else [], so_trang=0)


# ---------- Excel ----------

def gia_tri_goc(o) -> str | None:
    """Giá trị ô đúng như người xem thấy trong Excel nhưng KHÔNG làm tròn."""
    v = o.value
    if v is None:
        return None
    if isinstance(v, bool):
        return "Có" if v else "Không"
    if isinstance(v, datetime):
        return v.strftime("%d/%m/%Y") if (v.hour, v.minute) == (0, 0) else v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, (int, float)):
        so = Decimal(repr(v)) if isinstance(v, float) else Decimal(v)
        phan_tram = "%" in (o.number_format or "")
        if phan_tram:
            so = so * 100
        chuoi = format(so.normalize(), "f")
        if "." in chuoi:
            chuoi = chuoi.rstrip("0").rstrip(".")
        return chuoi.replace(".", ",") + ("%" if phan_tram else "")
    return chuan(str(v)) or None


def _xlsx(du_lieu: bytes) -> KetQua:
    import openpyxl
    from openpyxl.utils import get_column_letter
    wb = openpyxl.load_workbook(io.BytesIO(du_lieu), data_only=True)   # data_only: lấy kết quả công thức
    kq = KetQua()
    for so, ws in enumerate(wb.worksheets, 1):
        if ws.sheet_state != "visible":
            continue
        # giá trị ô gộp: chép ô đầu vùng cho cả vùng, để tiêu đề cột gộp phủ đủ các cột con
        gop = {}
        for vung in ws.merged_cells.ranges:
            v = ws.cell(vung.min_row, vung.min_col)
            for r in range(vung.min_row, vung.max_row + 1):
                for c in range(vung.min_col, vung.max_col + 1):
                    gop[(r, c)] = v
        luoi = {}
        for hang in ws.iter_rows():
            for o in hang:
                if o.value is not None:
                    luoi[(o.row, o.column)] = gia_tri_goc(o)
        for (r, c), o in gop.items():
            if (r, c) not in luoi and o.value is not None:
                luoi[(r, c)] = gia_tri_goc(o)
        if not luoi:
            continue
        dong = [f"Trang tính: {ws.title}"]
        for r in sorted({r for r, _ in luoi}):
            cac_o = [luoi[(r, c)] for c in sorted(c for rr, c in luoi if rr == r)
                     if luoi[(r, c)] and ((r, c) not in gop or gop[(r, c)].row == r and gop[(r, c)].column == c)]
            if cac_o:
                dong.append(" | ".join(cac_o))
        kq.trang.append((so, "\n".join(dong)))
        if not kq.goi_y_tieu_de and len(dong) > 1 and " | " not in dong[1] and 8 <= len(dong[1]) <= 200:
            kq.goi_y_tieu_de = dong[1]          # dòng đầu chỉ có một ô chữ: thường là tên bảng
        la_so = lambda s: s is not None and re.fullmatch(r"-?[\d,]+%?", s) is not None
        for (r, c), gt in sorted(luoi.items()):
            neo = (r, c) not in gop or (gop[(r, c)].row, gop[(r, c)].column) == (r, c)
            if len(kq.o) >= O_TOI_DA or not la_so(gt) or not neo:
                continue
            tieu_de_hang = next((luoi[(r, cc)] for cc in range(1, c) if luoi.get((r, cc)) and not la_so(luoi[(r, cc)])), "")
            tieu_de_cot = []
            for rr in range(r - 1, max(0, r - 12), -1):
                t = luoi.get((rr, c))
                if t and not la_so(t):
                    if t not in tieu_de_cot:
                        tieu_de_cot.insert(0, t)
                    if len(tieu_de_cot) == 2:
                        break
            kq.o.append((ws.title, r, get_column_letter(c), tieu_de_hang, " › ".join(tieu_de_cot), gt))
    kq.so_trang = len(kq.trang)
    return kq


# ---------- PowerPoint ----------

def _pptx(du_lieu: bytes) -> KetQua:
    from pptx import Presentation
    pr = Presentation(io.BytesIO(du_lieu))
    kq = KetQua()
    for so, slide in enumerate(pr.slides, 1):
        dong = []
        for hinh in slide.shapes:
            if hinh.has_text_frame:
                dong += [chuan(p.text) for p in hinh.text_frame.paragraphs if chuan(p.text)]
            if getattr(hinh, "has_table", False) and hinh.has_table:
                for hang in hinh.table.rows:
                    o = [chuan(x.text) for x in hang.cells if chuan(x.text)]
                    if o:
                        dong.append(" | ".join(o))
        if dong:
            kq.trang.append((so, "\n".join(dong)))
            if not kq.goi_y_tieu_de and slide.shapes.title is not None and chuan(slide.shapes.title.text):
                kq.goi_y_tieu_de = chuan(slide.shapes.title.text)
    kq.so_trang = len(pr.slides)
    return kq


# ---------- PDF ----------

def _pdf(du_lieu: bytes) -> KetQua:
    from pypdf import PdfReader
    doc = PdfReader(io.BytesIO(du_lieu))
    if doc.is_encrypted and not doc.decrypt(""):
        return KetQua(ghi_chu="PDF có mật khẩu, chưa đọc được nội dung.")
    kq = KetQua(so_trang=len(doc.pages))
    for so, trang in enumerate(doc.pages, 1):
        try:
            chu = trang.extract_text() or ""
        except Exception:
            chu = ""
        chu = "\n".join(chuan(d) for d in chu.splitlines() if chuan(d))
        if chu:
            kq.trang.append((so, chu))
    so_ky_tu = sum(len(t) for _, t in kq.trang)
    if kq.so_trang and so_ky_tu < 80 * kq.so_trang:   # gần như không có chữ: bản scan
        kq.can_ocr = True
        kq.ghi_chu = "PDF dạng ảnh scan: chữ sẽ được đọc ở giai đoạn OCR."
    return kq


# ---------- chữ thuần, trang web ----------

def _giai_ma(du_lieu: bytes) -> str:
    for ma in ("utf-8-sig", "cp1258", "latin-1"):
        try:
            return du_lieu.decode(ma)
        except UnicodeDecodeError:
            continue
    return du_lieu.decode("utf-8", "replace")


def _chu(du_lieu: bytes) -> KetQua:
    chu = "\n".join(chuan(d) for d in _giai_ma(du_lieu).splitlines() if chuan(d))
    return KetQua(trang=[(None, chu)] if chu else [])


class _LocHTML(HTMLParser):
    BO = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    KHOI = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "td", "th"}

    def __init__(self):
        super().__init__()
        self.sau, self.phan, self.tieu_de, self._trong_title = 0, [], "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.BO:
            self.sau += 1
        if tag == "title":
            self._trong_title = True
        if tag in self.KHOI:
            self.phan.append("\n")

    def handle_endtag(self, tag):
        if tag in self.BO and self.sau:
            self.sau -= 1
        if tag == "title":
            self._trong_title = False

    def handle_data(self, data):
        if self._trong_title:
            self.tieu_de += data
        elif not self.sau:
            self.phan.append(data)


def _html(du_lieu: bytes) -> KetQua:
    p = _LocHTML()
    p.feed(_giai_ma(du_lieu))
    dong = [chuan(d) for d in "".join(p.phan).splitlines() if chuan(d)]
    if chuan(p.tieu_de):
        dong.insert(0, chuan(p.tieu_de))
    return KetQua(trang=[(None, "\n".join(dong))] if dong else [], goi_y_tieu_de=chuan(p.tieu_de)[:200])
