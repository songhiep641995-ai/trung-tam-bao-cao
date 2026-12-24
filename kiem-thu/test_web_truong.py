"""GĐ11.1 – Đọc Tin tức sự kiện của website trường, chỉ giữ link ảnh.
Thử trên website trường GIẢ (thu-nghiem/web_truong_gia.py) dựng theo khung HTML của web thật, to hơn thật:
96 tin, nhiều tin 60 ảnh (web thật ~65 tin, nhiều nhất 51 ảnh)."""
import json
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


def _gia():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gia", os.path.join(GOC_REPO, "thu-nghiem", "web_truong_gia.py"))
    gia = importlib.util.module_from_spec(spec); spec.loader.exec_module(gia)
    return gia


@tc("CL1")
def test_doc_ca_website_chi_luu_link(web_doc, web_gia):
    """Bấm "Đọc bài mới": đọc đủ 96 tin, giữ link mọi ảnh, KHÔNG tải ảnh nào; bài lỗi thì lượt sau đọc lại"""
    qt = dang_nhap(web_doc["goc"], "quan_tri")
    r = qt.post("/so-su-kien/doc-lai")
    assert "Đã bắt đầu" in r.text
    t = doc_xong(qt)
    db = csdl(web_doc["thu_muc"])
    assert db.execute("SELECT COUNT(*) FROM tin_web").fetchone()[0] == SO_BAI - 1   # tin số 7 báo 404 lần đầu
    gia = _gia()
    tong_anh = sum(gia.so_anh(i) if gia.so_anh(i) > 0 else (1 if gia.so_anh(i) == -1 else 0)
                   for i in range(SO_BAI) if i != 7)
    assert db.execute("SELECT COUNT(*) FROM anh_web WHERE duong_dan IS NULL").fetchone()[0] == tong_anh == t["anh_moi"]
    assert t["so_loi"] == 1 and httpx.get(web_gia + "/dem").json()["anh"] == 0      # không tải ảnh nào về
    assert not os.listdir(os.path.join(web_doc["thu_muc"], "kho", "anh-web"))
    trang = qt.get("/so-su-kien?tab=tin").text
    assert "Ảnh minh chứng" in trang and "/anh-web/" in trang
    assert "Tủ Mây chỉ giữ link" in qt.get("/so-su-kien").text
    a = db.execute("SELECT id, url FROM anh_web").fetchone()
    k = httpx.Client(base_url=web_doc["goc"], cookies=qt.cookies, follow_redirects=False)
    r = k.get(f"/anh-web/{a['id']}?nho=1")
    assert r.status_code == 302 and r.headers["location"] == a["url"] + "?w=400" and r.headers["referrer-policy"] == "no-referrer"

    # Lượt hai: chỉ đọc bài còn thiếu
    qt.post("/so-su-kien/doc-lai")
    t2 = doc_xong(qt)
    assert db.execute("SELECT COUNT(*) FROM tin_web").fetchone()[0] == SO_BAI
    assert t2["bai_moi"] == 1 and t2["anh_moi"] == gia.so_anh(7)
    db.close()


