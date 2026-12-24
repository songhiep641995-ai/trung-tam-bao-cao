"""GĐ11.2–3 – Ghép tin ảnh ↔ kế hoạch, AI đọc hiểu con số.
Chạy thẳng trên CSDL tạm (không cần website), AI giả thay cho Haiku. Có một bài thử cỡ lớn hơn thật:
200 tin ảnh × 150 kế hoạch (web thật ~74 tin ảnh, ~52 kế hoạch một năm)."""
import json
import os
import sys
import time

import pytest

from conftest import GOC_REPO

sys.path.insert(0, GOC_REPO)
tc = pytest.mark.tieu_chi


@pytest.fixture()
def kho(tmp_path, monkeypatch):
    from app.kho import csdl, web_truong, ghep_anh, doc_hieu, ai
    monkeypatch.setattr(csdl, "THU_MUC_KHO", str(tmp_path))
    monkeypatch.setattr(csdl, "DUONG_DAN_DB", str(tmp_path / "kho.db"))
    monkeypatch.setattr(web_truong, "THU_MUC_ANH", str(tmp_path / "anh-web"))
    monkeypatch.setattr(ai, "_tep_cai_dat", lambda: str(tmp_path / "cai-dat-ai.json"))
    csdl.khoi_tao()
    web_truong.khoi_tao()
    ghep_anh.khoi_tao()
    doc_hieu.khoi_tao()
    return csdl


_SO = [0]


def them_ke_hoach(csdl, tieu_de, ngay, so_hieu=None, nam_hoc="2026-2027", loai="KH", doan=()):
    _SO[0] += 1
    with csdl.ket_noi() as c:
        cur = c.execute(
            "INSERT INTO ho_so (ten_goc, duoi, sha256, co_byte, nguon, nguoi_nop, ten_nguoi_nop, pham_vi, trang_thai, "
            "so_hieu, loai, ngay, nam_hoc, tieu_de, ten_hien_thi, duong_dan, nap_luc, cap_nhat_luc) "
            "VALUES (?, '.docx', ?, 1000, 'tai_len', 1, 'Cô Linh', 'chung', 'xong', ?, ?, ?, ?, ?, ?, 'goc/x.docx', ?, ?)",
            (f"{tieu_de[:30]}.docx", f"sha-{_SO[0]}-{time.time()}", so_hieu, loai, ngay, nam_hoc, tieu_de,
             f"{so_hieu or ''} {tieu_de}".strip(), time.time(), time.time()))
        for i, (trang, nd) in enumerate(doan):
            c.execute("INSERT INTO doan (ho_so_id, thu_tu, trang, noi_dung) VALUES (?,?,?,?)", (cur.lastrowid, i, trang, nd))
        return cur.lastrowid


def them_tin(csdl, tin_id, tieu_de, ngay_dang, noi_dung="", so_anh=5):
    with csdl.ket_noi() as c:
        c.execute("INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, mo_dau, noi_dung, so_anh, so_video, "
                  "co_tep, doc_luc) VALUES (?, 'tin-tuc-su-kien', ?, ?, ?, '', ?, ?, 0, 0, ?)",
                  (tin_id, f"http://web/tin/{tin_id}", tieu_de, ngay_dang, noi_dung, so_anh, time.time()))
        for k in range(so_anh):
            c.execute("INSERT INTO anh_web (tin_id, thu_tu, url, duong_dan, duong_dan_nho, co_byte, luu_luc) "
                      "VALUES (?,?,?,?,?,?,?)", (tin_id, k, f"http://web/a/{tin_id}/{k}.jpg",
                                                 f"anh-web/{tin_id}/{k:03d}.jpg", f"anh-web/{tin_id}/{k:03d}-nho.jpg",
                                                 200000, time.time()))


def trang_thai(csdl, tin_id):
    with csdl.ket_noi() as c:
        return dict(c.execute("SELECT * FROM ghep_anh WHERE tin_id=?", (tin_id,)).fetchone())


# ---------------- Ghép ảnh ↔ kế hoạch ----------------

