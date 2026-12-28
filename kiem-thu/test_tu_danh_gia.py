"""GĐ15 – Báo cáo tự đánh giá theo từng ý: AI (giả) chỉ gợi ý, chương trình soát lời trích, con số, mã minh chứng."""
import json
import os
import re
import sys

import pytest

from conftest import GOC_REPO

sys.path.insert(0, GOC_REPO)
sys.path.insert(0, os.path.join(GOC_REPO, "thu-nghiem"))
tc = pytest.mark.tieu_chi
TOI = {"id": 1, "ho_ten": "Người thử", "to_chuyen_mon": ""}


@pytest.fixture()
def kho(tmp_path, monkeypatch):
    from app.kho import csdl, ai, hoi_sql
    db = str(tmp_path / "kho" / "kho.db")
    monkeypatch.setattr(csdl, "THU_MUC_KHO", str(tmp_path / "kho"))
    from app.kho import web_truong
    monkeypatch.setattr(web_truong, "THU_MUC_ANH", str(tmp_path / "kho" / "anh-web"))
    monkeypatch.setattr(csdl, "DUONG_DAN_DB", db)
    monkeypatch.setattr(hoi_sql, "DUONG_DAN_DB", db)
    monkeypatch.setattr(ai, "_tep_cai_dat", lambda: str(tmp_path / "cai-dat-ai.json"))
    import gemma_gia
    import tao_tu_danh_gia as gia
    gia.nap(30)
    gia.tao_thong_tu(str(tmp_path / "tt.docx"))
    may = gemma_gia.May.__new__(gemma_gia.May)
    dem = {"goi": 0, "sua": None}

    def goi(loi_nhac, phu=None, toi_da=None):
        dem["goi"] += 1
        ham = next(h for d, h in (("TÁCH TIÊU CHÍ", may._tach_y), ("KẾ HOẠCH TÌM", may._tim_mc), ("XÉT MINH CHỨNG", may._xet_mc), ("DÒ LẠI KHO HỒ SƠ", may._do_lai),
                                  ("VIẾT HIỆN TRẠNG", may._viet_ht), ("ĐỌC LẠI BÁO CÁO", may._doc_lai),
                                  ("ĐỐI CHIẾU TỪNG CÂU", may._doi_chieu), ("SO SỐ GIỮA CÁC Ý", may._so_so)) if d in loi_nhac)
        y = ham(loi_nhac)
        if dem["sua"]:
            y = dem["sua"](ham.__name__, y)
        return json.dumps({gemma_gia.KHOA_TRA.get(ham.__name__, "y"): y}, ensure_ascii=False), {"nguon": "claude", "mo_hinh": "gia", "token_vao": 5000, "token_ra": 500}
    monkeypatch.setattr(ai, "goi", goi)
    from app.kho import tu_danh_gia as t
    t.them_thong_tu("TT mẫu", (tmp_path / "tt.docx").read_bytes(), "Người thử")
    return {"t": t, "tc": next(x["id"] for x in t.danh_sach() if x["ma"] == "2.2"), "dem": dem, "gia": gia}


def _lam(kho):
    t = kho["t"]
    t.bat_dau_tach(kho["tc"], chay_nen=False)
    t.duyet_y(kho["tc"], "Người thử")
    return t.tao(kho["tc"], "2026-2027", "Người thử", chay_nen=False)


def _y(kho, lam, ma):
    return next(y for y in kho["t"].ket_qua(lam) if y["ma"] == ma)


@tc("BM3")
def test_tach_y_dung_nguyen_van(kho):
    """Chỉ nhận ý có lời trích nguyên văn trong thông tư; lấy đúng nhóm phổ thông, không lấy mầm non."""
    t = kho["t"]
    assert [x["ma"] for x in t.danh_sach()] == ["2.1", "2.2"] and t.lay_tc(kho["tc"])["ten"] == "Giáo viên"
    kho["dem"]["sua"] = lambda ten, y: y + [{"muc": "1", "trich": "yêu cầu do AI tự nghĩ ra", "ten": "Bịa", "can": []}]
    t.bat_dau_tach(kho["tc"], chay_nen=False)
    ds = t.cac_y(kho["tc"])
    assert len(ds) == 15 and ds[9]["ma"] == "1.10" and "Bỏ" not in [y["ten"] for y in ds] and "bỏ 1 ý" in t.lay_tc(kho["tc"])["loi"]
    t.sua_y(kho["tc"], ds[0]["id"], "tach_doi", "Số lượng", "", "Định mức")
    t.sua_y(kho["tc"], t.cac_y(kho["tc"])[0]["id"], "gop")
    assert len(t.cac_y(kho["tc"])) == 15


@tc("BM3")
def test_minh_chung_va_lech(kho):
    """Số do chương trình đếm, tên người bị chặn, câu trích bịa bị bỏ, hai nguồn lệch thì báo, một minh chứng một mã."""
    t, lam = kho["t"], _lam(kho)
    assert not t.lay(lam)["loi"]
    ds = t.ket_qua(lam)
    assert t.dem(ds) == {"co": 1, "mot_phan": 5, "ke_hoach": 3, "chua": 6}
    y1 = _y(kho, lam, "1.1")
    assert [n["chu"] for n in y1["can_cu"]] == ["48", "28"]           # câu SELECT ho_ten bị chặn
    assert "Tiếng Anh: 6" in _y(kho, lam, "1.2")["can_cu"][0]["chu"]
    y3 = _y(kho, lam, "1.3")
    assert [x["gia_tri"] for x in y3["lech"]["chon"]] == ["4", "05"] and y3["lech"]["dung"] == 0
    ma = {n["ho_so_id"]: n["mc"][0] for y in ds for n in y["can_cu"] if n["loai"] == "kho"}
    assert len(set(ma.values())) == len(ma)
    ten = {n["ten"] for y in ds for n in y["can_cu"] if n["loai"] == "kho"}
    assert not any("904" in x or "905" in x for x in ten)              # thông tư và hồ sơ quá cũ không làm minh chứng
    kho["dem"]["sua"] = lambda h, y: [{**x, "can_cu": [{**n, "trich": "câu này AI bịa ra hoàn toàn"} for n in x["can_cu"]]} for x in y] \
        if h == "_xet_mc" else y
    t.tim_lai(lam, chay_nen=False)
    assert not any(n["loai"] == "kho" for y in t.ket_qua(lam) for n in y["can_cu"])


