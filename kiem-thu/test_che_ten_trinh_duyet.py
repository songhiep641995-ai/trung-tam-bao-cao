"""Che tên học sinh NGAY TRONG TRÌNH DUYỆT trước khi tệp gửi lên máy chủ (app/static/che-ten/).

Dựng tệp mẫu có tên học sinh GIẢ, nạp vào trình duyệt thật (Chromium), che, rồi đọc lại bản đã che bằng Python
để chắc tên + ngày sinh không còn, mã đúng em, định dạng/công thức giữ nguyên.
"""
import base64
import io
import json
from datetime import datetime

import pytest
from playwright import sync_api as pw

tc = pytest.mark.tieu_chi

DS = [("Nguyễn Văn An", "12/03/2018", "3A"), ("Nguyễn Văn An", "05/11/2018", "3B"),
      ("Trần Thị Bích Ngọc", "01/01/2017", "4A"), ("Lê Hoàng Minh Khôi", "23/07/2016", "5C"),
      ("Phạm Gia Hân", "14/02/2019", "2A"), ("Đỗ Quang Huy", "30/09/2017", "4B")]
TEN_CAM = ["Nguyễn Văn An", "NGUYỄN VĂN AN", "Bích Ngọc", "Minh Khôi", "Gia Hân", "Quang Huy", "Pham Gia Han"]


def b64(du):
    return base64.b64encode(du).decode()


def _luu(doi):
    b = io.BytesIO()
    doi.save(b)
    return b.getvalue()


def tep_mau(trang):
    import openpyxl
    from docx import Document
    from pptx import Presentation
    from pptx.util import Inches

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["STT", "Họ và tên", "Ngày sinh", "Lớp"])
    for i, (t, n, l) in enumerate(DS, 1):
        ws.append([i, t, datetime.strptime(n, "%d/%m/%Y"), l])
    ws.append(["", "Tổng cộng: 6 em", "", ""])
    ds = _luu(wb)

    d = Document()
    d.add_heading("Biên bản khen thưởng", 1)
    p = d.add_paragraph("Em ")
    p.add_run("Trần Thị ").bold = True
    p.add_run("Bích Ngọc").italic = True
    p.add_run(" lớp 4A, sinh 01/01/2017, đạt giải Nhất. GVCN: Lê Thị Linh.")
    d.add_paragraph("Phụ huynh em Vũ Thanh Tùng đề nghị gặp nhà trường.")
    t = d.add_table(rows=3, cols=3)
    for i, hang in enumerate([("Họ và tên", "Ngày sinh", "Lớp"), ("Nguyễn Văn An", "05/11/2018", "3B"),
                              ("Nguyễn Văn An", "12/03/2018", "3A")]):
        for j, v in enumerate(hang):
            t.cell(i, j).text = v
    d.sections[0].header.paragraphs[0].text = "Hồ sơ em Đỗ Quang Huy"
    d.core_properties.title = "Khen thưởng Phạm Gia Hân"
    docx = _luu(d)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["STT", "Họ và tên", "Ngày sinh", "Điểm", "Ghi chú"])
    ws.append([1, "Nguyễn Văn An", datetime(2018, 3, 12), 9.25, "Tiến bộ"])
    ws.append([2, "Nguyễn Văn An", datetime(2018, 11, 5), 8.5, ""])
    ws.append([3, "NGUYỄN VĂN AN", None, 7, "Không rõ em nào"])
    ws.append([4, "Đỗ Quang Huy", "30/09/2017", 10, "Bạn của Phạm Gia Hân"])
    ws.append(["", "Trung bình", None, "=AVERAGE(D2:D5)", None])
    xlsx = _luu(wb)

    pr = Presentation()
    s = pr.slides.add_slide(pr.slide_layouts[5])
    s.shapes.title.text = "Gương mặt tiêu biểu: Lê Hoàng Minh Khôi"
    tb = s.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(6), Inches(1)).table
    tb.cell(0, 0).text, tb.cell(0, 1).text = "Học sinh", "Ngày sinh"
    tb.cell(1, 0).text, tb.cell(1, 1).text = "Phạm Gia Hân", "14/02/2019"
    pptx = _luu(pr)

    trang.set_content("<html><body style='font:16px Arial'><h3>DANH SÁCH HỌC SINH ĐẠT GIẢI</h3>"
                      "<p>1. Trần Thị Bích Ngọc - 4A - sinh 01/01/2017</p><p>2. Lê Hoàng Minh Khôi - 5C</p>"
                      "<p>Người lập: Lê Thị Linh</p></body></html>")
    pdf = trang.pdf()
    trang.set_content("<p>Kế hoạch tổ chức Ngày sách năm học 2026-2027</p>")
    pdf_sach = trang.pdf()
    return {"danh-sach.xlsx": ds, "Khen thuong Pham Gia Han.docx": docx, "diem.xlsx": xlsx, "tuyen-duong.pptx": pptx,
            "dat-giai.pdf": pdf, "ke-hoach.pdf": pdf_sach, "phieu.jpg": b"\xff\xd8\xff\xe0gia", "cu.doc": b"\xd0\xcf\x11\xe0"}


