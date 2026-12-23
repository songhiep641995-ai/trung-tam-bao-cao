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
        ham = next(h for d, h in (("TÁCH TIÊU CHÍ", may._tach_y), ("KẾ HOẠCH TÌM", may._tim_mc), ("XÉT MINH CHỨNG", may._xet_mc),
                                  ("VIẾT HIỆN TRẠNG", may._viet_ht)) if d in loi_nhac)
        y = ham(loi_nhac)
        if dem["sua"]:
            y = dem["sua"](ham.__name__, y)
        return json.dumps({"y": y}, ensure_ascii=False), {"nguon": "claude", "mo_hinh": "gia", "token_vao": 5000, "token_ra": 500}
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
    assert t.dem(ds) == {"co": 1, "mot_phan": 8, "chua": 6}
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
    with pytest.raises(ValueError):                                    # đổi số mà chưa viết lại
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


@tc("BM1")
def test_quyen_trang_tu_danh_gia(gv, bgh):
    """Giáo viên không vào được trang Báo cáo tự đánh giá; BGH vào được."""
    assert gv.get("/tu-danh-gia").status_code == 403 and gv.post("/tu-danh-gia/1/viec", data={"viec": "xoa"}).status_code == 403
    r = bgh.get("/tu-danh-gia")
    assert r.status_code == 200 and "Báo cáo tự đánh giá" in r.text