@tc("CL1")
def test_chon_muc_che_ten_va_link_hong(web_doc, web_gia, monkeypatch):
    """Lấy danh sách mục từ menu, chọn thêm mục Liên đội; tên học sinh bị che trước khi lưu; link hỏng được báo, còn bản cũ thì dùng"""
    qt = dang_nhap(web_doc["goc"], "quan_tri")
    assert "Website trường có 3 mục" in qt.post("/so-su-kien/muc", data={"viec": "cap_nhat"}).text
    assert "Chọn ít nhất một mục" in qt.post("/so-su-kien/muc", data={"viec": "luu"}).text
    gv = dang_nhap(web_doc["goc"], "giao_vien")
    assert gv.get("/so-su-kien/muc").status_code == 403 and gv.post("/so-su-kien/muc", data={"viec": "cap_nhat"}).status_code == 403
    r = qt.post("/so-su-kien/muc", data={"viec": "luu", "ma": ["23304", "77585"]})
    assert "Đã chọn 2 mục" in r.text
    doc_xong(qt)
    db = csdl(web_doc["thu_muc"])
    assert db.execute("SELECT COUNT(*) FROM tin_web").fetchone()[0] == SO_BAI + 40
    nd = db.execute("SELECT noi_dung FROM tin_web WHERE chuyen_muc='lien-doi'").fetchone()[0]
    assert "[đã che tên]" in nd and "Trần Thị Thử" not in nd and "Lê Văn Mẫu" not in nd and "1.318" in nd

    from app.kho import csdl as kho_csdl, web_truong as w
    monkeypatch.setattr(kho_csdl, "THU_MUC_KHO", os.path.join(web_doc["thu_muc"], "kho"))
    monkeypatch.setattr(kho_csdl, "DUONG_DAN_DB", os.path.join(web_doc["thu_muc"], "kho", "kho.db"))
    monkeypatch.setattr(w, "NGHI", 0)
    monkeypatch.setattr(w, "GOC", web_gia)
    # cùng một bài đăng lại ở mục khác với mã khác: chỉ giữ một bản
    tt = {"bai_moi": 0, "anh_moi": 0}
    with httpx.Client() as may:
        w._doc_mot_bai(may, "lien-doi", 1500901, "/tin-tuc-su-kien/bai-so-1/ct/23304/1400001", tt, set())
    b = db.execute("SELECT trung, so_anh FROM tin_web WHERE id=1500901").fetchone()
    assert tuple(b) == (1400001, 0) and tt["bai_moi"] == 0 and not db.execute("SELECT 1 FROM anh_web WHERE tin_id=1500901").fetchone()
    db.execute("UPDATE anh_web SET url=url || '.mat' WHERE id=2")
    db.execute("UPDATE anh_web SET url='" + web_gia + "/khong-co/x.jpg' WHERE id=2")
    db.execute("UPDATE tin_web SET url='" + web_gia + "/khong-co' WHERE id=1400001"); db.commit()
    kq = w.kiem_link(so_anh=20, so_tin=5)
    assert kq["hong"] == 2 and "404" in db.execute("SELECT hong FROM anh_web WHERE id=2").fetchone()[0]
    assert "không còn mở được" in qt.get("/so-su-kien").text and "1 ảnh hỏng link" in qt.get("/so-su-kien?tab=tin&hong=1").text
    assert qt.get("/anh-web/2").status_code == 404
    os.makedirs(os.path.join(web_doc["thu_muc"], "kho", "anh-web", "1"), exist_ok=True)
    with open(os.path.join(web_doc["thu_muc"], "kho", "anh-web", "1", "001.jpg"), "wb") as f:
        f.write(b"\xff\xd8\xffcu")
    db.execute("UPDATE anh_web SET duong_dan='anh-web/1/001.jpg' WHERE id=2"); db.commit()
    assert qt.get("/anh-web/2").content == b"\xff\xd8\xffcu"        # bản tải từ trước vẫn cứu được link hỏng
    db.execute("UPDATE tin_web SET hong=NULL, url=? WHERE id=1400001", (web_gia + "/tin-tuc-su-kien/bai-so-1/ct/23304/1400001",)); db.commit(); db.close()


@tc("CL1")
def test_che_ten_trong_tin():
    from app.kho import web_truong as w
    cb = {"nguyen thi giao"}
    assert w.che_ten("Em Trần Văn Thử, Lê Thị Mẫu lớp 5/1", cb) == "Em [đã che tên], [đã che tên] lớp 5/1"
    giu = "Cô Nguyễn Thị Lạ và Nguyễn Thị Giáo dự hội thi tại Thành phố Hồ Chí Minh, đường Trần Hưng Đạo."
    assert w.che_ten(giu, cb) == giu


@tc("BM1")
def test_phan_quyen_so_su_kien(web_doc):
    """Giáo viên không vào được Sổ sự kiện, không bấm đọc được; ảnh cần đăng nhập; không đọc được tệp ngoài thư mục ảnh"""
    gv = dang_nhap(web_doc["goc"], "giao_vien")
    assert gv.get("/so-su-kien").status_code == 403
    assert gv.post("/so-su-kien/doc-lai").status_code == 403
    khach = httpx.Client(base_url=web_doc["goc"], follow_redirects=False)
    assert khach.get("/anh-web/1").status_code in (302, 303)
    db = csdl(web_doc["thu_muc"])
    db.execute("UPDATE anh_web SET duong_dan='../kho.db', hong='x' WHERE id=1"); db.commit(); db.close()
    assert gv.get("/anh-web/1").status_code == 404


