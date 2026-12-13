"""Đọc số hiệu + tiêu đề từ bản quét OCR (lỗi cần sửa số 4, 5 – hồ sơ 361-KH)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.kho.dat_ten import dat_ten, doc  # noqa: E402

TEN_TEP = "361-KH tổ chức Chuyên đề Em làm quen với thư viện dành cho học sinh lớp 1 năm học 2026-2027.signed.pdf"
DAU = ("UBND PHƯỜNG TÂN HÒA CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
       "TRƯỜNG TIỂU HỌC ĐỐNG ĐA Độc lập - Tự do - Hạnh phúc\n")
THAN = ("KẾ HOẠCH\nTổ chức Chuyên đề: “Em làm quen với thư viện”\n"
        "dành cho học sinh lớp 1 Năm học 2026 - 2027\n"
        "_ Căn cứ Kế hoạch sỐ 302/KH-ĐĐ ngày 20 tháng 8 năm 2026 của Trường\n")
TIEU_DE = "Kế hoạch tổ chức Chuyên đề: “Em làm quen với thư viện” dành cho học sinh lớp 1 Năm học 2026 - 2027"


def test_so_viet_hoa_ocr():
    k = doc(DAU + "SỐ: 361/KH-ĐĐ Tân Hòa, ngày 10 tháng 9 năm 2026\n" + THAN, TEN_TEP)
    assert k["so_hieu"] == "361/KH-ĐĐ" and k["tieu_de"] == TIEU_DE
    assert dat_ten(k)[0].startswith("361/KH-ĐĐ Kế hoạch tổ chức")


def test_ocr_mat_so_hieu_lay_tu_ten_tep():
    # Bản quét không đọc được dòng "Số:" → số từ tên tệp, cơ quan từ "302/KH-ĐĐ" trong bài; không lấy nhầm 302.
    k = doc(DAU + THAN, TEN_TEP)
    assert k["so_hieu"] == "361/KH-ĐĐ" and k["tieu_de"] == TIEU_DE


def test_van_ban_duoc_nhac_toi_khong_phai_so_hieu():
    k = doc("KẾ HOẠCH\nTổ chức ngày hội đọc sách\nThực hiện Kế hoạch số 432/KH-ĐĐ của Trường\n", "ke-hoach.pdf")
    assert k["so_hieu"] is None and k["tieu_de"] == "Kế hoạch tổ chức ngày hội đọc sách"


def test_mau_cu_van_dung():
    k = doc("Số: 460/KH-ĐĐ\nKẾ HOẠCH\nTỔ CHỨC NGÀY HỘI ĐỌC SÁCH\nNĂM HỌC 2026-2027\nCăn cứ", "x.pdf")
    assert k["so_hieu"] == "460/KH-ĐĐ" and k["tieu_de"] == "Kế hoạch tổ chức ngày hội đọc sách năm học 2026-2027"
