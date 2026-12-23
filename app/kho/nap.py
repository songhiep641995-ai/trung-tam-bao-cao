"""Nạp một hồ sơ: nối các khâu lấy chữ → đặt tên → chia đoạn → ghi chỉ mục.

Gọi từ thợ nạp (app/tho_nap.py). Lỗi ở khâu nào thì ghi rõ khâu đó vào hồ sơ, tệp gốc không bị mất.
"""
import os
import shutil
import traceback

from . import ai, chia_doan, csdl, dat_ten, lay_chu, ocr


def _cho_trong(thu_muc_tuong_doi: str, ten_luu: str, duoi: str, bo_qua: str | None = None) -> str:
    """Đường dẫn tương đối chưa bị chiếm; trùng tên thì thêm -2, -3..."""
    os.makedirs(csdl.duong_dan_that(f"goc/{thu_muc_tuong_doi}"), exist_ok=True)
    for i in range(1, 1000):
        hau_to = "" if i == 1 else f"-{i}"
        p = f"goc/{thu_muc_tuong_doi}/{ten_luu}{hau_to}{duoi}"
        if p == bo_qua or not os.path.exists(csdl.duong_dan_that(p)):
            return p
    raise RuntimeError("Quá nhiều tệp trùng tên")


def _chuyen(h, thong_tin: dict) -> tuple[str, str, str]:
    """Đặt tên và chuyển tệp vào đúng thư mục trong goc/. Trả về (tên hiển thị, tên lưu, đường dẫn mới)."""
    hien_thi, ten_luu = dat_ten.dat_ten(thong_tin)
    moi = _cho_trong(dat_ten.thu_muc_luu(thong_tin), ten_luu, h["duoi"], bo_qua=h["duong_dan"])
    if moi != h["duong_dan"]:
        shutil.move(csdl.duong_dan_that(h["duong_dan"]), csdl.duong_dan_that(moi))
    ten_luu_that = os.path.splitext(os.path.basename(moi))[0]
    return hien_thi, ten_luu_that, moi


def _doc_goc(p: str, duoi: str) -> tuple[str, bytes | None]:
    try:
        return ocr.doc_goc_trai(p, duoi)
    except Exception:
        traceback.print_exc()
        return "", None


def _ai_doc_so_hieu(thong_tin: dict, anh_goc: bytes, ten_goc: str) -> None:
    """Số hiệu viết tay mà OCR đọc không ra (hoặc khác tên tệp): nhờ AI nhìn ảnh góc số hiệu.
    Chỉ chạy khi đã bật Claude; tốn khoảng 0,0002 USD một lần. AI trả sai dạng thì giữ số đang có."""
    if not ai.dung_claude() or not thong_tin.get("so_hieu") and not thong_tin.get("loai"):
        return
    try:
        so = ai.doc_so_hieu_trong_anh(anh_goc)
    except Exception as e:
        print(f"[so-hieu] AI không đọc được số hiệu của {ten_goc!r}: {type(e).__name__}", flush=True)
        return
    if not so:
        return
    cu = thong_tin.get("so_hieu") or ""
    ky_hieu = cu.split("/", 1)[1] if "/" in cu else "-".join(x for x in (thong_tin.get("loai"), thong_tin.get("co_quan")) if x)
    thong_tin["so_hieu"] = f"{so}/{ky_hieu}" if ky_hieu else so
    print(f"[so-hieu] {ten_goc!r}: AI đọc số viết tay = {so} (trước: {cu or 'chưa có'})", flush=True)


