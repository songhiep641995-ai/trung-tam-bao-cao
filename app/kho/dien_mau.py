"""GĐ14 – Làm báo cáo một kỳ từ mẫu đã duyệt công thức: điền số, AI viết nhận xét, người duyệt, lưu vào kho.

  1. Thầy cô chọn kỳ (năm học, từ ngày, đến ngày) → CHƯƠNG TRÌNH chạy lại công thức đã duyệt cho kỳ đó, lấy số
     (không gọi AI, 0 đồng). Ô nhập tay để trống chờ người nhập.
  2. AI (một lần gọi) viết các đoạn nhận xét từ chính những số đã điền + tên các kế hoạch trong kỳ.
     Chương trình soát: mọi con số trong đoạn AI viết phải có trong bảng số đã điền (hoặc trong tên/kỳ báo cáo);
     số lạ → cảnh báo "cần xem".
  3. Trang bản nháp: xem trước báo cáo, số tô vàng, bấm số xem lấy từ đâu, sửa tay; sửa đoạn nhận xét trực tiếp.
  4. Duyệt & lưu: chương trình điền vào tệp Word/Excel gốc (giữ định dạng mẫu), lưu vào kho Hồ sơ (phạm vi riêng:
     người làm và BGH), kho tự nạp như hồ sơ thường.

Bảng (kho.db): bao_cao_ky (mỗi lần làm một dòng), gia_tri_bc (giá trị từng ô của lần đó).
"""
import html
import io
import json
import os
import re
import threading
import time
import traceback

from . import ai, csdl, doc_hieu, ghep_anh, nhan_tep
from . import bao_cao_mau as bcm

SCHEMA = """
CREATE TABLE IF NOT EXISTS bao_cao_ky (
    id INTEGER PRIMARY KEY,
    mau_id INTEGER NOT NULL,
    nam_hoc TEXT, ky_tu TEXT, ky_den TEXT,
    trang_thai TEXT NOT NULL,          -- dang_viet | nhap | da_luu | loi
    buoc TEXT, loi TEXT,
    ho_so_id INTEGER,                  -- hồ sơ trong kho sau khi lưu
    token_vao INTEGER DEFAULT 0, token_ra INTEGER DEFAULT 0, usd REAL DEFAULT 0, lan_goi INTEGER DEFAULT 0, mo_hinh TEXT,
    nguoi TEXT, tao_luc REAL, duyet_luc REAL, duyet_boi TEXT
);
CREATE TABLE IF NOT EXISTS gia_tri_bc (
    id INTEGER PRIMARY KEY,
    bc_id INTEGER NOT NULL,
    o_id INTEGER NOT NULL,
    gia_tri TEXT,
    ghi TEXT,                          -- lấy từ đâu (chương trình ghi)
    loi TEXT,                          -- lấy không được
    canh_bao TEXT,                     -- đoạn nhận xét có số lạ...
    sua_tay INTEGER NOT NULL DEFAULT 0, nguoi TEXT,
    UNIQUE (bc_id, o_id)
);
CREATE INDEX IF NOT EXISTS gia_tri_bc_bc ON gia_tri_bc(bc_id);
"""
LAY_SO = ("du_lieu", "su_kien", "chi_so", "kho", "co_dinh")
_KHOA = threading.Lock()
DANG_VIET: set[int] = set()


def khoi_tao():
    with csdl.ket_noi() as c:
        c.executescript(SCHEMA)
        c.execute("UPDATE bao_cao_ky SET trang_thai='nhap', buoc=NULL, "
                  "loi='Máy chủ khởi động lại khi AI đang viết nhận xét. Bấm “AI viết lại nhận xét”.' "
                  "WHERE trang_thai='dang_viet'")


# ---------- đọc, liệt kê ----------

def lay(bc_id: int) -> dict | None:
    with csdl.ket_noi() as c:
        r = c.execute("SELECT * FROM bao_cao_ky WHERE id=?", (bc_id,)).fetchone()
    return dict(r) if r else None


