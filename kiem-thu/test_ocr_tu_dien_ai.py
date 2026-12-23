"""OCR đọc tốt nhất (23/12/2026): từ điển sửa dấu của trường, bộ chữ Tesseract tốt nhất, Haiku chép trang quét.
Dữ liệu dựng theo lỗi thật đo trên 10 PDF quét của trường (Đống Đa → Đồng Đa 18 lần, Tân Hòa → Tán Hoà 8 lần...).
AI giả thay cho Haiku (không gọi mạng)."""
import json
import os
import sys

import pytest
from PIL import Image, ImageDraw

from conftest import GOC_REPO

sys.path.insert(0, GOC_REPO)
from app.kho import ai, ocr, tu_dien_ocr  # noqa: E402
from app.kho.dat_ten import doc  # noqa: E402


@pytest.fixture()
def kho(tmp_path, monkeypatch):
    from app.kho import csdl
    monkeypatch.setattr(csdl, "THU_MUC_KHO", str(tmp_path))
    monkeypatch.setattr(csdl, "DUONG_DAN_DB", str(tmp_path / "kho.db"))
    monkeypatch.setattr(ai, "_tep_cai_dat", lambda: str(tmp_path / "cai-dat-ai.json"))
    csdl.khoi_tao()
    return csdl


# ---- Từ điển sửa dấu ----
@pytest.mark.parametrize("sai, dung", [
    ("TRƯỜNG TIỂU HỌC ĐÔNG ĐA", "TRƯỜNG TIỂU HỌC ĐỐNG ĐA"),
    ("Trường Tiểu học Đồng Đa", "Trường Tiểu học Đống Đa"),
    ("Tán Hoà, ngày 20", "Tân Hòa, ngày 20"),
    ("Kế hoạch triên khai các hoạt động", "Kế hoạch triển khai các hoạt động"),
    ("KẾT QUÁ XÂY DỰNG", "KẾT QUẢ XÂY DỰNG"),
    ("Triên khai", "Triển khai"),          # giữ chữ hoa đầu câu
    ("trường tiểu học", "trường tiểu học"),  # chỉ đổi dấu, không đổi hoa/thường
])
def test_tu_dien_sua_dau(sai, dung):
    assert tu_dien_ocr.sua(sai) == dung


def test_tu_dien_khong_dung_chu_khac():
    for c in ("về việc tổ chức", "Đông Nam Á", "Hà Nội", "đóng góp", "kết thúc"):
        assert tu_dien_ocr.sua(c) == c


def test_tu_dien_quan_tri_them(kho):
    assert tu_dien_ocr.chuan_danh_sach("Ngô Thị Mỹ Linh\n  \nLinh\nNgô Thị Mỹ Linh") == ["Ngô Thị Mỹ Linh"]
    ai.luu_cai_dat(tu_dien_ocr="Ngô Thị Mỹ Linh")
    assert tu_dien_ocr.sua_theo_cai_dat("Cô Ngô Thi Mỳ Linh") == "Cô Ngô Thị Mỹ Linh"


def test_ngay_thang_bo_chu_tot():
    assert ocr.sua_chu_ocr("Tân Hòa, ngày l6 tháng 1] năm 2026") == "Tân Hòa, ngày 16 tháng 11 năm 2026"
    assert ocr.sua_chu_ocr("ngày 20 tháng Ï Ï năm 2O26") == "ngày 20 tháng 11 năm 2026"
    assert ocr.sua_chu_ocr("ngày 5 tháng 13 năm 2026") == "ngày 5 tháng 13 năm 2026"   # tháng 13 không có: giữ


def test_ky_hieu_mat_net_d():
    dau = "TRƯỜNG TIỂU HỌC ĐỐNG ĐA\nSố: 432/KH-ĐĐ Tân Hòa, ngày 15 tháng 10 năm 2026\nKẾ HOẠCH\nPhối hợp\n"
    assert doc(dau, "432-KH.pdf", goc_trai="Số: 432/KH-ĐD")["so_hieu"] == "432/KH-ĐĐ"


# ---- Haiku chép trang quét ----
def _anh_trang(tmp_path):
    p = tmp_path / "trang.png"
    a = Image.new("RGB", (1240, 1754), "white")
    ImageDraw.Draw(a).text((100, 100), "KE HOACH", fill="black")
    a.save(p)
    return str(p)


