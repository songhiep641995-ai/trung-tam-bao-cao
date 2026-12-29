"""GĐ16 – Soát trước khi nộp: chương trình tự soát, AI (giả) chỉ được nêu chỗ có lời trích thật, tên học sinh không tới AI."""
import json
import os
import sys

import pytest

from conftest import GOC_REPO

sys.path.insert(0, GOC_REPO)
sys.path.insert(0, os.path.join(GOC_REPO, "thu-nghiem"))
tc = pytest.mark.tieu_chi


@pytest.fixture(scope="module")
def ho_so(tmp_path_factory):
    import tao_ho_so_soat
    ra = tmp_path_factory.mktemp("ho-so-soat")
    tao_ho_so_soat.tao(str(ra), 30)
    return ra


@pytest.fixture()
def kho(tmp_path, monkeypatch, ho_so):
    from app.kho import ai, csdl
    monkeypatch.setattr(csdl, "THU_MUC_KHO", str(tmp_path / "kho"))
    from app.kho import web_truong
    monkeypatch.setattr(web_truong, "THU_MUC_ANH", str(tmp_path / "kho" / "anh-web"))
    monkeypatch.setattr(csdl, "DUONG_DAN_DB", str(tmp_path / "kho" / "kho.db"))
    monkeypatch.setattr(ai, "_tep_cai_dat", lambda: str(tmp_path / "cai-dat-ai.json"))
    monkeypatch.setattr(ai, "co_ai", lambda: True)
    import gemma_gia
    import tao_tu_danh_gia
    tao_tu_danh_gia.nap(0)
    may = gemma_gia.May.__new__(gemma_gia.May)
    nhac = []

    def goi(loi_nhac, phu=None, toi_da=None):
        nhac.append(loi_nhac)
        return json.dumps(may._soat(loi_nhac), ensure_ascii=False), {"nguon": "claude", "mo_hinh": "gia", "token_vao": 9000, "token_ra": 900}
    monkeypatch.setattr(ai, "goi", goi)
    from app.kho import soat
    soat.khoi_tao()
    bo = soat.tao("Trường học xanh", "2026-2027", "Người thử")
    for p in sorted((ho_so / "nop").iterdir()):
        soat.them_tep(bo, "nop", p.name, p.read_bytes())
    for p in sorted((ho_so / "minh-chung").rglob("*")):
        if p.is_file() and p.suffix != ".rar":
            soat.them_tep(bo, "mc", p.name, p.read_bytes(), str(p.relative_to(ho_so)))
    return {"soat": soat, "bo": bo, "nhac": nhac, "goc": ho_so}


def _ten(kho, tt=("mo", "ghi")):
    return [x["ten"] for x in kho["soat"].cac_cho(kho["bo"]) if x["trang_thai"] in tt]


@tc("BM3")
def test_soat_va_soat_lai(kho):
    """Tìm đúng các lỗi cài sẵn, bỏ chỗ AI bịa; thay tệp đã sửa thì tự ghi đã sửa, chỗ bỏ qua không báo lại."""
    s, bo = kho["soat"], kho["bo"]
    s.bat_dau(bo, chay_nen=False)
    b, ds = s.lay(bo), s.cac_cho(bo)
    assert b["trang_thai"] == "xong" and not b["loi"] and b["usd"] > 0
    ten = _ten(kho)
    for x in ("Chỗ mẫu chưa điền", "Số học sinh lệch: 848 và 849", "Giáo viên trên chuẩn lệch: 05 và 4", "Minh chứng của năm học trước", "Còn 1 chỗ để dấu chấm",
              "Câu viết rộng hơn minh chứng", "Bỏ sót tồn tại đã ghi nhận"):
        assert x in ten, (x, ten)
    assert "Chỗ AI tự bịa ra" not in ten and any(x.startswith("Ảnh trùng") for x in ten)
    assert not any("820" in x or "120" in x for x in ten)                         # số của một hoạt động không so với tổng
    cu = next(x for x in ds if x["loai"] == "nam_cu")
    assert len(cu["noi"]) == 2 and cu["o_dau"] == ["MC-03"]
    s.quyet(bo, next(x["id"] for x in ds if x["ten"].startswith("Giáo viên trên chuẩn")), "bo_qua", "Người thử")
    theo = {t["ten"]: t["id"] for t in s.cac_tep(bo) if t["vai"] == "nop"}
    for p in (kho["goc"] / "nop-da-sua").iterdir():
        s.them_tep(bo, "nop", p.name, p.read_bytes(), thay=theo[p.name])
    s.bat_dau(bo, chay_nen=False)
    xong = _ten(kho, ("da_sua",))
    for x in ("Chỗ mẫu chưa điền", "Số học sinh lệch: 848 và 849", "Câu viết rộng hơn minh chứng", "Bỏ sót tồn tại đã ghi nhận"):
        assert x in xong, (x, xong)
    assert _ten(kho, ("bo_qua",)) == ["Giáo viên trên chuẩn lệch: 05 và 4"] and s.dem(s.cac_cho(bo))["da_sua"] >= 4
    ten_tep, w = s.tao_word(bo)
    assert ten_tep.endswith(".docx") and w[:2] == b"PK"
    s.xoa(bo)
    assert not s.lay(bo) and not s.cac_cho(bo)