@tc("BM3")
def test_sql_xau_bi_chan(kho):
    """Lệnh sửa dữ liệu, bảng lạ, hoặc kết quả có tên giáo viên đều bị bỏ."""
    t = kho["t"]
    ten = t._ten_nguoi("2026-2027")
    for sql in ("DELETE FROM dl_lop", "SELECT mk FROM tai_khoan", "SELECT ho_ten FROM dl_giao_vien LIMIT 3",
                "SELECT 'x' || group_concat(gvcn) FROM dl_lop", "SELECT ma FROM dl_hoc_sinh LIMIT 3"):
        assert t.chay_so_lieu("x", sql, "2026-2027", ten) is None, sql
    assert t.chay_so_lieu("x", "SELECT COUNT(*) FROM dl_lop", "2026-2027", ten)["chu"] == "28"


@tc("BM3")
def test_viet_soat_so_va_luu_khi_thieu(kho):
    """Câu có số lạ hoặc thiếu mã thì cảnh báo; ý thiếu ghi rõ phần thiếu; còn thiếu vẫn lưu kho được."""
    import io
    from docx import Document
    t, lam = kho["t"], _lam(kho)
    t.viet(lam, _y(kho, lam, "1.1")["id"], chay_nen=False)             # chỉ viết đúng một ý
    assert [y["ma"] for y in t.ket_qua(lam) if y["van"]] == ["1.1"]
    t.viet(lam, chay_nen=False)
    ds = t.ket_qua(lam)
    assert not t.lay(lam)["loi"] and not t.kiem_tra(ds)["canh_bao"] and not t.kiem_tra(ds)["can_viet"]
    assert not _y(kho, lam, "1.4")["van"] and t.danh_gia(ds) == {"1": "Chưa đủ căn cứ", "2": "Chưa xét"}
    bao = t.sua_van(lam, ds[0]["id"], "Trường có 999 giáo viên.", "Người thử")
    assert "999" in bao and "chưa có mã" in bao
    t.chon_lech(lam, _y(kho, lam, "1.3")["id"], 1, "Người thử")
    assert not _y(kho, lam, "1.3")["can_viet"] and "05" in _y(kho, lam, "1.3")["van"]   # chương trình tự điền số đã chọn, không cần AI
    t.bo_can_cu(lam, _y(kho, lam, "1.2")["id"], 0)
    with pytest.raises(ValueError):                                    # đổi minh chứng mà chưa viết lại
        t.luu_kho(lam, TOI)
    t.viet(lam, chay_nen=False)
    assert "999" in _y(kho, lam, "1.1")["van"]                         # câu người sửa không bị viết đè
    assert "bản nháp" in t.ten_tep(t.lay(lam), t.lay_tc(kho["tc"]), t.ket_qua(lam))
    assert "Đã lưu" in t.luu_kho(lam, TOI)
    _, b = t.tao_word(lam)
    chu = " ".join(o.text for bg in Document(io.BytesIO(b)).tables for h in bg.rows for o in h.cells)
    assert "[Thiếu: " in chu and "MC.2.2.01" in chu


@tc("BM3")
def test_ho_so_moi_chi_dung_y_lien_quan(kho):
    """Hồ sơ mới vào kho: đề nghị câu mới cho đúng ý liên quan, câu cũ giữ nguyên đến khi người nhận."""
    t, lam = kho["t"], _lam(kho)
    t.viet(lam, chay_nen=False)
    truoc = {y["ma"]: y["van"] for y in t.ket_qua(lam)}
    assert t.ho_so_moi(lam) == []
    kho["gia"].nap_moi()
    assert [x["ma"] for x in t.ho_so_moi(lam)[0]["y"]] == ["1.10"]
    t.xet_ho_so_moi(lam, chay_nen=False)
    assert {y["ma"]: y["van"] for y in t.ket_qua(lam)} == truoc and [y["ma"] for y in t.ket_qua(lam) if y["de_nghi"]] == ["1.10"]
    t.quyet_de_nghi(lam, _y(kho, lam, "1.10")["id"], "nhan", "Người thử")
    y = _y(kho, lam, "1.10")
    assert y["muc_do"] == "co" and "47/48" in y["van"] and t.ho_so_moi(lam) == []
    assert re.findall(r"MC\.2\.2\.\d+", y["van"])


@tc("BM3")
def test_chi_co_ke_hoach_thi_noi_ro(kho):
    """AI lúc ghi "Chưa có", lúc ghi "Một phần" cho cùng loại ý chỉ có kế hoạch: web luôn ghi "Mới có kế hoạch" và giữ tên hồ sơ."""
    t = kho["t"]
    nguon = lambda loai, nam="2026-2027": {"D1": {"loai": "kho", "doan_id": 1, "ho_so_id": 1, "trang": 1, "nam_hoc": nam, "loai_vb": loai,
                                                  "ten": "Kế hoạch 907", "chu": "Tổ chức diễn tập chữa cháy cho toàn trường trong tháng 12."}}
    viec, lap = {"ten": "Phòng cháy", "trich": "bảo đảm phòng cháy, chữa cháy"}, {"ten": "Kế hoạch PCCC", "trich": "có kế hoạch phòng cháy, chữa cháy"}
    xet = lambda muc, loai="KH", nam="2026-2027", vb=False, y=viec: t._kiem_xet({"muc_do": muc, "chi_can_van_ban": vb, "can_cu": [
        {"nguon": "D1", "trich": "Tổ chức diễn tập chữa cháy cho toàn trường"}], "thieu": ""}, nguon(loai, nam), "4.2", "2026-2027", y)
    for muc in ("chua", "mot_phan", "co", "ke_hoach"):
        kq = xet(muc)
        assert (kq["muc_do"], len(kq["can_cu"]), kq["thieu"]) == ("ke_hoach", 1, "kết quả thực hiện"), muc
    assert xet("co", vb=True, y=lap)["muc_do"] == "co"                  # ý chỉ đòi có kế hoạch thì kế hoạch là đủ
    for vb in (True, None):                                             # AI nói "chỉ cần văn bản" mà thông tư không nhắc kế hoạch: không theo AI
        assert xet("mot_phan", vb=vb)["muc_do"] == "ke_hoach"
    assert xet("mot_phan", "BC")["muc_do"] == "mot_phan"
    for kq in (xet("chua", "BC"), xet("chua", nam="2025-2026")):         # báo cáo AI đã loại, kế hoạch năm trước: không giữ
        assert kq["muc_do"] == "chua" and not kq["can_cu"]