@tc("CL1")
def test_ghep_tu_dong_va_cho_xac_nhan(kho):
    """Số hiệu trong tin → tự gắn; tên + thời gian khớp chắc → tự gắn; hai kế hoạch gần giống → chờ xác nhận;
    không có kế hoạch → chưa thấy; tin đăng TRƯỚC ngày ký kế hoạch không tự gắn"""
    from app.kho import ghep_anh
    kh_432 = them_ke_hoach(kho, "Kế hoạch tổ chức Hội thi vẽ tranh Em yêu trường em", "2026-10-01", "432/KH-ĐĐ")
    kh_ng = them_ke_hoach(kho, "Kế hoạch tổ chức Lễ kỷ niệm 44 năm Ngày Nhà giáo Việt Nam 20/11", "2026-11-02")
    kh_qd = them_ke_hoach(kho, "Kế hoạch tổ chức giao lưu nghệ thuật “Tiếng đàn em hát – Giai điệu tự hào” "
                               "chào mừng 82 năm Ngày thành lập QĐNDVN", "2026-12-07", "519/KH-ĐĐ")
    kh_doi = them_ke_hoach(kho, "Kế hoạch hoạt động Đội tháng 12 chào mừng Ngày thành lập QĐNDVN", "2026-12-01")
    kh_pc = them_ke_hoach(kho, "Kế hoạch tập huấn Phòng cháy chữa cháy - Cứu nạn, cứu hộ năm 2026", "2026-11-05")
    them_tin(kho, 1, "Ngày hội vẽ tranh của học sinh", "2026-10-20 08:00", "Thực hiện Kế hoạch số 432/KH-ĐĐ của trường.")
    them_tin(kho, 2, "Lễ Kỷ niệm 44 năm ngày Nhà giáo Việt Nam 20/11", "2026-11-21 08:00")
    them_tin(kho, 3, "Học sinh biểu diễn văn nghệ chào mừng 82 năm Ngày thành lập QĐNDVN", "2026-12-20 08:00")
    them_tin(kho, 4, "Hoạt động giáo dục ngoài nhà trường – Tropical Garden Happy Farm khối 4, 5", "2026-11-28 08:00")
    them_tin(kho, 5, "Tập huấn Phòng cháy chữa cháy - Cứu nạn, cứu hộ năm 2026", "2026-09-01 08:00")   # trước ngày ký
    them_tin(kho, 6, "Văn bản không ảnh", "2026-11-01 08:00", so_anh=0)
    dem = ghep_anh.ghep_lai()

    t1 = trang_thai(kho, 1)
    assert (t1["trang_thai"], t1["ho_so_id"]) == ("tu_dong", kh_432) and "432/KH-ĐĐ" in t1["ly_do"]
    t2 = trang_thai(kho, 2)
    assert (t2["trang_thai"], t2["ho_so_id"]) == ("tu_dong", kh_ng) and t2["diem"] >= 0.9
    assert "ngày sau ngày ký" in t2["ly_do"]
    t3 = trang_thai(kho, 3)
    assert t3["trang_thai"] == "cho" and t3["ho_so_id"] is None
    uv = json.loads(t3["ung_vien"])
    assert [u["id"] for u in uv][:2] == [kh_qd, kh_doi] and uv[0]["diem"] > uv[1]["diem"]
    assert trang_thai(kho, 4)["trang_thai"] == "chua_thay"
    t5 = trang_thai(kho, 5)
    assert t5["trang_thai"] != "tu_dong" and t5["diem"] < 0.5
    with kho.ket_noi() as c:
        assert c.execute("SELECT COUNT(*) FROM ghep_anh WHERE tin_id=6").fetchone()[0] == 0   # tin không ảnh: bỏ qua
    assert dem["tu_dong"] == 2

    # Bảng kế hoạch & 4 ô số
    ds, tq = ghep_anh.bang_ke_hoach("2026-2027")
    tt = {k["id"]: k["tinh_trang"] for k in ds}
    assert tt[kh_432] == "co" and tt[kh_ng] == "co" and tt[kh_qd] == "cho" and tt[kh_doi] == "cho" and tt[kh_pc] in ("chua", "cho")
    assert (tq["co"], tq["tong"]) == (2, 5) and tq["cho_xac_nhan"] + tq["chua_thay"] == 2   # tin cũ hơn mọi kế hoạch: không hỏi quản trị
    assert ghep_anh.so_anh_theo_ho_so() == {kh_432: 5, kh_ng: 5}
    assert [t["tin_id"] for t in ghep_anh.tin_cua_ho_so(kh_ng)] == [2]
    can = ghep_anh.can_xac_nhan()
    assert 3 in [t["tin_id"] for t in can["cho"]] and 4 in [t["tin_id"] for t in can["chua_thay"]]