CHAY = """async ([tep, matKhau]) => {
  const CT = window.CheTen, BM = CT.BangMa;
  const f = (ten) => new File([Uint8Array.from(atob(tep[ten]), c => c.charCodeAt(0))], ten);
  const b64 = async (blob) => { const u = new Uint8Array(await blob.arrayBuffer()); let s = ""; for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s); };
  localStorage.clear(); sessionStorage.clear();
  const ra = {};
  await BM.taoMoi(matKhau);
  const ds = CT.docDanhSach(await CT.docBangTinh(f("danh-sach.xlsx")));
  ra.nap1 = await BM.napDanhSach(ds.dong); ra.bo_dong = ds.bo_qua_dong;
  const ma1 = BM.hs.map(h => h.ma);
  ra.nap2 = await BM.napDanhSach(ds.dong);
  ra.giu_ma = JSON.stringify(BM.hs.map(h => h.ma)) === JSON.stringify(ma1);
  ra.hs = BM.hs;
  ra.kho = localStorage.getItem("che-ten:bang-ma");
  BM.boQua = ["Lê Thị Linh"]; await BM.luu();
  BM.khoa();
  try { await BM.mo("sai-mat-khau-123"); ra.sai_mk = "mở được"; } catch (e) { ra.sai_mk = e instanceof BM.SaiMatKhau ? "chặn" : String(e); }
  const tepKhoa = BM.tepKhoa(); BM.xoaKhoiMay();
  await BM.mo(matKhau, tepKhoa);  // mở trên "máy khác" bằng tệp khóa
  ra.mo_lai = BM.hs.length;
  ra.tra = BM.tra(BM.hs[2].ma).map(h => h.ten);
  const bo = BM.boTimTen();
  ra.tep = {};
  for (const ten of Object.keys(tep).filter(t => t !== "danh-sach.xlsx")) {
    const k = await CT.cheTep(bo, f(ten));
    ra.tep[ten] = { ten_ra: k.ten_ra, trang_thai: k.trang_thai, bc: k.bc, loi: k.loi, du: await b64(k.blob) };
  }
  const trong = new CT.BoTimTen([], []);   // máy giáo viên chưa có bảng mã: chỉ dò tên nghi
  ra.may_khac = (await CT.cheTep(trong, f("diem.xlsx"))).bc.nghi;
  return ra;
}"""


@pytest.fixture(scope="module")
def ket_qua(web):
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        t = b.new_page()
        tep = tep_mau(t)
        t.goto(web["goc"] + "/dang-nhap")
        loi = []
        t.on("pageerror", lambda e: loi.append(str(e)))
        for s in ("loi.js", "the-thuc.js", "bang-ma.js", "thu-vien/jszip.min.js", "che-tep.js"):
            t.add_script_tag(url=f"/static/che-ten/{s}")
        kq = t.evaluate(CHAY, [{k: b64(v) for k, v in tep.items()}, "mat-khau-bang-ma-1"])
        b.close()
    assert not loi, loi
    kq["ma"] = {(h["ten"], h["ngay_sinh"]): h["ma"] for h in kq["hs"]}
    return kq


def chu_docx(du):
    from docx import Document
    d = Document(io.BytesIO(du))
    x = [p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]
    x += [p.text for p in d.sections[0].header.paragraphs] + [d.core_properties.title or ""]
    return "\n".join(x), d.core_properties.keywords