def ky_cua(bc: dict, m: dict) -> dict:
    """Mẫu + kỳ của lần làm này (để chạy công thức theo đúng kỳ)."""
    return {**m, "nam_hoc": bc["nam_hoc"], "ky_tu": bc["ky_tu"], "ky_den": bc["ky_den"]}


def ten_bao_cao(bc: dict, m: dict) -> str:
    return f"{m['ten']} – {bcm.ten_ky(ky_cua(bc, m))}"


def cac_ky(mau_id: int) -> list[dict]:
    with csdl.ket_noi() as c:
        return [dict(r) for r in c.execute("SELECT * FROM bao_cao_ky WHERE mau_id=? ORDER BY tao_luc DESC, id DESC", (mau_id,))]


def dem_ky() -> dict:
    """mau_id → (số lần làm, số đã lưu)."""
    with csdl.ket_noi() as c:
        return {r[0]: (r[1], r[2] or 0) for r in c.execute(
            "SELECT mau_id, COUNT(*), SUM(trang_thai='da_luu') FROM bao_cao_ky GROUP BY mau_id")}


def cac_o(bc_id: int) -> list[dict]:
    """Ô của mẫu (trừ chỗ bỏ qua) kèm giá trị của lần làm này."""
    bc = lay(bc_id)
    o_ds = [o for o in bcm.cac_o(bc["mau_id"]) if o["nguon"] != "bo_qua"]
    with csdl.ket_noi() as c:
        gt = {r["o_id"]: dict(r) for r in c.execute("SELECT * FROM gia_tri_bc WHERE bc_id=?", (bc_id,))}
    for o in o_ds:
        g = gt.get(o["id"]) or {}
        o.update(gia_tri=g.get("gia_tri") or "", ghi=g.get("ghi") or "", loi=g.get("loi") or "",
                 canh_bao=g.get("canh_bao") or "", sua_tay=g.get("sua_tay") or 0, nguoi_sua=g.get("nguoi"))
    return o_ds


def kiem_tra(ds: list[dict]) -> dict:
    so = [o for o in ds if o["nguon"] != "nhan_xet"]
    nx = [o for o in ds if o["nguon"] == "nhan_xet"]
    return {"so": len(so), "co_so": sum(bool(o["gia_tri"]) for o in so),
            "trong": [o for o in so if not o["gia_tri"]],
            "loi": [o for o in so if o["loi"] and not o["sua_tay"]],
            "tay": sum(o["nguon"] == "tay" for o in so),
            "nx": len(nx), "nx_co": sum(bool(o["gia_tri"]) for o in nx),
            "nx_canh_bao": [o for o in nx if o["canh_bao"] and not o["sua_tay"]]}


# ---------- 1. Chương trình lấy số cho kỳ ----------

def _ghi(c, bc_id, o_id, **truong):
    c.execute("INSERT INTO gia_tri_bc (bc_id, o_id) VALUES (?,?) ON CONFLICT(bc_id, o_id) DO NOTHING", (bc_id, o_id))
    c.execute(f"UPDATE gia_tri_bc SET {', '.join(k + '=?' for k in truong)} WHERE bc_id=? AND o_id=?",
              (*truong.values(), bc_id, o_id))


