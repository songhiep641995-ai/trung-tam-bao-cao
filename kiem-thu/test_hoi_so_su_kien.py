"""GĐ12 – Bé Mây tra Sổ sự kiện. CSDL tạm, AI giả (trả sẵn JSON); kiểm phần chương trình: quyền xem, chỉ đọc,
đếm đúng, nguồn lệch nhau, câu gốc phải có nguyên văn."""
import json
import sqlite3
import time

import pytest

from test_ghep_doc_hieu import kho, them_ke_hoach, them_tin  # noqa: F401

N = "2026-2027"


@pytest.fixture()
def hoi(kho, monkeypatch):  # noqa: F811
    """hoi(câu, *JSON AI giả trả lần lượt, **quyền) → kết quả."""
    from app.kho import ai, du_lieu_truong, hoi_sql
    monkeypatch.setattr(hoi_sql, "DUONG_DAN_DB", kho.DUONG_DAN_DB)
    du_lieu_truong.khoi_tao()
    hoi_sql.khoi_tao()

    def f(cau, *tra, **kw):
        tra, f.nhac = list(tra), []

        def goi(loi_nhac, **_):
            f.nhac.append(loi_nhac)
            return json.dumps(tra.pop(0), ensure_ascii=False), {"mo_hinh": "gia"}
        monkeypatch.setattr(ai, "goi", goi)
        return hoi_sql.tra_loi(cau, N, **kw)
    f.csdl = kho
    return f


def them_so(csdl, ho_so_id, ten, gia_tri, nam=N):
    from app.kho import doc_hieu
    with csdl.ket_noi() as c:
        c.execute("INSERT INTO su_kien (ho_so_id, chu_de, ten, gia_tri, don_vi, nam_hoc, cau_goc, nguon, khoa) VALUES (?,?,?,?,?,?,?,?,?)",
                  (ho_so_id, "Thư viện", ten, gia_tri, "lượt", nam, f"Có {gia_tri} lượt.", "van_ban", doc_hieu._khoa("Thư viện", ten, nam)))


def dat(csdl, ho_so_id, **t):
    with csdl.ket_noi() as c:
        c.execute(f"UPDATE ho_so SET {', '.join(f'{k}=?' for k in t)} WHERE id=?", (*t.values(), ho_so_id))


SO = "SELECT ten, gia_tri, don_vi, nam_hoc, ho_so FROM ssk_con_so WHERE khop(ten, 'luot muon')"


def test_ke_hoach_chua_co_anh(hoi):
    from app.kho import ghep_anh
    a = them_ke_hoach(hoi.csdl, "Kế hoạch tổ chức Hội thao Khỏe để học tốt", "2026-10-01", "501/KH-ĐĐ")
    them_ke_hoach(hoi.csdl, "Kế hoạch Ngày hội đọc sách", "2026-10-05", "502/KH-ĐĐ")
    them_tin(hoi.csdl, 1, "Hội thao Khỏe để học tốt", "2026-10-20 08:00", "Thực hiện Kế hoạch số 501/KH-ĐĐ.")
    ghep_anh.ghep_lai()
    sql = "SELECT so_hieu, ten, ngay_ky FROM ssk_ke_hoach WHERE tinh_trang_anh = 'chưa có ảnh' AND nam_hoc = '2026-2027'"
    kq = hoi("kế hoạch nào chưa có ảnh", {"sql": sql, "mau": "Kế hoạch chưa có ảnh: {so_hieu} {ten}, ký ngày {ngay_ky}."})
    assert kq["cau_tra_loi"] == "Kế hoạch chưa có ảnh: 502/KH-ĐĐ Kế hoạch Ngày hội đọc sách, ký ngày 05/10/2026."
    assert kq["nguon_ds"][0]["url"] == f"/ho-so/{a + 1}"
    assert hoi("kế hoạch nào chưa có ảnh")["cach"] == "da_luu"       # hỏi lại: không gọi AI