@tc("BM3")
def test_do_lai_y_chua_co(kho):
    """Lượt đầu tìm sai chữ thì dò lại theo tên hồ sơ; lượt dò lại hỏng vẫn giữ kết quả lượt đầu."""
    t = kho["t"]
    kho["gia"].them_ho_so("Báo cáo 906 Tổng kết công tác tổ chức năm học 2026-2027", ["Có 48/48 giáo viên thực hiện tốt quy tắc ứng xử, không ai bị kỷ luật."], "BC")
    lam = _lam(kho)
    y = next(y for y in t.ket_qua(lam) if y["ten"].startswith("Phẩm chất"))
    assert y["muc_do"] == "mot_phan" and "906" in y["can_cu"][0]["ten"] and "quy tắc ứng xử" in y["tu_khoa"]
    assert t.dem(t.ket_qua(lam))["chua"] == 5 and not t.lay(lam)["loi"]

    def hong(ten, y):
        if ten == "_do_lai":
            raise RuntimeError("đứt mạng")
        return y
    kho["dem"]["sua"] = hong
    t.tim_lai(lam, chay_nen=False)
    assert t.dem(t.ket_qua(lam)) == {"co": 1, "mot_phan": 5, "ke_hoach": 3, "chua": 6} and "chưa dò lại" in t.lay(lam)["loi"]


@tc("BM3")
def test_tin_bai_lam_minh_chung(kho, monkeypatch):
    """Tin bài trên website trường được dùng làm minh chứng kèm link; chỉ ảnh người chọn mới tải về, lưu cùng báo cáo và vào Word."""
    import io
    import docx
    from PIL import Image
    from app.kho import csdl, web_truong as w
    t = kho["t"]
    w.khoi_tao()
    with csdl.ket_noi() as c:
        for i, (ngay, chu) in enumerate((("2026-11-05 08:00", "Tổ 4 sinh hoạt chuyên môn theo nghiên cứu bài học với 12 giáo viên dự giờ."),
                                         ("2020-11-05 08:00", "Tổ 3 sinh hoạt chuyên môn năm học cũ.")), 1):
            c.execute("INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, mo_dau, noi_dung, so_anh, doc_luc) VALUES (?,?,?,?,?,'',?,8,1)",
                      (i, "khoi-4", f"https://truong.example/khoi-4/a/ct/80234/{i}", f"Sinh hoạt tổ {i}", ngay, chu))
            for k in range(8):
                c.execute("INSERT INTO anh_web (tin_id, thu_tu, url) VALUES (?,?,?)", (i, k, f"https://anh.example/{i}-{k}.jpg"))
            w._ghi_tim(c, i)
    lam = _lam(kho)
    y = next(y for y in t.ket_qua(lam) if y["ten"].startswith("Sinh hoạt"))
    tin = [n for n in y["can_cu"] if n["loai"] == "tin"]
    assert len(tin) == 1 and tin[0]["tin_id"] == 1 and "12 giáo viên" in tin[0]["trich"]     # tin năm 2020 quá cũ: không dùng
    t.viet(lam, chay_nen=False)
    assert not t.lay(lam)["loi"]
    mc = next(m for m in t.cac_mc(lam) if m["ma"] == tin[0]["mc"][0])
    assert mc["link"].endswith("/80234/1") and mc["noi"].startswith("Website trường: https://")

    da_tai = []

    def tai(url, may=None):
        da_tai.append(url)
        if url.endswith("-3.jpg"):
            raise RuntimeError("404")
        b = io.BytesIO(); Image.new("RGB", (2000, 1500), "navy").save(b, "JPEG")
        return b.getvalue()
    monkeypatch.setattr(w, "tai_anh", tai)
    ids = [a["id"] for a in w.anh_cua_tin(1)]
    with pytest.raises(ValueError, match="tối đa 6"):
        t.chon_anh(lam, y["id"], 1, ids, "Người thử")
    with pytest.raises(ValueError, match="không phải minh chứng"):
        t.chon_anh(lam, y["id"], 2, ids[:1], "Người thử")
    with pytest.raises(ValueError, match="không trả 1 ảnh"):
        t.chon_anh(lam, y["id"], 1, ids[1:4], "Người thử")
    assert "2 ảnh" in t.chon_anh(lam, y["id"], 1, ids[1:3], "Người thử") and len(da_tai) == 3   # ảnh đã có không tải lại
    thu_muc = os.path.join(csdl.THU_MUC_KHO, "anh-bao-cao", str(lam))
    assert len(os.listdir(thu_muc)) == 2
    d = docx.Document(io.BytesIO(t.tao_word(lam)[1]))
    assert len(d.inline_shapes) == 2 and any("Ảnh minh chứng" == p.text for p in d.paragraphs)
    t.bo_can_cu(lam, y["id"], next(i for i, n in enumerate(_y(kho, lam, y["ma"])["can_cu"]) if n["loai"] == "tin"))
    assert not os.listdir(thu_muc) and not t.anh_da_chon(lam)