def lay_so(bc_id: int, giu_sua_tay: bool = True) -> str:
    """Chạy lại mọi công thức cho kỳ của lần làm này. Không gọi AI."""
    bc = lay(bc_id)
    m = ky_cua(bc, bcm.lay(bc["mau_id"]))
    n = loi = 0
    with csdl.ket_noi() as c:
        tay = {r[0] for r in c.execute("SELECT o_id FROM gia_tri_bc WHERE bc_id=? AND sua_tay=1", (bc_id,))} if giu_sua_tay else set()
        for o in bcm.cac_o(bc["mau_id"]):
            if o["nguon"] in ("bo_qua", "nhan_xet") or o["id"] in tay:
                continue
            if o["nguon"] == "tay":
                _ghi(c, bc_id, o["id"], gia_tri="", ghi="Nhập tay", loi=None, sua_tay=0)
                continue
            try:
                gt, ghi = bcm.chay_thu(o["nguon"], o["cach"], m)
                if gt == "" and o["nguon"] != "co_dinh":
                    raise bcm.LoiThu("kết quả trống")
                _ghi(c, bc_id, o["id"], gia_tri=gt, ghi=ghi, loi=None, sua_tay=0)
            except bcm.LoiThu as e:
                loi += 1
                _ghi(c, bc_id, o["id"], gia_tri="", ghi="", loi=str(e)[:300], sua_tay=0)
            n += 1
    return f"Chương trình đã lấy {n - loi}/{n} số" + (f", {loi} ô lấy không được (tô đỏ)." if loi else ".")


def tao_ky(mau_id: int, nam_hoc: str, ky_tu: str, ky_den: str, nguoi: str, chay_nen: bool = True) -> int:
    m = bcm.lay(mau_id)
    if not m:
        raise ValueError("Không thấy mẫu.")
    if m["trang_thai"] != "da_duyet":
        raise ValueError("Mẫu chưa duyệt công thức: duyệt công thức trước rồi mới làm báo cáo.")
    for v in (ky_tu, ky_den):
        if v and not re.fullmatch(r"20\d\d-\d\d-\d\d", v):
            raise ValueError("Ngày không hợp lệ.")
    if not re.fullmatch(r"20\d\d-20\d\d", nam_hoc or ""):
        raise ValueError("Chọn năm học.")
    if ky_tu and ky_den and ky_tu > ky_den:
        raise ValueError("Từ ngày phải trước đến ngày.")
    with csdl.ket_noi() as c:
        bc_id = c.execute("INSERT INTO bao_cao_ky (mau_id, nam_hoc, ky_tu, ky_den, trang_thai, nguoi, tao_luc) "
                          "VALUES (?,?,?,?,'nhap',?,?)", (mau_id, nam_hoc, ky_tu, ky_den, nguoi, time.time())).lastrowid
    lay_so(bc_id)
    if any(o["nguon"] == "nhan_xet" for o in bcm.cac_o(mau_id)):
        bat_dau_viet(bc_id, chay_nen)
    return bc_id


# ---------- 2. AI viết nhận xét từ chính các số đã điền ----------

LOI_NHAC = """Bạn viết các đoạn NHẬN XÉT cho báo cáo «{ten}» của Trường Tiểu học Đống Đa, {ky}.

Số liệu chương trình đã điền vào báo cáo ([mục] nhãn: giá trị):
{so_lieu}

Kế hoạch, hoạt động có văn bản trong kho thuộc kỳ này (tên văn bản):
{ke_hoach}

Các đoạn cần viết (id. [mục] ý cần viết ‖ ngữ cảnh trong mẫu, ▢ là chỗ đặt đoạn văn):
{doan}

Quy tắc:
- Chỉ dùng con số có trong danh sách số liệu ở trên, chép NGUYÊN VĂN (không làm tròn, không tự tính tỉ lệ, tổng, hiệu).
- Không bịa hoạt động, sự việc, tên người không có ở trên. Không nêu tên học sinh.
- Văn phong hành chính, ngắn gọn: mỗi đoạn 2–4 câu, không gạch đầu dòng, không tiêu đề.
- Đoạn về hạn chế/giải pháp/phương hướng: viết chung, không nêu số liệu không có.

Trả về đúng MỘT JSON: {{"doan": [{{"id": <id>, "van": "..."}}]}}"""


def _ke_hoach_trong_ky(m: dict) -> list[str]:
    tu, den = bcm.khoang_ky(m)
    loai = ghep_anh.LOAI_KE_HOACH
    with csdl.ket_noi() as c:
        return [r[0] for r in c.execute(
            f"SELECT COALESCE(ten_hien_thi, ten_goc) FROM ho_so WHERE trang_thai='xong' AND an=0 AND loai IN ({','.join('?' * len(loai))}) "
            "AND ngay BETWEEN ? AND ? ORDER BY ngay LIMIT 40", (*loai, tu, den))]


