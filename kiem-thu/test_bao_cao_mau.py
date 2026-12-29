"""GĐ13 – Mẫu báo cáo: chương trình tìm ô cần điền, AI (giả) lập công thức, chương trình chạy thử, người duyệt.
Có một bài thử cỡ lớn hơn thật: mẫu Word ~515 ô (TT57 Mẫu 1 khoảng 200 ô)."""
import json
import os
import sys
import time

import pytest

from conftest import GOC_REPO

sys.path.insert(0, GOC_REPO)
sys.path.insert(0, os.path.join(GOC_REPO, "thu-nghiem"))
tc = pytest.mark.tieu_chi


@pytest.fixture()
def kho(tmp_path, monkeypatch):
    from app.kho import csdl, ai, hoi_sql
    monkeypatch.setattr(csdl, "THU_MUC_KHO", str(tmp_path / "kho"))
    from app.kho import web_truong
    monkeypatch.setattr(web_truong, "THU_MUC_ANH", str(tmp_path / "kho" / "anh-web"))
    monkeypatch.setattr(csdl, "DUONG_DAN_DB", str(tmp_path / "kho" / "kho.db"))
    monkeypatch.setattr(hoi_sql, "DUONG_DAN_DB", str(tmp_path / "kho" / "kho.db"))   # kết nối chỉ đọc của Bé Mây
    monkeypatch.setattr(ai, "_tep_cai_dat", lambda: str(tmp_path / "cai-dat-ai.json"))
    import tao_mau_bao_cao
    tao_mau_bao_cao.tao_mau(str(tmp_path / "mau"))
    tao_mau_bao_cao.tao_mau(str(tmp_path / "mau"), so_dong_lon=250)
    tao_mau_bao_cao.nap_du_lieu()
    return tmp_path


@tc("CL3")
def test_tim_o_word_va_excel(kho):
    from app.kho import bao_cao_mau as b
    ds = b.tim_o(str(kho / "mau" / "mau-so-ket.docx"), ".docx")
    ma = [o["ma"] for o in ds]
    assert ma[:5] == ["p4#0", "p5#0", "p5#1", "p5#2", "p6#0"]          # 3 chỗ chấm trong cùng một đoạn
    assert {"t0r1c1", "t0r2c1", "t0r3c1", "t0r4c1"} <= set(ma)        # cột Số lượng của mọi hàng
    assert not any(o["nhan"].startswith("Mục lục") for o in ds)       # dòng mục lục "....... 5" không phải ô
    assert ds[0]["muc"].startswith("I.")
    x = b.tim_o(str(kho / "mau" / "mau-thong-ke.xlsx"), ".xlsx")
    assert len(x) == 18 and x[0]["nhan"] == "Khối 1 | Số lớp"


@tc("CL3")
def test_mau_lon_hon_that(kho):
    from app.kho import bao_cao_mau as b
    t0 = time.time()
    ds = b.tim_o(str(kho / "mau" / "mau-lon.docx"), ".docx")
    assert len(ds) == 515 and time.time() - t0 < 20


def _gia_ai(monkeypatch, tra):
    """AI giả: trả công thức cho từng ô theo hàm tra(nhan)."""
    import re
    from app.kho import ai
    goi = []

    def gia(loi_nhac, phu=None, toi_da=None):
        goi.append(loi_nhac)
        o = []
        for so, dong in re.findall(r"^(\d+)\. (.*)$", loi_nhac.split("Các ô cần điền")[-1], re.M):
            o.append({"id": int(so), **tra(dong)})
        return json.dumps({"o": o}, ensure_ascii=False), {"nguon": "claude", "mo_hinh": "gia", "token_vao": 9000, "token_ra": 900}
    monkeypatch.setattr(ai, "goi", gia)
    return goi


