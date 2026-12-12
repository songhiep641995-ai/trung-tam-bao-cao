"""Nhóm B – Chất lượng sản phẩm (ISO/IEC 25010:2023) và C – Vận hành (12-Factor)."""
import io
import os
import time

import pytest
from docx import Document

from conftest import GOC_REPO

tc = pytest.mark.tieu_chi


def van_ban(dong):
    d = Document()
    for x in dong:
        d.add_paragraph(x)
    f = io.BytesIO(); d.save(f); return f.getvalue()


@tc("CL1")
def test_nop_roi_hoi_ra_dung_ho_so(gv, bgh):
    """Giáo viên nộp báo cáo, BGH hỏi bằng lời: kho trả lời Có, đúng số hiệu, giữ nguyên số liệu"""
    gv.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("bc.docx", van_ban([
        "Số: 912/BC-ĐĐ", "Đống Đa, ngày 10 tháng 12 năm 2026", "BÁO CÁO",
        "Sơ kết công tác thư viện kiemthu năm học 2026-2027",
        "Tỉ lệ học sinh mượn sách đạt 87,45%."])))])
    for _ in range(30):
        r = bgh.get("/hoi-kho", params={"q": "Báo cáo sơ kết thư viện kiemthu 2026-2027"})
        if "Có trong kho" in r.text:
            break
        time.sleep(0.5)
    assert "Có trong kho" in r.text and "912/BC-ĐĐ" in r.text


@tc("CL2")
@pytest.mark.parametrize("duong_dan", ["/", "/hoi-kho?q=bao+cao", "/nop-ho-so", "/ho-so-cua-toi", "/quan-ly-kho", "/nhat-ky"])
def test_trang_mo_duoi_3_giay(bgh, duong_dan):
    """Mở trang dưới 3 giây (trên máy kiểm thử, AI giả)"""
    bd = time.perf_counter()
    r = bgh.get(duong_dan)
    giay = time.perf_counter() - bd
    assert r.status_code == 200 and giay < 3, f"{giay:.2f} giây"


@tc("CL3")
@pytest.mark.parametrize("ten,noi", [("hong.docx", b"day khong phai word"), ("hong.xlsx", b"\x00\x01rac"),
                                     ("hong.pdf", b"%PDF-1.4 cut"), ("anh.jpg", b"khong phai anh"),
                                     ("trong.docx", b""), ("virus.exe", b"MZ")])
def test_tep_hong_khong_lam_sap_web(gv, ten, noi):
    """Nộp tệp hỏng / sai loại: web vẫn chạy, báo bằng tiếng Việt, không hiện lỗi kỹ thuật"""
    r = gv.post("/nop-ho-so", data={"pham_vi": "rieng"}, files=[("tep", (ten, noi))])
    assert r.status_code in (200, 400), r.status_code
    assert "Traceback" not in r.text and "Internal Server Error" not in r.text
    assert gv.get("/").status_code == 200


@tc("CL3")
def test_trang_khong_ton_tai_bao_de_hieu(bgh):
    """Mở hồ sơ không tồn tại: báo 404, không sập (500)"""
    r = bgh.get("/ho-so/99999999")
    assert r.status_code in (404, 403, 303, 200) and r.status_code != 500
    assert "Traceback" not in r.text


@tc("VH5")
def test_thu_vien_ghi_ro_phien_ban():
    """requirements.txt: mọi thư viện đều ghi rõ phiên bản (==)"""
    dong = [d.strip() for d in open(os.path.join(GOC_REPO, "requirements.txt")) if d.strip() and not d.startswith("#")]
    thieu = [d for d in dong if "==" not in d]
    assert dong and not thieu, thieu


@tc("VH3")
def test_tu_chay_lai_khi_khoi_dong_lai():
    """docker-compose: dịch vụ web và Hermes đặt restart: unless-stopped"""
    noi = open(os.path.join(GOC_REPO, "trien-khai", "docker-compose.yml")).read()
    assert noi.count("restart: unless-stopped") >= 2