SO = re.compile(r"(?<![\w/])\d+(?:[.,]\d+)*%?")


def so_la(van: str, cho_phep: str) -> list[str]:
    """Các con số trong đoạn AI viết mà không có trong số liệu đã điền / tên, kỳ báo cáo."""
    co = {x.rstrip(".,").rstrip("%") for x in SO.findall(cho_phep)}
    ra = []
    for x in SO.findall(van or ""):
        x = x.rstrip(".,")
        if x.rstrip("%") in co or re.fullmatch(r"[1-5]", x):     # "khối 1..5", "học kì 1"
            continue
        ra.append(x)
    return ra


def _cong_tien(bc_id: int, tt: dict):
    vao, ra = tt.get("token_vao") or 0, tt.get("token_ra") or 0
    usd = (vao * doc_hieu.GIA_VAO + ra * doc_hieu.GIA_RA) / 1e6 if tt.get("nguon") == "claude" else 0.0
    with csdl.ket_noi() as c:
        c.execute("UPDATE bao_cao_ky SET token_vao=token_vao+?, token_ra=token_ra+?, usd=usd+?, lan_goi=lan_goi+1, mo_hinh=? "
                  "WHERE id=?", (vao, ra, usd, tt.get("mo_hinh"), bc_id))


def viet_nhan_xet(bc_id: int) -> None:
    try:
        bc = lay(bc_id)
        m = ky_cua(bc, bcm.lay(bc["mau_id"]))
        ds = cac_o(bc_id)
        doan = [o for o in ds if o["nguon"] == "nhan_xet" and not o["sua_tay"]]
        if not doan:
            return
        so_lieu = [f"- [{o['muc'] or '-'}] {o['nhan'].rstrip(' :')}: {o['gia_tri']}" for o in ds if o["nguon"] != "nhan_xet" and o["gia_tri"]]
        kh = _ke_hoach_trong_ky(m)
        loi_nhac = LOI_NHAC.format(
            ten=m["ten"], ky=bcm.ten_ky(m), so_lieu="\n".join(so_lieu) or "(chưa có số nào)",
            ke_hoach="\n".join(f"- {x}" for x in kh) or "(chưa có)",
            doan="\n".join(f"{o['thu_tu']}. [{o['muc'] or '-'}] {o['cach'].get('y') or o['nhan']} ‖ {o['ngu_canh']}" for o in doan))
        with csdl.ket_noi() as c:
            c.execute("UPDATE bao_cao_ky SET buoc=? WHERE id=?", (f"AI đang viết {len(doan)} đoạn nhận xét…", bc_id))
        van_ban, tt = ai.goi(loi_nhac, toi_da=min(8000, 400 + 450 * len(doan)))
        _cong_tien(bc_id, tt)
        tra = {}
        for x in ai.lay_json(van_ban).get("doan", []):
            try:
                tra[int(x.get("id"))] = re.sub(r"\s+", " ", str(x.get("van") or "")).strip()[:3000]
            except (TypeError, ValueError):
                continue
        cho_phep = " ".join(o["gia_tri"] for o in ds if o["nguon"] != "nhan_xet") + f" {m['ten']} {bcm.ten_ky(m)} " + " ".join(kh)
        with csdl.ket_noi() as c:
            for o in doan:
                van = tra.get(o["thu_tu"], "")
                la = so_la(van, cho_phep)
                cb = ("AI chưa viết đoạn này" if not van else
                      f"Có số không thấy trong bảng số liệu: {', '.join(la[:5])}. Thầy cô xem lại." if la else None)
                _ghi(c, bc_id, o["id"], gia_tri=van, ghi=f"AI viết ({tt.get('mo_hinh') or 'AI'})", canh_bao=cb, loi=None)
            c.execute("UPDATE bao_cao_ky SET trang_thai='nhap', buoc=NULL, loi=NULL WHERE id=?", (bc_id,))
    except ai.LoiAI as e:
        _loi(bc_id, f"AI chưa viết được nhận xét ({e}). Bấm “AI viết lại nhận xét” hoặc tự viết.")
    except Exception as e:
        traceback.print_exc()
        _loi(bc_id, f"AI chưa viết được nhận xét ({type(e).__name__}). Bấm “AI viết lại nhận xét” hoặc tự viết.")
    finally:
        DANG_VIET.discard(bc_id)


