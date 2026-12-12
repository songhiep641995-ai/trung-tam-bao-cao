"""Nhóm A – Bảo mật (OWASP Top 10:2025, ASVS 5.0)."""
import os
import re
import sqlite3
import subprocess

import httpx
import pytest

from conftest import GOC_REPO, MK, TAI_KHOAN, dung_web

tc = pytest.mark.tieu_chi

# Trang chỉ BGH/quản trị được vào (giáo viên phải bị chặn)
CHI_QUAN_LY = ["/giao-viec", "/tien-do", "/cho-duyet", "/kho", "/quan-ly-kho", "/nhat-ky",
               "/tro-ly/so-lieu?q=so+luong"]
# Trang chỉ quản trị được vào (BGH cũng bị chặn)
CHI_QUAN_TRI = ["/tai-khoan", "/danh-sach-hs"]
# Mọi trang cần đăng nhập
CAN_DANG_NHAP = ["/", "/nop-ho-so", "/ho-so-cua-toi", "/hoi-kho", "/doi-mat-khau", "/tro-ly/hoi?q=a"] \
    + CHI_QUAN_LY + CHI_QUAN_TRI


def bi_chan(r):
    return r.status_code in (401, 403) or (r.status_code in (302, 303, 307) and "/dang-nhap" in r.headers.get("location", ""))


@tc("BM1")
@pytest.mark.parametrize("duong_dan", CAN_DANG_NHAP)
def test_chua_dang_nhap_bi_chan(khach, duong_dan):
    """Chưa đăng nhập: mọi trang đều đưa về trang đăng nhập"""
    r = khach.get(duong_dan)
    assert bi_chan(r), f"{duong_dan} trả {r.status_code}"


@tc("BM1")
@pytest.mark.parametrize("duong_dan", CHI_QUAN_LY + CHI_QUAN_TRI)
def test_giao_vien_bi_chan(gv, duong_dan):
    """Giáo viên gõ thẳng địa chỉ trang quản lý: bị chặn (403)"""
    r = gv.get(duong_dan, follow_redirects=False)
    assert r.status_code == 403, f"{duong_dan} trả {r.status_code}"


@tc("BM1")
@pytest.mark.parametrize("duong_dan", CHI_QUAN_TRI)
def test_bgh_bi_chan_trang_quan_tri(bgh, duong_dan):
    """BGH gõ thẳng trang quản trị tài khoản / danh sách HS: bị chặn (403)"""
    assert bgh.get(duong_dan, follow_redirects=False).status_code == 403


@tc("BM1")
def test_giao_vien_khong_tao_duoc_tai_khoan(gv):
    """Giáo viên gửi form tạo tài khoản quản trị: bị chặn"""
    r = gv.post("/tai-khoan", data={"ten": "ke_gian", "ho_ten": "x", "vai_tro": "quan_tri", "mk": MK, "mk2": MK},
                follow_redirects=False)
    assert r.status_code == 403


@tc("BM1")
def test_quan_tri_vao_duoc(qt):
    """Quản trị vào được trang Tài khoản (kiểm tra ngược: không chặn nhầm người đúng quyền)"""
    assert qt.get("/tai-khoan").status_code == 200


@tc("BM1")
def test_api_can_khoa(web):
    """Cổng /api/hoi cho Hermes: thiếu khóa hoặc sai khóa bị từ chối"""
    goc = web["goc"]
    assert httpx.get(goc + "/api/hoi?q=a").status_code == 401
    assert httpx.get(goc + "/api/hoi?q=a", headers={"Authorization": "Bearer sai"}).status_code == 401


@tc("BM2")
def test_mat_khau_duoc_bam(web):
    """Cột mật khẩu trong CSDL là chuỗi băm scrypt, không có mật khẩu thật"""
    with sqlite3.connect(os.path.join(web["thu_muc"], "web.sqlite3")) as c:
        ds = [r[0] for r in c.execute("SELECT mat_khau_bam FROM tai_khoan")]
    assert ds, "Không thấy tài khoản nào"
    for h in ds:
        assert h.startswith("scrypt$") and MK not in h


@tc("BM3")
def test_khong_co_khoa_bi_mat_trong_code():
    """Không có khóa API / khóa riêng / mật khẩu thật trong các tệp trên GitHub"""
    tep = subprocess.run(["git", "ls-files"], cwd=GOC_REPO, capture_output=True, text=True).stdout.split()
    mau = {
        "khóa Google": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
        "khóa OpenRouter/OpenAI": re.compile(r"sk-(or-v1-)?[0-9A-Za-z]{32,}"),
        "khóa GitHub": re.compile(r"gh[pousr]_[0-9A-Za-z]{36}"),
        "khóa riêng": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
        "khóa Fernet/phiên gán cứng": re.compile(r"(KHOA_HS|KHOA_PHIEN|API_KEY)\s*=\s*['\"][A-Za-z0-9_\-]{30,}"),
    }
    thay = []
    for t in tep:
        if t.startswith("kiem-thu/"):
            continue
        try:
            noi = open(os.path.join(GOC_REPO, t), encoding="utf-8", errors="ignore").read()
        except (IsADirectoryError, FileNotFoundError):
            continue
        thay += [f"{ten} trong {t}" for ten, m in mau.items() if m.search(noi)]
    assert any(t == ".env" for t in tep) is False, ".env đang nằm trên GitHub"
    assert not thay, "; ".join(thay)


TAN_CONG = ["' OR 1=1 --", "\" OR \"1\"=\"1", "'; DROP TABLE tai_khoan; --", "<script>alert(1)</script>", "%' --"]