@tc("GD1")
def test_chup_trang_so_su_kien(web_doc):
    """Chụp danh sách tin đã đọc từ web trường giả (Sổ sự kiện › Xem mọi tin)"""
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
        trang.goto(web_doc["goc"] + "/so-su-kien?tab=tin")
        trang.evaluate("document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager')")
        trang.wait_for_load_state("networkidle")
        trang.wait_for_timeout(500)
        trang.screenshot(path=os.path.join(KET_QUA, "anh", "so-su-kien-danh-sach-tin.png"), full_page=True)
        assert trang.locator("table.bang-tin tr").count() == 21   # 20 tin một trang + tiêu đề
        b.close()


# ---------------- GĐ11.2–3 trên website chạy thật: ghép ảnh, đọc hiểu con số, các trang ----------------

KE_HOACH = [  # (số hiệu, tiêu đề, ngày ký) – năm học 2026-2027, khớp các tin của web trường giả
    ("423/KH-ĐĐ", "Kế hoạch tổ chức hoạt động giáo dục ngoài nhà trường khối 4, 5 học kì I", "2026-12-01"),
    (None, "Kế hoạch tập huấn Phòng cháy chữa cháy - Cứu nạn, cứu hộ năm 2026", "2026-09-10"),
    (None, "Kế hoạch tổ chức Lễ kỷ niệm 44 năm ngày Nhà giáo Việt Nam năm 2026", "2026-10-15"),
    (None, "Kế hoạch tham gia Đấu trường công nghệ AIROC 2026", "2026-09-01"),
    (None, "Kế hoạch tổ chức Hội thi Đấu trường công nghệ AIROC cấp trường 2026", "2026-09-03"),
    ("519/KH-ĐĐ", "Kế hoạch tổ chức giao lưu nghệ thuật “Tiếng đàn em hát – Giai điệu tự hào” chào mừng 82 năm "
                  "Ngày thành lập QĐNDVN", "2026-12-07"),
    (None, "Kế hoạch tổ chức kiểm tra định kì cuối học kì I – Khối 5", "2026-12-11"),
]
CHU_PCCC = ("Năm 2026, nhà trường tổ chức tập huấn cho 849 học sinh và 51 cán bộ, giáo viên, nhân viên. "
            "Kinh phí dự kiến 12.500.000 đồng từ nguồn ngân sách. Có 28 lớp tham gia diễn tập thoát hiểm. "
            "Phấn đấu 100% học sinh biết cách thoát hiểm khi có cháy. Câu saiso có 3 bình chữa cháy mới.")


def them_ho_so(db, so_hieu, tieu_de, ngay, loai="KH", nam_hoc="2026-2027", doan=()):
    cur = db.execute(
        "INSERT INTO ho_so (ten_goc, duoi, sha256, co_byte, nguon, nguoi_nop, ten_nguoi_nop, pham_vi, trang_thai, so_hieu, "
        "loai, ngay, nam_hoc, tieu_de, ten_hien_thi, ten_luu, duong_dan, nap_luc, cap_nhat_luc) "
        "VALUES (?, '.pdf', ?, 250000, 'tai_len', 1, 'Cô Ngô Thị Mỹ Linh', 'chung', 'xong', ?, ?, ?, ?, ?, ?, ?, 'goc/x.pdf', ?, ?)",
        (f"{tieu_de[:40]}.pdf", f"sha-{tieu_de}", so_hieu, loai, ngay, nam_hoc, tieu_de,
         f"{so_hieu + ' ' if so_hieu else ''}{tieu_de}", (so_hieu or "").replace("/", "-") + " " + tieu_de[:40],
         time.time(), time.time()))
    for k, (trang, nd) in enumerate(doan):
        db.execute("INSERT INTO doan (ho_so_id, thu_tu, trang, noi_dung) VALUES (?,?,?,?)", (cur.lastrowid, k, trang, nd))
    db.execute("INSERT OR REPLACE INTO doc_hieu (ho_so_id, trang_thai, luc) VALUES (?, 'cho', ?)", (cur.lastrowid, time.time()))
    return cur.lastrowid