def _loi(bc_id, loi):
    with csdl.ket_noi() as c:
        c.execute("UPDATE bao_cao_ky SET trang_thai='nhap', buoc=NULL, loi=? WHERE id=?", (loi[:500], bc_id))


def bat_dau_viet(bc_id: int, chay_nen: bool = True) -> None:
    with _KHOA:
        if bc_id in DANG_VIET:
            return
        DANG_VIET.add(bc_id)
    with csdl.ket_noi() as c:
        c.execute("UPDATE bao_cao_ky SET trang_thai='dang_viet', buoc='AI chuẩn bị viết nhận xét…', loi=NULL WHERE id=?", (bc_id,))
    if chay_nen:
        threading.Thread(target=viet_nhan_xet, args=(bc_id,), daemon=True).start()
    else:
        viet_nhan_xet(bc_id)


def viet_lai(bc_id: int, chay_nen: bool = True) -> str:
    """Bỏ các đoạn nhận xét (kể cả đã sửa tay) để AI viết lại theo số mới."""
    bc = lay(bc_id)
    if bc["trang_thai"] == "da_luu":
        raise ValueError("Báo cáo đã lưu vào kho, không sửa được nữa. Làm lần mới cho kỳ này.")
    with csdl.ket_noi() as c:
        c.execute("UPDATE gia_tri_bc SET sua_tay=0 WHERE bc_id=? AND o_id IN (SELECT id FROM o_mau WHERE nguon='nhan_xet')", (bc_id,))
    bat_dau_viet(bc_id, chay_nen)
    return "AI đang viết lại nhận xét."


# ---------- 3. Sửa tay ----------

def sua_o(bc_id: int, o_id: int, gia_tri: str, nguoi: str) -> str:
    bc = lay(bc_id)
    if bc["trang_thai"] == "da_luu":
        raise ValueError("Báo cáo đã lưu vào kho, không sửa được nữa.")
    o = next((x for x in cac_o(bc_id) if x["id"] == o_id), None)
    if not o:
        raise ValueError("Không thấy ô này.")
    gia_tri = re.sub(r"[ \t]+", " ", gia_tri or "").strip()[: 3000 if o["nguon"] == "nhan_xet" else 200]
    with csdl.ket_noi() as c:
        _ghi(c, bc_id, o_id, gia_tri=gia_tri, sua_tay=1, nguoi=nguoi, loi=None, canh_bao=None,
             ghi=(o["ghi"] if o["nguon"] == "nhan_xet" else f"Nhập tay bởi {nguoi}"))
    return f"Đã lưu ô {o['thu_tu']}."


# ---------- 4. Điền vào tệp mẫu ----------

def _thay_doan(para, thay: dict[int, str]) -> None:
    """Thay chỗ chấm thứ k trong đoạn văn bằng thay[k], giữ định dạng chữ (run) đầu tiên của chỗ chấm."""
    runs = list(para.runs)
    if not runs:
        return
    chu = "".join(r.text for r in runs)
    khop = list(bcm.CHO_TRONG.finditer(chu))
    for k in sorted(thay, reverse=True):
        if k >= len(khop):
            continue
        s, e = khop[k].span()
        trai = "" if s == 0 or chu[s - 1].isspace() else " "
        phai = "" if e >= len(chu) or chu[e].isspace() or chu[e] in ".,;:)" else " "
        vao = f"{trai}{thay[k]}{phai}"
        vi_tri = 0
        dau = True
        for r in runs:
            a, b = vi_tri, vi_tri + len(r.text)
            vi_tri = b
            if b <= s or a >= e:
                continue
            t = r.text
            truoc = t[:max(0, s - a)]
            sau = t[max(0, e - a):] if b > e else ""
            r.text = truoc + (vao if dau else "") + sau
            dau = False
        chu = "".join(r.text for r in runs)


