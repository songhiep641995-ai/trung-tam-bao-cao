"""GĐ13 – Báo cáo từ mẫu: tải mẫu (Word/Excel) bất kỳ, AI lập "công thức" từng ô, người duyệt, lưu để dùng lại.

Nguyên tắc (như Sổ sự kiện): CHƯƠNG TRÌNH đọc và tính số, AI chỉ hiểu và chọn.
  1. Chương trình đọc mẫu, tìm các ô cần điền:
       - Word: chỗ chấm/gạch ("......", "……", "____") trong đoạn văn; ô bảng trống có tiêu đề hàng + tiêu đề cột.
       - Excel: ô trống có tiêu đề hàng (bên trái) + tiêu đề cột (phía trên).
  2. AI (Claude Haiku, hoặc Gemma) đọc danh sách ô + "bản đồ dữ liệu" (tên cột Dữ liệu trường, tên các con số trong
     Sổ sự kiện, các bảng Excel trong kho) + văn bản hướng dẫn, rồi với mỗi ô nói LẤY SỐ Ở ĐÂU:
       du_lieu  một câu SQL chỉ đọc trên Dữ liệu trường (chương trình kiểm rồi chạy, như Bé Mây)
       su_kien  một con số trong Sổ sự kiện (chủ đề + tên), lấy nguyên văn
       chi_so   chỉ số chương trình tự đếm: kế hoạch, kế hoạch đã có ảnh minh chứng, tin ảnh, ảnh, hồ sơ trong kỳ
       kho      một ô trong bảng Excel đã nộp vào kho (tên hồ sơ + tiêu đề hàng + tiêu đề cột), lấy nguyên văn
       co_dinh  chữ cố định (tên trường, năm học...)    tay  không tìm thấy, người nhập tay
       nhan_xet đoạn AI viết ở GĐ14                      bo_qua không phải ô cần điền (chữ ký, ghi chú...)
     AI KHÔNG viết con số nào. Ô mơ hồ thì AI hỏi lại.
  3. Chương trình chạy thử từng công thức cho kỳ báo cáo, hiện "số thử". Người duyệt từng ô (Đúng / Sửa / Nhập tay).
  4. Công thức đã duyệt được lưu: kỳ sau dùng lại, không phải gọi AI đọc mẫu nữa (GĐ14 điền mẫu + nhận xét).

Bảng (kho.db): mau_bao_cao (mỗi mẫu một dòng), o_mau (mỗi ô một dòng: vị trí, nhãn, công thức, số thử).
"""
import io
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import traceback
from datetime import date

from . import ai, csdl, doc_hieu, ghep_anh, hoi_sql, the_thuc, du_lieu_truong as dlt
from .chu import bo_dau

DUOI_MAU = (".docx", ".xlsx")
O_TOI_DA = 600              # ô tối đa một mẫu (TT57 ~200)
O_MOT_LAN = 45              # ô gửi AI mỗi lần gọi
HD_TOI_DA = 12000           # ký tự văn bản hướng dẫn lưu lại
HD_GUI_AI = 6000            # ký tự hướng dẫn gửi AI mỗi lần gọi
NGUON = {"du_lieu": "Dữ liệu trường", "su_kien": "Con số AI ghi nhớ", "chi_so": "Con số AI ghi nhớ", "kho": "Kho hồ sơ",
         "co_dinh": "Chữ cố định", "tay": "Nhập tay", "nhan_xet": "AI viết nhận xét", "bo_qua": "Bỏ qua"}