@pytest.fixture(scope="module")
def kho_mau(web_doc):
    """Nạp 7 kế hoạch + 2 báo cáo thư viện vào kho rồi cho máy đọc lại web trường (lượt đọc xong thì tự ghép)."""
    db = csdl(web_doc["thu_muc"])
    ids = [them_ho_so(db, sh, td, ng, doan=[(1, CHU_PCCC)] if "Phòng cháy" in td else ()) for sh, td, ng in KE_HOACH]
    bc1 = them_ho_so(db, "125/BC-ĐĐ", "Báo cáo tổng kết thư viện năm học 2025-2026", "2026-05-31", "BC", "2025-2026",
                     [(2, "Tính đến 31/5/2026, thư viện có 1.318 cuốn sách giáo khoa và nhiều sách tham khảo. "
                          "Lượt mượn sách cả năm là 4.527 lượt.")])
    bc2 = them_ho_so(db, "120/BC-ĐĐ", "Sơ kết thư viện học kì 2 năm học 2025-2026", "2026-05-20", "BC", "2025-2026",
                     [(3, "Lượt mượn sách cả năm là 4.572 lượt.")])
    db.execute("INSERT INTO o_bang VALUES (?, 'Tổng hợp', 8, 'F', 'Tỉ lệ HS đọc sách tại thư viện', 'Cả năm', '92,35%')", (bc2,))
    db.commit(); db.close()
    qt = dang_nhap(web_doc["goc"], "quan_tri")
    qt.post("/so-su-kien/doc-lai")
    doc_xong(qt)
    return {"ke_hoach": ids, "bc": [bc1, bc2], "qt": qt}


@tc("CL1")
def test_ghep_anh_tren_web(web_doc, kho_mau):
    """Tin có số hiệu 423/KH-ĐĐ tự gắn đúng kế hoạch; trang hồ sơ có dải ảnh + tải zip; quản trị xác nhận ghép;
    giáo viên lọc Hồ sơ chung theo ảnh, tải được zip nhưng không vào được trang xác nhận"""
    qt, ids = kho_mau["qt"], kho_mau["ke_hoach"]
    db = csdl(web_doc["thu_muc"])
    g = db.execute("SELECT * FROM ghep_anh WHERE ho_so_id=?", (ids[0],)).fetchall()
    assert {r["tin_id"] for r in g} == {1400023, 1500023} and g[0]["trang_thai"] == "tu_dong"
    trang = qt.get("/so-su-kien?tab=anh").text
    assert "Kế hoạch đã có ảnh" in trang and "423/KH-ĐĐ" in trang
    assert "Chưa có ảnh" in trang and "519/KH-ĐĐ" in trang

    h = qt.get(f"/ho-so/{ids[0]}").text
    assert "Ảnh minh chứng từ website trường" in h and f"/ho-so/{ids[0]}/anh/1400023.zip" in h and "Gỡ ghép" in h
    so_anh = db.execute("SELECT COUNT(*) FROM anh_web WHERE tin_id=1400023").fetchone()[0]
    gv = dang_nhap(web_doc["goc"], "giao_vien")
    r = gv.get(f"/ho-so/{ids[0]}/anh/1400023.zip")
    import io, zipfile
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert r.status_code == 200 and len(z.namelist()) == so_anh and z.read(z.namelist()[0])[:3] == b"\xff\xd8\xff"
    assert gv.get(f"/ho-so/{ids[0]}/anh/1400001.zip").status_code == 404          # tin không gắn với hồ sơ này
    assert "Gỡ ghép" not in gv.get(f"/ho-so/{ids[0]}").text
    assert gv.get("/so-su-kien/xac-nhan").status_code == 403
    assert gv.post("/so-su-kien/ghep", data={"tin_id": 1400023, "chon": "go"}).status_code == 403

    # Hồ sơ chung của giáo viên: cột Ảnh + lọc "Chỉ hồ sơ có ảnh minh chứng"
    chung = gv.get("/ho-so?tab=chung").text
    assert "<th>Ảnh</th>" in chung and f"📷 {2 * so_anh}" in chung      # bài ở hai mục
    co_anh = gv.get("/ho-so?tab=chung&co_anh=1").text
    co = {r[0] for r in db.execute("SELECT DISTINCT ho_so_id FROM ghep_anh WHERE trang_thai IN ('tu_dong','xac_nhan')")}
    assert all(f'href="/ho-so/{i}"' in co_anh for i in co) and "kiểm tra định kì" not in co_anh
    assert "kiểm tra định kì" in chung

    # Quản trị xác nhận: chọn kế hoạch cho một tin đang chờ, giữ chờ một tin chưa thấy
    xn = qt.get("/so-su-kien/xac-nhan").text
    assert "Xác nhận ghép ảnh" in xn
    cho = db.execute("SELECT tin_id, ung_vien FROM ghep_anh WHERE trang_thai='cho'").fetchone()
    if cho:
        uv = json.loads(cho["ung_vien"])[0]["id"]
        r = qt.post("/so-su-kien/ghep", data={"tin_id": cho["tin_id"], "chon": str(uv)})
        assert "Đã gắn ảnh vào kế hoạch." in r.text
        assert db.execute("SELECT trang_thai FROM ghep_anh WHERE tin_id=?", (cho["tin_id"],)).fetchone()[0] == "xac_nhan"
    chua = db.execute("SELECT tin_id FROM ghep_anh WHERE trang_thai='chua_thay'").fetchone()
    r = qt.post("/so-su-kien/ghep", data={"tin_id": chua[0], "chon": "khac", "khac": f"#{ids[6]} kiểm tra định kì"})
    assert "Đã gắn ảnh vào kế hoạch." in r.text
    r = qt.post("/so-su-kien/ghep", data={"tin_id": chua[0], "chon": "khac", "khac": "gõ bừa"})
    assert "Chọn một kế hoạch trong danh sách" in r.text
    db.close()