@tc("BM7")
def test_ban_quet_va_ten_hs(kho):
    """Bản quét đọc bằng Tesseract; tên học sinh trong bản quét được báo, không hiện ra, không tới AI."""
    from app.kho import ocr
    if not ocr.co_ocr():
        pytest.skip("máy không có Tesseract")
    s, bo = kho["soat"], kho["bo"]
    s.bat_dau(bo, chay_nen=False)
    hs = [x for x in s.cac_cho(bo) if x["loai"] == "ten_hs"]
    assert len(hs) == 1 and hs[0]["muc"] == "sua" and "Thử" not in json.dumps(hs, ensure_ascii=False, default=str)
    gui = "\n".join(kho["nhac"])
    assert "Nguyễn Văn Thử" not in gui and "Trần Thị Mẫu" not in gui and "HS-????" in gui
    x = next(x for x in s.cac_cho(bo) if x["ten"].startswith("Ngày đoàn kiểm tra"))
    assert x["muc"] == "sua" and x["noi"][1]["trang"] == 1 and "05/11/2026" in x["de_nghi"]["moi"]


@tc("BM3")
def test_kiem_loi_ai(kho):
    """Lời trích sai, hai giá trị giống nhau, câu kết luận Đạt, đề nghị có số lạ: chương trình đều chặn."""
    s, bo = kho["soat"], kho["bo"]
    s._doc_tat_ca(bo)
    ds = s.cac_tep(bo, True)
    t = next(t for t in ds if t["ten"].startswith("477"))
    theo = {x["id"]: x for x in ds}
    a = {"tep": f"T{t['id']}", "trich": "toàn trường có 28 lớp, 849 học sinh", "gia_tri": "849"}
    goc = {"loai": "lech", "ten": "Số học sinh lệch nhau", "chi_tiet": "", "trich": [a, {**a, "trich": "Có 820 học sinh tham gia bán trú", "gia_tri": "820"}]}
    assert s._kiem(goc, theo, set(), 1)["muc"] == "sua"
    assert not s._kiem({**goc, "trich": [a, a]}, theo, set(), 1)
    assert not s._kiem({**goc, "trich": [a, {**a, "trich": "có 900 học sinh toàn trường"}]}, theo, set(), 1)
    assert not s._kiem({**goc, "chi_tiet": "Vì vậy tiêu chí này không đạt."}, theo, set(), 1)
    assert not s._kiem({**goc, "de_nghi": {"tep": a["tep"], "cu": a["trich"], "moi": "toàn trường có 28 lớp, 900 học sinh"}}, theo, set(), 1)["de_nghi"]