def test_giao_vien_khong_thay_ho_so_rieng(hoi):
    rieng = them_ke_hoach(hoi.csdl, "Kế hoạch riêng của BGH", "2026-10-01", "601/KH-ĐĐ")
    cua_toi = them_ke_hoach(hoi.csdl, "Kế hoạch của tôi", "2026-10-02", "602/KH-ĐĐ")
    dat(hoi.csdl, rieng, pham_vi="rieng", nguoi_nop=1)
    dat(hoi.csdl, cua_toi, pham_vi="rieng", nguoi_nop=7)
    them_so(hoi.csdl, rieng, "Lượt mượn sách", "99")
    dem = {"sql": "SELECT COUNT(*) FROM ssk_ke_hoach", "mau": "Có {so} kế hoạch."}
    assert hoi("mấy kế hoạch", dem)["cau_tra_loi"] == "Có 2 kế hoạch."
    kq = hoi("mấy kế hoạch", dem, nguoi_id=7, toan_kho=False)         # không dùng lại câu đã lưu của BGH
    assert kq["cau_tra_loi"] == "Có 1 kế hoạch." and "riêng của BGH" not in hoi.nhac[0]
    kq = hoi("lượt mượn", {"sql": SO, "mau": "{gia_tri} lượt."}, nguoi_id=7, toan_kho=False)
    assert "99" not in json.dumps(kq, ensure_ascii=False)


def test_doc_ngoai_ba_bang_bi_chan(hoi):
    """Kể cả câu SQL lọt qua phần xét chữ thì SQLite vẫn chặn."""
    from app.kho import hoi_sql
    for sql in ("SELECT ten_goc FROM dl_lop, ho_so", "SELECT * FROM (ho_so)", "SELECT (SELECT gia_tri FROM(su_kien))"):
        with pytest.raises(sqlite3.DatabaseError):
            hoi_sql.chay_sql(sql)
    with pytest.raises(ValueError):
        hoi_sql.kiem_sql("SELECT * FROM ssk_con_so", N)              # nơi khác (báo cáo từ mẫu) vẫn chỉ có ba bảng dl_


def test_nguon_lech_thi_neu_ca_hai(hoi):
    a = them_ke_hoach(hoi.csdl, "Báo cáo thư viện", "2026-10-01", "701/BC-ĐĐ", loai="BC")
    b = them_ke_hoach(hoi.csdl, "Báo cáo sơ kết", "2026-11-01", "702/BC-ĐĐ", loai="BC")
    them_so(hoi.csdl, a, "Lượt mượn sách", "1.318")
    them_so(hoi.csdl, b, "Lượt mượn sách", "1.320")
    kq = hoi("bao nhiêu lượt mượn", {"sql": SO, "mau": "Có {so} hồ sơ ghi số này."})
    assert {h[1] for h in kq["bang_kq"]["hang"]} == {"1.318", "1.320"}      # giữ đúng như nguồn
    assert "1.318" in kq["ghi_chu"] and "1.320" in kq["ghi_chu"] and "701/BC-ĐĐ" in kq["ghi_chu"]
    assert len(kq["bang_kq"]["link"]) == 2


def test_dem_du_khi_hon_200_dong(hoi):
    for i in range(450):
        them_tin(hoi.csdl, i + 1, f"Tin số {i}", "2026-11-05 08:00", so_anh=0)
    kq = hoi("kể tên tin tháng 11", {"sql": "SELECT tieu_de, ngay_dang FROM ssk_tin WHERE ngay_dang LIKE '2026-11%'", "mau": "Có {so} tin:"})
    assert kq["cau_tra_loi"] == "Có 450 tin:" and kq["bang_kq"]["tong"] == 450 and kq["bang_kq"]["hang"][0][1] == "05/11/2026"


def _hoi_thao(csdl):
    from app.kho import web_truong
    them_tin(csdl, 5, "Hội thao Khỏe để học tốt", "2026-11-16 08:00",
             "Sáng ngày 14/11/2026, tại sân trường, 28 lớp tham gia Hội thao Khỏe để học tốt.")
    with csdl.ket_noi() as c:
        web_truong._ghi_tim(c, 5)


DOC = {"doc": {"tim": ["hội thao"], "can": "ngày tổ chức", "nam_hoc": N}}


def test_doc_tin_tra_ngay_to_chuc(hoi):
    _hoi_thao(hoi.csdl)
    kq = hoi("hội thao tổ chức ngày nào", DOC, {"tra_loi": "Hội thao diễn ra sáng 14/11/2026.",
                                                "can_cu": [{"d": 1, "trich": "Sáng ngày 14/11/2026, tại sân trường"}], "lech": ""})
    assert kq["trang_thai"] == "xong" and "14/11/2026" in kq["cau_tra_loi"]
    assert kq["nguon_ds"][0]["url"] == "http://web/tin/5" and "đăng 16/11/2026" in hoi.nhac[1]