@tc("CP1")
def test_doc_hieu_tren_web(web_doc, kho_mau):
    """Thẻ Con số: báo giá trước, chỉ quản trị bấm "Bắt đầu đọc"; đọc xong có số đúng nguyên văn, số AI bịa bị bỏ,
    hai báo cáo ghi lượt mượn khác nhau → Cần xem lại; trang hồ sơ có "AI ghi nhớ gì" """
    qt = kho_mau["qt"]
    t = qt.get("/so-su-kien?tab=con-so").text
    assert "Báo giá trước khi cho AI đọc" in t and "Bắt đầu đọc" in t and "CHƯA ĐỌC" in t
    pc = kho_mau["ke_hoach"][1]
    assert "CHƯA ĐỌC" in qt.get(f"/ho-so/{pc}").text
    bgh = dang_nhap(web_doc["goc"], "bgh")
    assert "Bắt đầu đọc</button>" not in bgh.get("/so-su-kien?tab=con-so").text
    assert bgh.post("/so-su-kien/doc-hieu", data={"bat": 1}).status_code == 403
    assert "Đã bắt đầu" in qt.post("/so-su-kien/doc-hieu", data={"bat": 1}).text
    db = csdl(web_doc["thu_muc"])
    het = time.time() + 90
    while time.time() < het and db.execute("SELECT COUNT(*) FROM doc_hieu WHERE trang_thai IN ('cho','dang')").fetchone()[0]:
        time.sleep(1)
    assert db.execute("SELECT COUNT(*) FROM doc_hieu WHERE trang_thai='loi'").fetchone()[0] == 0
    so = {r["gia_tri"] for r in db.execute("SELECT gia_tri FROM su_kien")}
    assert {"849", "12.500.000", "28", "100%", "1.318", "4.527", "4.572", "92,35%"} <= so and "9999" not in so
    assert db.execute("SELECT SUM(so_bo) FROM doc_hieu").fetchone()[0] >= 1
    t = qt.get("/so-su-kien?tab=con-so").text
    assert "Cần xem lại" in t and "<mark>1.318</mark>" in t and "Ô bảng Excel" in t
    h = qt.get(f"/ho-so/{pc}").text
    assert "AI ghi nhớ gì từ hồ sơ này" in h and "ĐỌC XONG" in h and "ghi nhớ <b>4 con số</b>" in h and "Cho AI đọc lại" in h
    assert "đã đọc hết" in t and "ĐỌC XONG" in t
    qt.post("/so-su-kien/doc-hieu", data={"bat": 0})
    db.close()