@tc("CL1")
def test_ghep_nguoi_quyet_va_ai_nho(kho):
    """Xác nhận / gỡ / không thuộc / giữ chờ kế hoạch: AI nhớ lựa chọn, không gắn lại kế hoạch đã bị gỡ,
    và tự gắn khi kế hoạch được nộp sau; xóa kế hoạch thì tin quay về chưa ghép"""
    from app.kho import ghep_anh
    kh_qd = them_ke_hoach(kho, "Kế hoạch giao lưu nghệ thuật chào mừng 82 năm Ngày thành lập QĐNDVN", "2026-12-07")
    kh_doi = them_ke_hoach(kho, "Kế hoạch hoạt động Đội tháng 12 chào mừng Ngày thành lập QĐNDVN", "2026-12-01")
    them_tin(kho, 3, "Học sinh biểu diễn văn nghệ chào mừng 82 năm Ngày thành lập QĐNDVN", "2026-12-20 08:00")
    them_tin(kho, 4, "Hoạt động giáo dục ngoài nhà trường Tropical Garden Happy Farm khối 4, 5", "2026-11-28 08:00")
    them_tin(kho, 7, "Chúc mừng cô Lan đạt giải giáo viên dạy giỏi", "2026-11-28 08:00")
    ghep_anh.ghep_lai()
    assert trang_thai(kho, 3)["trang_thai"] == "cho"

    assert ghep_anh.quyet(3, "gan", "Thầy Hiệp", kh_qd) == "Đã gắn ảnh vào kế hoạch."
    t = trang_thai(kho, 3)
    assert (t["trang_thai"], t["ho_so_id"], t["nguoi"]) == ("xac_nhan", kh_qd, "Thầy Hiệp")
    ghep_anh.ghep_lai()
    assert trang_thai(kho, 3)["trang_thai"] == "xac_nhan"            # người đã quyết: không chấm lại

    ghep_anh.quyet(3, "go", "Thầy Hiệp")                                # gỡ: bác kế hoạch này
    t = trang_thai(kho, 3)
    assert t["ho_so_id"] != kh_qd and kh_qd in json.loads(t["tu_choi"])
    ghep_anh.quyet(3, "khong", "Thầy Hiệp")                             # không thuộc các gợi ý còn lại
    t = trang_thai(kho, 3)
    assert t["trang_thai"] == "giu_cho" and kh_qd in set(json.loads(t["tu_choi"]))

    ghep_anh.quyet(7, "khong_can", "Thầy Hiệp")
    ghep_anh.quyet(4, "giu", "Thầy Hiệp")
    kh_tg = them_ke_hoach(kho, "Kế hoạch tổ chức hoạt động giáo dục ngoài nhà trường Tropical Garden Happy Farm "
                               "cho học sinh khối 4, 5", "2026-11-10", "601/KH-ĐĐ")
    ghep_anh.ghep_lai()                                                   # nap.py gọi khi kế hoạch mới vào kho
    t4 = trang_thai(kho, 4)
    assert (t4["trang_thai"], t4["ho_so_id"]) == ("tu_dong", kh_tg)
    assert trang_thai(kho, 7)["trang_thai"] == "khong_can"
    assert {x["tin_id"] for x in ghep_anh.can_xac_nhan()["chua_thay"]} == set()

    with kho.ket_noi() as c:
        c.execute("DELETE FROM ho_so WHERE id=?", (kh_tg,))
    ghep_anh.ghep_lai()
    assert trang_thai(kho, 4)["trang_thai"] == "chua_thay"
    with pytest.raises(ValueError):
        ghep_anh.quyet(4, "gan", "x", 99999)