@tc("BM3")
def test_doc_lai_chi_lam_chat_hon(kho):
    """Viết xong AI đọc lại: chỉ hạ mức, bỏ minh chứng hoặc viết lại; ý người đã quyết chỉ nhắc; trả lại được bản trước."""
    t, lam = kho["t"], _lam(kho)
    t.sua_muc_do(lam, _y(kho, lam, "2.3")["id"], "mot_phan", "người ghi")
    truoc, thieu_12 = _y(kho, lam, "1.1"), _y(kho, lam, "1.2")["thieu"]
    kho["dem"]["sua"] = lambda h, y: [{**x, "muc_do": "co", "ly_do": "thử nâng"} if x["id"] == 2 else x for x in y] \
        + [{"id": 99, "ly_do": "ý không có", "muc_do": "chua"}] if h == "_doc_lai" else y
    t.viet(lam, chay_nen=False)
    ds = t.ket_qua(lam)
    dl = t.xem_doc_lai(t.lay(lam), ds)
    y1 = _y(kho, lam, "1.1")
    assert t.dem(ds)["co"] == 0 or y1["muc_do"] != "co"
    assert "định mức" in y1["thieu"] and y1["can_cu"] == truoc["can_cu"]
    assert _y(kho, lam, "1.2")["muc_do"] == "mot_phan" and _y(kho, lam, "1.2")["thieu"] == thieu_12   # AI không được nâng mức
    assert [x["y"]["ma"] for x in dl["nhac"]] == ["2.3"] and _y(kho, lam, "2.3")["thieu"] == "người ghi"
    assert _y(kho, lam, "1.9")["muc_do"] == "ke_hoach" and all(x["tra_duoc"] for x in dl["sua"]) and not dl["cu"]
    t.tra_lai(lam, y1["id"])
    assert _y(kho, lam, "1.1")["thieu"] == truoc["thieu"]
    t.doc_lai(lam, chay_nen=False)                                     # đã trả lại: lần sau chỉ nhắc
    assert _y(kho, lam, "1.1")["thieu"] == truoc["thieu"]
    assert "1.1" in [x["y"]["ma"] for x in t.xem_doc_lai(t.lay(lam), t.ket_qua(lam))["nhac"]]
    kho["dem"]["sua"] = lambda h, y: 1 / 0 if h == "_doc_lai" else y   # đọc lại hỏng: bản viết vẫn còn
    t.tim_lai(lam, chay_nen=False)
    t.viet(lam, chay_nen=False)
    assert t.lay(lam)["trang_thai"] == "da_viet" and "chưa đọc lại được" in t.lay(lam)["loi"] and _y(kho, lam, "1.1")["van"]


@tc("BM3")
def test_cau_bia_bi_bo(kho):
    """Lỗi đo được 23/12 với AI thật: viết lại thì thêm "Kế hoạch ... đặt mục tiêu" không có trong minh chứng."""
    t, lam = kho["t"], _lam(kho)
    bia = " Kế hoạch năm học do AI tự thêm mục tiêu mới (MC.2.2.03)."

    def sua(h, y):
        if h == "_viet_ht":
            return [{**x, "van": x["van"] + bia} for x in y]
        return [{**x, "kq": "cat", "sua": "Câu AI viết mới hẳn chứ không cắt (MC.2.2.03)."} if x["id"] == "1.1" else x for x in y] if h == "_doi_chieu" else y
    kho["dem"]["sua"] = sua
    t.viet(lam, chay_nen=False)
    ds = t.ket_qua(lam)
    dl = t.xem_doc_lai(t.lay(lam), ds)
    assert not any("tự thêm" in y["van"] or "mới hẳn" in y["van"] for y in ds) and len(dl["bo_cau"]) >= 9
    t.viet(lam, _y(kho, lam, "1.2")["id"], chay_nen=False)              # viết riêng một ý: báo ngay ở ý đó
    y = _y(kho, lam, "1.2")
    assert "tự thêm" not in y["van"] and "đã bỏ phần không có" in y["canh_bao"]
    t._ghi_kq(lam, y["id"], van="Trường có đủ giáo viên các môn phần thừa (MC.2.2.01)." + bia, canh_bao=None)
    kho["dem"]["sua"] = None
    t.doc_lai(lam, chay_nen=False)                                     # báo cáo viết từ trước cũng được đối chiếu
    assert _y(kho, lam, "1.2")["van"] == "Trường có đủ giáo viên các môn (MC.2.2.01)."
    assert t._chi_cat("Trường có 42 giáo viên", "Trường hiện có 42 giáo viên giỏi") and not t._chi_cat("Trường có đủ 42 giáo viên", "Trường có 42 giáo viên")
    assert t.tach_cau("Sở GD TP. Hồ Chí Minh mở lớp (MC.2.2.01). Kế hoạch 5 nêu rõ (MC.2.2.02).")[1].startswith("Kế hoạch")
    t._ghi_kq(lam, y["id"], van="Trường có đủ giáo viên các môn (MC.2.2.01)." + bia)
    kho["dem"]["sua"] = lambda h, y: 1 / 0 if h == "_doc_lai" else y     # đọc lại hỏng: câu đã bỏ vẫn hiện ra cho người xem
    t.doc_lai(lam, chay_nen=False)
    assert t.lay(lam)["loi"] and "tự thêm" in t.xem_doc_lai(t.lay(lam), t.ket_qua(lam))["bo_cau"][0]["cau"]
    lech = {"mo_ta": "x", "dung": 0, "chon": [{"gia_tri": "04", "nguon": "a", "mc": ["MC.2.2.01"]}]}
    assert t.soat_van("Có 04 thạc sĩ (MC.2.2.01).", [], "2026-2027", lech) is None


@tc("BM3")
def test_ai_bi_cat_giua_chung(kho, monkeypatch):
    """Lỗi gặp trên web thật 23/12: đọc lại vượt trần token. Phải báo đúng lý do, vẫn tính tiền, lần sau đọc đủ mọi ý."""
    from app.kho import ai
    t, lam, that = kho["t"], _lam(kho), ai.goi

    def cat(nhac, phu=None, toi_da=None):
        assert toi_da >= 16000
        van, tt = that(nhac, phu, toi_da)
        return ("", {**tt, "bi_cat": True}) if "ĐỌC LẠI BÁO CÁO" in nhac else (van, tt)
    monkeypatch.setattr(ai, "goi", cat)
    t.viet(lam, chay_nen=False)
    truoc = t.lay(lam)
    assert "bị cắt" in truoc["loi"] and truoc["trang_thai"] == "da_viet" and not truoc["doc_lai"]
    t.doc_lai(lam, chay_nen=False)
    assert t.lay(lam)["usd"] > truoc["usd"]
    monkeypatch.setattr(ai, "goi", that)
    t._ghi_kq(lam, _y(kho, lam, "1.2")["id"], can_viet=1)
    t.viet(lam, chay_nen=False)                                        # chỉ viết lại một ý nhưng phải đọc lại đủ
    assert len(t.xem_doc_lai(t.lay(lam), t.ket_qua(lam))["sua"]) == 3
    monkeypatch.setattr(ai, "_post", lambda *a: {"content": [], "stop_reason": "max_tokens", "usage": {}})
    monkeypatch.setattr(ai, "_khoa_claude", lambda: "gia")
    assert ai._goi_claude("x", 1)[1]["bi_cat"]