def _dat_o(o, gia_tri: str) -> None:
    ps = o.paragraphs
    if not ps:
        return
    if ps[0].runs:
        ps[0].runs[0].text = gia_tri
        for r in ps[0].runs[1:]:
            r.text = ""
    else:
        ps[0].add_run(gia_tri)
    for p in ps[1:]:
        for r in p.runs:
            r.text = ""


def _duyet_word(doc):
    """Đi qua thân văn bản đúng thứ tự như bao_cao_mau.tim_o_word: ('p', p_so, para) và ('t', t_so, ri, ci, ô)."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    p_so = t_so = 0
    for el in doc.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            yield "p", p_so, Paragraph(el, doc)
            p_so += 1
        elif tag == "tbl":
            yield "t", t_so, Table(el, doc)
            t_so += 1


def dien_word(du_lieu: bytes, gt: dict[str, str]) -> bytes:
    from docx import Document
    doc = Document(io.BytesIO(du_lieu))
    for loai, so, x in _duyet_word(doc):
        if loai == "p":
            thay = {int(ma.split("#")[1]): v for ma, v in gt.items() if ma.startswith(f"p{so}#")}
            if thay:
                _thay_doan(x, thay)
            continue
        if not any(ma.startswith(f"t{so}r") for ma in gt):
            continue
        da_gap = set()
        for ri, hang in enumerate(x.rows):
            for ci, o in enumerate(hang.cells):
                if o._tc in da_gap:
                    continue
                da_gap.add(o._tc)
                goc = f"t{so}r{ri}c{ci}"
                if goc in gt:
                    _dat_o(o, gt[goc])
                    continue
                thay = {int(ma.split("#")[1]): v for ma, v in gt.items() if ma.startswith(goc + "#")}
                if thay:
                    dem = 0
                    for p in o.paragraphs:      # chỗ chấm đánh số liên tục qua các đoạn trong ô
                        n = len(bcm.CHO_TRONG.findall(p.text))
                        rieng = {k - dem: v for k, v in thay.items() if dem <= k < dem + n}
                        if rieng:
                            _thay_doan(p, rieng)
                        dem += n
    ra = io.BytesIO()
    doc.save(ra)
    return ra.getvalue()


def _so_excel(v: str):
    """Số nguyên giữ kiểu số để Excel tính được; số thập phân, phần trăm giữ đúng chữ như nguồn (không làm tròn)."""
    return int(v) if re.fullmatch(r"-?\d{1,15}", v or "") else v


def dien_excel(du_lieu: bytes, gt: dict[str, str]) -> bytes:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(du_lieu))
    for ma, v in gt.items():
        ten, o = ma.rsplit("!", 1)
        if ten in wb.sheetnames:
            wb[ten][o].value = _so_excel(v)
    ra = io.BytesIO()
    wb.save(ra)
    return ra.getvalue()


def tao_tep(bc_id: int) -> tuple[str, bytes]:
    bc = lay(bc_id)
    m = bcm.lay(bc["mau_id"])
    gt = {o["ma"]: o["gia_tri"] for o in cac_o(bc_id) if o["gia_tri"]}
    with open(os.path.join(csdl.THU_MUC_KHO, m["duong_dan"]), "rb") as f:
        goc = f.read()
    du_lieu = dien_word(goc, gt) if m["duoi"] == ".docx" else dien_excel(goc, gt)
    ten = re.sub(r'[\\/:*?"<>|]+', "-", ten_bao_cao(bc, m))[:150] + m["duoi"]
    return ten, du_lieu


# ---------- 5. Xem trước (HTML) ----------

def _o_html(o: dict) -> str:
    v = o["gia_tri"]
    if o["nguon"] == "nhan_xet":
        lop = "o-dien nx" + (" cb" if o["canh_bao"] and not o["sua_tay"] else "")
        return (f'<span class="{lop}" data-o="{o["id"]}" tabindex="0">'
                f'<i>✦ {"Thầy cô đã sửa" if o["sua_tay"] else "AI viết – bấm để sửa"}</i>'
                f'{html.escape(v) if v else "(chưa có đoạn nhận xét)"}</span>')
    lop = "o-dien" + (" trong" if not v else "") + (" loi" if o["loi"] and not o["sua_tay"] else "") + \
          (" tay" if o["nguon"] == "tay" or o["sua_tay"] else "")
    lech = not v and not o["sua_tay"] and "khác nhau (" in (o["loi"] or "")
    if lech:
        lop += " lech"
    return (f'<span class="{lop}" data-o="{o["id"]}" tabindex="0">'
            f'{html.escape(v) if v else ("lệch" if lech else "trống")}</span>')


def _doan_html(chu: str, ma_goc: str, theo_ma: dict) -> str:
    ra, cuoi = [], 0
    for k, mk in enumerate(bcm.CHO_TRONG.finditer(chu)):
        o = theo_ma.get(f"{ma_goc}#{k}")
        if not o:
            continue
        ra.append(html.escape(chu[cuoi:mk.start()]))
        ra.append(_o_html(o))
        cuoi = mk.end()
    ra.append(html.escape(chu[cuoi:]))
    return "".join(ra)


def xem_truoc(bc_id: int, ds: list[dict] | None = None) -> str:
    bc = lay(bc_id)
    m = bcm.lay(bc["mau_id"])
    ds = ds if ds is not None else cac_o(bc_id)
    theo_ma = {o["ma"]: o for o in ds}
    with open(os.path.join(csdl.THU_MUC_KHO, m["duong_dan"]), "rb") as f:
        goc = f.read()
    return _xem_word(goc, theo_ma) if m["duoi"] == ".docx" else _xem_excel(goc, theo_ma)


def _xem_word(goc: bytes, theo_ma: dict) -> str:
    from docx import Document
    doc = Document(io.BytesIO(goc))
    ra = []
    for loai, so, x in _duyet_word(doc):
        if loai == "p":
            chu = x.text
            if not chu.strip():
                continue
            kieu = ((x.style.name if x.style is not None else "") or "").lower()
            can = {1: "center", 2: "right", 3: "justify"}.get(x.alignment if x.alignment is not None else -1, "")
            the = "h3" if kieu.startswith(("heading", "title")) else "p"
            dam = bool(x.runs) and all(r.bold for r in x.runs if r.text.strip())
            ra.append(f'<{the} class="{"dam" if dam else ""}" style="{f"text-align:{can}" if can else ""}">'
                      f'{_doan_html(chu, f"p{so}", theo_ma)}</{the}>')
            continue
        ra.append('<table class="bang-bc">')
        da_gap = set()
        for ri, hang in enumerate(x.rows):
            ra.append("<tr>")
            o_ds = hang.cells
            ci = 0
            while ci < len(o_ds):
                o = o_ds[ci]
                rong = 1
                while ci + rong < len(o_ds) and o_ds[ci + rong]._tc is o._tc:
                    rong += 1
                if o._tc in da_gap:          # ô gộp dọc: đã hiện ở hàng trên
                    ra.append(f'<td colspan="{rong}" class="gop"></td>')
                else:
                    da_gap.add(o._tc)
                    goc_ma = f"t{so}r{ri}c{ci}"
                    noi = _o_html(theo_ma[goc_ma]) if goc_ma in theo_ma else \
                        "<br>".join(_doan_html(p.text, goc_ma, theo_ma) for p in o.paragraphs)
                    ra.append(f'<td colspan="{rong}">{noi}</td>' if rong > 1 else f"<td>{noi}</td>")
                ci += rong
            ra.append("</tr>")
        ra.append("</table>")
    return "\n".join(ra)


def _xem_excel(goc: bytes, theo_ma: dict) -> str:
    import openpyxl
    from openpyxl.utils import get_column_letter
    wb = openpyxl.load_workbook(io.BytesIO(goc))
    ra = []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            continue
        max_r, max_c = min(ws.max_row, 200), min(ws.max_column, 26)
        phu, dau = set(), {}
        for vung in ws.merged_cells.ranges:
            dau[(vung.min_row, vung.min_col)] = (vung.max_row - vung.min_row + 1, vung.max_col - vung.min_col + 1)
            for r in range(vung.min_row, vung.max_row + 1):
                for cc in range(vung.min_col, vung.max_col + 1):
                    if (r, cc) != (vung.min_row, vung.min_col):
                        phu.add((r, cc))
        ra.append(f'<h3>{html.escape(ws.title)}</h3><table class="bang-bc">')
        for r in range(1, max_r + 1):
            ra.append("<tr>")
            for cc in range(1, max_c + 1):
                if (r, cc) in phu:
                    continue
                ma = f"{ws.title}!{get_column_letter(cc)}{r}"
                v = ws.cell(r, cc).value
                noi = _o_html(theo_ma[ma]) if ma in theo_ma else html.escape("" if v is None else str(v))
                hr, hc = dau.get((r, cc), (1, 1))
                ra.append(f'<td{f" rowspan={hr}" if hr > 1 else ""}{f" colspan={hc}" if hc > 1 else ""}>{noi}</td>')
            ra.append("</tr>")
        ra.append("</table>")
    return "\n".join(ra)


# ---------- 6. Duyệt & lưu vào kho ----------

def luu_kho(bc_id: int, toi: dict) -> str:
    bc = lay(bc_id)
    if bc["trang_thai"] == "da_luu":
        raise ValueError("Báo cáo này đã lưu vào kho rồi.")
    if bc["trang_thai"] == "dang_viet":
        raise ValueError("AI đang viết nhận xét, chờ xong rồi duyệt.")
    kt = kiem_tra(cac_o(bc_id))
    # 28/12: không có số liệu thì để trống cho người dùng điền sau, nêu rõ chỗ đó; vẫn lưu được.
    con_trong = len(kt["trong"]) + kt["nx"] - kt["nx_co"]
    ten, du_lieu = tao_tep(bc_id)
    ho_so_id, moi = nhan_tep.luu(ten, du_lieu, toi, "rieng", nguon="bao_cao_mau")
    with csdl.ket_noi() as c:
        c.execute("UPDATE bao_cao_ky SET trang_thai='da_luu', ho_so_id=?, duyet_luc=?, duyet_boi=? WHERE id=?",
                  (ho_so_id, time.time(), toi["ho_ten"], bc_id))
    them = f" Còn {con_trong} chỗ để trống trong tệp cho thầy cô điền tay." if con_trong else ""
    return (f"Đã duyệt và lưu vào kho Hồ sơ (số {ho_so_id}, phạm vi riêng: người làm và BGH).{them}" if moi else
            f"Tệp giống hệt hồ sơ số {ho_so_id} đã có trong kho, không lưu lần hai.")


def xoa(bc_id: int) -> None:
    with csdl.ket_noi() as c:
        c.execute("DELETE FROM gia_tri_bc WHERE bc_id=?", (bc_id,))
        c.execute("DELETE FROM bao_cao_ky WHERE id=?", (bc_id,))


def xoa_cua_mau(mau_id: int) -> None:
    with csdl.ket_noi() as c:
        c.executescript(SCHEMA)
    for bc in cac_ky(mau_id):
        xoa(bc["id"])