def chu_xlsx(du):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(du))
    return "\n".join(" | ".join(str(c.value) for c in r) for ws in wb for r in ws.iter_rows())


def tep_ra(kq, ten):
    k = kq["tep"][ten]
    return k, base64.b64decode(k["du"])


def con_ten(chu):
    return [t for t in TEN_CAM if t in chu]


@tc("BM7")
def test_bang_ma_khoa_mat_khau(ket_qua):
    """Bảng tên ↔ mã: mã ngẫu nhiên HS-XXXX, nạp lại giữ mã, lưu mã hóa, sai mật khẩu bị chặn, mở được bằng tệp khóa"""
    kq = ket_qua
    assert kq["nap1"]["moi"] == 6 and kq["bo_dong"] == 1, kq["nap1"]
    assert kq["nap2"] == {"moi": 0, "giu_ma": 6, "tong": 6} and kq["giu_ma"]
    ma = [h["ma"] for h in kq["hs"]]
    assert len(set(ma)) == 6 and all(len(m) == 7 and m.startswith("HS-") and not m[3:].isdigit() for m in ma)
    assert kq["hs"][0]["ngay_sinh"] == "12/03/2018"
    assert "Nguy" not in kq["kho"] and "Ngọc" not in kq["kho"], "bảng lưu trên máy phải mã hóa"
    assert kq["sai_mk"] == "chặn"
    assert kq["mo_lai"] == 6 and kq["tra"] == ["Trần Thị Bích Ngọc"]


@tc("BM7")
def test_che_word(ket_qua):
    """Word: che tên (cả tên chia nhiều kiểu chữ, đầu trang, tiêu đề tệp), ngày sinh, trùng tên phân biệt bằng ngày sinh"""
    kq, ma = ket_qua, ket_qua["ma"]
    k, du = tep_ra(kq, "Khen thuong Pham Gia Han.docx")
    chu, dau = chu_docx(du)
    assert not con_ten(chu), con_ten(chu)
    assert ma[("Trần Thị Bích Ngọc", "01/01/2017")] in chu
    assert ma[("Nguyễn Văn An", "05/11/2018")] in chu and ma[("Nguyễn Văn An", "12/03/2018")] in chu
    assert "05/11/2018" not in chu and "01/01/2017" not in chu and "**/**/****" in chu
    assert ma[("Đỗ Quang Huy", "30/09/2017")] in chu
    assert k["ten_ra"] == f"Khen thuong {ma[('Phạm Gia Hân', '14/02/2019')]}.docx"
    assert "Lê Thị Linh" in chu, "tên giáo viên trong danh sách bỏ qua phải giữ"
    assert k["bc"]["nghi"] == ["Vũ Thanh Tùng"] and k["trang_thai"] == "can_xem"
    assert dau == "da-che-ten-tai-truong"


@tc("BM7")
def test_che_excel(ket_qua):
    """Excel: che tên, ô ngày sinh kiểu ngày, tên không rõ em nào ghi HS-????, giữ công thức và điểm"""
    k, du = tep_ra(ket_qua, "diem.xlsx")
    chu = chu_xlsx(du)
    assert not con_ten(chu), con_ten(chu)
    assert "2018-03-12" not in chu and "2018-11-05" not in chu and "30/09/2017" not in chu
    assert "HS-????" in chu and k["bc"]["trung_ten"] == 1 and k["trang_thai"] == "can_xem"
    assert "=AVERAGE(D2:D5)" in chu and "9.25" in chu
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(du))
    toan_bo = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
    assert "Nguyễn Văn An" not in toan_bo and "Gia Hân" not in toan_bo, "tên không được sót trong chuỗi dùng chung"


@tc("BM7")
def test_che_powerpoint(ket_qua):
    """PowerPoint: che tên trong tiêu đề và bảng, che ngày sinh"""
    from pptx import Presentation
    k, du = tep_ra(ket_qua, "tuyen-duong.pptx")
    pr = Presentation(io.BytesIO(du))
    chu = "\n".join(h.text_frame.text for s in pr.slides for h in s.shapes if h.has_text_frame)
    chu += "\n".join(c.text for s in pr.slides for h in s.shapes if h.has_table for r in h.table.rows for c in r.cells)
    assert not con_ten(chu) and "14/02/2019" not in chu and k["trang_thai"] == "da_che", chu