@tc("BM3")
def test_lech_so_ap_dung_cho_moi_y(kho):
    """Lỗi đo được 23/12 với AI thật: ý 1.3 dùng 04 nhưng ý 2.4 trích cùng hồ sơ vẫn viết 05."""
    t, lam = kho["t"], _lam(kho)
    y3, y2 = _y(kho, lam, "1.3"), _y(kho, lam, "2.3")
    cung = next(n for n in y3["can_cu"] if n["loai"] == "kho")
    t._ghi_kq(lam, y2["id"], can_cu=[cung], muc_do="mot_phan", thieu="x", lech=None)
    t._ghi_kq(lam, _y(kho, lam, "1.2")["id"], can_cu=[{**cung, "trich": "Trường có 05 phòng máy tính và 02 sân chơi rộng."}])
    assert t.lan_lech(lam) == 1 and t.lan_lech(lam) == 0
    assert _y(kho, lam, "2.3")["lech"]["lay_tu"] == y3["id"] and not _y(kho, lam, "1.2")["lech"]   # số 05 khác nghĩa: không đụng
    assert t._soat_lech("Có 05/48 giáo viên trên chuẩn.", _y(kho, lam, "2.3")["lech"])
    t.chon_lech(lam, y3["id"], 1, "Người thử")                         # chọn một lần, áp cho cả hai ý
    assert _y(kho, lam, "2.3")["lech"]["dung"] == 1 and len(t.kiem_tra(t.ket_qua(lam))["lech"]) == 1


@tc("BM1")
def test_quyen_trang_tu_danh_gia(gv, bgh):
    """Giáo viên không vào được trang Báo cáo tự đánh giá; BGH vào được."""
    assert gv.get("/tu-danh-gia").status_code == 403 and gv.post("/tu-danh-gia/1/viec", data={"viec": "xoa"}).status_code == 403
    r = bgh.get("/tu-danh-gia")
    assert r.status_code == 200 and "Báo cáo tự đánh giá" in r.text


@tc("BM3")
def test_minh_chung_y_khac_co_ten_dung_viec(kho):
    """Minh chứng dùng ở ý kia mà tên nói đúng việc của ý này thì ý này cũng được xét với nó; không tốt hơn thì giữ nguyên."""
    t, lam = kho["t"], _lam(kho)
    ds = t.ket_qua(lam)
    nguon = next(n for y in ds for n in y["can_cu"] if n["loai"] == "kho")
    a, b = ds[0], ds[1]
    a, b = {**a, "ten": "Tập huấn chữa cháy"}, {**b, "ten": "Việc khác hẳn"}
    trong = {"muc_do": "chua", "can_cu": [], "thieu": "x", "lech": None}
    goc = {a["id"]: dict(trong), b["id"]: {**trong, "muc_do": "mot_phan", "can_cu": [{**nguon, "ten": "Tập huấn Chữa cháy, cứu nạn 2026"}]}}
    da_xet = []

    def xet(lam_, tc_, viec):
        da_xet.extend((y["id"], [n["ten"] for n in ds_n], ["trich" in n for n in ds_n]) for y, ds_n in viec)
        return {y["id"]: {**trong, "muc_do": muc, "can_cu": ds_n} for y, ds_n in viec}
    cu, t._xet = t._xet, xet
    try:
        for muc, mong in (("mot_phan", 1), ("chua", 0)):
            kq = {k: dict(v) for k, v in goc.items()}
            t._dung_chung(t.lay(lam), t.lay_tc(kho["tc"]), [(a, []), (b, [])], kq, {a["id"]: ["chữa cháy"], b["id"]: ["khác"]})
            assert (kq[a["id"]]["muc_do"] == "mot_phan") == bool(mong) and kq[b["id"]] == goc[b["id"]]
    finally:
        t._xet = cu
    assert da_xet[0] == (a["id"], ["Tập huấn Chữa cháy, cứu nạn 2026"], [False]) and {x[0] for x in da_xet} == {a["id"]}


@tc("BM3")
def test_cau_khong_bi_cut():
    """Đoạn trích không cắt giữa câu; câu dừng ở chữ nối thì bỏ vế dở dang, chỉ bớt chữ."""
    from app.kho import tu_danh_gia as t
    from app.kho.chu import cat_gon
    dai = "Trường báo cáo định kỳ. " * 60 + "Báo cáo đột xuất theo yêu cầu của cấp trên."
    assert cat_gon(dai, 1200).endswith("định kỳ.") and len(cat_gon("a" * 30 + " " + "b" * 2000, 1200)) == 30 and cat_gon("ngắn", 9) == "ngắn"
    cut = "kế hoạch quy định thực hiện báo cáo đột xuất khi có vụ việc phức tạp phát sinh hoặc theo yêu cầu của (MC.4.2.12)."
    sua = t._sua_cut(cut)
    assert sua == "Kế hoạch quy định thực hiện báo cáo đột xuất khi có vụ việc phức tạp phát sinh (MC.4.2.12)." and t._chi_cat(sua, cut)
    assert t._con_cut(cut) and not t._con_cut(sua)
    du = "Nhà trường có 28 lớp (MC.2.2.01, MC.2.2.02)."
    assert t._sua_cut(du) == du and t._sua_cut("Theo yêu cầu của (MC.1.1.01).") == "Theo yêu cầu của (MC.1.1.01)."


@tc("BM3")
def test_tin_co_ten_dung_viec_duoc_uu_tien(kho):
    """Nhiều tin nhắc tới cùng một việc: tin có tên nói đúng việc đó đứng đầu."""
    from app.kho import csdl, web_truong as w
    w.khoi_tao()
    with csdl.ket_noi() as c:
        for i in range(1, 41):
            ten, chu = ("Tập huấn Phòng cháy, chữa cháy", "Trường mời cán bộ đến hướng dẫn. " + "Nội dung dài. " * 200) if i == 7 else \
                (f"Bản tin tháng {i}", "Nhắc phòng cháy chữa cháy, phòng cháy chữa cháy.")
            c.execute("INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, mo_dau, noi_dung, so_anh, doc_luc) VALUES (?,?,?,?,?,'',?,0,1)",
                      (i, "x", f"https://truong.example/{i}", ten, "2026-11-13 08:00", chu))
            w._ghi_tim(c, i)
    assert w.tim_tin(["phòng cháy chữa cháy"], ["2026-2027"])[0]["tin_id"] == 7