def test_doc_bia_thi_khong_dung(hoi):
    _hoi_thao(hoi.csdl)
    kq = hoi("hội thao ngày nào", DOC, {"tra_loi": "Ngày 20/11/2026.", "can_cu": [{"d": 1, "trich": "Hội thao diễn ra ngày 20/11/2026"}]})
    assert kq["trang_thai"] == "khong_co" and "20/11" not in kq["cau_tra_loi"]        # câu gốc bịa
    kq = hoi("hội thao ngày nào ạ", DOC, {"tra_loi": "Ngày 20/11/2026.", "can_cu": [{"d": 1, "trich": "Sáng ngày 14/11/2026, tại sân trường"}]})
    assert "20/11" not in kq["cau_tra_loi"] and "14/11/2026" in kq["nguon_ds"][0]["trich"]   # câu gốc thật, câu trả lời sai số
    kq = hoi("lễ hội hoa ngày nào", {"doc": {"tim": ["lễ hội hoa"], "can": "ngày"}})
    assert kq["trang_thai"] == "khong_co" and len(hoi.nhac) == 1     # không có đoạn nào thì không gọi AI lần hai


def test_so_khong_co_thi_doc_ho_so_roi_ve_kho(hoi):
    them_ke_hoach(hoi.csdl, "Kế hoạch bất kỳ", "2026-10-01")
    assert hoi("bao nhiêu lượt mượn", {"sql": SO, "mau": "{gia_tri}", "tim": ["lượt mượn"]})["trang_thai"] == "ve_kho"
    kq = hoi("số lượt mượn", {"sql": SO, "mau": "Có {gia_tri} lượt."})
    assert kq["cau_tra_loi"] == "Em không thấy dữ liệu nào khớp câu hỏi này."


def test_sql_loi_thi_ai_sua_mot_lan(hoi):
    them_ke_hoach(hoi.csdl, "Kế hoạch A", "2026-10-01")
    kq = hoi("mấy kế hoạch", {"sql": "SELECT COUNT(khong_co_cot) FROM ssk_ke_hoach", "mau": "{so}"},
             {"sql": "SELECT COUNT(*) FROM ssk_ke_hoach", "mau": "Có {so} kế hoạch."})
    assert kq["cau_tra_loi"] == "Có 1 kế hoạch." and "khong_co_cot" in hoi.nhac[1]


@pytest.mark.parametrize("cau,dung", [("460/KH-ĐĐ", True), ("kế hoạch số 460/KH-ĐĐ", True), ("lớp 5/2", False),
                                      ("kế hoạch nào chưa có ảnh", False), ("460/KH-ĐĐ có ảnh chưa", False)])
def test_chi_so_hieu_moi_di_thang_vao_kho(cau, dung):
    from app.kho import hoi_sql
    assert hoi_sql.la_so_hieu(cau) is dung


@pytest.mark.parametrize("chu,so", [("1.318", 1318), ("92,35%", 92.35), ("1.234.000", 1234000), ("0.85", 0.85), ("07", 7), ("không", None)])
def test_so_de_so_sanh(chu, so):
    from app.kho import so_tra
    assert so_tra.so_thuc(chu) == so


def test_nhanh_voi_kho_lon(hoi):
    """1.000 kế hoạch, 3.600 tin, 5.000 con số: chương trình trả lời dưới 3 giây."""
    csdl = hoi.csdl
    for i in range(1000):
        them_ke_hoach(csdl, f"Kế hoạch hoạt động số {i} của tổ chuyên môn", "2026-10-01", f"{i}/KH-ĐĐ")
    with csdl.ket_noi() as c:
        c.executemany("INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, mo_dau, noi_dung, doc_luc) VALUES (?,'m',?,?,?,?,?,0)",
                      [(i, f"http://w/{i}", f"Hoạt động trải nghiệm {i}", "2026-11-05 08:00", "mở đầu " * 30, "nội dung " * 300) for i in range(3600)])
        c.executemany("INSERT INTO su_kien (ho_so_id, chu_de, ten, gia_tri, nam_hoc, nguon, khoa) VALUES (?,?,?,?,?,?,?)",
                      [(i % 1000 + 1, "Thi đua", f"Số giải {i}", str(i), N, "van_ban", f"k{i}") for i in range(5000)])
    t0 = time.perf_counter()
    kq = hoi("tin trải nghiệm", {"sql": "SELECT COUNT(*) FROM ssk_tin WHERE khop(tieu_de || ' ' || mo_dau, 'trai nghiem')", "mau": "{so} tin"})
    giay = time.perf_counter() - t0
    assert kq["cau_tra_loi"] == "3600 tin" and giay < 3, giay
    assert len(hoi.nhac[0]) < 25000
    print(giay, len(hoi.nhac[0]))