@tc("BM7")
def test_che_pdf(ket_qua):
    """PDF có chữ: tên và ngày sinh không còn trong tệp gửi đi; PDF không có tên HS giữ nguyên"""
    from pypdf import PdfReader
    k, du = tep_ra(ket_qua, "dat-giai.pdf")
    assert k["bc"]["so_ten"] == 2 and k["bc"]["so_ngay"] == 1, k["bc"]
    r = PdfReader(io.BytesIO(du))
    chu = "\n".join(p.extract_text() or "" for p in r.pages)
    assert not con_ten(chu) and "01/01/2017" not in chu, chu
    assert b"Ngoc" not in du and "da-che-ten-tai-truong" in (r.metadata.get("/Keywords") or "")
    k2, _ = tep_ra(ket_qua, "ke-hoach.pdf")
    assert k2["trang_thai"] == "sach" and not k2["bc"]["so_ten"]


@tc("BM7")
def test_anh_va_tep_cu_can_xem(ket_qua):
    """Ảnh/scan và tệp đời cũ (.doc): không tự che, bắt buộc người xem lại"""
    assert ket_qua["tep"]["phieu.jpg"]["trang_thai"] == "anh"
    assert ket_qua["tep"]["cu.doc"]["trang_thai"] == "khong_che"


@tc("BM7")
def test_may_chua_co_bang_ma_van_do_ten(ket_qua):
    """Máy chưa có bảng mã: vẫn dò ra cụm giống tên người để không cho gửi"""
    assert "Nguyễn Văn An" in ket_qua["may_khac"] and "Đỗ Quang Huy" in ket_qua["may_khac"]


CHAY_900 = """async (n) => {
  const BM = window.CheTen.BangMa;
  localStorage.clear(); sessionStorage.clear();
  await BM.taoMoi("mat-khau-bang-ma-900");
  const ho = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi"], dem = ["Văn", "Thị", "Minh", "Gia", "Ngọc"];
  const dong = [];
  for (let i = 0; i < n; i++) dong.push({ ten: `${ho[i % 8]} ${dem[i % 5]} Học Sinh ${i}`, ngay_sinh: `${1 + i % 28}/0${1 + i % 9}/2018`,
                                          lop: `${1 + i % 5}A${i % 6}`, ma_dinh_danh: String(7900000000 + i), so_dinh_danh: String(79218000000 + i) });
  const nap = await BM.napDanhSach(dong);
  await BM.luu(); BM.khoa();
  await BM.mo("mat-khau-bang-ma-900");
  return { nap, mo_lai: BM.hs.length, co_kb: Math.round(localStorage.getItem("che-ten:bang-ma").length / 1024) };
}"""


@tc("BM7")
def test_bang_ma_1500_em(web):
    """Chặn tái phát sổ lỗi mục 1: bảng mã 1.500 em (lớn hơn trường thật 858 em) lưu, khóa, mở lại không tràn ngăn xếp"""
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        t = b.new_page()
        loi = []
        t.on("pageerror", lambda e: loi.append(str(e)))
        t.goto(web["goc"] + "/dang-nhap")
        for s in ("loi.js", "the-thuc.js", "bang-ma.js"):
            t.add_script_tag(url=f"/static/che-ten/{s}")
        kq = t.evaluate(CHAY_900, 1500)
        b.close()
    assert not loi, loi
    assert kq["nap"]["moi"] == 1500 and kq["mo_lai"] == 1500, kq
    assert kq["co_kb"] > 200, f"bảng mã chỉ {kq['co_kb']} KB, chưa đủ lớn để thử lỗi cũ"


def _trang(p, web):
    try:
        b = p.chromium.launch()
    except Exception:
        b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    t = b.new_page()
    t.goto(web["goc"] + "/dang-nhap")
    for s in ("loi.js", "the-thuc.js", "bang-ma.js", "thu-vien/jszip.min.js", "che-tep.js"):
        t.add_script_tag(url=f"/static/che-ten/{s}")
    return b, t