@tc("GD1")
def test_chup_cac_trang_gd11(web_doc, kho_mau):
    """Chụp 5 màn hình GĐ11 để anh duyệt: Con số, Kế hoạch & ảnh, Xác nhận ghép, trang hồ sơ, Hồ sơ chung (GV)"""
    from playwright.sync_api import sync_playwright
    os.makedirs(os.path.join(KET_QUA, "anh"), exist_ok=True)
    pc = kho_mau["ke_hoach"][1]
    chup = [("quan_tri", "/so-su-kien?tab=con-so", "gd11-1-so-su-kien-con-so.png"),
            ("quan_tri", "/so-su-kien?tab=anh", "gd11-2-ke-hoach-anh-minh-chung.png"),
            ("quan_tri", "/so-su-kien/xac-nhan", "gd11-3-xac-nhan-ghep.png"),
            ("quan_tri", f"/ho-so/{pc}", "gd11-4-ho-so-anh-va-ai-ghi-nho.png"),
            ("giao_vien", "/ho-so?tab=chung", "gd11-5-giao-vien-ho-so-chung.png")]
    from conftest import TAI_KHOAN, MK
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception:
            b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        for vai, duong, ten in chup:
            ng = b.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
            trang = ng.new_page()
            trang.goto(web_doc["goc"] + "/dang-nhap")
            trang.fill("input[name=ten]", TAI_KHOAN[vai]); trang.fill("input[name=mk]", MK)
            trang.click("button")
            trang.goto(web_doc["goc"] + duong)
            trang.evaluate("document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager')")
            trang.wait_for_load_state("networkidle")
            trang.wait_for_timeout(500)
            trang.screenshot(path=os.path.join(KET_QUA, "anh", ten), full_page=True)
            ng.close()
        b.close()


@tc("CL1")
def test_xoa_anh_cu(tmp_path, monkeypatch):
    """Chỉ xóa ảnh có link còn mở được; link hỏng hoặc chưa rõ thì giữ; không đụng tệp ngoài thư mục ảnh web."""
    from app.kho import csdl as db, web_truong as w
    monkeypatch.setattr(db, "THU_MUC_KHO", str(tmp_path / "kho"))
    monkeypatch.setattr(db, "DUONG_DAN_DB", str(tmp_path / "kho" / "kho.db"))
    monkeypatch.setattr(w, "THU_MUC_ANH", str(tmp_path / "kho" / "anh-web"))
    monkeypatch.setattr(w, "NGHI", 0)
    db.khoi_tao(); w.khoi_tao()
    (tmp_path / "kho" / "anh-bao-cao").mkdir()
    (tmp_path / "kho" / "anh-bao-cao" / "a.jpg").write_bytes(b"x")
    with db.ket_noi() as c:
        for i in range(1, 1001):
            for duoi in ("", "-nho"):
                (tmp_path / "kho" / "anh-web" / f"{i}{duoi}.jpg").write_bytes(b"x" * 100)
            c.execute("INSERT INTO anh_web (id, tin_id, thu_tu, url, duong_dan, duong_dan_nho, co_byte) VALUES (?,1,?,?,?,?,100)",
                      (i, i, f"https://a.example/{i}.jpg", f"anh-web/{i}.jpg", f"anh-web/{i}-nho.jpg"))

    def link(may, url):
        i = int(url.rsplit("/", 1)[1][:-4])
        if i == 6:
            raise RuntimeError("HTTP 502")
        return "web trường trả lời 404" if i == 5 else None
    monkeypatch.setattr(w, "_link_con", link)
    w._xoa_anh_cu()
    con = sorted(p.name for p in (tmp_path / "kho" / "anh-web").iterdir())
    assert con == ["5-nho.jpg", "5.jpg", "6-nho.jpg", "6.jpg"] and "Đã xóa 998 ảnh cũ" in w.TRANG_THAI["thong_bao"]
    assert "Giữ 1 ảnh" in w.TRANG_THAI["thong_bao"] and "Còn 1 ảnh" in w.TRANG_THAI["thong_bao"]
    assert (tmp_path / "kho" / "anh-bao-cao" / "a.jpg").exists() and w.tong_quan()["anh_cu"] == 2 and w.lay_anh(5)["hong"]
    with pytest.raises(RuntimeError):
        w._xoa_tep_anh("anh-bao-cao/a.jpg")