@tc("BM3")
def test_lap_cong_thuc_chuong_trinh_lay_so(kho, monkeypatch):
    from app.kho import bao_cao_mau as b, csdl

    def tra(dong):
        dong = dong.split("‖")[0]      # chỉ xét nhãn ô, không xét ngữ cảnh cả đoạn
        if "Tổng số lớp" in dong:
            return {"nguon": "du_lieu", "sql": "SELECT COUNT(*) FROM dl_lop", "mo_ta": "Đếm lớp"}
        if "Tổng số học sinh" in dong:
            return {"nguon": "du_lieu", "sql": "SELECT COUNT(*) FROM dl_hoc_sinh WHERE trang_thai='Đang học'", "mo_ta": "HS"}
        if "học sinh nữ" in dong:   # AI định "xóa" dữ liệu: chương trình phải chặn
            return {"nguon": "du_lieu", "sql": "DELETE FROM dl_hoc_sinh", "mo_ta": "sai"}
        if "dân tộc" in dong:
            return {"nguon": "co_dinh", "gia_tri": "37", "mo_ta": "AI tự nghĩ ra số"}
        if "trải nghiệm" in dong and "Số lượng" in dong:
            return {"nguon": "chi_so", "ma": "so_ke_hoach_co_anh", "mo_ta": "Kế hoạch có ảnh"}
        if "LMS" in dong and "Số lượng" in dong:
            return {"nguon": "kho", "ho_so": "LMS", "hang": "Toàn trường", "cot": "Tỉ lệ hoàn thành bài giảng"}
        if "sách" in dong and "Số lượng" in dong:
            return {"nguon": "su_kien", "chu_de": "Thư viện", "ten": "Số sách trong thư viện"}
        if "cán bộ" in dong:
            return {"nguon": "du_lieu", "sql": "SELECT COUNT(*) FROM dl_giao_vien WHERE trang_thai='Đang làm việc'",
                    "chac": False, "hoi": "Có tính nhân viên không?"}
        return {"nguon": "bo_qua" if "Ghi chú" in dong or "Nơi nhận" in dong else "tay", "ly_do": "chưa có"}
    goi = _gia_ai(monkeypatch, tra)
    m = b.tao("Sơ kết HK I", "mau-so-ket.docx", (kho / "mau" / "mau-so-ket.docx").read_bytes(), "Thầy Hiệp",
              "2026-2027", "2026-09-05", "2027-01-15")
    b.bat_dau_doc(m, chay_nen=False)
    assert b.lay(m)["trang_thai"] == "cho_duyet" and len(goi) == 1
    assert "dl_hoc_sinh" in goi[0] and "Thư viện | Số sách trong thư viện" in goi[0]   # bản đồ dữ liệu có đủ nguồn
    assert "HS-" not in goi[0]                                                            # không gửi mã/tên học sinh
    o = {x["nhan"]: x for x in b.cac_o(m)}
    assert o["Tổng số lớp:"]["gia_tri_thu"] == "28"
    assert o["Tổng số học sinh:"]["gia_tri_thu"] == "849"
    nu = o["em, trong đó học sinh nữ:"]
    assert nu["can_xem"] and "không phải câu SELECT" in nu["loi_thu"]
    assert o["em, học sinh dân tộc:"]["can_xem"]                                          # số AI tự nghĩ: phải xem
    assert o["Số hoạt động trải nghiệm đã tổ chức | Số lượng"]["gia_tri_thu"] == "3"
    assert o["Tỉ lệ hoàn thành bài giảng trên LMS | Số lượng"]["gia_tri_thu"] == "87,45%"  # nguyên văn, bản tháng 12
    assert o["Số sách trong thư viện | Số lượng"]["gia_tri_thu"] == "12.318"
    assert o["Tổng số cán bộ, giáo viên, nhân viên:"]["hoi"] == "Có tính nhân viên không?"
    assert abs(b.lay(m)["usd"] - (9000 * 0.10 + 900 * 0.50) / 1e6) < 1e-9

    with pytest.raises(ValueError, match="Còn"):
        b.duyet(m, "Thầy Hiệp")
    with pytest.raises(ValueError, match="lỗi"):
        b.quyet_o(m, nu["id"], "dung", "Thầy Hiệp")
    b.quyet_o(m, nu["id"], "tay", "Thầy Hiệp")
    for x in b.cac_o(m):
        if x["can_xem"]:
            b.quyet_o(m, x["id"], "dung" if not x["loi_thu"] else "tay", "Thầy Hiệp")
    assert "Đã duyệt" in b.duyet(m, "Thầy Hiệp") and b.lay(m)["trang_thai"] == "da_duyet"
    # đổi kỳ sang tháng 10–11: chương trình lấy bảng LMS tháng 11, không gọi AI
    assert "không ô nào lỗi" in b.doi_ky(m, "2026-2027", "2026-10-01", "2026-11-30")
    assert len(goi) == 1
    o = {x["nhan"]: x for x in b.cac_o(m)}
    assert o["Tỉ lệ hoàn thành bài giảng trên LMS | Số lượng"]["gia_tri_thu"] == "84,90%"
    b.xoa(m)
    assert b.lay(m) is None and not os.path.exists(os.path.join(b.thu_muc_mau(), str(m)))