def test_ai_chep_trang_khi_bat(kho, tmp_path, monkeypatch):
    gui = {}

    def post(url, body, headers, giay):
        gui.update(body)
        return {"content": [{"type": "text", "text": "TRƯỜNG TIỂU HỌC ĐỐNG ĐA\nđạt 05 giải II, 03 giải III"}],
                "stop_reason": "end_turn", "usage": {"input_tokens": 2600, "output_tokens": 1400}}
    monkeypatch.setattr(ai, "_post", post)
    monkeypatch.setattr(ai, "_khoa_claude", lambda: "khoa-thu")
    ai.luu_cai_dat(ocr_ai_bat=True, nao="claude")
    tk = {}
    trang = ocr.doc_anh(_anh_trang(tmp_path), ho_so_id=7, thong_ke=tk)
    assert trang == [(1, "TRƯỜNG TIỂU HỌC ĐỐNG ĐA\nđạt 05 giải II, 03 giải III")]
    assert tk["trang_ai"] == {1}
    anh = gui["messages"][0]["content"][0]
    assert anh["type"] == "image" and anh["source"]["media_type"] == "image/jpeg"
    from PIL import Image as I
    import base64
    import io
    assert max(I.open(io.BytesIO(base64.b64decode(anh["source"]["data"]))).size) <= ocr.CANH_DAI_AI
    with kho.ket_noi() as c:
        r = c.execute("SELECT ho_so_id, trang, usd FROM ocr_ai").fetchone()
    assert (r[0], r[1]) == (7, 1) and abs(r[2] - 0.00096) < 1e-9


def test_ai_loi_thi_ve_tesseract(kho, tmp_path, monkeypatch):
    def hong(*a):
        raise OSError("mất mạng")
    monkeypatch.setattr(ai, "_post", hong)
    monkeypatch.setattr(ai, "_khoa_claude", lambda: "khoa-thu")
    monkeypatch.setattr(ocr, "_doc", lambda anh: "chữ Tesseract")
    ai.luu_cai_dat(ocr_ai_bat=True, nao="claude")
    tk = {}
    assert ocr.doc_anh(_anh_trang(tmp_path), 1, tk) == [(1, "chữ Tesseract")]
    assert tk["loi_ai"] == 1 and tk["trang_tess"] == {1}


def test_tat_ai_khong_goi(kho, tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "_post", lambda *a: pytest.fail("không được gọi AI khi chưa bật"))
    monkeypatch.setattr(ai, "_khoa_claude", lambda: "khoa-thu")
    monkeypatch.setattr(ocr, "_doc", lambda anh: "chữ Tesseract")
    assert ocr.doc_anh(_anh_trang(tmp_path), 1, {}) == [(1, "chữ Tesseract")]


def test_bao_gia_va_doc_lai_ho_so_quet(kho):
    with kho.ket_noi() as c:
        for i, (ghi_chu, so_trang) in enumerate([("Chữ đọc từ ảnh bằng OCR, có thể sai vài chữ.", 3),
                                                 ("Chữ đọc từ ảnh bằng OCR, có thể sai vài chữ.", 2), (None, 5)]):
            c.execute("INSERT INTO ho_so (ten_goc, duoi, sha256, co_byte, nguon, nguoi_nop, ten_nguoi_nop, pham_vi, trang_thai, "
                      "duong_dan, nap_luc, cap_nhat_luc, ghi_chu, so_trang) VALUES (?, '.pdf', ?, 1, 'tai_len', 1, 'Cô Linh', "
                      "'chung', 'xong', 'goc/x.pdf', 0, 0, ?, ?)", (f"{i}.pdf", f"h{i}", ghi_chu, so_trang))
    bg = ocr.bao_gia_doc_lai()
    assert bg["ho_so"] == 2 and bg["trang"] == 5 and abs(bg["usd"] - 5 * 0.00096) < 1e-9
    assert ocr.doc_lai_ho_so_quet() == 2
    with kho.ket_noi() as c:
        assert c.execute("SELECT COUNT(*) FROM ho_so WHERE trang_thai='cho_nap'").fetchone()[0] == 2


def test_bo_chu_tot_dung_khi_co(kho, tmp_path):
    assert "--tessdata-dir" not in ocr._cau_hinh(3)
    os.makedirs(ocr.thu_muc_bo_chu(), exist_ok=True)
    with open(os.path.join(ocr.thu_muc_bo_chu(), "vie.traineddata"), "wb") as f:
        f.write(b"x" * 6_000_000)
    assert f"--tessdata-dir {ocr.thu_muc_bo_chu()}" in ocr._cau_hinh(3)