@tc("HQ1")
def test_ghep_co_lon_hon_that(kho):
    """200 tin ảnh × 150 kế hoạch (3 năm học): ghép xong dưới 20 giây, tin chỉ tự gắn vào kế hoạch cùng năm,
    tin có số hiệu gắn đúng kế hoạch đó"""
    from app.kho import ghep_anh
    hoat_dong = ["Hội thi vẽ tranh {k}", "Ngày hội đọc sách {k}", "Hội khỏe Phù Đổng cấp trường {k}",
                 "Tham quan dã ngoại khối {k}", "Lễ khai giảng năm học {k}", "Tập huấn an toàn giao thông {k}",
                 "Giao lưu tiếng Anh Olympic {k}", "Trung thu cho em {k}", "Hội trại truyền thống {k}",
                 "Chuyên đề Toán tư duy {k}"]
    ten_k = ["mùa thu", "mùa xuân", "lần thứ nhất", "lần thứ hai", "khối ba", "Sắc màu", "Ước mơ xanh",
             "Cùng em đến trường", "Vui khỏe", "Tri thức"]
    kh, i = [], 0
    for nam in (2024, 2025, 2026):
        for a in range(10):
            for k in range(5):
                ngay = f"{nam}-{9 + (a % 4):02d}-{1 + k * 5:02d}"
                kh.append((them_ke_hoach(kho, "Kế hoạch tổ chức " + hoat_dong[a].format(k=ten_k[(a + k) % 10]), ngay,
                                         f"{100 + i}/KH-ĐĐ", f"{nam}-{nam + 1}"), nam, a, k, ngay))
                i += 1
    ma = 1
    for (kh_id, nam, a, k, ngay) in kh[::3] + kh[1::3][:50]:
        tieu = hoat_dong[a].format(k=ten_k[(a + k) % 10])
        so_hieu_tin = f"Thực hiện Kế hoạch số {kh.index((kh_id, nam, a, k, ngay)) + 100}/KH-ĐĐ" if ma % 4 == 0 else ""
        them_tin(kho, ma, tieu, ngay[:8] + f"{min(int(ngay[8:10]) + 7, 28):02d} 08:00",
                 so_hieu_tin, so_anh=3)
        ma += 1
    luc = time.time()
    dem = ghep_anh.ghep_lai()
    assert time.time() - luc < 20
    assert sum(dem.values()) == ma - 1 >= 100
    with kho.ket_noi() as c:
        sai_nam = c.execute("SELECT COUNT(*) FROM ghep_anh g JOIN tin_web t ON t.id=g.tin_id JOIN ho_so h ON h.id=g.ho_so_id "
                            "WHERE substr(t.ngay_dang,1,4) NOT IN (substr(h.nam_hoc,1,4), substr(h.nam_hoc,6,4))").fetchone()[0]
        assert sai_nam == 0
        dung_so_hieu = c.execute("SELECT COUNT(*) FROM ghep_anh g JOIN tin_web t ON t.id=g.tin_id JOIN ho_so h "
                                 "ON h.id=g.ho_so_id WHERE instr(t.noi_dung, h.so_hieu) > 0").fetchone()[0]
        co_so_hieu = c.execute("SELECT COUNT(*) FROM tin_web WHERE noi_dung LIKE '%/KH-ĐĐ%'").fetchone()[0]
        assert dung_so_hieu == co_so_hieu > 20
    ds, tq = ghep_anh.bang_ke_hoach("2026-2027")
    assert tq["tong"] == 50 and tq["co"] >= 15


# ---------------- AI đọc hiểu con số ----------------