@tc("BM3")
def test_tep_sai_loai(kho):
    from app.kho import bao_cao_mau as b
    for ten in ("mau.pdf", "mau.doc", "x.exe"):
        with pytest.raises(ValueError, match="docx"):
            b.tao("x", ten, b"abc", "Thầy Hiệp")


@tc("GD1")
def test_trang_web_mau_bao_cao(web, qt, gv, kho):
    """Giáo viên không vào được; quản trị tải mẫu, AI giả (Gemma giả) lập công thức, trang hiện đủ ô."""
    assert gv.get("/mau-bao-cao").status_code == 403
    r = qt.get("/mau-bao-cao")                                        # trang cũ chuyển sang trang chung
    assert r.status_code == 200 and str(r.url).endswith("/bao-cao") and "Tạo báo cáo mới" in r.text
    with open(kho / "mau" / "mau-so-ket.docx", "rb") as f:
        r = qt.post("/bao-cao/nhan", data={"ten": "Sơ kết thử", "nam_hoc": "2026-2027", "ghi_chu": "chỉ khối 4, 5"},
                    files={"tep": ("mau-so-ket.docx", f, "application/octet-stream")})
    assert r.status_code == 200 and "/mau-bao-cao/" in str(r.url)
    for _ in range(60):
        r = qt.get(str(r.url).split("?")[0])
        if "AI đang đọc" not in r.text:
            break
        time.sleep(1)
    assert "Ô trong mẫu" in r.text and "Tổng số lớp" in r.text and "AI hỏi" in r.text
    assert "AI đọc thấy mẫu này đòi" in r.text                         # chương trình gom theo mục, 0 đồng
    r = qt.get("/bao-cao")
    assert "Sơ kết thử" in r.text and "AI thấy cần" in r.text


@tc("GD1")
def test_mot_cua_tu_nhan_ra_loai_mau(web, qt, kho):
    """Một cửa: Word có bảng tiêu chí thì chia phần (không gọi AI); PDF chưa nhận, báo rõ; cả hai luồng chung một danh sách."""
    import io
    import docx
    import tao_tu_danh_gia as gia
    gia.tao_thong_tu(str(kho / "tt.docx"))
    d = docx.Document(str(kho / "tt.docx"))
    d.paragraphs[0].insert_paragraph_before("Ban hành kèm theo Thông tư số 57/2026/TT-BGDĐT ngày 01/9/2026")
    b = io.BytesIO()
    d.save(b)
    r = qt.post("/bao-cao/nhan", data={"nam_hoc": "2026-2027"}, files={"tep": ("tt.docx", b.getvalue(), "application/octet-stream")})
    assert r.status_code == 200 and "/bao-cao/thong-tu?vb=" in str(r.url)
    assert "Thông tư 57/2026/TT-BGDĐT" in r.text and "Giáo viên" in r.text and "Báo cáo tự đánh giá" in r.text
    r = qt.post("/bao-cao/nhan", data={}, files={"tep": ("mau.pdf", b"%PDF-1.4", "application/pdf")})
    assert "/bao-cao/moi?loi=" in str(r.url) and "sẽ thêm" in r.text
    r = qt.post("/bao-cao/nhan", data={})
    assert "Thả hoặc chọn một tệp mẫu" in r.text
    r = qt.get("/bao-cao")
    assert "Thông tư 57/2026/TT-BGDĐT" in r.text and "tiêu chí" in r.text and "Chưa làm phần nào" in r.text


# ---------- GĐ14: làm báo cáo một kỳ ----------