# Mỗi dòng: (chữ, các cụm phải báo). Tên người đều là tên bịa.
THE_THUC = [
    ("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc", []),
    ("CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAMĐộc lập - Tự do - Hạnh phúc", []),
    ("UBND PHƯỜNG TÂN HÒA\nTRƯỜNG TIỂU HỌC ĐỐNG ĐA\nSố: 12/KH-ĐĐ\nTân Hòa, ngày 05 tháng 11 năm 2026", []),
    ("TRUONG TIEU HOC DONG DA", []),
    ("SỞ GIÁO DỤC VÀ ĐÀO TẠO THÀNH PHỐ HỒ CHÍ MINH\nHà Nội, ngày 01 tháng 9 năm 2026", []),
    ("BAN CHẤP HÀNH ĐOÀN THANH NIÊN CỘNG SẢN HỒ CHÍ MINH", []),
    ("TỜ TRÌNH ĐỀ NGHỊ\nKẾ HOẠCH TỔ CHỨC LỄ KHAI GIẢNG\nPHẦN MỘT\nNơi nhận:\n- Như trên;\n- Lưu: VT, HỒ SƠ", []),
    ("TRƯỜNG TIỂU HỌC NGUYỄN TRÃI\nTrường THCS Võ Văn Tần\nphường Võ Thị Sáu", []),
    ("KT. HIỆU TRƯỞNG\nPHÓ HIỆU TRƯỞNG\n(Đã ký)\nLê Thị Mẫu", []),
    # Tên học sinh nằm sát phần thể thức vẫn phải báo
    ("TRƯỜNG TIỂU HỌC ĐỐNG ĐA Nguyễn Văn Tèo", ["Nguyễn Văn Tèo"]),
    ("Trường Tiểu học Nguyễn Trãi Trần Văn Bi", ["Trần Văn Bi"]),
    ("TRƯỜNG TIỂU HỌC LÊ VĂN SĨ PHẠM THỊ NA", ["PHẠM THỊ NA"]),
    ("CHỦ NGHĨA VIỆT NAM VŨ VĂN TÍ", ["VŨ VĂN TÍ"]),
    ("Tổ Nguyễn Thị Lan", ["Nguyễn Thị Lan"]),
    ("Em Trương Tiểu My, Chu Văn Tèo, Từ Minh Tâm", ["Trương Tiểu My", "Chu Văn Tèo", "Từ Minh Tâm"]),
    ("Cao Đăng Khoa\nĐoàn Trường Giang\nHà Giang Linh\nVăn Phong Phú", ["Cao Đăng Khoa", "Đoàn Trường Giang", "Hà Giang Linh", "Văn Phong Phú"]),
    ("Đỗ Quang Bi, ngày 12 tháng 3 năm 2018", ["Đỗ Quang Bi"]),
    ("lop truong Nguyen Van Teo", ["Nguyen Van Teo"]),
    # Chức danh của học sinh, hai người ký cạnh nhau, danh sách dưới chức vụ: không được coi là người ký
    ("LỚP TRƯỞNG\nNguyễn Văn Tèo", ["Nguyễn Văn Tèo"]),
    ("LỚP TRƯỞNG\nHIỆU TRƯỞNG\nNguyễn Văn Tèo\nLê Thị Mẫu", ["Nguyễn Văn Tèo", "Lê Thị Mẫu"]),
    ("HIỆU TRƯỞNG\nNguyễn Văn Tèo\nTrần Thị Na", ["Nguyễn Văn Tèo", "Trần Thị Na"]),
    ("HIỆU TRƯỞNG\nLê Thị Mẫu\nDanh sách kèm theo: Lê Thị Mẫu, lớp 3A", ["Lê Thị Mẫu"]),
]