CHI_SO = {
    "so_ke_hoach": "Số kế hoạch (KH, CTr, PA, ĐA) có ngày ký trong kỳ",
    "so_ke_hoach_co_anh": "Số kế hoạch có ngày ký trong kỳ và đã có ảnh minh chứng trên website trường",
    "so_tin_anh": "Số tin ảnh hoạt động đăng trên website trường trong kỳ",
    "so_anh": "Tổng số ảnh hoạt động trên website trường trong kỳ",
    "so_ho_so": "Số hồ sơ trong kho thuộc năm học của kỳ",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS mau_bao_cao (
    id INTEGER PRIMARY KEY,
    ten TEXT NOT NULL,
    ten_tep TEXT NOT NULL, duoi TEXT NOT NULL, duong_dan TEXT NOT NULL,   -- tương đối trong /data/kho
    ten_huong_dan TEXT, huong_dan_chu TEXT,
    nam_hoc TEXT, ky_tu TEXT, ky_den TEXT, nop_cho TEXT, han_nop TEXT,
    trang_thai TEXT NOT NULL,          -- dang_doc | cho_duyet | da_duyet | loi
    buoc TEXT, loi TEXT,
    token_vao INTEGER DEFAULT 0, token_ra INTEGER DEFAULT 0, usd REAL DEFAULT 0, lan_goi INTEGER DEFAULT 0, mo_hinh TEXT,
    nguoi TEXT, tao_luc REAL, duyet_luc REAL, duyet_boi TEXT
);
CREATE TABLE IF NOT EXISTS o_mau (
    id INTEGER PRIMARY KEY,
    mau_id INTEGER NOT NULL,
    thu_tu INTEGER NOT NULL,
    ma TEXT NOT NULL,                  -- vị trí trong mẫu: p12#0 (đoạn 12, chỗ trống 0), t1r2c3 (bảng), Sheet1!C7
    muc TEXT, nhan TEXT, ngu_canh TEXT,
    nguon TEXT,                        -- du_lieu | su_kien | chi_so | kho | co_dinh | tay | nhan_xet | bo_qua
    cach TEXT,                         -- JSON công thức (sql / chu_de+ten / ma chỉ số / ho_so+hang+cot / gia_tri)
    mo_ta TEXT,                        -- AI giải thích bằng lời: lấy số ở đâu
    hoi TEXT,                          -- AI hỏi lại (ô mơ hồ)
    do_chac TEXT,                      -- chac | can_xem | tay
    gia_tri_thu TEXT, loi_thu TEXT,
    xac_nhan INTEGER NOT NULL DEFAULT 0, nguoi TEXT
);
CREATE INDEX IF NOT EXISTS o_mau_mau ON o_mau(mau_id);
"""

_KHOA = threading.Lock()
DANG_DOC: set[int] = set()


def thu_muc_mau() -> str:
    return os.path.join(csdl.THU_MUC_KHO, "mau-bao-cao")


def khoi_tao():
    with csdl.ket_noi() as c:
        c.executescript(SCHEMA)
        # máy chủ khởi động lại giữa lúc AI đang đọc: báo lỗi để người bấm đọc lại
        c.execute("UPDATE mau_bao_cao SET trang_thai='loi', loi='Máy chủ khởi động lại khi AI đang đọc. Bấm “Cho AI đọc lại”.' "
                  "WHERE trang_thai='dang_doc'")


# ---------- 1. Chương trình đọc mẫu, tìm ô cần điền ----------

CHO_TRONG = re.compile(r"[.…](?:\s?[.…]){3,}|…{2,}|_{3,}")
LA_MUC = re.compile(r"^\s*(?:[IVX]{1,5}|[A-ZĐ]|\d{1,2}(?:\.\d{1,2}){0,3})[.)]\s+\S")


def _gon(s, n=160) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _chi_cho_trong(s: str) -> bool:
    """Ô/đoạn chỉ có chấm, gạch (hoặc trống)."""
    return not CHO_TRONG.sub("", s or "").strip(" :\t\n")


def tim_o_word(du_lieu: bytes) -> list[dict]:
    """Duyệt thân văn bản theo đúng thứ tự (đoạn văn, bảng). Đánh số đoạn văn ngoài bảng p0, p1...; bảng t0, t1...
    GĐ14 điền lại theo đúng cách đánh số này."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(io.BytesIO(du_lieu))
    ra, muc = [], ""
    p_so = t_so = 0
    for el in doc.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(el, doc)
            chu = para.text
            ten_kieu = (para.style.name if para.style is not None else "") or ""
            if chu.strip() and not CHO_TRONG.search(chu) and len(chu) < 160 and (
                    ten_kieu.lower().startswith(("heading", "title")) or LA_MUC.match(chu)):
                muc = _gon(chu, 90)
            for k, m in enumerate(CHO_TRONG.finditer(chu)):
                sau = chu[m.end():]
                if re.fullmatch(r"\s*\d{1,4}\s*", sau) and m.start() > 0:   # dòng mục lục "Phần I ....... 5"
                    continue
                truoc = chu[:m.start()]
                truoc_gon = re.split(r"(?<=[.;!?])\s+", truoc)[-1] if truoc.strip() else ""
                ra.append({"ma": f"p{p_so}#{k}", "muc": muc,
                           "nhan": _gon(truoc_gon, 120) or _gon(sau, 80) or "(cả dòng trống)",
                           "ngu_canh": _gon(f"{truoc[-140:]} ▢ {sau[:80]}", 240)})
            p_so += 1
        elif tag == "tbl":
            bang = Table(el, doc)
            hang_ds = bang.rows
            da_gap = set()
            for ri, hang in enumerate(hang_ds):
                o_ds = hang.cells
                for ci, o in enumerate(o_ds):
                    if o._tc in da_gap:      # ô gộp: python-docx trả cùng một ô nhiều lần
                        continue
                    da_gap.add(o._tc)
                    chu = o.text
                    if chu.strip() and not _chi_cho_trong(chu):
                        # ô có chữ + chỗ chấm bên trong ("Tổng số: ........ em")
                        for k, m in enumerate(CHO_TRONG.finditer(chu)):
                            ra.append({"ma": f"t{t_so}r{ri}c{ci}#{k}", "muc": muc,
                                       "nhan": _gon(chu[:m.start()].split("\n")[-1], 120) or _gon(chu, 80),
                                       "ngu_canh": _gon(f"{chu[max(0, m.start() - 140):m.start()]} ▢ {chu[m.end():m.end() + 80]}", 240)})
                        continue
                    if ri == 0:
                        continue
                    tieu_hang = []
                    for x in o_ds[:ci]:
                        t = _gon(x.text, 60)
                        if t and not _chi_cho_trong(t) and t not in tieu_hang:
                            tieu_hang.append(t)
                    tieu_cot = []
                    for rj in range(ri - 1, -1, -1):
                        try:
                            t = _gon(hang_ds[rj].cells[ci].text, 60)
                        except IndexError:
                            break
                        if t and not _chi_cho_trong(t) and not re.fullmatch(r"[\d.,%\s–-]+", t):
                            if t not in tieu_cot:
                                tieu_cot.insert(0, t)
                            if len(tieu_cot) >= 2 or rj == 0:
                                break
                    if not tieu_hang or not tieu_cot:
                        continue
                    ra.append({"ma": f"t{t_so}r{ri}c{ci}", "muc": muc,
                               "nhan": _gon(f"{' – '.join(tieu_hang[-2:])} | {' / '.join(tieu_cot)}", 160),
                               "ngu_canh": _gon(f"Bảng {t_so + 1}, hàng {ri + 1}, cột {ci + 1}", 60)})
            t_so += 1
        if len(ra) >= O_TOI_DA:
            break
    return ra[:O_TOI_DA]


def _la_chu(v) -> bool:
    return isinstance(v, str) and bool(v.strip()) and not _chi_cho_trong(v) and not re.fullmatch(r"[\d.,%\s–-]+", v)


def tim_o_excel(du_lieu: bytes) -> list[dict]:
    """Ô trống có tiêu đề hàng (chữ ở bên trái cùng hàng) và tiêu đề cột (chữ phía trên cùng cột, trong 12 hàng)."""
    import openpyxl
    from openpyxl.utils import get_column_letter
    wb = openpyxl.load_workbook(io.BytesIO(du_lieu))
    ra = []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        max_r, max_c = min(ws.max_row, 400), min(ws.max_column, 40)
        gop_phu = set()
        gop_dau = {}
        for vung in ws.merged_cells.ranges:
            for r in range(vung.min_row, vung.max_row + 1):
                for cc in range(vung.min_col, vung.max_col + 1):
                    if (r, cc) != (vung.min_row, vung.min_col):
                        gop_phu.add((r, cc))
                        gop_dau[(r, cc)] = (vung.min_row, vung.min_col)
        luoi = {}
        for hang in ws.iter_rows(min_row=1, max_row=max_r, max_col=max_c):
            for o in hang:
                if o.value is not None:
                    luoi[(o.row, o.column)] = o.value

        def gia(r, cc):
            return luoi.get(gop_dau.get((r, cc), (r, cc)))
        muc = ""
        for r in range(1, max_r + 1):
            hang_co_chu = [gia(r, cc) for cc in range(1, max_c + 1) if _la_chu(gia(r, cc))]
            if len(hang_co_chu) == 1 and LA_MUC.match(str(hang_co_chu[0])):
                muc = _gon(str(hang_co_chu[0]), 90)
            for cc in range(2, max_c + 1):
                if (r, cc) in gop_phu:
                    continue
                v = luoi.get((r, cc))
                if v is not None and not (isinstance(v, str) and _chi_cho_trong(v)):
                    continue
                if isinstance(v, str) and v.startswith("="):
                    continue
                tieu_hang = ""
                for k in range(cc - 1, 0, -1):
                    if _la_chu(gia(r, k)):
                        tieu_hang = _gon(str(gia(r, k)), 70)
                        break
                tieu_cot = []
                for k in range(r - 1, max(0, r - 12), -1):
                    t = gia(k, cc)
                    if _la_chu(t):
                        t = _gon(str(t), 60)
                        if t not in tieu_cot:
                            tieu_cot.insert(0, t)
                        if len(tieu_cot) >= 2:
                            break
                    elif t is not None and not tieu_cot:
                        continue
                if not tieu_hang or not tieu_cot:
                    continue
                o = ws.cell(r, cc)
                co_vien = any(getattr(getattr(o.border, ben), "style", None) for ben in ("left", "right", "top", "bottom"))
                if not co_vien:
                    continue
                ra.append({"ma": f"{ws.title}!{get_column_letter(cc)}{r}", "muc": muc or ws.title,
                           "nhan": _gon(f"{tieu_hang} | {' / '.join(tieu_cot)}", 160),
                           "ngu_canh": f"Trang tính {ws.title}, ô {get_column_letter(cc)}{r}"})
                if len(ra) >= O_TOI_DA:
                    return ra
    return ra


def tim_o(duong_dan: str, duoi: str) -> list[dict]:
    with open(duong_dan, "rb") as f:
        du_lieu = f.read()
    return tim_o_word(du_lieu) if duoi == ".docx" else tim_o_excel(du_lieu)


# ---------- 2. Bản đồ dữ liệu cho AI (không có dòng dữ liệu, không có tên người) ----------

def khoang_ky(m: dict) -> tuple[str, str]:
    """(từ, đến) dạng YYYY-MM-DD. Không ghi kỳ thì lấy cả năm học (1/8 – 31/7)."""
    tu, den = (m.get("ky_tu") or "").strip(), (m.get("ky_den") or "").strip()
    nh = m.get("nam_hoc") or ""
    if re.fullmatch(r"20\d\d-20\d\d", nh):
        tu = tu or f"{nh[:4]}-08-01"
        den = den or f"{nh[5:]}-07-31"
    return tu or "0000-01-01", den or "9999-12-31"


def ten_ky(m: dict) -> str:
    tu, den = khoang_ky(m)
    vn = lambda d: f"{d[8:10]}/{d[5:7]}/{d[:4]}"
    nh = f"năm học {m['nam_hoc']}" if m.get("nam_hoc") else ""
    if m.get("ky_tu") or m.get("ky_den"):
        return f"{nh}, từ {vn(tu)} đến {vn(den)}".strip(", ")
    return nh or "chưa chọn kỳ"


def ban_do_su_kien(nam_hoc: str) -> list[str]:
    with csdl.ket_noi() as c:
        return [f"{r[0]} | {r[1]}" for r in c.execute(
            "SELECT chu_de, ten, COUNT(*) FROM su_kien WHERE trang_thai != 'bo' AND (nam_hoc = ? OR ? = '') "
            "GROUP BY chu_de, ten ORDER BY chu_de, ten LIMIT 200", (nam_hoc, nam_hoc))]


def ban_do_kho(nam_hoc: str) -> list[str]:
    """Hồ sơ Excel có ô số trong kho: tên + vài tiêu đề hàng/cột (để AI biết bảng nào có gì)."""
    ra = []
    with csdl.ket_noi() as c:
        for h in c.execute("SELECT h.id, h.ten_hien_thi, h.ten_goc, h.nam_hoc FROM ho_so h WHERE h.trang_thai='xong' AND h.an=0 "
                           "AND EXISTS (SELECT 1 FROM o_bang o WHERE o.ho_so_id=h.id) AND (h.nam_hoc = ? OR ? = '') "
                           "ORDER BY h.ngay DESC, h.id DESC LIMIT 40", (nam_hoc, nam_hoc)).fetchall():
            hang = [r[0] for r in c.execute("SELECT DISTINCT tieu_de_hang FROM o_bang WHERE ho_so_id=? AND tieu_de_hang != '' "
                                            "LIMIT 8", (h["id"],))]
            cot = [r[0] for r in c.execute("SELECT DISTINCT tieu_de_cot FROM o_bang WHERE ho_so_id=? AND tieu_de_cot != '' "
                                           "LIMIT 10", (h["id"],))]
            ra.append(f"«{h['ten_hien_thi'] or h['ten_goc']}» (năm học {h['nam_hoc'] or '?'}) – hàng: {', '.join(hang)}"
                      f"; cột: {', '.join(cot)}")
    return ra


LOI_NHAC = the_thuc.CHO_AI + """

Bạn giúp một trường tiểu học lập CÔNG THỨC điền mẫu báo cáo «{ten}» ({ky}).
Chương trình đã tìm các ô cần điền trong mẫu (danh sách cuối). Với MỖI ô, hãy nói ô đó lấy giá trị Ở ĐÂU.
Bạn KHÔNG được tự viết con số nào: chương trình sẽ chạy công thức của bạn để lấy số thật.

Các nguồn (chọn một cho mỗi ô):
A) "du_lieu": Dữ liệu trường năm học {nam_hoc}. Viết MỘT câu SQLite SELECT trả về ĐÚNG MỘT giá trị (1 hàng, 1 cột).
   Không lọc năm học (chương trình tự lọc). Giải nghĩa của nhà trường:
{ban_do_dl}
   Bảng (cột [các giá trị có thật]):
{luoc_do}
B) "su_kien": một con số AI đã đọc từ hồ sơ trong kho (Sổ sự kiện). Chép đúng "chu_de" và "ten" trong danh sách:
{su_kien}
C) "chi_so": chỉ số chương trình tự đếm trong kỳ báo cáo. "ma" là một trong:
{chi_so}
D) "kho": một ô trong bảng Excel đã nộp vào kho. "ho_so" = một phần tên hồ sơ (chương trình lấy bản mới nhất trong kỳ),
   "hang" = tiêu đề hàng, "cot" = tiêu đề cột, chép đúng như danh sách:
{kho}
E) "co_dinh": chữ cố định, vd tên trường "Trường Tiểu học Đống Đa", "năm học {nam_hoc}". "gia_tri" KHÔNG chứa số liệu.
F) "tay": không có nguồn nào ở trên (vd số khen thưởng, kinh phí khi kho chưa có). Nêu "ly_do" ngắn.
G) "nhan_xet": chỗ cần viết đoạn nhận xét, đánh giá, giải pháp, phương hướng. "y" = nên viết về gì.
H) "bo_qua": không phải chỗ cần điền số liệu/chữ (chữ ký, "nơi nhận", ghi chú, dòng kẻ trang trí).

Văn bản hướng dẫn kèm mẫu (có thể trống):
<<<
{huong_dan}
>>>

Quy tắc:
- "mo_ta": một câu tiếng Việt dễ hiểu cho người duyệt: lấy gì, đếm gì, lọc gì (vd "Đếm học sinh trạng thái Đang học").
- "chac": true khi rất chắc; false khi tên ô mơ hồ (khi đó thêm "hoi": câu hỏi ngắn cho người duyệt, nêu cách bạn đang hiểu).
- Mặc định chỉ tính người còn ở trường (bỏ nghỉ hưu, chuyển đi, thôi học), trừ khi ô hỏi riêng về họ.
- Ô thuộc cột "Ghi chú", "STT", hoặc tiêu đề không phải số liệu: "bo_qua".

Trả về đúng MỘT JSON: {{"o": [{{"id": <số thứ tự ô>, "nguon": "...", "mo_ta": "...", "chac": true, "hoi": "",
  "sql": "...", "chu_de": "...", "ten": "...", "ma": "...", "ho_so": "...", "hang": "...", "cot": "...", "gia_tri": "...",
  "ly_do": "...", "y": "..."}}]}}  (mỗi ô chỉ ghi các trường cần cho nguồn đã chọn)

Các ô cần điền ([mục] nhãn ‖ ngữ cảnh, ▢ là chỗ trống):
{cac_o}"""


def _loi_nhac(m: dict, cac_o: list[dict], goi_y: str = "") -> str:
    nh = m.get("nam_hoc") or ""
    co_dl = nh in dlt.cac_nam_hoc()
    dong = []
    for o in cac_o:
        dong.append(f"{o['thu_tu']}. [{o['muc'] or '-'}] {o['nhan']} ‖ {o['ngu_canh']}"
                    + (f"\n   Người duyệt nói về ô này: «{goi_y}»" if goi_y else ""))
    return LOI_NHAC.format(
        ten=m["ten"], ky=ten_ky(m), nam_hoc=nh or "(chưa chọn)",
        ban_do_dl=ai.cai_dat().get("ban_do") or hoi_sql.BAN_DO_MAC_DINH,
        luoc_do=hoi_sql.luoc_do(nh) if co_dl else "   (Chưa nạp Dữ liệu trường năm học này: KHÔNG dùng nguồn A.)",
        su_kien="\n".join(f"   - {x}" for x in ban_do_su_kien(nh)) or "   (Sổ sự kiện chưa có con số nào: KHÔNG dùng nguồn B.)",
        chi_so="\n".join(f"   - {k}: {v}" for k, v in CHI_SO.items()),
        kho="\n".join(f"   - {x}" for x in ban_do_kho(nh)) or "   (Kho chưa có bảng Excel nào: KHÔNG dùng nguồn D.)",
        huong_dan=(m.get("huong_dan_chu") or "")[:HD_GUI_AI], cac_o="\n".join(dong))


# ---------- 3. Chạy thử công thức (chương trình lấy số, không AI) ----------

class LoiThu(Exception):
    pass


def _so_chu(v) -> str:
    """Số từ SQL → chữ kiểu Việt Nam, KHÔNG làm tròn (12.5 → "12,5"; 849 → "849")."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(int(v))
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v).replace(".", ",")
    return str(v)


def chi_so(ma: str, m: dict) -> str:
    tu, den = khoang_ky(m)
    loai = ghep_anh.LOAI_KE_HOACH
    with csdl.ket_noi() as c:
        if ma in ("so_ke_hoach", "so_ke_hoach_co_anh"):
            sql = (f"SELECT COUNT(*) FROM ho_so h WHERE h.trang_thai='xong' AND h.an=0 AND h.loai IN ({','.join('?' * len(loai))}) "
                   "AND h.ngay BETWEEN ? AND ?")
            if ma == "so_ke_hoach_co_anh":
                sql += " AND EXISTS (SELECT 1 FROM ghep_anh g WHERE g.ho_so_id=h.id AND g.trang_thai IN ('tu_dong','xac_nhan'))"
            return str(c.execute(sql, (*loai, tu, den)).fetchone()[0])
        if ma in ("so_tin_anh", "so_anh"):
            cot = "COUNT(*)" if ma == "so_tin_anh" else "COALESCE(SUM(so_anh),0)"
            return str(c.execute(f"SELECT {cot} FROM tin_web WHERE so_anh > 0 AND co_tep = 0 "
                                 "AND substr(ngay_dang,1,10) BETWEEN ? AND ?", (tu, den)).fetchone()[0])
        if ma == "so_ho_so":
            return str(c.execute("SELECT COUNT(*) FROM ho_so WHERE trang_thai='xong' AND an=0 AND nam_hoc = ?",
                                 (m.get("nam_hoc") or "",)).fetchone()[0])
    raise LoiThu(f"không có chỉ số “{ma}”")


def _khop(a: str, b: str) -> bool:
    a, b = re.sub(r"\s+", " ", bo_dau(a or "").lower()).strip(), re.sub(r"\s+", " ", bo_dau(b or "").lower()).strip()
    return bool(a) and (a == b or a in b)


def lay_tu_kho(cach: dict, m: dict) -> tuple[str, str]:
    """(giá trị nguyên văn, ghi chú). Lấy hồ sơ mới nhất trong kỳ có tên khớp, rồi ô có tiêu đề hàng + cột khớp."""
    tu, den = khoang_ky(m)
    with csdl.ket_noi() as c:
        ds = [dict(r) for r in c.execute(
            "SELECT id, ten_hien_thi, ten_goc, ngay, nam_hoc FROM ho_so WHERE trang_thai='xong' AND an=0 "
            "AND EXISTS (SELECT 1 FROM o_bang o WHERE o.ho_so_id=ho_so.id) ORDER BY ngay DESC, id DESC")]
        ds = [h for h in ds if _khop(cach.get("ho_so", ""), f"{h['ten_hien_thi'] or ''} {h['ten_goc']}")]
        trong_ky = [h for h in ds if (h["ngay"] and tu <= h["ngay"] <= den) or (not h["ngay"] and h["nam_hoc"] == m.get("nam_hoc"))]
        ds = trong_ky or [h for h in ds if h["nam_hoc"] == m.get("nam_hoc")]
        if not ds:
            raise LoiThu("kho chưa có hồ sơ này trong kỳ")
        h = ds[0]
        o = [r["gia_tri"] for r in c.execute("SELECT tieu_de_hang, tieu_de_cot, gia_tri FROM o_bang WHERE ho_so_id=?", (h["id"],))
             if _khop(cach.get("hang", ""), r["tieu_de_hang"]) and _khop(cach.get("cot", ""), r["tieu_de_cot"])]
    if not o:
        raise LoiThu(f"không thấy ô “{cach.get('hang')} / {cach.get('cot')}” trong {h['ten_hien_thi'] or h['ten_goc']}")
    if len(set(o)) > 1:
        raise LoiThu(f"có {len(o)} ô khớp với giá trị khác nhau, cần ghi rõ hàng/cột")
    return o[0], f"từ {h['ten_hien_thi'] or h['ten_goc']}"


def lay_su_kien(cach: dict, m: dict) -> tuple[str, str]:
    khoa = doc_hieu._khoa(cach.get("chu_de"), cach.get("ten"), m.get("nam_hoc"))
    with csdl.ket_noi() as c:
        ds = c.execute("SELECT s.gia_tri, s.gia_tri_sua, s.trang_thai, h.ten_hien_thi FROM su_kien s JOIN ho_so h ON h.id=s.ho_so_id "
                       "WHERE s.khoa=? AND s.trang_thai != 'bo'", (khoa,)).fetchall()
    if not ds:
        raise LoiThu("Con số AI ghi nhớ chưa có số này cho năm học của kỳ")
    xn = [r for r in ds if r["trang_thai"] == "xac_nhan"]
    gt = {(r["gia_tri_sua"] or r["gia_tri"]) for r in (xn or ds)}
    if len(gt) > 1:
        raise LoiThu("hai hồ sơ ghi hai số khác nhau (" + "; ".join(sorted(gt)) + "): xác nhận ở Hoạt động và ảnh, thẻ Con số AI ghi nhớ")
    return gt.pop(), f"từ {ds[0]['ten_hien_thi'] or 'hồ sơ'}"


def chay_thu(nguon: str, cach: dict, m: dict) -> tuple[str, str]:
    """(giá trị, ghi chú). Lỗi → LoiThu (lời dễ hiểu)."""
    if nguon == "du_lieu":
        nh = m.get("nam_hoc") or ""
        if nh not in dlt.cac_nam_hoc():
            raise LoiThu(f"chưa nạp Dữ liệu trường năm học {nh or '(chưa chọn)'}")
        try:
            sql = hoi_sql.kiem_sql(cach.get("sql", ""), nh)
            cot, hang = hoi_sql.chay_sql(sql, 3)
        except (ValueError, sqlite3.Error) as e:
            raise LoiThu(f"câu SQL không chạy được ({e})") from None
        if len(hang) != 1 or len(cot) != 1:
            raise LoiThu(f"SQL trả {len(hang)} hàng × {len(cot)} cột, cần đúng 1 giá trị")
        return _so_chu(hang[0][0]), f"Dữ liệu trường năm học {nh}"
    if nguon == "su_kien":
        return lay_su_kien(cach, m)
    if nguon == "chi_so":
        return chi_so(cach.get("ma", ""), m), ten_ky(m)
    if nguon == "kho":
        return lay_tu_kho(cach, m)
    if nguon == "co_dinh":
        return str(cach.get("gia_tri", "")), ""
    if nguon == "tay":
        return str(cach.get("gia_tri", "")), ""
    return "", ""


def _co_dinh_hop_le(gia_tri: str, m: dict) -> bool:
    """Chữ cố định không được mang số liệu AI tự nghĩ ra: mọi cụm số phải có trong tên báo cáo / kỳ."""
    nen = f"{m.get('ten', '')} {m.get('nam_hoc', '')} {ten_ky(m)} {m.get('nop_cho', '')}"
    return all(s in nen for s in re.findall(r"\d+", gia_tri or ""))


def _ap_cong_thuc(o_id: int, thu_tu: int, j: dict, m: dict, c) -> None:
    nguon = j.get("nguon") if j.get("nguon") in NGUON else "tay"
    cach = {k: str(j[k])[:2000] for k in ("sql", "chu_de", "ten", "ma", "ho_so", "hang", "cot", "gia_tri", "ly_do", "y")
            if j.get(k) not in (None, "")}
    mo_ta = str(j.get("mo_ta") or "")[:300]
    hoi = str(j.get("hoi") or "")[:300] if not j.get("chac", True) else ""
    do_chac = "chac" if j.get("chac", True) else "can_xem"
    gia_tri = loi = ""
    if nguon == "co_dinh" and not _co_dinh_hop_le(cach.get("gia_tri", ""), m):
        do_chac, loi = "can_xem", "chữ cố định có con số không thấy trong tên/kỳ báo cáo"
    if nguon == "tay":
        do_chac, mo_ta = "tay", mo_ta or cach.get("ly_do", "")
        cach.pop("gia_tri", None)
    elif nguon in ("nhan_xet", "bo_qua"):
        pass
    else:
        try:
            gia_tri, ghi = chay_thu(nguon, cach, m)
            if nguon in ("du_lieu", "su_kien", "kho") and gia_tri == "":
                raise LoiThu("kết quả trống")
            cach["ghi"] = ghi
        except LoiThu as e:
            do_chac, loi = "can_xem", str(e)[:300]
    c.execute("UPDATE o_mau SET nguon=?, cach=?, mo_ta=?, hoi=?, do_chac=?, gia_tri_thu=?, loi_thu=?, xac_nhan=0, nguoi=NULL "
              "WHERE id=?", (nguon, json.dumps(cach, ensure_ascii=False), mo_ta, hoi, do_chac, gia_tri, loi, o_id))


def _cong_tien(mau_id: int, tt: dict):
    vao, ra = tt.get("token_vao") or 0, tt.get("token_ra") or 0
    usd = (vao * doc_hieu.GIA_VAO + ra * doc_hieu.GIA_RA) / 1e6 if tt.get("nguon") == "claude" else 0.0
    with csdl.ket_noi() as c:
        c.execute("UPDATE mau_bao_cao SET token_vao=token_vao+?, token_ra=token_ra+?, usd=usd+?, lan_goi=lan_goi+1, mo_hinh=? "
                  "WHERE id=?", (vao, ra, usd, tt.get("mo_hinh"), mau_id))


def lap_cong_thuc(mau_id: int) -> None:
    """Chạy nền: tìm ô, gọi AI theo từng lô, chạy thử. Xong → cho_duyet; lỗi → loi."""
    try:
        m = lay(mau_id)
        _buoc(mau_id, "Chương trình đang tìm ô cần điền trong mẫu…")
        cac_o = tim_o(os.path.join(csdl.THU_MUC_KHO, m["duong_dan"]), m["duoi"])
        if not cac_o:
            raise LoiThu("Không tìm thấy ô nào cần điền. Mẫu Word cần chỗ chấm (……) hoặc ô bảng trống có tiêu đề hàng/cột; "
                         "mẫu Excel cần ô trống có kẻ viền, có tiêu đề hàng bên trái và tiêu đề cột phía trên.")
        with csdl.ket_noi() as c:
            c.execute("DELETE FROM o_mau WHERE mau_id=?", (mau_id,))
            for i, o in enumerate(cac_o, 1):
                c.execute("INSERT INTO o_mau (mau_id, thu_tu, ma, muc, nhan, ngu_canh) VALUES (?,?,?,?,?,?)",
                          (mau_id, i, o["ma"], o["muc"], o["nhan"], o["ngu_canh"]))
            ds = [dict(r) for r in c.execute("SELECT * FROM o_mau WHERE mau_id=? ORDER BY thu_tu", (mau_id,))]
        for k in range(0, len(ds), O_MOT_LAN):
            lo = ds[k:k + O_MOT_LAN]
            _buoc(mau_id, f"AI đang lập công thức ô {k + 1}–{k + len(lo)} / {len(ds)}…")
            van_ban, tt = ai.goi(_loi_nhac(m, lo), toi_da=min(16000, 300 + 160 * len(lo)))
            _cong_tien(mau_id, tt)
            tra = {}
            for x in ai.lay_json(van_ban).get("o", []):
                try:
                    tra[int(x.get("id"))] = x
                except (TypeError, ValueError):
                    continue
            with csdl.ket_noi() as c:
                for o in lo:
                    j = tra.get(o["thu_tu"]) or {"nguon": "tay", "mo_ta": "AI không trả lời ô này", "ly_do": "AI bỏ sót"}
                    _ap_cong_thuc(o["id"], o["thu_tu"], j, m, c)
        with csdl.ket_noi() as c:
            c.execute("UPDATE mau_bao_cao SET trang_thai='cho_duyet', buoc=NULL, loi=NULL WHERE id=?", (mau_id,))
    except (LoiThu, ai.LoiAI) as e:
        _loi(mau_id, str(e))
    except Exception as e:  # đọc tệp hỏng...
        traceback.print_exc()
        _loi(mau_id, f"Không đọc được mẫu ({type(e).__name__}). Mẫu Word/Excel có bị khóa mật khẩu hoặc hỏng không?")
    finally:
        DANG_DOC.discard(mau_id)


def _buoc(mau_id, buoc):
    with csdl.ket_noi() as c:
        c.execute("UPDATE mau_bao_cao SET buoc=? WHERE id=?", (buoc, mau_id))


def _loi(mau_id, loi):
    with csdl.ket_noi() as c:
        c.execute("UPDATE mau_bao_cao SET trang_thai='loi', buoc=NULL, loi=? WHERE id=?", (loi[:500], mau_id))


def bat_dau_doc(mau_id: int, chay_nen: bool = True) -> None:
    with _KHOA:
        if mau_id in DANG_DOC:
            return
        DANG_DOC.add(mau_id)
    with csdl.ket_noi() as c:
        c.execute("UPDATE mau_bao_cao SET trang_thai='dang_doc', buoc='Đang chờ…', loi=NULL WHERE id=?", (mau_id,))
    if chay_nen:
        threading.Thread(target=lap_cong_thuc, args=(mau_id,), daemon=True).start()
    else:
        lap_cong_thuc(mau_id)


# ---------- 4. Lưu mẫu, xem, duyệt ----------

def tao(ten: str, ten_tep: str, du_lieu: bytes, nguoi: str, nam_hoc: str = "", ky_tu: str = "", ky_den: str = "",
        nop_cho: str = "", han_nop: str = "", ten_hd: str = "", huong_dan_chu: str = "") -> int:
    duoi = os.path.splitext(ten_tep.lower())[1]
    if duoi not in DUOI_MAU:
        raise ValueError("Mẫu cần là tệp Word (.docx) hoặc Excel (.xlsx). Tệp .doc/.xls cũ: mở bằng Word/Excel, "
                         "Lưu thành .docx/.xlsx. PDF: chuyển sang Word trước.")
    if not du_lieu:
        raise ValueError("Tệp mẫu trống.")
    for v in (ky_tu, ky_den, han_nop):
        if v and not re.fullmatch(r"20\d\d-\d\d-\d\d", v):
            raise ValueError("Ngày không hợp lệ.")
    if nam_hoc and not re.fullmatch(r"20\d\d-20\d\d", nam_hoc):
        raise ValueError("Năm học không hợp lệ.")
    with csdl.ket_noi() as c:
        cur = c.execute("INSERT INTO mau_bao_cao (ten, ten_tep, duoi, duong_dan, ten_huong_dan, huong_dan_chu, nam_hoc, ky_tu, "
                        "ky_den, nop_cho, han_nop, trang_thai, nguoi, tao_luc) VALUES (?,?,?,?,?,?,?,?,?,?,?,'dang_doc',?,?)",
                        ((ten or os.path.splitext(ten_tep)[0])[:200], ten_tep[:200], duoi, "", ten_hd[:200] or None,
                         (huong_dan_chu or "")[:HD_TOI_DA] or None, nam_hoc, ky_tu, ky_den, nop_cho[:200], han_nop,
                         nguoi, time.time()))
        mau_id = cur.lastrowid
        tuong_doi = os.path.join("mau-bao-cao", str(mau_id), "mau" + duoi)
        os.makedirs(os.path.join(csdl.THU_MUC_KHO, os.path.dirname(tuong_doi)), exist_ok=True)
        with open(os.path.join(csdl.THU_MUC_KHO, tuong_doi), "wb") as f:
            f.write(du_lieu)
        c.execute("UPDATE mau_bao_cao SET duong_dan=? WHERE id=?", (tuong_doi, mau_id))
    return mau_id


def lay(mau_id: int) -> dict | None:
    with csdl.ket_noi() as c:
        r = c.execute("SELECT * FROM mau_bao_cao WHERE id=?", (mau_id,)).fetchone()
    return dict(r) if r else None


def danh_sach() -> list[dict]:
    with csdl.ket_noi() as c:
        ds = [dict(r) for r in c.execute("SELECT * FROM mau_bao_cao ORDER BY COALESCE(duyet_luc, tao_luc) DESC, id DESC")]
        dem = {r[0]: dict(r) for r in c.execute(
            "SELECT mau_id, COUNT(*) AS tong, SUM(nguon NOT IN ('bo_qua')) AS can_dien, "
            "SUM(do_chac='can_xem' AND xac_nhan=0 AND nguon NOT IN ('bo_qua','nhan_xet')) AS can_xem, "
            "SUM(nguon='tay') AS tay, SUM(nguon='nhan_xet') AS nhan_xet FROM o_mau GROUP BY mau_id")}
    for m in ds:
        m.update({k: v or 0 for k, v in (dem.get(m["id"]) or {"tong": 0, "can_dien": 0, "can_xem": 0, "tay": 0,
                                                             "nhan_xet": 0}).items() if k != "mau_id"})
    return ds


def cac_o(mau_id: int, loc: str = "") -> list[dict]:
    with csdl.ket_noi() as c:
        ds = [dict(r) for r in c.execute("SELECT * FROM o_mau WHERE mau_id=? ORDER BY thu_tu", (mau_id,))]
    for o in ds:
        o["cach"] = json.loads(o["cach"] or "{}")
        o["can_xem"] = o["do_chac"] == "can_xem" and not o["xac_nhan"] and o["nguon"] not in ("bo_qua", "nhan_xet")
    if loc == "can_xem":
        ds.sort(key=lambda o: (not o["can_xem"], o["thu_tu"]))
    elif loc == "an_bo_qua":
        ds = [o for o in ds if o["nguon"] != "bo_qua"]
    return ds


def tong_ket(ds: list[dict]) -> dict:
    tk = {"chac": 0, "can_xem": 0, "tay": 0, "nhan_xet": 0, "bo_qua": 0, "tong": len(ds)}
    for o in ds:
        if o["nguon"] == "bo_qua":
            tk["bo_qua"] += 1
        elif o["nguon"] == "nhan_xet":
            tk["nhan_xet"] += 1
        elif o["nguon"] == "tay":
            tk["tay"] += 1
        elif o["can_xem"]:
            tk["can_xem"] += 1
        else:
            tk["chac"] += 1
    return tk


def _o(mau_id: int, o_id: int, c) -> dict:
    r = c.execute("SELECT * FROM o_mau WHERE id=? AND mau_id=?", (o_id, mau_id)).fetchone()
    if not r:
        raise ValueError("Không thấy ô này.")
    return dict(r)


def quyet_o(mau_id: int, o_id: int, chon: str, nguoi: str, gia_tri: str = "") -> str:
    """chon: dung (đồng ý cách AI hiểu) | tay (chuyển sang nhập tay) | bo_qua | nhan_xet."""
    m = lay(mau_id)
    if not m:
        raise ValueError("Không thấy mẫu.")
    with csdl.ket_noi() as c:
        o = _o(mau_id, o_id, c)
        if chon == "dung":
            if o["loi_thu"] and o["nguon"] not in ("tay", "bo_qua", "nhan_xet"):
                raise ValueError("Ô này chạy thử bị lỗi, chưa đồng ý được: sửa cách lấy số hoặc chuyển sang nhập tay.")
            c.execute("UPDATE o_mau SET xac_nhan=1, do_chac=CASE WHEN nguon='tay' THEN 'tay' ELSE 'chac' END, hoi=NULL, nguoi=? "
                      "WHERE id=?", (nguoi, o_id))
            bao = f"Đã đồng ý ô {o['thu_tu']}."
        elif chon in ("tay", "bo_qua", "nhan_xet"):
            cach = {"gia_tri": gia_tri.strip()[:200]} if chon == "tay" and gia_tri.strip() else {}
            mo_ta = {"tay": "Người duyệt chọn nhập tay", "bo_qua": "Người duyệt chọn bỏ qua (không điền)",
                     "nhan_xet": "Đoạn nhận xét AI viết ở bước điền mẫu"}[chon]
            c.execute("UPDATE o_mau SET nguon=?, cach=?, mo_ta=?, hoi=NULL, do_chac=?, gia_tri_thu=?, loi_thu=NULL, xac_nhan=1, "
                      "nguoi=? WHERE id=?", (chon, json.dumps(cach, ensure_ascii=False), mo_ta,
                                             "tay" if chon == "tay" else "chac", cach.get("gia_tri", ""), nguoi, o_id))
            bao = f"Ô {o['thu_tu']}: {NGUON[chon].lower()}."
        else:
            raise ValueError("Lựa chọn không hợp lệ.")
        if m["trang_thai"] == "da_duyet":
            c.execute("UPDATE mau_bao_cao SET trang_thai='cho_duyet' WHERE id=?", (mau_id,))
            bao += " Công thức đã sửa nên cần duyệt lại."
    return bao


def hoi_lai_o(mau_id: int, o_id: int, goi_y: str, nguoi: str) -> str:
    """Người duyệt nói lại ý (vd "chỉ tính học sinh khối 5") → AI lập lại công thức cho ô này, chương trình chạy thử."""
    goi_y = goi_y.strip()[:300]
    if not goi_y:
        raise ValueError("Gõ ý của thầy cô cho ô này (vd “chỉ tính học sinh nữ khối 5”).")
    m = lay(mau_id)
    with csdl.ket_noi() as c:
        o = _o(mau_id, o_id, c)
    try:
        van_ban, tt = ai.goi(_loi_nhac(m, [o], goi_y), toi_da=800)
        _cong_tien(mau_id, tt)
        j = next((x for x in ai.lay_json(van_ban).get("o", []) if str(x.get("id")) == str(o["thu_tu"])), None)
    except ai.LoiAI as e:
        raise ValueError(f"AI đang bận, thử lại sau ({e}).") from None
    if not j:
        raise ValueError("AI không trả lời ô này, thử nói rõ hơn.")
    j["chac"] = True
    with csdl.ket_noi() as c:
        _ap_cong_thuc(o_id, o["thu_tu"], j, m, c)
        c.execute("UPDATE o_mau SET nguoi=? WHERE id=?", (nguoi, o_id))
        moi = _o(mau_id, o_id, c)
        if m["trang_thai"] == "da_duyet":
            c.execute("UPDATE mau_bao_cao SET trang_thai='cho_duyet' WHERE id=?", (mau_id,))
    return (f"AI đã lập lại ô {o['thu_tu']}: " + (f"số thử {moi['gia_tri_thu']}." if moi["gia_tri_thu"] else
                                                (moi["loi_thu"] or moi["mo_ta"] or "")))


def thu_lai(mau_id: int) -> str:
    """Chạy thử lại mọi công thức (vd sau khi nạp Dữ liệu trường, đổi kỳ). Không gọi AI."""
    m = lay(mau_id)
    n = loi = 0
    with csdl.ket_noi() as c:
        for o in c.execute("SELECT * FROM o_mau WHERE mau_id=? AND nguon IN ('du_lieu','su_kien','chi_so','kho','co_dinh')",
                           (mau_id,)).fetchall():
            cach = json.loads(o["cach"] or "{}")
            try:
                gt, ghi = chay_thu(o["nguon"], cach, m)
                cach["ghi"] = ghi
                c.execute("UPDATE o_mau SET gia_tri_thu=?, loi_thu=NULL, cach=?, "
                          "do_chac=CASE WHEN do_chac='can_xem' AND (hoi IS NULL OR hoi='') THEN 'chac' ELSE do_chac END WHERE id=?",
                          (gt, json.dumps(cach, ensure_ascii=False), o["id"]))
            except LoiThu as e:
                loi += 1
                c.execute("UPDATE o_mau SET gia_tri_thu='', loi_thu=?, do_chac='can_xem', xac_nhan=0 WHERE id=?",
                          (str(e)[:300], o["id"]))
            n += 1
    return f"Đã chạy thử lại {n} công thức" + (f", {loi} ô lỗi." if loi else ", không ô nào lỗi.")


def doi_ky(mau_id: int, nam_hoc: str, ky_tu: str, ky_den: str) -> str:
    for v in (ky_tu, ky_den):
        if v and not re.fullmatch(r"20\d\d-\d\d-\d\d", v):
            raise ValueError("Ngày không hợp lệ.")
    if nam_hoc and not re.fullmatch(r"20\d\d-20\d\d", nam_hoc):
        raise ValueError("Năm học không hợp lệ.")
    with csdl.ket_noi() as c:
        c.execute("UPDATE mau_bao_cao SET nam_hoc=?, ky_tu=?, ky_den=? WHERE id=?", (nam_hoc, ky_tu, ky_den, mau_id))
    return thu_lai(mau_id)


def duyet(mau_id: int, nguoi: str) -> str:
    ds = cac_o(mau_id)
    con = [o for o in ds if o["can_xem"]]
    if con:
        raise ValueError(f"Còn {len(con)} ô cần xem (tô cam). Bấm Đúng, sửa, hoặc chuyển sang nhập tay rồi duyệt.")
    with csdl.ket_noi() as c:
        c.execute("UPDATE mau_bao_cao SET trang_thai='da_duyet', duyet_luc=?, duyet_boi=? WHERE id=?", (time.time(), nguoi, mau_id))
    return "Đã duyệt và lưu công thức. Kỳ sau dùng lại, không cần AI đọc mẫu nữa."


def xoa(mau_id: int) -> None:
    m = lay(mau_id)
    if not m:
        return
    from . import dien_mau
    dien_mau.xoa_cua_mau(mau_id)
    with csdl.ket_noi() as c:
        c.execute("DELETE FROM o_mau WHERE mau_id=?", (mau_id,))
        c.execute("DELETE FROM mau_bao_cao WHERE id=?", (mau_id,))
    shutil.rmtree(os.path.join(thu_muc_mau(), str(mau_id)), ignore_errors=True)


def tong_quan() -> dict:
    ds = danh_sach()
    return {"tong": len(ds), "da_duyet": sum(m["trang_thai"] == "da_duyet" for m in ds),
            "cho_duyet": sum(m["trang_thai"] == "cho_duyet" for m in ds),
            "dang_doc": sum(m["trang_thai"] == "dang_doc" for m in ds),
            "usd": sum(m["usd"] or 0 for m in ds)}


def uoc_tinh(so_o: int) -> float:
    """USD ước tính để AI lập công thức cho một mẫu có so_o ô (Haiku): ~9.000 token vào + ~110 token ra mỗi ô mỗi lô."""
    lo = max(1, -(-so_o // O_MOT_LAN))
    return (lo * 9000 * doc_hieu.GIA_VAO + so_o * 110 * doc_hieu.GIA_RA) / 1e6


def hom_nay() -> str:
    return date.today().isoformat()