def _mau_da_duyet(kho, monkeypatch):
    from app.kho import bao_cao_mau as b

    def tra(dong):
        nhan = dong.split("‖")[0]
        if "Tổng số lớp" in nhan:
            return {"nguon": "du_lieu", "sql": "SELECT COUNT(*) FROM dl_lop", "mo_ta": "Đếm lớp"}
        if "Tổng số học sinh" in nhan:
            return {"nguon": "du_lieu", "sql": "SELECT COUNT(*) FROM dl_hoc_sinh WHERE trang_thai='Đang học'", "mo_ta": "HS"}
        if "LMS" in nhan and "Số lượng" in nhan:
            return {"nguon": "kho", "ho_so": "LMS", "hang": "Toàn trường", "cot": "Tỉ lệ hoàn thành bài giảng"}
        if "sách" in nhan and "Số lượng" in nhan:
            return {"nguon": "su_kien", "chu_de": "Thư viện", "ten": "Số sách trong thư viện"}
        if "Ghi chú" in nhan or "Nơi nhận" in nhan:
            return {"nguon": "bo_qua"}
        if "Đánh giá chung" in nhan:
            return {"nguon": "nhan_xet", "y": "Đánh giá chung kết quả học kì"}
        return {"nguon": "tay", "ly_do": "chưa có"}
    _gia_ai(monkeypatch, tra)
    m = b.tao("Sơ kết HK I", "mau-so-ket.docx", (kho / "mau" / "mau-so-ket.docx").read_bytes(), "Thầy Hiệp",
              "2026-2027", "2026-09-05", "2027-01-15")
    b.bat_dau_doc(m, chay_nen=False)
    for x in b.cac_o(m):
        if x["can_xem"]:
            b.quyet_o(m, x["id"], "tay", "Thầy Hiệp")
    b.duyet(m, "Thầy Hiệp")
    return m


@tc("BM3")
def test_lam_bao_cao_ky_dien_so_nhan_xet_luu_kho(kho, monkeypatch):
    import io
    from docx import Document
    from app.kho import ai, bao_cao_mau as b, csdl, dien_mau as d
    m = _mau_da_duyet(kho, monkeypatch)
    loi_nhac = []

    def gia(p, phu=None, toi_da=None):    # AI viết nhận xét, cố tình bịa số 95% để chương trình bắt
        loi_nhac.append(p)
        import re
        ids = re.findall(r"^(\d+)\. ", p.split("Các đoạn cần viết")[-1], re.M)
        return json.dumps({"doan": [{"id": int(i), "van": "Nhà trường có 28 lớp, 849 học sinh, tỉ lệ LMS 84,90%, "
                                     "đạt 95% kế hoạch."} for i in ids]}, ensure_ascii=False), \
            {"nguon": "claude", "mo_hinh": "gia", "token_vao": 3000, "token_ra": 300}
    monkeypatch.setattr(ai, "goi", gia)
    d.khoi_tao()
    with pytest.raises(ValueError, match="năm học"):
        d.tao_ky(m, "", "", "", "Thầy Hiệp", chay_nen=False)
    bc = d.tao_ky(m, "2026-2027", "2026-10-01", "2026-11-30", "Thầy Hiệp", chay_nen=False)
    assert len(loi_nhac) == 1 and "Tổng số học sinh:: 849" not in loi_nhac[0] and ": 849" in loi_nhac[0]
    assert "HS-" not in loi_nhac[0]
    o = {x["nhan"]: x for x in d.cac_o(bc)}
    assert o["Tổng số lớp:"]["gia_tri"] == "28" and o["Tổng số học sinh:"]["gia_tri"] == "849"
    assert o["Tỉ lệ hoàn thành bài giảng trên LMS | Số lượng"]["gia_tri"] == "84,90%"   # kỳ 10–11: bảng tháng 11
    nx = next(x for x in d.cac_o(bc) if x["nguon"] == "nhan_xet")
    assert "95%" in nx["canh_bao"] and "84,90" not in nx["canh_bao"]                    # chỉ số bịa bị bắt
    kt = d.kiem_tra(d.cac_o(bc))
    assert kt["trong"] and kt["nx_canh_bao"]
    for x in kt["trong"]:
        d.sua_o(bc, x["id"], "-", "Thầy Hiệp")
    d.sua_o(bc, nx["id"], "Nhà trường có 28 lớp với 849 học sinh.", "Thầy Hiệp")
    kt = d.kiem_tra(d.cac_o(bc))
    assert not kt["trong"] and not kt["nx_canh_bao"]
    xem = d.xem_truoc(bc)
    assert 'class="o-dien"' in xem and ">849<" in xem and "Nhà trường có 28 lớp" in xem
    ten, du_lieu = d.tao_tep(bc)
    chu = "\n".join(p.text for p in Document(io.BytesIO(du_lieu)).paragraphs)
    assert "Tổng số lớp: 28 lớp." in chu and "Tổng số học sinh: 849 em" in chu
    assert "Mục lục .......... 5" in chu                                                 # dòng mục lục giữ nguyên
    bang = Document(io.BytesIO(du_lieu)).tables[0]
    assert any(c.text == "84,90%" for r in bang.rows for c in r.cells)
    kq = d.luu_kho(bc, {"id": 1, "ho_ten": "Thầy Hiệp", "to_chuyen_mon": ""})
    assert "Đã duyệt và lưu vào kho" in kq
    h = csdl.lay(d.lay(bc)["ho_so_id"])
    assert h["pham_vi"] == "rieng" and h["ten_goc"].startswith("Sơ kết HK I")
    with pytest.raises(ValueError, match="đã lưu"):
        d.sua_o(bc, nx["id"], "x", "Thầy Hiệp")
    assert abs(d.lay(bc)["usd"] - (3000 * 0.10 + 300 * 0.50) / 1e6) < 1e-9
    b.xoa(m)
    assert d.lay(bc) is None


