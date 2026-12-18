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
    r = qt.get("/mau-bao-cao")
    assert r.status_code == 200 and "Tải mẫu mới" in r.text
    with open(kho / "mau" / "mau-so-ket.docx", "rb") as f:
        r = qt.post("/mau-bao-cao/moi", data={"ten": "Sơ kết thử", "nam_hoc": "2026-2027"},
                    files={"tep": ("mau-so-ket.docx", f, "application/octet-stream")})
    assert r.status_code == 200 and "/mau-bao-cao/" in str(r.url)
    for _ in range(60):
        r = qt.get(str(r.url))
        if "AI đang đọc" not in r.text:
            break
        time.sleep(1)
    assert "Ô trong mẫu" in r.text and "Tổng số lớp" in r.text and "AI hỏi" in r.text