@tc("BM3")
def test_con_lai_toan_ke_hoach_thi_ha_muc(kho):
    """Đọc lại hoặc người bỏ minh chứng mà chỉ còn kế hoạch: chương trình tự hạ, không chờ AI; mức người đã chọn thì giữ."""
    t, lam = kho["t"], _lam(kho)
    y = next(y for y in t.ket_qua(lam) if y["muc_do"] == "mot_phan" and y["can_cu"][0]["loai"] == "kho" and not t._doi_ke_hoach(y))
    kh, bc = {**y["can_cu"][0], "loai_vb": "KH"}, {**y["can_cu"][0], "loai_vb": "BC"}
    dat = lambda **k: t._ghi_kq(lam, y["id"], **{"muc_do": "mot_phan", "can_cu": [kh, bc], "muc_tay": 0, "sua_tay": 0, "lech": None, **k})
    muc = lambda: _y(kho, lam, y["ma"])["muc_do"]
    dat()
    t.bo_can_cu(lam, y["id"], 1)
    assert muc() == "ke_hoach"
    dat(muc_tay=1)
    t.bo_can_cu(lam, y["id"], 1)
    assert muc() == "mot_phan"
    dat(van="Trường đã tổ chức hoạt động này.", can_viet=0)
    kho["dem"]["sua"] = lambda ham, ds: [{"id": i, "minh_chung": [{"so": 1, "tra_loi": "mot_phan"}, {"so": 2, "tra_loi": "khong"}],
                                          "muc_do": "mot_phan", "thieu": "", "ly_do": ""} for i in range(1, 30)] if ham == "_doc_lai" else ds
    t._doc_lai(lam, {y["id"]})
    y2 = _y(kho, lam, y["ma"])
    assert y2["muc_do"] == "ke_hoach" and len(y2["can_cu"]) == 1


@tc("BM3")
def test_y_mot_phan_van_duoc_do_lai_theo_ten_tin(kho):
    """Ý đã "Một phần" vẫn được dò tiếp: AI xem tên mọi tin bài của năm học rồi gọi đúng tin, dù tin không có từ khóa của ý."""
    from app.kho import csdl, web_truong as w
    t = kho["t"]
    w.khoi_tao()
    with csdl.ket_noi() as c:
        for i in range(1, 301):
            ten, ngay, chu = f"Bản tin {i}", "2026-10-15 08:00", "Tin thường."
            if i == 9:
                ten, chu = "Thao giảng cấp trường", "Khối 4 thao giảng, có 12 giáo viên dự giờ."
            if i == 10:
                ten, ngay = "Thao giảng năm học trước", "2025-10-15 08:00"
            c.execute("INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, mo_dau, noi_dung, so_anh, doc_luc) VALUES (?,?,?,?,?,'',?,0,1)",
                      (i, "x", f"https://truong.example/{i}", ten, ngay, chu))
            w._ghi_tim(c, i)
    ten = w.ten_tin("2026-2027", 400)
    assert len(ten) > 298 and all(x["ngay"] >= "2026-08" for x in ten) and not any("năm học trước" in x["ten"] for x in ten)
    lam = _lam(kho)
    y = next(y for y in t.ket_qua(lam) if y["ten"].startswith("Sinh hoạt"))
    assert y["muc_do"] == "mot_phan" and {n["loai"] for n in y["can_cu"]} == {"kho", "tin"}      # giữ minh chứng cũ, thêm tin mới
    assert next(n for n in y["can_cu"] if n["loai"] == "tin")["tin_id"] == 9 and not t.lay(lam)["loi"]


@tc("BM3")
def test_ke_hoach_khong_bi_viet_nhu_da_lam():
    """Câu chỉ dựa vào kế hoạch phải nói rõ là kế hoạch; câu dùng mã của ý khác thì bỏ."""
    from app.kho import tu_danh_gia as t
    kh = {"loai": "kho", "loai_vb": "KH", "mc": ["MC.1.1.01"], "ten": "x", "chu": "x"}
    bc, tin = {**kh, "loai_vb": "BC", "mc": ["MC.1.1.02"]}, {**kh, "loai": "tin", "mc": ["MC.1.1.03"]}
    cc = [kh, bc, tin]
    cau = "Sau mỗi kì giám sát, Hiệu trưởng cùng rút kinh nghiệm (MC.1.1.01)."
    assert t._ro_ke_hoach(cau, cc) == ("Theo kế hoạch, sau mỗi kì giám sát, Hiệu trưởng cùng rút kinh nghiệm (MC.1.1.01).", False)
    for giu in ("Nhà trường xây dựng Kế hoạch số 1 về an toàn (MC.1.1.01).", "Tổ 4 đã dự giờ (MC.1.1.02).",
                "Tổ 4 dự giờ (MC.1.1.01, MC.1.1.03).", "Theo kế hoạch, sau mỗi kì giám sát (MC.1.1.01).", "Không có mã."):
        assert t._ro_ke_hoach(giu, cc) == (giu, False)
    assert t._ro_ke_hoach("Trường đã sửa sân chơi (MC.1.1.01).", cc)[1] is True
    assert t._la_du_dinh({**tin, "ten": "Kế hoạch tổ chức Hội thao"}) and not t._la_du_dinh({**tin, "ten": "Hội thao kéo co"})
    co = {"MC.1.1.01"}
    assert t._bo_ma_la("Ngày 19/10 học sinh đi trải nghiệm (MC.9.9.09).", co) == ""
    assert t._bo_ma_la("Có 28 lớp (MC.1.1.01, MC.9.9.09).", co) == "Có 28 lớp (MC.1.1.01)." and t._bo_ma_la(cau, co) == cau


