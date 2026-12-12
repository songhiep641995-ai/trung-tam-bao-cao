"""Dữ liệu trường (HS, giáo viên, lớp) và Bé Mây trả lời số liệu.
5 câu hỏi + đáp án do anh Hiệp soạn (12/12/2026, tệp 5-cau-hoi.docx). Dữ liệu dưới đây là dữ liệu giả
dựng sao cho đáp án đúng như dữ liệu thật; khi có tệp thật thì đối chiếu thêm trên web."""
import pytest

tc = pytest.mark.tieu_chi
NAM = "2030-2031"   # năm học riêng cho bài thử, không lẫn dữ liệu khác

GV = [("Ngô Thị Mỹ Linh", "Nữ", "1980-01", "Cán bộ quản lý", "Cán bộ quản lý"),
      ("Trần Văn Hùng", "Nam", "1975-03", "Cán bộ quản lý", "Cán bộ quản lý"),
      ("Nguyễn Thị Thúy Lan", "Nữ", "1988-06", "Giáo viên", "Tổ trưởng chuyên môn"),
      ("Lê Văn Nam", "Nam", "1990-02", "Giáo viên", "Giáo viên"),
      ("Phạm Văn Tú", "Nam", "1985-09", "Nhân viên", "Nhân viên"),
      ("Đỗ Thị Hà", "Nữ", "1979-11", "Giáo viên", "Tổ trưởng chuyên môn"),
      ("Hoàng Thị Mai", "Nữ", "1981-04", "Cán bộ quản lý", "Cán bộ quản lý")]


@pytest.fixture(scope="module")
def du_lieu(bgh):
    gv = [{"ho_ten": a, "gioi_tinh": b, "ngay_sinh": c, "nam_sinh": c[:4], "vi_tri": e, "chuc_vu": f} for a, b, c, e, f in GV]
    lop = [{"ten_lop": f"{k}/{i}", "khoi": f"Khối {k}", "gvcn": "Nguyễn Thị Thúy Lan" if (k, i) == (1, 2) else f"GV {k}{i}",
            "nn1": "" if (k, i) in ((1, 1), (2, 1)) else "Tiếng Anh"} for k in range(1, 6) for i in range(1, 7)]
    for bang, dong in (("giao_vien", gv), ("lop", lop)):
        r = bgh.post("/du-lieu-truong/nap", json={"bang": bang, "nam_hoc": NAM, "dong": dong})
        assert r.status_code == 200, r.text
    return True


def hoi(bgh, cau):
    r = bgh.get("/tro-ly/hoi", params={"q": f"{cau} năm học {NAM}"}).json()
    assert r["ket_luan"] == "du_lieu" and r["dl"]["trang_thai"] == "xong", r
    return r["dl"]


@tc("CL1")
@pytest.mark.parametrize("cau, dung", [
    ("Số lượng ( có bao nhiêu ) lớp học ngoại ngữ 1 ?", "28 lớp"),
    ("Cô Thúy Lan dạy lớp mấy ?", "lớp 1/2"),
    # 13/12 anh chốt: "giáo viên" = Vị trí việc làm Giáo viên (không tính CBQL, nhân viên) → dữ liệu giả có 1 thầy
    ("Có bao nhiêu giáo viên là Nam ?", ": 1 giáo viên"),
    ("Có bao nhiêu giáo viên là Tổ trưởng chuyên môn là Nam ?", ": 0 giáo viên"),
    ("Có bao nhiêu Nữ là Cán bộ quản lí sinh trước tháng 5 năm 1980 , người đó tên gì ?", "Ngô Thị Mỹ Linh"),
])
def test_5_cau_hoi_cua_anh(bgh, du_lieu, cau, dung):
    """Bé Mây trả đúng đáp án 5 câu hỏi mẫu (chương trình đếm, không gọi AI)"""
    dl = hoi(bgh, cau)
    assert dung in dl["cau_tra_loi"], dl["cau_tra_loi"]
    assert dl["cach"] == "chuong_trinh"


@tc("BM7")
def test_may_chu_tu_choi_ten_hoc_sinh(bgh):
    """Máy chủ từ chối cả lần nạp nếu danh sách HS có cột họ tên / ngày sinh đầy đủ"""
    for cot in ("ho_ten", "ngay_sinh", "ma_dinh_danh"):
        r = bgh.post("/du-lieu-truong/nap", json={"bang": "hoc_sinh", "nam_hoc": NAM,
                                                  "dong": [{"ma": "HS-AB2K", "lop": "1/1", cot: "x"}]})
        assert r.status_code == 400 and "không nhận cột" in r.json()["loi"]


@tc("BM7")
def test_gv_chi_gui_thang_nam_sinh(bgh):
    """Ngày sinh giáo viên chỉ được dạng tháng/năm (anh chọn 12/12), ngày cụ thể ở máy trường"""
    r = bgh.post("/du-lieu-truong/nap", json={"bang": "giao_vien", "nam_hoc": "2031-2032",
                                              "dong": [{"ho_ten": "A B", "ngay_sinh": "1980-01-29"}]})
    assert r.status_code == 400