def nap_mot(ho_so_id: int):
    h = csdl.lay(ho_so_id)
    csdl.cap_nhat(ho_so_id, trang_thai="dang_nap", loi=None)
    khau = "lấy chữ"
    try:
        kq = lay_chu.lay(csdl.duong_dan_that(h["duong_dan"]), h["duoi"])
        da_ocr = False
        goc_trai, anh_goc = "", None
        if kq.can_ocr and ocr.co_ocr():
            khau = "đọc ảnh (OCR)"
            p = csdl.duong_dan_that(h["duong_dan"])
            da_ocr = True
            try:
                tk = {}
                if h["duoi"] == ".pdf":
                    trang_co_chu = {so for so, _ in kq.trang}
                    if 1 not in trang_co_chu:
                        goc_trai, anh_goc = _doc_goc(p, h["duoi"])
                    them = ocr.doc_pdf(p, trang_co_chu, ho_so_id, tk)
                    kq.trang = sorted(kq.trang + them, key=lambda x: x[0] or 0)
                else:
                    goc_trai, anh_goc = _doc_goc(p, h["duoi"])
                    kq.trang = ocr.doc_anh(p, ho_so_id, tk)
                    kq.so_trang = 1
                if 1 in tk.get("trang_ai", ()):
                    goc_trai = ""        # AI đã chép trang 1 (cả dòng "Số:") – tin bản AI hơn Tesseract đọc góc
                if len(kq.chu) < 30:
                    kq.ghi_chu = "Đã thử đọc ảnh bằng OCR nhưng gần như không thấy chữ."
                elif tk.get("trang_ai") and not tk.get("trang_tess"):
                    kq.ghi_chu = f"Chữ đọc từ ảnh bằng AI ({ai.mo_ta_nao()})."
                elif tk.get("trang_ai"):
                    kq.ghi_chu = (f"Chữ đọc từ ảnh: {len(tk['trang_ai'])} trang bằng AI, {len(tk['trang_tess'])} trang bằng "
                                  "OCR (có thể sai vài chữ).")
                else:
                    kq.ghi_chu = "Chữ đọc từ ảnh bằng OCR, có thể sai vài chữ."
            except Exception as e:   # ảnh hỏng, định dạng lạ: vẫn giữ bản gốc trong kho, chỉ không có chữ
                traceback.print_exc()
                kq.ghi_chu = f"Không đọc được chữ trong ảnh ({type(e).__name__}). Bản gốc vẫn lưu, tìm theo tên tệp."
        khau = "đặt tên"
        if h["da_sua_tay"]:
            thong_tin = {k: h[k] for k in ("so_hieu", "loai", "co_quan", "ngay", "nam_hoc", "tieu_de")}
        else:
            thong_tin = dat_ten.doc(kq.chu, h["ten_goc"], kq.goi_y_tieu_de, goc_trai)
            if thong_tin.pop("so_can_kiem", False) and anh_goc:
                _ai_doc_so_hieu(thong_tin, anh_goc, h["ten_goc"])
        hien_thi, ten_luu, duong_dan = _chuyen(h, thong_tin)
        khau = "ghi chỉ mục"
        doan = chia_doan.chia(kq.trang)
        trang_thai = "cho_ocr" if kq.can_ocr and not da_ocr and len(kq.chu) < 200 else "xong"
        csdl.ghi_chi_muc(
            ho_so_id, doan, kq.o, **thong_tin, ten_hien_thi=hien_thi, ten_luu=ten_luu, duong_dan=duong_dan,
            mo_dau=kq.chu[:600], so_trang=kq.so_trang or None, so_doan=len(doan), so_ky_tu=len(kq.chu),
            ghi_chu=kq.ghi_chu or None, trang_thai=trang_thai)
        if trang_thai == "xong":
            khau = "xếp hàng đọc hiểu"
            from . import doc_hieu, ghep_anh
            doc_hieu.xep_hang(ho_so_id, xoa_cu=True)          # GĐ11.3: AI đọc hiểu khi quản trị đã bật
            if thong_tin.get("loai") in ghep_anh.LOAI_KE_HOACH:
                ghep_anh.ghep_lai()                             # GĐ11.2: kế hoạch mới có thể khớp tin ảnh cũ
    except Exception as e:
        traceback.print_exc()
        csdl.cap_nhat(ho_so_id, trang_thai="loi", loi=f"Lỗi ở khâu {khau}: {type(e).__name__}: {e}"[:500])
        csdl.ghi_thao_tac(None, "nap_loi", ho_so_id, f"{khau}: {e}")


def sua_tay(ho_so_id: int, so_hieu: str, tieu_de: str, nam_hoc: str, ngay: str | None = None):
    """Người dùng sửa số hiệu / tiêu đề / năm học: đặt lại tên và đổi tên tệp trên ổ."""
    h = csdl.lay(ho_so_id)
    thong_tin = {"so_hieu": so_hieu or None, "tieu_de": tieu_de, "nam_hoc": nam_hoc or None,
                 "loai": h["loai"], "co_quan": h["co_quan"], "ngay": ngay if ngay is not None else h["ngay"]}
    if so_hieu:
        ky_hieu = [p for p in so_hieu.split("/")[1:] if not p.isdigit()]
        if ky_hieu:
            phan = ky_hieu[-1].split("-")
            thong_tin["loai"], thong_tin["co_quan"] = phan[0], "-".join(phan[1:]) or None
    if h["trang_thai"] in ("cho_nap", "dang_nap"):
        # chưa nạp xong: chỉ ghi lại, thợ nạp sẽ dùng thông tin này
        csdl.cap_nhat_ten(ho_so_id, **thong_tin, da_sua_tay=1)
        return
    hien_thi, ten_luu, duong_dan = _chuyen(h, thong_tin)
    csdl.cap_nhat_ten(ho_so_id, **thong_tin, ten_hien_thi=hien_thi, ten_luu=ten_luu, duong_dan=duong_dan, da_sua_tay=1)
