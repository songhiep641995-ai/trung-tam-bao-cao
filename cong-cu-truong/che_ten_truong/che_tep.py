"""Chọn cách che theo loại tệp, che cả tên tệp, không bao giờ ghi đè tệp gốc."""
import os
import traceback
from dataclasses import dataclass, field

from . import che_anh, che_excel, che_pdf, che_pptx, che_word
from .chung import BaoCao

CACH_CHE = {".docx": che_word.che, ".xlsx": che_excel.che, ".xlsm": che_excel.che, ".pptx": che_pptx.che,
            ".pdf": che_pdf.che, **{d: che_anh.che for d in che_anh.DUOI_ANH}}
CU = {".doc": "Word", ".xls": "Excel", ".ppt": "PowerPoint"}
NHAN = sorted(CACH_CHE)


@dataclass
class KetQua:
    ten_goc: str
    ten_ra: str = ""
    bao_cao: BaoCao = field(default_factory=BaoCao)
    loi: str = ""

    @property
    def tot(self):
        return not self.loi and not self.bao_cao.nghi and not self.bao_cao.trung_ten and not self.bao_cao.ghi_chu


def ten_ra(bo, ten_goc: str, thu_muc: str) -> str:
    goc, duoi = os.path.splitext(os.path.basename(ten_goc))
    kq = bo.thay_the(goc)
    goc = kq.chu_moi.replace("**/**/****", "xx-xx-xxxx").replace("?", "x")
    for ky in '<>:"/\\|*':
        goc = goc.replace(ky, "-")
    ten, n = goc + duoi, 2
    while os.path.exists(os.path.join(thu_muc, ten)):
        ten, n = f"{goc} ({n}){duoi}", n + 1
    return ten


def che_mot_tep(bo, vao: str, thu_muc_ra: str, ten_hien: str | None = None) -> KetQua:
    ten_hien = ten_hien or os.path.basename(vao)
    kq = KetQua(ten_hien)
    duoi = os.path.splitext(ten_hien)[1].lower()
    if duoi in CU:
        kq.loi = f"Tệp {CU[duoi]} đời cũ: mở bằng {CU[duoi]}, chọn Lưu thành ({duoi}x) rồi che lại"
        return kq
    if duoi not in CACH_CHE:
        kq.loi = "Chưa che được loại tệp này. Nhận: " + ", ".join(NHAN)
        return kq
    os.makedirs(thu_muc_ra, exist_ok=True)
    kq.ten_ra = ten_ra(bo, ten_hien, thu_muc_ra)
    dich = os.path.join(thu_muc_ra, kq.ten_ra)
    tam = dich + ".dang-che" + duoi
    try:
        kq.bao_cao = CACH_CHE[duoi](bo, vao, tam)
        os.replace(tam, dich)
    except Exception as e:                        # tệp hỏng / có mật khẩu…: không để lại bản dở dang
        if os.path.exists(tam):
            os.remove(tam)
        kq.loi = str(e) or type(e).__name__
        kq.ten_ra = ""
        if os.environ.get("CHE_TEN_GO_LOI"):
            traceback.print_exc()
    return kq
