"""GĐ10: Bé Mây hỏi dữ liệu trường bằng SQL do AI viết. Kiểm phần chương trình (không gọi AI thật)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.kho import hoi_sql  # noqa: E402

N = "2026-2027"


@pytest.mark.tieu_chi("BM7")
@pytest.mark.parametrize("sql", [
    "DELETE FROM dl_giao_vien",
    f"SELECT * FROM tai_khoan WHERE nam_hoc = '{N}'",
    f"SELECT * FROM dl_giao_vien WHERE nam_hoc = '{N}'; DROP TABLE dl_lop",
    f"SELECT * FROM sqlite_master WHERE nam_hoc = '{N}'",
    f"SELECT * FROM dl_lop WHERE nam_hoc = '{N}' -- chú thích",
])
def test_chan_sql_nguy_hiem(sql):
    with pytest.raises(ValueError):
        hoi_sql.kiem_sql(sql, N)


def test_cho_phep_select_va_with():
    hoi_sql.kiem_sql(f"SELECT COUNT(*) FROM dl_giao_vien WHERE nam_hoc = '{N}'", N)
    hoi_sql.kiem_sql(f"WITH s AS (SELECT lop, COUNT(*) n FROM dl_hoc_sinh WHERE nam_hoc = '{N}' GROUP BY lop) "
                     "SELECT lop FROM s WHERE n = (SELECT MAX(n) FROM s)", N)


def test_dien_mau_cau_tra_loi():
    assert hoi_sql._dien("Có {so} giáo viên nam.", ["COUNT(*)"], [(5,)], 5) == "Có 5 giáo viên nam."
    assert hoi_sql._dien("Lớp 2/1 có {so_nu} em nữ, GVCN là {gvcn}.", ["so_nu", "gvcn"], [(17, "Cô A")], 1) \
        == "Lớp 2/1 có 17 em nữ, GVCN là Cô A."
    assert hoi_sql._dien("Gồm: {ds}.", ["ho_ten"], [("A",), ("B",)], 2) == "Gồm: A; B."


@pytest.mark.parametrize("cau,ho_so", [
    ("Lớp 5/2 có bao nhiêu em?", False), ("Hiệu trưởng tên gì?", False),
    ("460/KH-ĐĐ", True), ("Báo cáo sơ kết thư viện 2025-2026", True), ("kế hoạch năm học", True),
])
def test_phan_biet_cau_ho_so(cau, ho_so):
    assert hoi_sql.la_cau_ho_so(cau) is ho_so


def test_chuong_trinh_tu_loc_nam_hoc():
    """AI quên năm học thì chương trình tự thêm (13/12: Haiku quên 6/20 câu)."""
    s = hoi_sql.kiem_sql("SELECT COUNT(*) FROM dl_giao_vien WHERE gioi_tinh = 'Nam'", N)
    assert f"(SELECT * FROM dl_giao_vien WHERE nam_hoc = '{N}') AS dl_giao_vien" in s
    s = hoi_sql.kiem_sql("SELECT h.lop, l.gvcn FROM dl_hoc_sinh h JOIN dl_lop AS l ON l.ten_lop = h.lop", N)
    assert "AS h JOIN" in s and s.endswith("AS l ON l.ten_lop = h.lop")
    s = hoi_sql.kiem_sql("SELECT dl_lop.gvcn FROM dl_lop, dl_hoc_sinh WHERE dl_lop.ten_lop = dl_hoc_sinh.lop", N)
    assert s.count(f"nam_hoc = '{N}'") == 2 and s.startswith("SELECT dl_lop.gvcn FROM")