@tc("BM3")
def test_co_viec_da_lam_thi_khong_ha_thanh_ke_hoach(kho):
    """AI đọc lại vừa nhận tin bài là việc đã làm vừa ghi "Mới có kế hoạch": theo minh chứng, không theo nhãn. Câu dùng mã lạ bị bỏ và hiện ra."""
    t, lam = kho["t"], _lam(kho)
    y = next(y for y in t.ket_qua(lam) if y["muc_do"] == "mot_phan" and y["can_cu"][0]["loai"] == "kho" and not t._doi_ke_hoach(y))
    kh, bc = {**y["can_cu"][0], "loai_vb": "KH", "mc": ["MC.8.8.01"]}, {**y["can_cu"][0], "loai_vb": "BC", "mc": ["MC.8.8.02"]}
    for tra_loi, mong in (("mot_phan", "mot_phan"), ("ke_hoach", "ke_hoach")):
        t._ghi_kq(lam, y["id"], muc_do="mot_phan", can_cu=[kh, bc], muc_tay=0, sua_tay=0, lech=None, van="Trường có làm (MC.8.8.02).", can_viet=0)
        kho["dem"]["sua"] = lambda ham, ds, k=tra_loi: [{"id": 1, "minh_chung": [{"so": 1, "tra_loi": "ke_hoach"}, {"so": 2, "tra_loi": k}],
                                                         "muc_do": "ke_hoach", "thieu": "kết quả", "ly_do": "x"}] if ham == "_doc_lai" else ds
        t._doc_lai(lam, {y["id"]})
        assert _y(kho, lam, y["ma"])["muc_do"] == mong
    kho["dem"]["sua"] = None
    van, bo, _ = t._doi_chieu(t.lay(lam), [({**y, "can_cu": [kh, bc]}, "Trường có làm (MC.8.8.02). Lớp 5 đi trải nghiệm (MC.7.7.07).")])[y["id"]]
    assert "7.7.07" not in van and "không thuộc ý này" in bo[0]["ly_do"]


@tc("BM3")
def test_nguon_lech_thi_de_trong(kho):
    """Anh dặn 28/12: không biết nguồn nào đúng thì để trống và nói rõ, người dùng điền sau. Web và Word cùng một câu."""
    import io
    from docx import Document
    t, lam = kho["t"], _lam(kho)
    t.viet(lam, chay_nen=False)
    y3 = _y(kho, lam, "1.3")
    t._ghi_kq(lam, y3["id"], van="Trường có 04 thạc sĩ và 40 đại học (MC.2.2.01).", sua_tay=0)
    ngay = {"mo_ta": "Ngày đi trải nghiệm khối 4, 5", "dung": 1, "nguoi": None,
            "chon": [{"gia_tri": "20/10/2026", "nguon": "13/KH-ĐĐ Đi trải nghiệm", "mc": []}, {"gia_tri": "19/10/2026", "nguon": "Bài đăng", "mc": []}]}
    y1 = _y(kho, lam, "1.1")
    t._ghi_kq(lam, y1["id"], lech=ngay, sua_tay=0, van="Ngày 19 tháng 10 năm 2026, khối 4, 5 đi trải nghiệm (MC.2.2.01).")
    ds = t.ket_qua(lam)
    assert _y(kho, lam, "1.3")["hien"] == "Trường có ........ thạc sĩ và 40 đại học (MC.2.2.01)."
    assert _y(kho, lam, "1.1")["hien"] == "Ngày ........, khối 4, 5 đi trải nghiệm (MC.2.2.01)."
    assert "13/KH-ĐĐ ghi 20/10/2026, «Bài đăng» ghi 19/10/2026" in t.chu_y(_y(kho, lam, "1.1"))
    cho = t.can_dien(ds)
    assert [x["loai"] for x in cho[:3]] == ["lech", "lech", "thieu"] and len(cho) == 2 + sum(bool(y["thieu"]) for y in ds)
    d = Document(io.BytesIO(t.tao_word(lam)[1]))
    chu = " ".join(o.text for bg in d.tables for h in bg.rows for o in h.cells)
    assert "Ngày ........, khối 4, 5" in chu and "19 tháng 10" not in chu and len(d.tables[-1].rows) == len(cho) + 1
    y4 = _y(kho, lam, "1.4")
    bao = t.dien(lam, [(y1["id"], "lech", "", "21/10/2026"), (y3["id"], "lech", "1", ""), (y4["id"], "thieu", "", "trường đã họp ngày 02/11"),
                       (_y(kho, lam, "1.2")["id"], "thieu", "", " ")], "Cô A")
    assert "3 chỗ" in bao and _y(kho, lam, "1.1")["hien"] == "Ngày 21/10/2026, khối 4, 5 đi trải nghiệm (MC.2.2.01)."
    assert "Trường có 05 thạc sĩ và 40 đại học" in t.chu_y(_y(kho, lam, "1.3")) and "05" not in _y(kho, lam, "1.3")["canh_bao"]
    y4 = _y(kho, lam, "1.4")
    assert t.chu_y(y4) == "Trường đã họp ngày 02/11." and y4["nguoi"] == "Cô A" and y4["muc_do"] == "chua"
    assert not any(x["y"]["ma"] in ("1.1", "1.3", "1.4") and x["loai"] == "lech" for x in t.can_dien(t.ket_qua(lam)))
    with pytest.raises(ValueError, match="Chưa điền"):
        t.dien(lam, [(y1["id"], "lech", "", "")], "Cô A")
    t._ghi_kq(lam, y1["id"], lech=ngay, sua_tay=0, van="Ngày 19/10/2026 đi trải nghiệm (MC.2.2.01).")      # sửa thẳng trong câu cũng là điền
    t.sua_van(lam, y1["id"], "Lớp 5 đi trải nghiệm ngày ........ (MC.2.2.01).", "Cô A")
    assert t.chua_chon(_y(kho, lam, "1.1"))
    t.sua_van(lam, y1["id"], "Lớp 5 đi trải nghiệm ngày 20/10/2026 (MC.2.2.01).", "Cô A")
    y1 = _y(kho, lam, "1.1")
    assert y1["lech"]["nguoi"] == "Cô A" and y1["lech"]["dung"] == 0 and "20/10/2026" in y1["hien"]


