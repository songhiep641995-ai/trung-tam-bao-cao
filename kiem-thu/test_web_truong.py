"""GĐ11.1 – Đọc Tin tức sự kiện của website trường, tải ảnh về kho.
Thử trên website trường GIẢ (thu-nghiem/web_truong_gia.py) dựng theo khung HTML của web thật, to hơn thật:
96 tin, nhiều tin 60 ảnh (web thật ~65 tin, nhiều nhất 51 ảnh)."""
import os
import sqlite3
import subprocess
import sys
import time

import httpx
import pytest

from conftest import GOC_REPO, KET_QUA, cong_trong, cho, dang_nhap, dung_web

sys.path.insert(0, GOC_REPO)
tc = pytest.mark.tieu_chi
SO_BAI = 96


@pytest.fixture(scope="module")
def web_gia():
    cong = cong_trong()
    p = subprocess.Popen([sys.executable, os.path.join(GOC_REPO, "thu-nghiem", "web_truong_gia.py"), str(cong), str(SO_BAI)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    goc = f"http://127.0.0.1:{cong}"
    cho(goc + "/dem")
    yield goc
    p.terminate()


@pytest.fixture(scope="module")
def web_doc(web_gia):
    goc, p, thu_muc = dung_web(them_env={"WEB_TRUONG_URL": web_gia, "WEB_TRUONG_NGHI": "0"})
    yield {"goc": goc, "thu_muc": thu_muc}
    p.terminate(); p.wait(10)


def doc_xong(c, giay=240):
    het = time.time() + giay
    while time.time() < het:
        t = c.get("/so-su-kien/trang-thai").json()
        if not t["dang_chay"]:
            return t
        time.sleep(1)
    raise AssertionError("Đọc website trường quá lâu")


def csdl(thu_muc):
    c = sqlite3.connect(os.path.join(thu_muc, "kho", "kho.db"))
    c.row_factory = sqlite3.Row
    return c


@tc("CL1")
def test_doc_mot_trang_tin_that():
    """Đọc đúng tiêu đề, ngày đăng, đoạn mở, chữ và ảnh của một trang tin theo khung web thật"""
    from app.kho import web_truong as w
    import importlib.util
    spec = importlib.util.spec_from_file_location("gia", os.path.join(GOC_REPO, "thu-nghiem", "web_truong_gia.py"))
    gia = importlib.util.module_from_spec(spec); spec.loader.exec_module(gia)
    t = w.doc_tin(gia.trang_tin(1, "http://a"), "http://a/tin")
    assert t["tieu_de"] == gia.tieu_de(1)
    assert t["ngay_dang"] == "2026-02-02 08:01"
    assert "1.318 cuốn sách" in t["noi_dung"] and "92,35%" in t["noi_dung"]   # giữ nguyên số như bản gốc
    assert t["mo_dau"].startswith("Ngày 2 tháng 2,")
    assert len(t["anh"]) == 60 and all("?" not in a for a in t["anh"])       # bỏ ảnh lặp và ?w=800
    assert not any("dai-dien" in a or "/Images/" in a or "khong-lay" in a for a in t["anh"])
    # tin chỉ có video: lấy ảnh đại diện; thông báo kèm PDF: không có ảnh, có tệp
    t6 = w.doc_tin(gia.trang_tin(6, "http://a"), "http://a/tin")
    assert [a.rsplit("/", 1)[1] for a in t6["anh"]] == ["dai-dien.jpg"] and t6["so_video"] == 1
    t4 = w.doc_tin(gia.trang_tin(4, "http://a"), "http://a/tin")
    assert t4["anh"] == [] and t4["co_tep"]


@tc("CL1")
def test_doc_ca_website_va_luu_anh(web_doc, web_gia):
    """Bấm "Đọc lại ngay": đọc đủ 96 tin, lưu mọi ảnh (gốc + ảnh nhỏ) vào kho, ghi lỗi ảnh hỏng mà không dừng"""
    qt = dang_nhap(web_doc["goc"], "quan_tri")
    r = qt.post("/so-su-kien/doc-lai")
    assert "Đã bắt đầu" in r.text
    t = doc_xong(qt)
    db = csdl(web_doc["thu_muc"])
    assert db.execute("SELECT COUNT(*) FROM tin_web").fetchone()[0] == SO_BAI - 1   # tin số 7 báo 404 lần đầu
    import importlib.util
    spec = importlib.util.spec_from_file_location("gia", os.path.join(GOC_REPO, "thu-nghiem", "web_truong_gia.py"))
    gia = importlib.util.module_from_spec(spec); spec.loader.exec_module(gia)
    tong_anh = sum(gia.so_anh(i) if gia.so_anh(i) > 0 else (1 if gia.so_anh(i) == -1 else 0)
                   for i in range(SO_BAI) if i != 7)
    assert db.execute("SELECT COUNT(*) FROM anh_web").fetchone()[0] == tong_anh
    da_luu = db.execute("SELECT COUNT(*) FROM anh_web WHERE duong_dan IS NOT NULL").fetchone()[0]
    assert da_luu == tong_anh - 1 == t["anh_moi"]        # chỉ ảnh 3 của tin số 5 hỏng
    assert t["so_loi"] == 2                               # ảnh hỏng + tin 404
    for a in db.execute("SELECT duong_dan, duong_dan_nho FROM anh_web WHERE duong_dan IS NOT NULL LIMIT 50"):
        for d in a:
            with open(os.path.join(web_doc["thu_muc"], "kho", d), "rb") as f:
                assert f.read(3) == b"\xff\xd8\xff"
    # Trang hiện đúng số và ảnh nhỏ xem được
    trang = qt.get("/so-su-kien").text
    assert "Tin có ảnh hoạt động" in trang and "/anh-web/" in trang
    anh_id = db.execute("SELECT id FROM anh_web WHERE duong_dan IS NOT NULL").fetchone()[0]
    r = qt.get(f"/anh-web/{anh_id}?nho=1")
    assert r.status_code == 200 and r.content[:3] == b"\xff\xd8\xff"
    assert len(r.content) < len(qt.get(f"/anh-web/{anh_id}").content)   # ảnh nhỏ nhẹ hơn ảnh gốc

    # Lượt hai: không tải lại ảnh đã có, chỉ đọc tin còn thiếu và thử lại ảnh lỗi
    dem_truoc = httpx.get(web_gia + "/dem").json()["anh"]
    qt.post("/so-su-kien/doc-lai")
    t2 = doc_xong(qt)
    dem_sau = httpx.get(web_gia + "/dem").json()["anh"]
    assert db.execute("SELECT COUNT(*) FROM tin_web").fetchone()[0] == SO_BAI
    so_anh_7 = gia.so_anh(7)
    assert t2["anh_moi"] == so_anh_7 and dem_sau - dem_truoc == 2 * so_anh_7 + 3   # 24 ảnh (gốc + nhỏ) + ảnh hỏng thử 3 lần
    db.close()


@tc("BM1")
def test_phan_quyen_so_su_kien(web_doc):
    """Giáo viên không vào được Sổ sự kiện, không bấm đọc được; ảnh cần đăng nhập; không đọc được tệp ngoài thư mục ảnh"""
    gv = dang_nhap(web_doc["goc"], "giao_vien")
    assert gv.get("/so-su-kien").status_code == 403
    assert gv.post("/so-su-kien/doc-lai").status_code == 403
    khach = httpx.Client(base_url=web_doc["goc"], follow_redirects=False)
    assert khach.get("/anh-web/1").status_code in (302, 303)
    db = csdl(web_doc["thu_muc"])
    db.execute("UPDATE anh_web SET duong_dan='../kho.db' WHERE id=1"); db.commit(); db.close()
    assert gv.get("/anh-web/1").status_code == 404


@tc("GD1")
def test_chup_trang_so_su_kien(web_doc):
    """Chụp trang Sổ sự kiện (thẻ Kế hoạch & ảnh minh chứng) sau khi đọc web trường giả"""
    from playwright.sync_api import sync_playwright
    os.makedirs(os.path.join(KET_QUA, "anh"), exist_ok=True)
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:   # máy chỉ có sẵn Chromium hệ thống
            b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        trang = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
        trang.goto(web_doc["goc"] + "/dang-nhap")
        trang.fill("input[name=ten]", "qt_thu"); trang.fill("input[name=mk]", "mat-khau-thu-123")
        trang.click("button")
        trang.goto(web_doc["goc"] + "/so-su-kien")
        trang.evaluate("document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager')")
        trang.wait_for_load_state("networkidle")
        trang.wait_for_timeout(500)
        trang.screenshot(path=os.path.join(KET_QUA, "anh", "so-su-kien-anh-minh-chung.png"), full_page=True)
        assert trang.locator("table.bang-tin tr").count() == 21   # 20 tin một trang + tiêu đề
        b.close()