@tc("BM4")
@pytest.mark.parametrize("chuoi", TAN_CONG)
def test_o_tim_kiem_khong_bi_loi_dung(bgh, qt, chuoi):
    """Gõ chuỗi phá CSDL / chèn mã vào ô tìm kiếm: không lỗi, không lộ dữ liệu, không chạy mã"""
    for duong_dan, ten in [("/hoi-kho", "q"), ("/kho", "tim"), ("/quan-ly-kho", "tim"), ("/nhat-ky", "hanh_dong")]:
        r = bgh.get(duong_dan, params={ten: chuoi})
        assert r.status_code == 200, f"{duong_dan} trả {r.status_code}"
        assert "Traceback" not in r.text and "sqlite3" not in r.text
        assert "<script>alert(1)</script>" not in r.text, f"{duong_dan} in nguyên mã script ra trang"
    assert qt.get("/tai-khoan").status_code == 200   # bảng tài khoản vẫn còn


@tc("BM5")
def test_cookie_phien_an_toan(gemma_gia):
    """Cookie đăng nhập: chỉ gửi qua HTTPS (Secure), JavaScript không đọc được (HttpOnly), chặn trang lạ (SameSite), hết hạn sau 8 giờ"""
    goc, p, _ = dung_web(chi_https="1")
    try:
        r = httpx.post(goc + "/dang-nhap", data={"ten": TAI_KHOAN["bgh"], "mk": MK})
        ck = r.headers.get("set-cookie", "").lower()
        assert "secure" in ck and "httponly" in ck and "samesite=strict" in ck, ck
        m = re.search(r"max-age=(\d+)", ck)
        assert m and int(m.group(1)) <= 8 * 3600
    finally:
        p.terminate()


@tc("BM5")
def test_dang_xuat_xoa_phien(web):
    """Đăng xuất xong, trình duyệt không còn vào được trang trong"""
    c = httpx.Client(base_url=web["goc"], follow_redirects=True, timeout=30)
    c.post("/dang-nhap", data={"ten": TAI_KHOAN["bgh"], "mk": MK})
    assert c.get("/", follow_redirects=False).status_code == 200
    c.post("/dang-xuat")
    assert bi_chan(c.get("/", follow_redirects=False))


@tc("BM5")
@pytest.mark.xfail(strict=True, reason="Phiên lưu trong cookie có chữ ký: ai chép được cookie cũ vẫn dùng được tới 8 giờ dù đã đăng xuất. Cần lưu phiên phía máy chủ.")
def test_cookie_cu_vo_hieu_sau_dang_xuat(web):
    """Cookie cũ bị chép trước khi đăng xuất thì không dùng lại được"""
    c = httpx.Client(base_url=web["goc"], follow_redirects=True, timeout=30)
    c.post("/dang-nhap", data={"ten": TAI_KHOAN["bgh"], "mk": MK})
    cu = dict(c.cookies)
    c.post("/dang-xuat")
    k = httpx.Client(base_url=web["goc"], cookies=cu, timeout=30)
    assert bi_chan(k.get("/", follow_redirects=False))


@tc("BM5")
def test_tai_khoan_bi_khoa_mat_quyen_ngay(web, qt):
    """Quản trị khóa một tài khoản đang đăng nhập: người đó bị đẩy ra ngay"""
    ten = "gv_se_khoa"
    qt.post("/tai-khoan", data={"ten": ten, "ho_ten": "GV sẽ khóa", "vai_tro": "giao_vien", "mk": MK, "mk2": MK})
    c = httpx.Client(base_url=web["goc"], follow_redirects=True, timeout=30)
    c.post("/dang-nhap", data={"ten": ten, "mk": MK})
    assert c.get("/", follow_redirects=False).status_code == 200
    with sqlite3.connect(os.path.join(web["thu_muc"], "web.sqlite3")) as db:
        tk_id = db.execute("SELECT id FROM tai_khoan WHERE ten_dang_nhap=?", (ten,)).fetchone()[0]
        db.execute("UPDATE tai_khoan SET hoat_dong=0 WHERE id=?", (tk_id,))
    assert bi_chan(c.get("/", follow_redirects=False))


@tc("BM5")
def test_chan_doan_mat_khau(gemma_gia):
    """Gõ sai mật khẩu 5 lần: bị khóa 15 phút, kể cả lần 6 gõ đúng"""
    goc, p, _ = dung_web()
    try:
        c = httpx.Client(base_url=goc, follow_redirects=True, timeout=30)
        for _ in range(5):
            c.post("/dang-nhap", data={"ten": TAI_KHOAN["bgh"], "mk": "sai-mat-khau"})
        r = c.post("/dang-nhap", data={"ten": TAI_KHOAN["bgh"], "mk": MK})
        assert "Sai quá nhiều lần" in r.text
    finally:
        p.terminate()


@tc("BM8")
@pytest.mark.xfail(strict=True, reason="Đăng nhập sai chưa được ghi vào Nhật ký, quản trị không biết có người dò mật khẩu.")
def test_dang_nhap_sai_duoc_ghi_nhat_ky(web, qt):
    """Đăng nhập sai được ghi vào Nhật ký để quản trị biết"""
    httpx.post(web["goc"] + "/dang-nhap", data={"ten": "ke-do-mat-khau", "mk": "x"})
    assert "ke-do-mat-khau" in qt.get("/nhat-ky").text


@tc("BM6")
def test_thu_vien_khong_co_lo_hong():
    """Quét lỗ hổng các thư viện trong requirements.txt (pip-audit, dữ liệu lỗ hổng PyPI/OSV)"""
    import shutil
    lenh = shutil.which("pip-audit")
    if not lenh:
        pytest.skip("Máy này chưa cài pip-audit (GitHub có cài)")
    r = subprocess.run([lenh, "-r", os.path.join(GOC_REPO, "requirements.txt"), "--progress-spinner", "off"],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, (r.stdout + r.stderr)[-500:]