@tc("BM3")
def test_ke_hoach_nam_truoc_khong_dung_cho_nam_nay(kho):
    """Lỗi đo được 28/12 với AI thật: ý của năm nay lấy kế hoạch năm học trước làm minh chứng."""
    t, lam = kho["t"], _lam(kho)
    y = next(y for y in t.ket_qua(lam) if y["muc_do"] == "mot_phan" and y["can_cu"][0]["loai"] == "kho" and not t._doi_ke_hoach(y))
    n = {**y["can_cu"][0], "loai_vb": "KH", "nam_hoc": "2025-2026"}
    xet = {"muc_do": "ke_hoach", "can_cu": [{"nguon": "D1", "trich": n["trich"]}]}
    y = {**y, "ten": "Hoạt động trải nghiệm", "trich": "tổ chức hoạt động trải nghiệm"}
    assert t._kiem_xet(xet, {"D1": n}, "2.2", "2026-2027", y)["muc_do"] == "chua"
    assert t._kiem_xet(xet, {"D1": {**n, "nam_hoc": "2026-2027"}}, "2.2", "2026-2027", y)["muc_do"] == "ke_hoach"
    assert t._kiem_xet(xet, {"D1": n}, "2.2", "2026-2027", {**y, "trich": "tăng so với năm trước"})["can_cu"]
    assert t._kiem_xet({**xet, "muc_do": "mot_phan"}, {"D1": {**n, "loai_vb": "BC"}}, "2.2", "2026-2027", y)["can_cu"]    # báo cáo năm trước: để AI xét


@tc("BM3")
def test_mat_het_minh_chung_thi_tim_bu(kho):
    """Lỗi đo được 28/12 với AI thật: đọc lại bỏ hết minh chứng sai rồi báo "Chưa có", dù ý khác đang dùng đúng minh chứng cần."""
    t, lam = kho["t"], _lam(kho)
    t.viet(lam, chay_nen=False)
    ds = t.ket_qua(lam)
    a = next(y for y in ds if y["muc_do"] == "mot_phan" and y["can_cu"][0]["loai"] == "kho" and not y["lech"])
    b = next(y for y in ds if y["muc_do"] == "chua")
    dung = a["can_cu"][0]
    t._ghi_kq(lam, b["id"], muc_do="mot_phan", van="Trường có tổ chức bữa ăn (MC.8.8.01).", can_viet=0,
              can_cu=[{**dung, "doan_id": 99999, "mc": ["MC.8.8.01"], "ten": "Tin sai", "trich": "nói chuyện khác hẳn"}])
    so = [y["ma"] for y in t.ket_qua(lam) if y["van"] and y["can_cu"]].index(b["ma"])

    def sua(h, y):
        if h == "_doc_lai":
            return [{"id": 1 + so, "minh_chung": [{"so": 1, "tra_loi": "khong"}], "muc_do": "chua", "thieu": "biên bản", "ly_do": "Tin nói việc khác."}]
        return [{"id": 1, "muc_do": "mot_phan", "thieu": "biên bản", "can_cu": [{"nguon": f"D{i}", "trich": dung["trich"]} for i in range(1, 9)]}] if h == "_xet_mc" else y
    kho["dem"]["sua"] = sua
    t._doc_lai(lam, {b["id"]})
    y = _y(kho, lam, b["ma"])
    assert y["muc_do"] != "chua" and dung["doan_id"] in [n["doan_id"] for n in y["can_cu"]] and y["van"] and "8.8.01" not in y["van"]
    dl = t.xem_doc_lai(t.lay(lam), t.ket_qua(lam))
    assert "minh chứng đang dùng ở ý khác" in next(x for x in dl["sua"] if x["y"]["ma"] == b["ma"])["ly_do"]


@tc("BM3")
def test_o_trong_khong_che_viec_khac_cung_ngay(kho):
    """Lỗi đo được 28/12 với AI thật: hội thao cùng ngày 19/10 cũng bị che, và một chỗ lệch hiện hai dòng ở "Chỗ cần điền"."""
    t, lam = kho["t"], _lam(kho)
    ngay = {"mo_ta": "Ngày đi trải nghiệm khối 4, 5", "dung": 1, "nguoi": None,
            "chon": [{"gia_tri": "20/10/2026", "nguon": "13/KH-ĐĐ Đi trải nghiệm", "mc": ["MC.1.1.01"]}, {"gia_tri": "19/10/2026", "nguon": "Bài đăng", "mc": ["MC.1.1.02"]}]}
    a, b = _y(kho, lam, "1.1"), _y(kho, lam, "1.2")
    t._ghi_kq(lam, a["id"], lech=ngay, van="Khối 4 và khối 5 đi trải nghiệm ngày 19/10/2026 (MC.1.1.02).")
    t._ghi_kq(lam, b["id"], van="Khối 4 đi trải nghiệm ngày 19/10/2026 theo Kế hoạch 13 (MC.1.1.02). Kế hoạch ghi ngày 20/10/2026 (MC.1.1.01). "
              "Môn kéo co tổ chức ngày 19/10/2026 (MC.1.1.09).",
              lech={"mo_ta": "Ngày tổ chức", "dung": 0, "nguoi": None, "chon": [{**ngay["chon"][1]}, {**ngay["chon"][0], "mc": []}]})
    assert _y(kho, lam, "1.2")["hien"] == ("Khối 4 đi trải nghiệm ngày ........ theo Kế hoạch 13 (MC.1.1.02). Kế hoạch ghi ngày ........ (MC.1.1.01). "
                                           "Môn kéo co tổ chức ngày 19/10/2026 (MC.1.1.09).")
    cho = [x for x in t.can_dien(t.ket_qua(lam)) if x["loai"] == "lech" and x["y"]["id"] in (a["id"], b["id"])]
    assert [x["ma"] for x in cho] == ["1.1, 1.2"]
    t.dien(lam, [(a["id"], "lech", "0", "")], "Cô A")
    assert "20/10/2026" in _y(kho, lam, "1.1")["hien"] and "Môn kéo co tổ chức ngày 19/10/2026" in _y(kho, lam, "1.2")["hien"]
    assert "trải nghiệm ngày 20/10/2026" in _y(kho, lam, "1.2")["hien"] and not t.chua_chon(_y(kho, lam, "1.2"))