def ai_gia(tra_ve):
    """Thay ai.goi: trả JSON theo hàm tra_ve(danh sách câu đánh số), đếm số lần gọi."""
    import re
    dem = {"lan": 0}

    def goi(loi_nhac, phu=None, toi_da=None):
        dem["lan"] += 1
        cau = dict((int(a), b) for a, b in re.findall(r"^(\d+)\. (.*)$", loi_nhac, re.M))
        return json.dumps({"su_kien": tra_ve(cau)}, ensure_ascii=False), {
            "token_vao": len(loi_nhac) // 3, "token_ra": 200, "mo_hinh": "claude-haiku-5-5"}
    return goi, dem


@tc("CL1")
def test_cat_cau_giu_nguyen_so():
    from app.kho import doc_hieu
    cau = doc_hieu.cat_cau("Tính đến 31/5/2026, thư viện có 1.318 cuốn sách giáo khoa. Tỉ lệ đọc đạt 92,35%.\nHết.")
    assert cau[0] == "Tính đến 31/5/2026, thư viện có 1.318 cuốn sách giáo khoa."
    assert cau[1] == "Tỉ lệ đọc đạt 92,35%."
    assert doc_hieu.con_so_khac_ngay(cau[0]) and doc_hieu.con_so_khac_ngay(cau[1])
    for chi_ngay in ("Ngày 2 tháng 2 năm 2026, trường tổ chức lễ.", "Số: 432/KH-ĐĐ", "Năm học 2025-2026",
                     "Điện thoại 0283456789", "Lớp 3 và lớp 5 tham gia vào lúc 8 giờ 30"):
        assert not doc_hieu.con_so_khac_ngay(chi_ngay), chi_ngay
    assert doc_hieu.so_trong_cau("1.318", "có 1.318 cuốn") == 3
    assert doc_hieu.so_trong_cau("318", "có 1.318 cuốn") == -1          # không nhận số nằm trong số khác
    assert doc_hieu.so_trong_cau("1318", "có 1.318 cuốn") == -1         # AI đổi dạng số: không nhận
    assert doc_hieu.so_trong_cau("92,35%", "đạt 92,35%.") == 4


@tc("CL1")
def test_doc_hieu_bo_so_sai_va_tim_so_venh(kho, monkeypatch):
    """Số AI đưa ra phải có NGUYÊN VĂN trong câu gốc, không thì bỏ; ô Excel ghi thẳng; hai hồ sơ ghi hai số khác
    nhau cho cùng một việc → "Cần xem lại" cho tới khi người chọn số đúng"""
    from app.kho import doc_hieu, ai
    bc = them_ke_hoach(kho, "Báo cáo tổng kết thư viện", "2026-05-31", "125/BC-ĐĐ", "2025-2026", "BC", doan=[
        (2, "Tính đến 31/5/2026, thư viện có 1.318 cuốn sách giáo khoa, 2.046 cuốn sách tham khảo. "
            "Trong năm có 4.527 lượt mượn sách. Ngày 2 tháng 2 năm 2026 trường tổ chức ngày hội đọc sách.")])
    sk = them_ke_hoach(kho, "Sơ kết học kì 2 thư viện", "2026-05-20", "120/BC-ĐĐ", "2025-2026", "BC", doan=[
        (3, "Học kì 2 thư viện phục vụ 4.572 lượt mượn sách của học sinh.")])
    with kho.ket_noi() as c:
        c.execute("INSERT INTO o_bang VALUES (?, 'Tổng hợp', 8, 'F', 'Tỉ lệ HS đọc sách tại thư viện', 'Cả năm', '92,35%')", (sk,))

    def tra_ve(cau):
        ra = []
        for k, c in cau.items():
            if "1.318" in c:
                ra += [{"c": k, "so": "1.318", "chu_de": "Thư viện", "ten": "Số sách giáo khoa", "don_vi": "cuốn"},
                       {"c": k, "so": "2046", "chu_de": "Thư viện", "ten": "Số sách tham khảo", "don_vi": "cuốn"},  # đổi dạng: bỏ
                       {"c": k, "so": "1.500", "chu_de": "Thư viện", "ten": "Bịa", "don_vi": "cuốn"}]            # bịa: bỏ
            if "lượt mượn" in c:
                so = "4.527" if "4.527" in c else "4.572"
                ra.append({"c": k, "so": so, "chu_de": "Thư viện", "ten": "Lượt mượn sách", "don_vi": "lượt"})
        return ra
    goi, dem = ai_gia(tra_ve)
    monkeypatch.setattr(ai, "goi", goi)
    r = doc_hieu.doc_mot(bc)
    assert r["so_su_kien"] == 2 and r["so_bo"] == 2 and r["usd"] > 0
    doc_hieu.doc_mot(sk)
    assert dem["lan"] == 2

    ds, tong = doc_hieu.danh_sach(nam_hoc="2025-2026")
    gt = {(d["ten"], d["gia_tri"]) for d in ds}
    assert gt == {("Số sách giáo khoa", "1.318"), ("Lượt mượn sách", "4.527"), ("Lượt mượn sách", "4.572"),
                  ("Tỉ lệ HS đọc sách tại thư viện · Cả năm", "92,35%")}
    o = [d for d in ds if d["nguon"] == "o_bang"][0]
    assert o["cau_goc"] == "Trang tính “Tổng hợp”, ô F8" and o["o_ref"] == "Tổng hợp!F8"
    sgk = [d for d in ds if d["gia_tri"] == "1.318"][0]
    assert sgk["cau_goc"][sgk["vi_tri"]:sgk["vi_tri"] + 5] == "1.318" and sgk["trang"] == 2
    tq = doc_hieu.tong_quan()
    assert tq["mau_thuan"] == 1 and tq["ho_so_mau_thuan"] == 2 and tq["so_bo"] == 2 and tq["su_kien"] == 4
    can, n = doc_hieu.danh_sach(trang_thai="can_xem")
    assert n == 2 and all(d["mau_thuan"] for d in can) and ds[0]["mau_thuan"]   # số vênh đứng đầu bảng
    assert {tuple(d["gia_tri_khac"]) for d in can} == {("4.527",), ("4.572",)}

    # Người chọn số đúng → hết "Cần xem lại"; đọc lại hồ sơ không xóa số đã xác nhận
    dung = [d for d in can if d["gia_tri"] == "4.527"][0]
    doc_hieu.quyet(dung["id"], "dung", "Cô Linh")
    assert doc_hieu.tong_quan()["mau_thuan"] == 0
    doc_hieu.doc_mot(bc)
    assert [d["trang_thai"] for d in doc_hieu.danh_sach(tim="lượt mượn")[0] if d["gia_tri"] == "4.527"] == ["xac_nhan"]
    sgk = [d for d in doc_hieu.danh_sach()[0] if d["gia_tri"] == "1.318"][0]      # đọc lại: dòng mới
    o = [d for d in doc_hieu.danh_sach()[0] if d["nguon"] == "o_bang"][0]
    with pytest.raises(ValueError):
        doc_hieu.quyet(sgk["id"], "sua", "Cô Linh", "nhiều")
    doc_hieu.quyet(sgk["id"], "sua", "Cô Linh", "1.320")
    doc_hieu.quyet(o["id"], "bo", "Cô Linh")
    assert {d["gia_tri_sua"] or d["gia_tri"] for d in doc_hieu.danh_sach()[0]} >= {"1.320"}
    assert "92,35%" not in {d["gia_tri"] for d in doc_hieu.danh_sach()[0]}


@tc("CP1")
def test_bao_gia_khong_goi_ai_va_chi_doc_khi_bat(kho, monkeypatch):
    """Báo giá chỉ do chương trình đếm (không gọi AI); khi chưa bấm "Bắt đầu đọc" thì máy không đọc hồ sơ nào"""
    from app.kho import doc_hieu, ai

    def cam(*a, **k):
        raise AssertionError("Không được gọi AI")
    monkeypatch.setattr(ai, "goi", cam)
    cau = " ".join(f"Lớp học số {i} có {20 + i} học sinh đạt {i},5 điểm." for i in range(120))
    for n in range(30):
        them_ke_hoach(kho, f"Báo cáo số liệu {n}", "2026-05-01", None, "2025-2026", "BC", doan=[(1, cau)])
    doc_hieu.khoi_tao()                                   # hồ sơ có sẵn trong kho: xếp hàng chờ đọc
    bg = doc_hieu.bao_gia()
    assert bg["ho_so"] == 30 and bg["so_cau"] == 30 * 120 and bg["lan_goi"] == 30 * 3
    assert 0 < bg["usd"] < bg["usd_cao"] < 1                 # 30 hồ sơ dày: dưới 1 USD với giá Haiku
    assert not doc_hieu.dang_bat()
    monkeypatch.setattr(ai, "co_ai", lambda: True)
    monkeypatch.setattr(doc_hieu, "NGHI", 0.05, raising=False)
    tq = doc_hieu.tong_quan()
    assert tq["cho"] == 30 and tq["xong"] == 0 and not tq["bat"]
    doc_hieu.bat(True)
    assert doc_hieu.dang_bat()
    doc_hieu.bat(False)
    assert not doc_hieu.dang_bat()