@tc("BM7")
def test_the_thuc_khong_phai_ten(web):
    """Chặn tái phát sổ lỗi mục 12: Quốc hiệu, tên cơ quan, chức vụ (NĐ 30/2020) không bị báo là tên; tên học sinh nằm sát đó vẫn bị báo"""
    from docx import Document
    d = Document()
    o = d.add_table(rows=1, cols=2).rows[0].cells
    o[0].text, o[1].text = "UBND PHƯỜNG TÂN HÒA\nTRƯỜNG TIỂU HỌC ĐỐNG ĐA\nSố: 12/KH-ĐĐ", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc"
    d.add_paragraph("KẾ HOẠCH\nTổ chức Ngày hội đọc sách")
    sach = b64(_luu(d))
    d.add_paragraph("Nguyễn Văn An\nLớp 3A")        # xuống dòng trong cùng một đoạn (Shift+Enter)
    co_ten = b64(_luu(d))
    with pw.sync_playwright() as p:
        b, t = _trang(p, web)
        nghi = t.evaluate("ds => ds.map(x => new CheTen.BoTimTen([], []).nghiTen(x))", [x for x, _ in THE_THUC])
        kq = t.evaluate("""async ([sach, coTen]) => {
          const f = s => new File([Uint8Array.from(atob(s), c => c.charCodeAt(0))], "a.docx"), ra = [];
          const bo = new CheTen.BoTimTen([{ ten: "Nguyễn Văn An", ma: "HS-AAAA", lop: "3A", ngay_sinh: "" }], []), trong = new CheTen.BoTimTen([], []);
          for (const [b, s] of [[trong, sach], [bo, sach], [trong, coTen], [bo, coTen]]) {
            const k = await CheTen.cheTep(b, f(s)), u = new Uint8Array(await k.blob.arrayBuffer());
            ra.push([k.trang_thai, k.bc.nghi, k.bc.so_ten, btoa(String.fromCharCode(...u.subarray(0, 60000)))]);
          }
          return ra; }""", [sach, co_ten])
        b.close()
    sai = [(x, mong, co) for (x, mong), co in zip(THE_THUC, nghi) if co != mong]
    assert not sai, sai
    assert kq[0][:3] == ["sach", [], 0] and kq[1][:3] == ["sach", [], 0]
    assert kq[2][:2] == ["can_xem", ["Nguyễn Văn An"]]
    assert kq[3][:3] == ["da_che", [], 1]
    chu = chu_docx(base64.b64decode(kq[3][3]))[0]
    assert "HS-AAAA" in chu and "Nguyễn Văn An" not in chu and "3A" in chu


@tc("BM7")
def test_the_thuc_tren_may_chu():
    """Tin bài website trường: địa danh, tên cơ quan, tên trường giữ nguyên; tên học sinh vẫn bị che, kể cả sau chữ lớp trưởng"""
    from app.kho import web_truong as w
    giu = "Sở Giáo dục và Đào Tạo Thành phố Hồ Chí Minh, Hà Nội, Trường Tiểu học Nguyễn Trãi, Hiệu trưởng Lê Thị Mẫu"
    assert w.che_ten(giu, set()) == giu
    for x in ("em Cao Đăng Khoa", "lớp trưởng Nguyễn Văn Tèo", "Trường Tiểu học Nguyễn Trãi Trần Văn Bi", "Thành phố Hồ Chí Minh Vũ Văn Tí"):
        assert w.che_ten(x, set()).endswith("[đã che tên]"), x


@tc("CL3")
def test_ai_duoc_day_the_thuc():
    """Các lời nhắc đọc văn bản đều kèm phần giải nghĩa thể thức, và vẫn điền được (không lỗi dấu ngoặc nhọn)"""
    from app.kho import ai, bao_cao_mau, dat_ten, doc_hieu, hoi, soat, the_thuc, tu_danh_gia
    assert "{" not in the_thuc.CHO_AI
    for x in (hoi.LOI_NHAC, doc_hieu.LOI_NHAC, soat.LOI_NHAC, bao_cao_mau.LOI_NHAC, tu_danh_gia.LOI_NHAC_XET, ai.LOI_NHAC_CHEP_TRANG):
        assert x.startswith(the_thuc.CHO_AI)
    assert "Nơi nhận" in hoi.LOI_NHAC.format(cau="a", ds="b")
    kq = dat_ten.doc("TRƯỜNG TIỂU HỌC ĐỐNG ĐA\nSố: 12/CT-ĐĐ\nTân Hòa, ngày 05 tháng 11 năm 2026\nCHỈ THỊ\nVề phòng cháy chữa cháy", "a.docx")
    assert (kq["so_hieu"], kq["loai"], kq["ngay"]) == ("12/CT-ĐĐ", "CT", "2026-11-05"), kq
