"""Lỗi cần sửa 13–15 (18/12/2026): số hiệu viết tay đọc sai (469 → 462), ngày ký lấy nhầm ngày của văn bản
"Căn cứ", số La Mã bản quét đọc thành chữ ("giải H", "giải IH"). Dữ liệu dựng giống bản quét thật của trường."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.kho import ai, nap  # noqa: E402
from app.kho.dat_ten import doc  # noqa: E402
from app.kho.ocr import sua_chu_ocr  # noqa: E402

DAU = ("UBND PHƯỜNG TÂN HÒA CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
       "TRƯỜNG TIỂU HỌC ĐỐNG ĐA Độc lập - Tự do - Hạnh phúc\n")


# ---- Lỗi 15: số La Mã ----
def test_la_ma_sau_giai_hang_phan():
    assert sua_chu_ocr("đạt giải H cấp trường, giải IH, giải Ill") == "đạt giải II cấp trường, giải III, giải III"
    assert sua_chu_ocr("hạng lI; học kỳ H; mục V1") == "hạng II; học kỳ II; mục VI"


def test_la_ma_dau_muc_viet_hoa():
    assert sua_chu_ocr("H. MỤC TIÊU YÊU CẦU\nIH. TỔ CHỨC THỰC HIỆN") == "II. MỤC TIÊU YÊU CẦU\nIII. TỔ CHỨC THỰC HIỆN"


def test_la_ma_khong_sua_chu_thuong():
    # Chữ H, I thật trong câu không bị đổi.
    for c in ("HUY HIỆU", "Hà Nội", "Hướng dẫn H tiết", "Ban ĐDCM học sinh"):
        assert sua_chu_ocr(c) == c


# ---- Lỗi 14: ngày ký ----
def test_ngay_ky_ocr_doc_l6():
    chu = sua_chu_ocr(DAU + "Số: 470/KH-ĐĐ Tân Hòa, ngày l6 tháng 11 năm 2026\nKẾ HOẠCH\nXây dựng trường học hạnh phúc\n"
                      "Căn cứ Kế hoạch số 12/KH-UBND ngày 16 tháng 10 năm 2023 của UBND\n")
    assert doc(chu, "470-KH.pdf")["ngay"] == "2026-11-16"


def test_ngay_ky_khong_lay_ngay_can_cu():
    # Dòng ngày ký đọc không ra → không được lấy ngày của văn bản Căn cứ.
    chu = DAU + ("Số: 194/QĐ-ĐĐ\nQUYẾT ĐỊNH\nPhân công nhiệm vụ\n"
                 "Căn cứ Quyết định số 08/QĐ-UBND ngày 01 tháng 7 năm 2025 của Ủy ban\n")
    assert doc(chu, "194-QD.pdf")["ngay"] is None


# ---- Lỗi 13: số hiệu ----
def test_so_hieu_lay_o_goc_trai_khong_lay_trong_bai():
    chu = DAU + "Số: 462/KH-ĐĐ Tân Hòa, ngày 12 tháng 11 năm 2026\nKẾ HOẠCH\nTriển khai\n"
    k = doc(chu, "469-KH.pdf", goc_trai="TRƯỜNG TIỂU HỌC ĐỐNG ĐA\nSố: 469/KH-ĐĐ\n")
    assert k["so_hieu"] == "469/KH-ĐĐ" and not k["so_can_kiem"]


def test_so_viet_tay_doc_khong_ra_thi_can_kiem():
    chu = DAU + ("Số: ñ32/KH-ĐĐ Tân Hòa, ngày 15 tháng 10 năm 2026\nKẾ HOẠCH\nPhối hợp với Ban ĐDCM\n"
                 "Căn cứ Kế hoạch số 385/KH-UBND ngày 01 tháng 9 năm 2026\n")
    k = doc(chu, "432-KH.pdf", goc_trai="Số: ñ32/KH-ĐĐ")
    assert k["so_hieu"] == "432/KH-ĐĐ" and k["so_can_kiem"] and k["ngay"] == "2026-10-15"


def test_khong_lay_van_ban_kem_theo_lam_so_hieu():
    chu = "PHỤ LỤC II\nPHIẾU TỰ ĐÁNH GIÁ\n(Kèm theo Kế hoạch số 11980/KH-SGDĐT ngày 3 tháng 10 năm 2026)\n"
    assert doc(chu, "02-PL2 Phieu tu danh gia.pdf")["so_hieu"] is None


def test_ky_hieu_nhan_doi_chu():
    assert doc(DAU + "Số: 193/QĐĐ-ĐĐ\nQUYẾT ĐỊNH\nThành lập Ban\n", "x.pdf")["so_hieu"] == "193/QĐ-ĐĐ"


def test_ten_loai_dinh_chu_va_rac():
    k = doc(DAU + "Số: 477/BC-ĐĐ\n_—__ BÁOCÁO.\nKẾT QUẢ XÂY DỰNG TRƯỜNG HỌC XANH\nPHẢN 1. THÔNG TIN CHUNG\n", "x.pdf")
    assert k["tieu_de"] == "Báo cáo kết quả xây dựng trường học xanh"


def test_ai_nhin_anh_goc_doc_so(monkeypatch):
    gui = {}

    def post(url, body, headers, giay):
        gui.update(body)
        return {"content": [{"type": "text", "text": '{"so": "432"}'}], "usage": {"input_tokens": 900, "output_tokens": 8}}
    monkeypatch.setattr(ai, "_post", post)
    monkeypatch.setattr(ai, "dung_claude", lambda: True)
    monkeypatch.setattr(ai, "_khoa_claude", lambda: "khoa-thu")
    tt = {"so_hieu": "432/KH-ĐĐ", "loai": "KH", "co_quan": "ĐĐ"}
    nap._ai_doc_so_hieu(tt, b"\x89PNG anh", "432-KH.pdf")
    assert tt["so_hieu"] == "432/KH-ĐĐ"
    noi_dung = gui["messages"][0]["content"]
    assert noi_dung[0]["type"] == "image" and "Số:" in noi_dung[1]["text"]


def test_ai_khong_chac_thi_giu_so_cu(monkeypatch):
    monkeypatch.setattr(ai, "_post", lambda *a: {"content": [{"type": "text", "text": '{"so": ""}'}]})
    monkeypatch.setattr(ai, "dung_claude", lambda: True)
    monkeypatch.setattr(ai, "_khoa_claude", lambda: "khoa-thu")
    tt = {"so_hieu": "432/KH-ĐĐ", "loai": "KH", "co_quan": "ĐĐ"}
    nap._ai_doc_so_hieu(tt, b"anh", "432-KH.pdf")
    assert tt["so_hieu"] == "432/KH-ĐĐ"