@tc("BM3")
def test_dien_excel_giu_so(kho, monkeypatch):
    import io
    import openpyxl
    from app.kho import dien_mau as d
    ten = openpyxl.load_workbook(kho / "mau" / "mau-thong-ke.xlsx").sheetnames[0]
    du = d.dien_excel((kho / "mau" / "mau-thong-ke.xlsx").read_bytes(), {f"{ten}!C5": "849", f"{ten}!D5": "87,45%"})
    ws = openpyxl.load_workbook(io.BytesIO(du))[ten]
    assert ws["C5"].value == 849 and ws["D5"].value == "87,45%"                       # số nguyên là số; phần trăm giữ nguyên văn


@tc("GD1")
def test_trang_web_lam_bao_cao(web, qt, gv, kho):
    """Mẫu đã duyệt → “Làm báo cáo kỳ này” → bản nháp (AI giả viết nhận xét) → tải Word → nhập ô trống → lưu kho."""
    import re
    with open(kho / "mau" / "mau-so-ket.docx", "rb") as f:
        r = qt.post("/mau-bao-cao/moi", data={"ten": "Sơ kết web", "nam_hoc": "2026-2027"},
                    files={"tep": ("mau-so-ket.docx", f, "application/octet-stream")})
    m = int(re.search(r"/mau-bao-cao/(\d+)", str(r.url)).group(1))
    for _ in range(60):
        r = qt.get(f"/mau-bao-cao/{m}")
        if "AI đang đọc" not in r.text:
            break
        time.sleep(1)
    for o_id in re.findall(r'<tr id="o(\d+)" class="noi', r.text):    # ô cần xem: chuyển sang nhập tay
        qt.post(f"/mau-bao-cao/{m}/o/{o_id}", data={"chon": "tay"})
    r = qt.post(f"/mau-bao-cao/{m}/viec", data={"viec": "duyet"})
    assert "Đã duyệt" in r.text and "Làm báo cáo kỳ này" in r.text
    assert gv.post(f"/mau-bao-cao/{m}/lam", data={"nam_hoc": "2026-2027"}).status_code == 403
    r = qt.post(f"/mau-bao-cao/{m}/lam", data={"nam_hoc": "2026-2027", "ky_tu": "2026-09-05", "ky_den": "2027-01-15"})
    bc = int(re.search(r"/bao-cao-ky/(\d+)", str(r.url)).group(1))
    for _ in range(60):
        r = qt.get(f"/bao-cao-ky/{bc}")
        if "AI đang viết" not in r.text and "AI chuẩn bị" not in r.text:
            break
        time.sleep(1)
    assert "Kiểm tra trước khi duyệt" in r.text and 'class="o-dien' in r.text and "duy trì ổn định" in r.text
    t = qt.get(f"/bao-cao-ky/{bc}/tep")
    assert t.status_code == 200 and t.content[:2] == b"PK"
    for o_id in re.findall(r'class="o-dien trong[^"]*" data-o="(\d+)"', r.text):
        qt.post(f"/bao-cao-ky/{bc}/o/{o_id}", data={"gia_tri": "5"})
    r = qt.post(f"/bao-cao-ky/{bc}/viec", data={"viec": "luu_kho"})
    assert "Đã duyệt và lưu vào kho" in r.text and "Mở trong Hồ sơ" in r.text