def test_cau_tra_loi_khong_bi_cut(hoi):
    """Lỗi thấy khi chạy Haiku thật 28/12: AI viết mẫu câu khi chưa biết kết quả có mấy dòng."""
    from app.kho import hoi_sql
    with hoi.csdl.ket_noi() as c:
        c.executemany("INSERT INTO dl_giao_vien (nam_hoc, ho_ten, vi_tri, ngay_sinh, stt) VALUES (?,?,?,?,?)",
                      [(N, "Người A", "Giáo viên", "1965-09", 1), (N, "Người B", "Giáo viên", "1980-01", 2),
                       (N, "Người C", "Nhân viên", "1980-01", 3)])
    s = "SELECT ho_ten, ngay_sinh FROM dl_giao_vien WHERE "
    kq = hoi("ai lớn tuổi nhất", {"sql": s + "ngay_sinh = '1965-09'", "mau": "Giáo viên nhiều tuổi nhất có {so} người, như sau:"})
    assert kq["cau_tra_loi"] == "Giáo viên nhiều tuổi nhất có 1 người, như sau: Người A, 09/1965."
    assert hoi("ai lớn tuổi nhất")["cau_tra_loi"] == kq["cau_tra_loi"]          # câu đã lưu cũng đủ
    kq = hoi("ai sinh 1980", {"sql": s + "ngay_sinh = '1980-01'", "mau": "Đó là {ho_ten}. Nếu nhiều người thì: {ds}",
                             "ghi_chu": "Lấy từ bảng dl_giao_vien. Tính cả nhân viên."})
    assert kq["cau_tra_loi"] == "Có 2 kết quả: Người B, 01/1980; Người C, 01/1980." and not kq["bang_kq"]
    assert kq["ghi_chu"] == "Tính cả nhân viên."
    kq = hoi("ai sinh 1950", {"sql": s + "ngay_sinh = '1950-01'", "mau": "Có {so} người, gồm:"})
    assert kq["cau_tra_loi"] == "Có 0 người."
    assert hoi_sql._loi_thuong("Chưa có nơi ở (cột phuong_xa trống), chỉ có mã.") == "Chưa có nơi ở, chỉ có mã."


def test_khong_con_ke_hoach_thieu_anh_thi_noi_ro_so_cho_xac_nhan(hoi):
    a = them_ke_hoach(hoi.csdl, "Kế hoạch A", "2026-10-01", "501/KH-ĐĐ")
    b = them_ke_hoach(hoi.csdl, "Kế hoạch B", "2026-10-01", "502/KH-ĐĐ")
    dat(hoi.csdl, b, nam_hoc=None)
    them_tin(hoi.csdl, 1, "Tin A", "2026-10-20 08:00")
    with hoi.csdl.ket_noi() as c:
        c.execute("DELETE FROM ghep_anh")
        c.execute("INSERT INTO ghep_anh (tin_id, trang_thai, ung_vien) VALUES (1, 'cho', ?)", (json.dumps([{"id": a}]),))
    kq = hoi("mấy kế hoạch chưa có ảnh", {"sql": "SELECT COUNT(*) FROM ssk_ke_hoach WHERE tinh_trang_anh = 'chưa có ảnh' AND nam_hoc = '2026-2027'",
                                         "mau": "Có {so} kế hoạch."})
    assert kq["cau_tra_loi"] == "Có 0 kế hoạch."
    assert "Còn 1 kế hoạch chờ xác nhận" in kq["ghi_chu"] and "Có 1 kế hoạch chưa rõ năm học" in kq["ghi_chu"]


def test_doc_khong_lo_so_thu_tu_doan(hoi):
    _hoi_thao(hoi.csdl)
    kq = hoi("kinh phí hội thao", DOC, {"khong_co": "Đoạn [1] không ghi số tiền."})
    assert "[1]" not in kq["cau_tra_loi"] and kq["nguon_ds"]
    kq = hoi("hội thao mấy lớp", DOC, {"tra_loi": "28 lớp.", "can_cu": [{"d": 1, "trich": "28 lớp tham gia Hội thao"}],
                                      "lech": "Tin đăng ghi ngày 14/11/2026."})
    assert kq["ghi_chu"] == "Tin đăng ghi ngày 14/11/2026."