@tc("BM1")
def test_quyen_trang_soat(gv, bgh):
    """Giáo viên không vào được trang Soát trước khi nộp; BGH vào được."""
    assert gv.get("/soat-truoc-khi-nop").status_code == 403 and gv.get("/soat-truoc-khi-nop/moi").status_code == 403 and gv.post("/soat-truoc-khi-nop/moi", data={"ten": "x", "nam_hoc": "2026-2027"}).status_code == 403
    r = bgh.get("/soat-truoc-khi-nop")
    assert r.status_code == 200 and "Soát bộ hồ sơ mới" in r.text
    r = bgh.get("/soat-truoc-khi-nop/moi")
    assert r.status_code == 200 and "Bắt đầu soát" in r.text


@tc("BM3")
def test_ai_hong_giua_chung(kho, monkeypatch):
    """Một phần AI lỗi: giữ kết quả phần khác, lần sau chỉ đọc lại phần hỏng."""
    from app.kho import ai
    s, bo, that, dem = kho["soat"], kho["bo"], ai.goi, []

    def goi(nhac, phu=None, toi_da=None):
        dem.append(nhac)
        if len(dem) == 1:
            raise RuntimeError("quá tải")
        return that(nhac, phu, toi_da)
    monkeypatch.setattr(ai, "goi", goi)
    s.bat_dau(bo, chay_nen=False)
    lan_1 = len(dem)
    assert lan_1 > 1 and "chưa đọc được 1/" in s.lay(bo)["loi"]
    s.bat_dau(bo, chay_nen=False)
    assert len(dem) == lan_1 + 1 and not s.lay(bo)["loi"]
    s.bat_dau(bo, chay_nen=False)
    assert len(dem) == lan_1 + 1                     # không có tệp mới thì không gọi AI


@tc("CL3")
def test_hai_ban_quet_cung_luc(tmp_path):
    """Hai người cùng nạp bản quét: Tesseract không được tranh lõi máy (từng kẹt hơn 60 giây một trang, đúng ra dưới 2 giây)."""
    import threading
    import time

    import pypdfium2
    import tao_ho_so_soat
    from app.kho import ocr
    if not ocr.co_ocr():
        pytest.skip("máy không có Tesseract")
    p = str(tmp_path / "q.pdf")
    tao_ho_so_soat.quet(p, [[f"Nội dung {j} thống nhất phân công giáo viên thực hiện hoạt động" for j in range(25)]])
    anh, ra = pypdfium2.PdfDocument(p)[0].render(scale=300 / 72).to_pil(), []
    luong = [threading.Thread(target=lambda: ra.append(ocr._doc(anh)), daemon=True) for _ in range(2)]
    t = time.time()
    for x in luong:
        x.start()
    for x in luong:
        x.join(30)
    assert len(ra) == 2 and time.time() - t < 30


@tc("BM3")
def test_ai_tra_loi_bi_cat(kho, monkeypatch):
    """AI bị cắt giữa chừng (đo thật 24/12: 9 tệp vượt 8.000 token ra): báo chưa đọc xong, không hiện lời yên tâm."""
    from app.kho import ai
    s, bo, tran = kho["soat"], kho["bo"], []

    def goi(nhac, phu=None, toi_da=None):
        tran.append(toi_da)
        return '{"cho": [{"loai": "lech", "ten": "', {"nguon": "claude", "mo_hinh": "gia", "token_vao": 9, "token_ra": 9, "bi_cat": True}
    monkeypatch.setattr(ai, "goi", goi)
    s.bat_dau(bo, chay_nen=False)
    assert min(tran) >= 24000 and "AI chưa đọc được" in s.lay(bo)["loi"]


@tc("BM3")
def test_ngoac_vuong_trong_ban_quet():
    """Bản quét đọc dấu ] thành |: vẫn bắt được chỗ mẫu chưa điền; vạch kẻ bảng thì không báo nhầm."""
    from app.kho import soat
    def tim(chu):
        return [x["chi_tiet"] for x in soat.soat_cho_trong([{"id": 1, "vai": "nop", "ten": "a.pdf", "trang": [[4, chu]]}])]
    assert len(tim("phụ huynh qua [kênh: website trường, Zalo nhóm lớp,\nhọp CMHS... |.\n(Minh chứng MC-13)")) == 1
    assert len(tim("phụ huynh qua [kênh: website trường, họp CMHS...].")) == 1
    assert not tim("[Trực tiếp theo dõi, điều phối | Thường xuyên | định kỳ")
