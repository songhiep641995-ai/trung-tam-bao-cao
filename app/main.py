"""Website trung tâm điều khiển: 5 màn hình.

  /dang-nhap   1. Đăng nhập
  /giao-viec   2. Giao việc (tải thông tư/mẫu + lời dặn)
  /tien-do     3. Tiến độ (7 bước, trả lời câu hỏi của Hermes)
  /cho-duyet   4. Chờ duyệt (xem bản nháp, ô lệch, nguồn; duyệt hoặc trả lại)
  /kho         5. Báo cáo đã duyệt (tìm, tải bản đã duyệt, xem nhật ký)
  /tai-khoan   Quản trị: thêm tài khoản, đặt vai trò, khóa, đặt lại mật khẩu
  /doi-mat-khau  Mọi người tự đổi mật khẩu
  /ho-so (thẻ cua-toi|chung|toan-kho), /ho-so/<số>   Kho hồ sơ một trang: tra cứu, nộp, xem, sửa tên, tải bản gốc
  /nhat-ky                                   BGH: nhật ký thao tác

Ai được vào trang nào: xem phan_quyen.py.

Chạy thử:  uvicorn app.main:app --reload
"""
import json
import re
import os
import secrets
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

from fastapi import FastAPI, Form, Request, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import db, mat_khau, phan_quyen, tho_nap
from .kho import csdl as kho_db
from .kho import nap as kho_nap, nhan_tep
from .kho import chu as kho_chu
from .kho import tim as kho_tim
from .kho import hoi as kho_hoi
from .kho import so_lieu as kho_so_lieu, dong_bo_drive
from .kho import du_lieu_truong as dlt, hoi_du_lieu, hoi_sql, ai as kho_ai
from .kho import ocr as kho_ocr, tu_dien_ocr
from .kho import web_truong, ghep_anh, doc_hieu, bao_cao_mau, dien_mau, mot_cua, tu_danh_gia as tdg, soat, viec_cho
from .kho import lay_chu as kho_lay_chu

THU_MUC = os.path.dirname(__file__)
GIO_VN = timezone(timedelta(hours=7))

app = FastAPI(title="Trung tâm báo cáo – TH Đống Đa", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ.get("KHOA_PHIEN") or secrets.token_hex(32),
    same_site="strict",                      # chặn trang lạ gửi form thay mình
    https_only=os.environ.get("CHI_HTTPS", "1") == "1",
    max_age=8 * 3600,
)
app.mount("/static", StaticFiles(directory=os.path.join(THU_MUC, "static")), name="static")
mau = Jinja2Templates(directory=os.path.join(THU_MUC, "templates"))
mau.env.filters["gio"] = lambda t: datetime.fromtimestamp(t, GIO_VN).strftime("%H:%M %d/%m/%Y") if t else ""
mau.env.globals["co_quyen"] = phan_quyen.co_quyen
# Tên trợ lý hiện trên giao diện; bộ não AI bên trong (Gemma...) đổi được mà không phải sửa giao diện
mau.env.globals["TEN_TRO_LY"] = os.environ.get("TEN_TRO_LY", "Bé Mây - Trợ Lý")
mau.env.globals["DONG_PHU_TRO_LY"] = os.environ.get("DONG_PHU_TRO_LY", "Truy vấn dữ liệu tức thời")
mau.env.globals["ten_vai_tro"] = phan_quyen.ten_vai_tro
mau.env.globals["VAI_TRO"] = phan_quyen.VAI_TRO
mau.env.globals["TT_HO_SO"] = kho_db.TRANG_THAI
mau.env.globals["PHAM_VI"] = kho_db.PHAM_VI
mau.env.globals["TEN_THAO_TAC"] = {"nop": "nộp", "sua": "sửa thông tin", "tai": "tải về", "nap_loi": "lỗi khi nạp",
                                  "an": "ẩn", "hien": "hiện lại", "chung": "chuyển sang Chung",
                                  "rieng": "chuyển sang Riêng", "xoa": "xóa khỏi kho",
                                  "ds_hs": "danh sách học sinh", "drive": "đồng bộ Drive",
                                  "du_lieu_truong": "dữ liệu trường", "cai_dat_ai": "cài đặt AI",
                                  "dang_nhap_sai": "đăng nhập sai", "web_truong": "đọc website trường",
                                  "ghep_anh": "ghép ảnh minh chứng", "su_kien": "sổ sự kiện",
                                  "doc_hieu": "AI đọc hiểu", "mau_bao_cao": "mẫu báo cáo", "tu_danh_gia": "tự đánh giá",
                                  "soat": "soát trước khi nộp"}
mau.env.filters["co"] = lambda n: (f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB").replace(".", ",")
from .kho.dat_ten import LOAI_VAN_BAN as _LOAI
_TEN_LOAI = {}
for _ten, _ma in _LOAI.items():
    _TEN_LOAI.setdefault(_ma, _ten[:1] + _ten[1:].lower())
mau.env.filters["ten_loai"] = lambda ma: f"{_TEN_LOAI[ma]} ({ma})" if ma in _TEN_LOAI else ma
mau.env.filters["ngay_vn"] = lambda d: f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d else ""

_lan_sai: dict[str, list[float]] = {}  # chống dò mật khẩu: tối đa 5 lần sai / 15 phút


@app.on_event("startup")
def _bat_dau():
    db.khoi_tao()
    kho_db.khoi_tao()
    dlt.khoi_tao()
    hoi_sql.khoi_tao()
    web_truong.khoi_tao()
    ghep_anh.khoi_tao()
    bao_cao_mau.khoi_tao()
    dien_mau.khoi_tao()
    tdg.khoi_tao()
    soat.khoi_tao()
    doc_hieu.khoi_dong()            # chỉ đọc khi quản trị đã bật (sau khi xem báo giá)
    if os.environ.get("TAT_THO_NAP") != "1":
        tho_nap.khoi_dong()
    if os.environ.get("TAT_WEB_TRUONG") != "1":
        web_truong.khoi_dong()      # kiểm kết nối web trường + tự đọc mỗi sáng


def nguoi_dung(request: Request):
    """Tài khoản đang đăng nhập, hoặc None. Tài khoản vừa bị khóa thì coi như đã đăng xuất."""
    tk_id = db.tk_cua_phien(request.session.get("phien"))
    tk = db.lay_tai_khoan(tk_id) if tk_id else None
    return tk if tk and tk["hoat_dong"] else None


class ChuaDangNhap(Exception):
    pass


class KhongDuQuyen(Exception):
    pass


def yeu_cau(request: Request, viec: str | None = None):
    """Đặt ở đầu mỗi trang: chưa đăng nhập thì về trang đăng nhập; không đủ quyền thì báo 403.
    viec là tên quyền trong phan_quyen.QUYEN; None = chỉ cần đăng nhập."""
    toi = nguoi_dung(request)
    if not toi:
        raise ChuaDangNhap()
    if viec and not phan_quyen.co_quyen(toi, viec):
        raise KhongDuQuyen()
    return toi


@app.exception_handler(ChuaDangNhap)
def _chua_dang_nhap(request: Request, exc):
    if request.method == "GET" and request.url.path.endswith("/trang-thai"):
        return JSONResponse({"dang_nhap": False})
    return ve_dang_nhap()


@app.exception_handler(KhongDuQuyen)
def _khong_du_quyen(request: Request, exc):
    r = trang(request, "khong_du_quyen.html")
    r.status_code = 403
    return r


def trang(request: Request, ten: str, **du_lieu):
    du_lieu.setdefault("toi", nguoi_dung(request))
    du_lieu["duong_dan"] = request.url.path
    return mau.TemplateResponse(request, ten, du_lieu)


def ve_dang_nhap():
    return RedirectResponse("/dang-nhap", status_code=303)


# ---------- 1. Đăng nhập ----------

@app.get("/dang-nhap", response_class=HTMLResponse)
def dang_nhap_form(request: Request):
    return trang(request, "dang_nhap.html", loi=None, toi=None)


@app.post("/dang-nhap")
def dang_nhap(request: Request, ten: str = Form(...), mk: str = Form(...)):
    ip = request.client.host if request.client else "?"
    gan_day = [t for t in _lan_sai.get(ip, []) if time.time() - t < 900]
    if len(gan_day) >= 5:
        return trang(request, "dang_nhap.html", loi="Sai quá nhiều lần. Thử lại sau 15 phút.", toi=None)
    tk = db.tim_tai_khoan(ten.strip())
    if not tk or not mat_khau.kiem_tra(mk, tk["mat_khau_bam"]) or not tk["hoat_dong"]:
        _lan_sai[ip] = gan_day + [time.time()]
        ly_do = "không có tài khoản này" if not tk else ("tài khoản đã khóa" if not tk["hoat_dong"] else "sai mật khẩu")
        kho_db.ghi_thao_tac(None, "dang_nhap_sai", None,
                            f"Tên gõ vào: {ten.strip()[:60]} · {ly_do} · máy {ip} · lần {len(gan_day) + 1}")
        return trang(request, "dang_nhap.html", loi="Sai tên đăng nhập hoặc mật khẩu.", toi=None)
    _lan_sai.pop(ip, None)
    db.xoa_phien(request.session.get("phien"))
    request.session.clear()
    request.session["phien"] = db.tao_phien(tk["id"])
    return RedirectResponse("/", status_code=303)


@app.post("/dang-xuat")
def dang_xuat(request: Request):
    db.xoa_phien(request.session.get("phien"))
    request.session.clear()
    return ve_dang_nhap()


@app.get("/", response_class=HTMLResponse)
def tong_quan(request: Request):
    """Trang chính. BGH, quản trị: hai việc chính, việc đang chờ quyết. Giáo viên: nộp, tìm, hồ sơ vừa nộp."""
    toi = yeu_cau(request)
    if not phan_quyen.co_quyen(toi, "quan_ly_kho"):
        return trang(request, "tong_quan_gv.html", ds=kho_db.cua_nguoi(toi["id"])[:5])
    return trang(request, "tong_quan.html", dem_kho=kho_db.dem_tong_quan(),
                 viec=viec_cho.danh_sach(phan_quyen.co_quyen(toi, "quan_ly_tai_khoan")))


# ---------- Tài khoản (chỉ quản trị) ----------

def _kiem_mat_khau(mk: str, mk2: str) -> str | None:
    if len(mk) < 10:
        return "Mật khẩu cần ít nhất 10 ký tự."
    if mk != mk2:
        return "Hai lần gõ mật khẩu không khớp."
    return None


def _trang_tai_khoan(request: Request, loi=None, bao=None, status_code=200, dang_them=None):
    ts = request.query_params.get("trang_so", "1")
    t = _cat_trang(list(db.danh_sach_tai_khoan()), int(ts) if ts.isdigit() else 1, TAI_KHOAN_MOT_TRANG)
    r = trang(request, "tai_khoan.html", ds=t.pop("phan"), loi=loi, bao=bao, goc="?", dang_them=dang_them, **t,
              cac_to=sorted({t["to_chuyen_mon"] for t in db.danh_sach_tai_khoan() if t["to_chuyen_mon"]}))
    r.status_code = status_code
    return r


@app.get("/tai-khoan", response_class=HTMLResponse)
def tai_khoan(request: Request, bao: str = ""):
    yeu_cau(request, "quan_ly_tai_khoan")
    return _trang_tai_khoan(request, bao={"them": "Đã thêm tài khoản.", "sua": "Đã lưu thay đổi.",
                                          "mk": "Đã đặt lại mật khẩu."}.get(bao))


@app.post("/tai-khoan")
def them_tai_khoan(request: Request, ten: str = Form(...), ho_ten: str = Form(...), vai_tro: str = Form(...),
                   to_chuyen_mon: str = Form(""), mk: str = Form(...), mk2: str = Form(...)):
    yeu_cau(request, "quan_ly_tai_khoan")
    ten, ho_ten = ten.strip().lower(), ho_ten.strip()[:100]
    loi = None
    if not ten or len(ten) > 40 or not all(ch.isascii() and (ch.isalnum() or ch in "._-") for ch in ten):
        loi = "Tên đăng nhập chỉ gồm chữ không dấu, số, dấu chấm, gạch ngang; tối đa 40 ký tự."
    elif not ho_ten:
        loi = "Cần ghi họ và tên."
    elif vai_tro not in phan_quyen.VAI_TRO:
        loi = "Vai trò không hợp lệ."
    else:
        loi = _kiem_mat_khau(mk, mk2)
    if not loi and not db.tao_tai_khoan(ten, ho_ten, mat_khau.bam(mk), vai_tro, to_chuyen_mon.strip()[:60]):
        loi = f"Tên đăng nhập \"{ten}\" đã có. Chọn tên khác, hoặc sửa tài khoản đó trong danh sách."
    if loi:
        return _trang_tai_khoan(request, loi=loi, status_code=400,
                                dang_them={"ten": ten, "ho_ten": ho_ten, "vai_tro": vai_tro, "to_chuyen_mon": to_chuyen_mon})
    return RedirectResponse("/tai-khoan?bao=them", status_code=303)


@app.post("/tai-khoan/{tk_id}")
def sua_tai_khoan(request: Request, tk_id: int, hanh_dong: str = Form(...), vai_tro: str = Form(""),
                  to_chuyen_mon: str = Form(""), ho_ten: str = Form(""), mk: str = Form(""), mk2: str = Form("")):
    toi = yeu_cau(request, "quan_ly_tai_khoan")
    tk = db.lay_tai_khoan(tk_id)
    if not tk:
        raise HTTPException(404, "Không tìm thấy tài khoản")
    la_quan_tri_cuoi = (tk["vai_tro"] == "quan_tri" and tk["hoat_dong"] and db.so_quan_tri_hoat_dong() <= 1)
    if hanh_dong == "sua":
        if vai_tro not in phan_quyen.VAI_TRO or not ho_ten.strip():
            return _trang_tai_khoan(request, loi="Họ tên hoặc vai trò không hợp lệ.", status_code=400)
        if la_quan_tri_cuoi and vai_tro != "quan_tri":
            return _trang_tai_khoan(request, loi="Đây là tài khoản quản trị cuối cùng, không đổi vai trò được.",
                                    status_code=400)
        db.sua_tai_khoan(tk_id, ho_ten=ho_ten.strip()[:100], vai_tro=vai_tro, to_chuyen_mon=to_chuyen_mon.strip()[:60])
        return RedirectResponse("/tai-khoan?bao=sua", status_code=303)
    if hanh_dong in ("khoa", "mo_khoa"):
        if hanh_dong == "khoa" and (tk["id"] == toi["id"] or la_quan_tri_cuoi):
            return _trang_tai_khoan(request, loi="Không khóa được tài khoản của chính mình hoặc quản trị cuối cùng.",
                                    status_code=400)
        db.sua_tai_khoan(tk_id, hoat_dong=0 if hanh_dong == "khoa" else 1)
        return RedirectResponse("/tai-khoan?bao=sua", status_code=303)
    if hanh_dong == "dat_mat_khau":
        loi = _kiem_mat_khau(mk, mk2)
        if loi:
            return _trang_tai_khoan(request, loi=f"{tk['ho_ten']}: {loi}", status_code=400)
        db.sua_tai_khoan(tk_id, mat_khau_bam=mat_khau.bam(mk))
        return RedirectResponse("/tai-khoan?bao=mk", status_code=303)
    raise HTTPException(400, "Thao tác không hợp lệ")


# ---------- Đổi mật khẩu (mọi người) ----------

@app.get("/doi-mat-khau", response_class=HTMLResponse)
def doi_mat_khau_form(request: Request, xong: int = 0):
    yeu_cau(request)
    return trang(request, "doi_mat_khau.html", loi=None, xong=bool(xong))


@app.post("/doi-mat-khau")
def doi_mat_khau(request: Request, mk_cu: str = Form(...), mk: str = Form(...), mk2: str = Form(...)):
    toi = yeu_cau(request)
    loi = None if mat_khau.kiem_tra(mk_cu, toi["mat_khau_bam"]) else "Mật khẩu hiện tại không đúng."
    loi = loi or _kiem_mat_khau(mk, mk2)
    if loi:
        r = trang(request, "doi_mat_khau.html", loi=loi, xong=False)
        r.status_code = 400
        return r
    db.sua_tai_khoan(toi["id"], mat_khau_bam=mat_khau.bam(mk))
    return RedirectResponse("/doi-mat-khau?xong=1", status_code=303)


# ---------- Cài đặt AI (quản trị): chọn não, khóa Claude, giải nghĩa dữ liệu (13/12) ----------

def _chi_phi_ai() -> list[tuple[str, float]]:
    """Tiền AI đã dùng, gom từ các bảng (29/12: để một chỗ, không rải ở từng trang)."""
    with kho_db.ket_noi() as c:
        tong = lambda *bang: sum(c.execute(f"SELECT COALESCE(SUM(usd),0) FROM {b}").fetchone()[0] for b in bang)
        return [("Đọc con số trong hồ sơ", tong("doc_hieu")), ("Đọc ảnh quét", kho_ocr.tong_tien()),
                ("Làm báo cáo từ mẫu", tong("mau_bao_cao", "bao_cao_ky")), ("Báo cáo tự đánh giá", tong("tdg_tieu_chi", "tdg_lam")),
                ("Soát trước khi nộp", tong("soat_bo"))]


def _trang_cai_dat_ai(request, bao=None, loi=None, ket_qua=None):
    cd = kho_ai.cai_dat()
    khoa = cd.get("khoa_claude") or os.environ.get("ANTHROPIC_API_KEY") or ""
    return trang(request, "cai_dat_ai.html", cd=cd, nao=kho_ai.mo_ta_nao(), mo_hinh=kho_ai.MO_HINH_CLAUDE,
                 mo_hinh_chon=kho_ai.mo_hinh_claude(), co_khoa=bool(khoa), duoi_khoa=khoa[-4:],
                 ban_do=cd.get("ban_do") or hoi_sql.BAN_DO_MAC_DINH, so_cau=len(hoi_sql.BO_THU),
                 ten_tro_ly=os.environ.get("TEN_TRO_LY", "Bé Mây"), bao=bao, loi=loi, ket_qua=ket_qua,
                 ocr=kho_ocr.bao_gia_doc_lai(), chi_phi=_chi_phi_ai(), so_tu_san=len(tu_dien_ocr.TU_MAC_DINH))


@app.get("/cai-dat-ai", response_class=HTMLResponse)
def cai_dat_ai(request: Request, bao: str = ""):
    yeu_cau(request, "quan_ly_tai_khoan")
    return _trang_cai_dat_ai(request, bao={"luu": "Đã lưu cài đặt AI.", "ocr": "Đã lưu cài đặt đọc ảnh quét."}.get(bao)
                             or (f"Đã xếp {bao[8:]} hồ sơ quét vào hàng đọc lại." if bao.startswith("doc_lai_") else None))


@app.post("/cai-dat-ai/ocr")
def luu_cai_dat_ocr(request: Request, ocr_ai: str = Form(""), tu_dien: str = Form(""), hanh_dong: str = Form("luu")):
    toi = yeu_cau(request, "quan_ly_tai_khoan")
    bat = bool(ocr_ai) and kho_ai.dung_claude()
    kho_ai.luu_cai_dat(ocr_ai_bat=bat, tu_dien_ocr="\n".join(tu_dien_ocr.chuan_danh_sach(tu_dien)))
    kho_db.ghi_thao_tac(toi, "cai_dat_ai", None, f"Đọc ảnh quét bằng AI: {'bật' if bat else 'tắt'}")
    if hanh_dong == "doc_lai":
        so = kho_ocr.doc_lai_ho_so_quet()
        kho_db.ghi_thao_tac(toi, "cai_dat_ai", None, f"Đọc lại {so} hồ sơ quét ({'AI' if bat else 'Tesseract'})")
        return RedirectResponse(f"/cai-dat-ai?bao=doc_lai_{so}#ocr", status_code=303)
    return RedirectResponse("/cai-dat-ai?bao=ocr#ocr", status_code=303)


@app.post("/cai-dat-ai")
def luu_cai_dat_ai(request: Request, nao: str = Form("claude"), mo_hinh_claude: str = Form("claude-haiku-5-5"),
                   khoa: str = Form(""), ban_do: str = Form("")):
    toi = yeu_cau(request, "quan_ly_tai_khoan")
    cu = kho_ai.cai_dat()
    nao = nao if nao in ("claude", "gemma") else "claude"
    mo_hinh_claude = mo_hinh_claude if mo_hinh_claude in kho_ai.MO_HINH_CLAUDE else "claude-haiku-5-5"
    khoa = khoa.strip()
    if khoa:
        loi = kho_ai.thu_claude(khoa, mo_hinh_claude)
        if loi:
            r = _trang_cai_dat_ai(request, loi="Chưa lưu khóa: " + loi)
            r.status_code = 400
            return r
    ban_do = ban_do.strip()[:4000]
    if ban_do == hoi_sql.BAN_DO_MAC_DINH.strip():
        ban_do = ""
    kho_ai.luu_cai_dat(nao=nao, mo_hinh_claude=mo_hinh_claude, khoa_claude=khoa or None, ban_do=ban_do)
    if (cu.get("nao", "claude"), cu.get("mo_hinh_claude"), cu.get("ban_do", "")) != (nao, mo_hinh_claude, ban_do) or khoa:
        hoi_sql.xoa_luu()          # não hoặc giải nghĩa đổi: để AI hiểu lại các câu hỏi
    kho_db.ghi_thao_tac(toi, "cai_dat_ai", None, f"Não {nao}, {mo_hinh_claude}" + (", đổi khóa" if khoa else ""))
    return RedirectResponse("/cai-dat-ai?bao=luu", status_code=303)


@app.post("/cai-dat-ai/thu", response_class=HTMLResponse)
def thu_cai_dat_ai(request: Request):
    yeu_cau(request, "quan_ly_tai_khoan")
    if not hoi_sql.dung_duoc():
        return _trang_cai_dat_ai(request, loi="Cần có khóa Claude và đã có dữ liệu trường hoặc hồ sơ trong kho.")
    return _trang_cai_dat_ai(request, ket_qua=hoi_sql.chay_bo_thu())


# ---------- Kho hồ sơ: nộp, xem, sửa tên, tải (GĐ2) ----------

def duoc_xem(toi, h) -> bool:
    if phan_quyen.co_quyen(toi, "xem_toan_kho"):
        return True
    if h["nguoi_nop"] == toi["id"]:
        return True                 # người nộp luôn thấy hồ sơ của mình, kể cả khi BGH đã ẩn
    return not h["an"] and h["pham_vi"] == "chung"


def duoc_sua(toi, h) -> bool:
    return phan_quyen.co_quyen(toi, "quan_ly_kho") or h["nguoi_nop"] == toi["id"]


def can_ho_so(toi, ho_so_id: int, sua: bool = False):
    h = kho_db.lay(ho_so_id)
    if not h:
        raise HTTPException(404, "Không tìm thấy hồ sơ")
    if not duoc_xem(toi, h) or (sua and not duoc_sua(toi, h)):
        raise KhongDuQuyen()
    return h


# ---------- Trang Hồ sơ: tra cứu, nộp, của tôi, hồ sơ chung, toàn kho trên một trang ----------

LOC = ("tim", "nguoi_nop", "to", "nam_hoc", "loai", "trang_thai", "pham_vi", "an")
HANH_DONG_HANG_LOAT = {"an": "Ẩn", "hien": "Hiện lại", "chung": "Chuyển sang Chung", "rieng": "Chuyển sang Riêng",
                       "xoa": "Xóa khỏi kho"}
TAB_HO_SO = ("cua-toi", "chung", "toan-kho")


def trang_ho_so(request: Request, tab: str = "", q: str = "", trang_so: int = 1, bao: str = "",
                ket_qua=None, mo_nop: bool = False):
    """Vẽ trang Hồ sơ. Các đường cũ (/hoi-kho, /nop-ho-so, /ho-so-cua-toi, /quan-ly-kho) đều vẽ trang này."""
    from urllib.parse import urlencode
    toi = yeu_cau(request, "nop_ho_so")
    ql = phan_quyen.co_quyen(toi, "quan_ly_kho")
    if tab not in TAB_HO_SO:          # mặc định: BGH, quản trị xem toàn trường; giáo viên xem hồ sơ của mình
        tab = "toan-kho" if ql else "cua-toi"
    if tab == "toan-kho" and not ql:
        raise KhongDuQuyen()
    q = q.strip()[:300]
    kq = kho_tim.hoi(q, toi, phan_quyen.co_quyen(toi, "xem_toan_kho")) if q else None
    trang_so = max(trang_so, 1)
    cua_toi = kho_db.cua_nguoi(toi["id"])
    co_anh = tab == "chung" and request.query_params.get("co_anh") == "1"
    ds_chung, tong_chung = kho_db.danh_sach({"pham_vi": "chung", "an": "0", "co_anh": co_anh},
                                            trang_so if tab == "chung" else 1)
    if co_anh:
        tong_chung_het = kho_db.danh_sach({"pham_vi": "chung", "an": "0"}, 1)[1]
    them = {}
    if tab == "cua-toi":
        ds_tab = cua_toi
    elif tab == "chung":
        ds_tab = ds_chung
        them = dict(tong=tong_chung, so_trang=max(1, -(-tong_chung // kho_db.TRANG_MOT_LAN)),
                    chuoi_loc="co_anh=1" if co_anh else "", co_anh=co_anh, so_anh=ghep_anh.so_anh_theo_ho_so())
    else:
        loc = {k: request.query_params.get(k, "").strip() for k in LOC}
        ds_tab, tong = kho_db.danh_sach(loc, trang_so)
        them = dict(loc=loc, tong=tong, gtl=kho_db.gia_tri_loc(), so_trang=max(1, -(-tong // kho_db.TRANG_MOT_LAN)),
                    chuoi_loc=urlencode({k: v for k, v in loc.items() if v}),
                    so_loc=sum(bool(v) for v in loc.values()))
    dem = kho_db.dem_tong_quan() if ql else {}
    return trang(request, "ho_so_trang.html", tab=tab, q=q, kq=kq, ten_loai=kho_tim.TEN_LOAI, ql=ql, ds_tab=ds_tab,
                 so={"cua_toi": len(cua_toi), "chung": tong_chung_het if co_anh else tong_chung, "toan_kho": dem.get("tong", 0)}, dem=dem,
                 dang_cho=any(h["trang_thai"] in ("cho_nap", "dang_nap") for h in cua_toi),
                 trang_so=trang_so, mot_trang=kho_db.TRANG_MOT_LAN, bao=bao[:200] or None,
                 ket_qua=ket_qua, mo_nop=mo_nop or bool(ket_qua), nhan=nhan_tep.NHAN_CHO_NGUOI_DUNG, **them)


@app.get("/ho-so", response_class=HTMLResponse)
def ho_so_trang(request: Request, tab: str = "", q: str = "", trang_so: int = 1, bao: str = ""):
    return trang_ho_so(request, tab, q, trang_so, bao)


@app.get("/nop-ho-so", response_class=HTMLResponse)
def nop_ho_so_form(request: Request):
    return trang_ho_so(request, mo_nop=True)


def _nhan_mot(toi, ten, ham) -> dict:
    """Chạy một lần nhận tệp/link, trả về một dòng kết quả cho trang Nộp hồ sơ."""
    try:
        ho_so_id, moi = ham()
        if moi:
            kho_db.ghi_thao_tac(toi, "nop", ho_so_id, ten)
            return {"ten": ten, "loai": "moi", "id": ho_so_id, "noi": "Đã nhận, đang nạp vào kho"}
        h = kho_db.lay(ho_so_id)
        xem = duoc_xem(toi, h)
        return {"ten": ten, "loai": "trung", "id": ho_so_id if xem else None,
                "noi": "Trùng với hồ sơ đã có trong kho" + (f": {h['ten_hien_thi'] or h['ten_goc']}" if xem else
                                                         " (do người khác nộp)") + ". Không lưu lần hai."}
    except nhan_tep.TuChoi as e:
        return {"ten": ten, "loai": "tu_choi", "noi": str(e)}
    except Exception as e:
        return {"ten": ten, "loai": "tu_choi", "noi": f"Không tải được: {type(e).__name__}"}


@app.post("/nop-ho-so")
async def nop_ho_so(request: Request, tep: list[UploadFile] = File(default=[]), link: str = Form(""),
                    pham_vi: str = Form("rieng")):
    toi = yeu_cau(request, "nop_ho_so")
    # Kết quả các tệp vừa tải lên từng mảnh (xem /nop-ho-so/manh), trình duyệt nộp xong mới gửi form này.
    ket_qua = request.session.pop("ket_qua_manh", [])
    for t in tep:
        if not t.filename:
            continue
        du_lieu = await t.read(nhan_tep.CO_TOI_DA + 1)
        ket_qua.append(_nhan_mot(toi, t.filename, lambda: nhan_tep.luu(t.filename, du_lieu, toi, pham_vi)))
    for url in [d.strip() for d in link.splitlines() if d.strip()][:20]:
        def tu_link(url=url):
            ten, du_lieu = nhan_tep.tai_link(url)
            return nhan_tep.luu(ten, du_lieu, toi, pham_vi, nguon="link", link=url[:1000])
        ket_qua.append(_nhan_mot(toi, url, tu_link))
    if not ket_qua:
        ket_qua.append({"ten": "", "loai": "tu_choi", "noi": "Chưa chọn tệp hoặc dán đường link nào."})
    return trang_ho_so(request, "cua-toi", ket_qua=ket_qua)


MANH_TOI_DA = 4 * 1024 * 1024   # mỗi mảnh 4 MB: mạng chậm vẫn gửi xong trong 60 giây (giới hạn của cổng Traefik)


async def _ghep_manh(toi, manh: UploadFile, ma: str, stt: int, tong: int) -> bytes | None:
    """Cất một mảnh của tệp đang tải lên. Mảnh cuối thì trả cả tệp, chưa đủ thì trả None."""
    import shutil
    if not re.fullmatch(r"[A-Za-z0-9-]{8,40}", ma) or not (1 <= tong <= nhan_tep.CO_TOI_DA // MANH_TOI_DA + 2) or not (0 <= stt < tong):
        raise nhan_tep.TuChoi("Mảnh tệp không hợp lệ.")
    thu_muc = os.path.join(kho_db.THU_MUC_KHO, "dang-tai", f"{toi['id']}-{ma}")
    os.makedirs(thu_muc, exist_ok=True)
    du_lieu = await manh.read(MANH_TOI_DA + 1)
    if len(du_lieu) > MANH_TOI_DA:
        raise nhan_tep.TuChoi("Mảnh tệp quá lớn.")
    with open(os.path.join(thu_muc, f"{stt:04d}"), "wb") as f:
        f.write(du_lieu)
    if stt < tong - 1:
        return None
    try:
        phan = [os.path.join(thu_muc, f"{i:04d}") for i in range(tong)]
        if not all(os.path.isfile(x) for x in phan):
            raise nhan_tep.TuChoi("Thiếu mảnh tệp, hãy nộp lại.")
        ra = b""
        for x in phan:
            with open(x, "rb") as f:
                ra += f.read()
        return ra                       # quá 50 MB thì nhan_tep.kiem_tra báo
    finally:
        shutil.rmtree(thu_muc, ignore_errors=True)


@app.post("/nop-ho-so/manh")
async def nop_ho_so_manh(request: Request, manh: UploadFile = File(...), ma: str = Form(...), stt: int = Form(...),
                         tong: int = Form(...), ten: str = Form(...), pham_vi: str = Form("rieng")):
    """Nhận tệp lớn theo từng mảnh. Mảnh cuối thì ghép lại và nộp như tệp thường."""
    toi = yeu_cau(request, "nop_ho_so")
    try:
        toan_bo = await _ghep_manh(toi, manh, ma, stt, tong)
    except nhan_tep.TuChoi as e:
        return JSONResponse({"loi": str(e)}, status_code=400)
    if toan_bo is None:
        return JSONResponse({"xong": False})
    kq = _nhan_mot(toi, ten, lambda: nhan_tep.luu(ten, toan_bo, toi, pham_vi))
    request.session["ket_qua_manh"] = (request.session.get("ket_qua_manh", []) + [kq])[-20:]
    return JSONResponse({"xong": True, "ket_qua": kq})


@app.get("/ho-so-cua-toi", response_class=HTMLResponse)
def ho_so_cua_toi(request: Request):
    return trang_ho_so(request, "cua-toi")


@app.get("/ho-so/{ho_so_id}", response_class=HTMLResponse)
def ho_so_chi_tiet(request: Request, ho_so_id: int, bao: str = "", loi: str = ""):
    toi = yeu_cau(request, "nop_ho_so")
    h = can_ho_so(toi, ho_so_id)
    su_kien, dh = doc_hieu.cua_ho_so(ho_so_id)
    return trang(request, "ho_so.html", h=h, sua=duoc_sua(toi, h), so_o=kho_db.so_o_bang(ho_so_id),
                 tin_anh=ghep_anh.tin_cua_ho_so(ho_so_id), su_kien=su_kien, doc_hieu=dh,
                 vai_o=kho_db.vai_o_bang(ho_so_id), nhat_ky=kho_db.nhat_ky_cua(ho_so_id),
                 bao="Đã lưu. Tên tệp trong kho đã được đặt lại." if bao == "sua" else None, loi=loi or None)


@app.post("/ho-so/{ho_so_id}/sua")
def ho_so_sua(request: Request, ho_so_id: int, so_hieu: str = Form(""), tieu_de: str = Form(...),
              nam_hoc: str = Form(""), pham_vi: str = Form("rieng")):
    import re as _re
    toi = yeu_cau(request, "nop_ho_so")
    h = can_ho_so(toi, ho_so_id, sua=True)
    so_hieu, tieu_de, nam_hoc = so_hieu.strip().replace(" ", ""), " ".join(tieu_de.split())[:250], nam_hoc.strip()
    loi = None
    if not tieu_de:
        loi = "Cần ghi tiêu đề."
    elif so_hieu and not _re.fullmatch(r"\d{1,5}[a-z]?/[\w/-]{1,40}", so_hieu):
        loi = "Số hiệu viết dạng 460/KH-ĐĐ."
    elif nam_hoc and not (_re.fullmatch(r"\d{4}-\d{4}", nam_hoc) and int(nam_hoc[5:]) == int(nam_hoc[:4]) + 1):
        loi = "Năm học viết dạng 2025-2026."
    if loi:
        from urllib.parse import quote
        return RedirectResponse(f"/ho-so/{ho_so_id}?loi={quote(loi)}", status_code=303)
    kho_nap.sua_tay(ho_so_id, so_hieu, tieu_de, nam_hoc)
    if pham_vi in kho_db.PHAM_VI and pham_vi != h["pham_vi"]:
        kho_db.cap_nhat(ho_so_id, pham_vi=pham_vi)
    kho_db.ghi_thao_tac(toi, "sua", ho_so_id, f"{so_hieu} {tieu_de} · {nam_hoc} · {pham_vi}")
    return RedirectResponse(f"/ho-so/{ho_so_id}?bao=sua", status_code=303)


@app.get("/ho-so/{ho_so_id}/tai")
def ho_so_tai(request: Request, ho_so_id: int):
    toi = yeu_cau(request, "nop_ho_so")
    h = can_ho_so(toi, ho_so_id)
    p = kho_db.duong_dan_that(h["duong_dan"])
    if not os.path.isfile(p):
        raise HTTPException(404, "Không thấy tệp gốc")
    kho_db.ghi_thao_tac(toi, "tai", ho_so_id)
    ten = (h["ten_luu"] or os.path.splitext(h["ten_goc"])[0]) + h["duoi"]
    # Gửi cả tên không dấu (filename=) cho trình duyệt cũ, và tên có dấu (filename*=) cho trình duyệt mới.
    khong_dau = re.sub(r'[^A-Za-z0-9._ -]', "_", kho_chu.bo_dau_giu_hoa(ten))
    return FileResponse(p, headers={"Content-Disposition":
                        f"attachment; filename=\"{khong_dau}\"; filename*=utf-8''{quote(ten)}"})


# ---------- Hỏi kho bằng lời (GĐ4), Gemma xác nhận (GĐ5) ----------

@app.get("/hoi-kho", response_class=HTMLResponse)
def hoi_kho(request: Request, q: str = ""):
    yeu_cau(request, "hoi_kho")
    return trang_ho_so(request, "cua-toi", q)


@app.get("/tro-ly/hoi")
def tro_ly_hoi(request: Request, q: str = "", truoc: str = "", truoc_sql: str = "", kho: int = 0):
    """Bong bóng Trợ lý số: kết quả của chương trình dạng JSON (dưới 1 giây). Xác nhận AI gọi tiếp /hoi-kho/ai."""
    toi = yeu_cau(request, "hoi_kho")
    q = q.strip()[:300]
    if not q:
        return JSONResponse({"ket_luan": "trong"})
    if not kho and hoi_sql.dung_duoc() and not hoi_sql.la_so_hieu(q):
        # GĐ12: cả câu về kế hoạch, tin bài, con số trong hồ sơ cũng do AI hiểu; muốn mở hồ sơ thì AI trả "ve_kho".
        # GĐ10 (13/12): AI (Claude Haiku) tự hiểu câu hỏi, viết SQL chỉ đọc, chương trình chạy. Câu đã hỏi thì trả ngay.
        dl = hoi_sql.tra_loi(q, hoi_du_lieu._nam_hoc(kho_chu.bo_dau(q)), truoc, truoc_sql, dung_ai=False,
                              nguoi_id=toi["id"], toan_kho=phan_quyen.co_quyen(toi, "xem_toan_kho"))
        return JSONResponse({"ket_luan": "du_lieu", "dl": dl})
    if not kho and not hoi_sql.dung_duoc():
        # Chưa có khóa Claude: dùng cách cũ (chương trình đếm theo quy tắc)
        dl = hoi_du_lieu.tra_loi(q, phan_quyen.co_quyen(toi, "lay_so_lieu"), truoc=truoc)
        if dl and dl["trang_thai"] in ("xong", "can_ai"):
            return JSONResponse({"ket_luan": "du_lieu", "dl": dl})
    kq = kho_tim.hoi(q, toi, phan_quyen.co_quyen(toi, "xem_toan_kho"))

    def the(u):
        h = u["h"]
        return {"id": h["id"], "ten": h["ten_hien_thi"] or h["ten_goc"],
                "mo": " · ".join(x for x in (kho_tim.TEN_LOAI.get(h["loai"], "Chưa rõ loại"), h["nam_hoc"] or "",
                                             h["ten_nguoi_nop"], "Chung" if h["pham_vi"] == "chung" else "Riêng") if x),
                "ly_do": ", ".join(u["ly_do"])}
    ds = [the(u) for u in kq["ung_vien"]]
    if kho_so_lieu.la_cau_so_lieu(q) and phan_quyen.co_quyen(toi, "lay_so_lieu"):
        # GĐ8: câu hỏi số liệu → bảng số theo năm học (chương trình đoán trước, AI xác nhận ở /tro-ly/so-lieu)
        sl = kho_so_lieu.lay(q, toi, True, dung_ai=False)
        if sl["hang"]:
            return JSONResponse({"ket_luan": "so_lieu", "nk_id": kq["nk_id"], "ms": kq["ms"], "so": sl,
                                 "chinh": [], "khac": ds[:3]})
    so_chinh = max(1, kq["so_chac"]) if kq["ket_luan"] == "co" else 1
    return JSONResponse({"ket_luan": kq["ket_luan"], "nk_id": kq["nk_id"], "ms": kq["ms"],
                         "chinh": ds[:min(so_chinh, 3)], "khac": ds[min(so_chinh, 3):]})


@app.get("/tro-ly/du-lieu")
def tro_ly_du_lieu(request: Request, q: str = "", truoc: str = "", truoc_sql: str = ""):
    """Câu hỏi dữ liệu trường: AI hiểu câu hỏi (không thấy dữ liệu), chương trình chạy và đếm."""
    toi = yeu_cau(request, "hoi_kho")
    q = q.strip()[:300]
    if hoi_sql.dung_duoc():
        dl = hoi_sql.tra_loi(q, hoi_du_lieu._nam_hoc(kho_chu.bo_dau(q)), truoc, truoc_sql,
                             nguoi_id=toi["id"], toan_kho=phan_quyen.co_quyen(toi, "xem_toan_kho"))
        if dl["trang_thai"] == "ai_ban" and hoi_sql.la_cau_ho_so(q):
            dl["trang_thai"] = "ve_kho"         # AI bận: câu về hồ sơ thì chương trình vẫn tìm trong kho được
        return JSONResponse(dl)
    dl = hoi_du_lieu.tra_loi(q, phan_quyen.co_quyen(toi, "lay_so_lieu"), dung_ai=True, truoc=truoc)
    return JSONResponse(dl or {"trang_thai": "khong_hieu"})


@app.get("/du-lieu-truong/ma")
def du_lieu_truong_ma(request: Request, q: str = "", truoc: str = ""):
    """Danh sách mã HS khớp câu hỏi (BGH, quản trị). Máy có bảng mã tự đổi mã thành tên."""
    toi = yeu_cau(request, "lay_so_lieu")
    dl = hoi_du_lieu.tra_loi(q.strip()[:300], True, truoc=truoc)
    if not dl or dl["trang_thai"] != "xong" or dl["bang"] != "hoc_sinh":
        return JSONResponse({"ma": []})
    return JSONResponse({"ma": dlt.ma_hs(dl["nam_hoc"], dl["loc"])})


@app.get("/tro-ly/so-lieu")
def tro_ly_so_lieu(request: Request, q: str = ""):
    """GĐ8: AI chọn chỗ có đúng con số; chương trình đọc số gốc + ghi nguồn."""
    toi = yeu_cau(request, "lay_so_lieu")
    q = q.strip()[:300]
    if not q:
        return JSONResponse({"trang_thai": "khong", "hang": []})
    return JSONResponse(kho_so_lieu.lay(q, toi, True))


@app.get("/hoi-kho/ai")
def hoi_kho_ai(request: Request, q: str = "", n: int = 0):
    """GĐ5: trang Hỏi kho gọi sau khi đã hiện kết quả, để Gemma xác nhận (chạy ở luồng riêng, không chặn trang)."""
    toi = yeu_cau(request, "hoi_kho")
    q = q.strip()[:300]
    if not q:
        return JSONResponse({"trang_thai": "khong_can"})
    return JSONResponse(kho_hoi.xac_nhan(q, toi, phan_quyen.co_quyen(toi, "xem_toan_kho"), n or None))


# ---------- Quản lý kho: chỉ BGH và quản trị (GĐ3), nay là thẻ "Toàn kho" của trang Hồ sơ ----------

@app.get("/quan-ly-kho", response_class=HTMLResponse)
def quan_ly_kho(request: Request, trang_so: int = 1, bao: str = ""):
    yeu_cau(request, "quan_ly_kho")
    return trang_ho_so(request, "toan-kho", trang_so=trang_so, bao=bao)


@app.post("/quan-ly-kho/hang-loat")
def quan_ly_hang_loat(request: Request, ids: list[int] = Form(default=[]), hanh_dong: str = Form(...),
                      xac_nhan: str = Form(""), quay_lai: str = Form("/quan-ly-kho")):
    from urllib.parse import quote
    toi = yeu_cau(request, "quan_ly_kho")
    if not (quay_lai.startswith("/quan-ly-kho") or quay_lai.startswith("/ho-so/") or quay_lai.startswith("/ho-so?")):
        quay_lai = "/ho-so?tab=toan-kho"
    noi = "&" if "?" in quay_lai else "?"
    if hanh_dong not in HANH_DONG_HANG_LOAT or not ids:
        return RedirectResponse(f"{quay_lai}{noi}bao={quote('Chưa chọn hồ sơ hoặc thao tác.')}", status_code=303)
    if hanh_dong == "xoa" and xac_nhan != "co":
        return RedirectResponse(f"{quay_lai}{noi}bao={quote('Muốn xóa, hãy đánh dấu ô xác nhận xóa.')}", status_code=303)
    so = 0
    for i in ids[:500]:
        h = kho_db.lay(i)
        if not h:
            continue
        if hanh_dong == "xoa":
            ten = kho_db.xoa(i)
            kho_db.ghi_thao_tac(toi, "xoa", i, ten or "")
            quay_lai = "/ho-so?tab=toan-kho" if quay_lai.startswith("/ho-so/") else quay_lai
        else:
            truong = {"an": {"an": 1}, "hien": {"an": 0}, "chung": {"pham_vi": "chung"}, "rieng": {"pham_vi": "rieng"}}[hanh_dong]
            kho_db.cap_nhat(i, **truong)
            kho_db.ghi_thao_tac(toi, hanh_dong, i)
        so += 1
    noi = "&" if "?" in quay_lai else "?"
    return RedirectResponse(f"{quay_lai}{noi}bao={quote(f'{HANH_DONG_HANG_LOAT[hanh_dong]}: {so} hồ sơ.')}", status_code=303)


NHAT_KY_MOT_TRANG = 20
TAI_KHOAN_MOT_TRANG = 10


def _cat_trang(ds: list, trang_so: int, mot_trang: int) -> dict:
    """Cắt danh sách theo trang; trả kèm số liệu cho thanh phân trang (_thanh_trang.html)."""
    tong = len(ds)
    so_trang = max(1, -(-tong // mot_trang))
    trang_so = min(max(trang_so, 1), so_trang)
    return {"phan": ds[(trang_so - 1) * mot_trang: trang_so * mot_trang], "trang_so": trang_so,
            "so_trang": so_trang, "tong": tong, "mot_trang": mot_trang}


@app.get("/nhat-ky", response_class=HTMLResponse)
def nhat_ky(request: Request, hanh_dong: str = "", trang_so: int = 1):
    yeu_cau(request, "xem_nhat_ky")
    from urllib.parse import urlencode
    goc = "?" + (urlencode({"hanh_dong": hanh_dong}) + "&" if hanh_dong else "")
    if hanh_dong == "hoi":
        t = _cat_trang(list(kho_tim.nhat_ky_hoi(300)), trang_so, NHAT_KY_MOT_TRANG)
        return trang(request, "nhat_ky.html", ds=[], ds_hoi=t.pop("phan"), hanh_dong=hanh_dong, goc=goc, **t)
    t = _cat_trang(list(kho_db.nhat_ky_gan_day(300, hanh_dong.strip())), trang_so, NHAT_KY_MOT_TRANG)
    return trang(request, "nhat_ky.html", ds=t.pop("phan"), hanh_dong=hanh_dong, goc=goc, **t)


# ---------- Dữ liệu trường: HS (chỉ mã + cột thống kê), giáo viên, lớp ----------

@app.get("/du-lieu-truong", response_class=HTMLResponse)
def du_lieu_truong(request: Request, nam_hoc: str = ""):
    yeu_cau(request, "quan_ly_kho")
    cac_nam = dlt.cac_nam_hoc()
    hien = hoi_du_lieu.nam_hoc_hien_tai()
    for n in (hien, nam_hoc):
        if n and dlt.NAM_HOC.match(n) and n not in cac_nam:
            cac_nam.append(n)
    cac_nam.sort(reverse=True)
    nam_hoc = nam_hoc if dlt.NAM_HOC.match(nam_hoc or "") else (hien if hien in cac_nam else cac_nam[0])
    return trang(request, "du_lieu_truong.html", nam_hoc=nam_hoc, cac_nam=cac_nam, tq=dlt.tong_quan(nam_hoc))


@app.post("/du-lieu-truong/nap")
async def du_lieu_truong_nap(request: Request):
    """Trình duyệt máy trường gửi JSON {bang, nam_hoc, dong:[...]} sau khi đã tách cột định danh."""
    toi = yeu_cau(request, "quan_ly_kho")
    try:
        than = await request.json()
        so = dlt.nap(str(than.get("bang", "")), str(than.get("nam_hoc", "")), than.get("dong"), toi["ho_ten"])
    except dlt.LoiNap as e:
        return JSONResponse({"ok": False, "loi": str(e)}, status_code=400)
    except ValueError:
        return JSONResponse({"ok": False, "loi": "Dữ liệu gửi lên không đọc được."}, status_code=400)
    kho_db.ghi_thao_tac(toi, "du_lieu_truong", None, f"nạp {dlt.TEN_BANG[than['bang']]} {than['nam_hoc']}: {so} dòng")
    return JSONResponse({"ok": True, "so_dong": so})


@app.get("/du-lieu-truong/bang")
def du_lieu_truong_bang(request: Request, bang: str, nam_hoc: str, trang_so: int = 1):
    yeu_cau(request, "quan_ly_kho")
    try:
        return JSONResponse(dlt.danh_sach(bang, nam_hoc, trang_so))
    except dlt.LoiNap as e:
        return JSONResponse({"loi": str(e)}, status_code=400)


# ---------- GĐ11: Sổ sự kiện (thẻ Kế hoạch & ảnh minh chứng: tin ảnh đọc từ website trường) ----------

@app.get("/so-su-kien", response_class=HTMLResponse)
def so_su_kien(request: Request, tab: str = "anh", tim: str = "", nam_hoc: str = "", tinh_trang: str = "",
               chu_de: str = "", trang_thai: str = "", ho_so: int = 0, tat_ca: int = 0, hong: int = 0, trang_so: int = 1, bao: str = "",
               loi: str = ""):
    yeu_cau(request, "quan_ly_kho")
    trang_so, tim = max(trang_so, 1), tim.strip()[:100]
    chung = dict(tq_anh=web_truong.tong_quan(), tq_so=doc_hieu.tong_quan(), tt=web_truong.TRANG_THAI, tim=tim,
                 trang_so=trang_so, goc_web=web_truong.GOC, gio_doc=web_truong.GIO_DOC_LAI, bao=bao[:200] or None,
                 loi=loi[:200] or None)
    if tab == "con-so":
        ds, tong = doc_hieu.danh_sach(tim, nam_hoc, chu_de, trang_thai, ho_so or None, trang_so, 25)
        return trang(request, "so_su_kien.html", tab="con-so", ds=ds, tong=tong, mot_trang=25,
                     so_trang=max(1, -(-tong // 25)), nam_hoc=nam_hoc, chu_de=chu_de, trang_thai=trang_thai,
                     ho_so=ho_so, cac_nam=doc_hieu.cac_nam_hoc(), cac_chu_de=doc_hieu.cac_chu_de(),
                     bao_gia=doc_hieu.bao_gia(), **chung)
    if tab == "tin":
        ds, tong = web_truong.danh_sach_tin(chi_anh=not tat_ca, tim=tim, trang_so=trang_so, chi_hong=bool(hong))
        return trang(request, "so_su_kien.html", tab="tin", ds=ds, tong=tong, tat_ca=tat_ca, hong=hong, mot_trang=20,
                     so_trang=max(1, -(-tong // 20)), **chung)
    cac_nam = ghep_anh.cac_nam_hoc()
    if not nam_hoc and request.query_params.get("nam_hoc") is None:
        hien = hoi_du_lieu.nam_hoc_hien_tai()
        nam_hoc = hien if hien in cac_nam else ""
    ds, tq = ghep_anh.bang_ke_hoach(nam_hoc, tim, tinh_trang)
    tong = len(ds)
    return trang(request, "so_su_kien.html", tab="anh", ds=ds[(trang_so - 1) * 20: trang_so * 20], tong=tong,
                 mot_trang=20, so_trang=max(1, -(-tong // 20)), nam_hoc=nam_hoc, cac_nam=cac_nam, tinh_trang=tinh_trang,
                 tq=tq, **chung)


@app.get("/so-su-kien/xac-nhan", response_class=HTMLResponse)
def so_su_kien_xac_nhan(request: Request, bao: str = "", loi: str = ""):
    yeu_cau(request, "quan_ly_kho")
    return trang(request, "xac_nhan_ghep.html", ds=ghep_anh.can_xac_nhan(), bao=bao[:200] or None, loi=loi[:200] or None)


@app.post("/so-su-kien/ghep")
def so_su_kien_ghep(request: Request, tin_id: int = Form(...), chon: str = Form(...), khac: str = Form(""),
                    quay_lai: str = Form("/so-su-kien/xac-nhan")):
    """chon: số id kế hoạch | khong | giu | khong_can | khac (gõ số hiệu/tên) | dung | go."""
    toi = yeu_cau(request, "quan_ly_kho")
    quay_lai = quay_lai if quay_lai.startswith("/") and not quay_lai.startswith("//") else "/so-su-kien/xac-nhan"
    noi = "&" if "?" in quay_lai else "?"
    try:
        if chon == "khac":
            m = re.match(r"\s*#?(\d+)\b", khac)
            if not m:
                raise ValueError("Chọn một kế hoạch trong danh sách gợi ý (dạng “#12 …”).")
            bao = ghep_anh.quyet(tin_id, "gan", toi["ho_ten"], int(m.group(1)))
        elif chon.isdigit():
            bao = ghep_anh.quyet(tin_id, "gan", toi["ho_ten"], int(chon))
        else:
            bao = ghep_anh.quyet(tin_id, chon, toi["ho_ten"])
    except ValueError as e:
        return RedirectResponse(f"{quay_lai}{noi}loi={quote(str(e))}", status_code=303)
    kho_db.ghi_thao_tac(toi, "ghep_anh", None, f"tin {tin_id}: {chon} {khac}"[:200])
    return RedirectResponse(f"{quay_lai}{noi}bao={quote(bao)}", status_code=303)


@app.post("/so-su-kien/su-kien/{sk_id}")
def so_su_kien_quyet(request: Request, sk_id: int, chon: str = Form(...), gia_tri: str = Form(""),
                     quay_lai: str = Form("/so-su-kien?tab=con-so")):
    toi = yeu_cau(request, "quan_ly_kho")
    quay_lai = quay_lai if quay_lai.startswith("/") and not quay_lai.startswith("//") else "/so-su-kien?tab=con-so"
    noi = "&" if "?" in quay_lai else "?"
    try:
        _, bao = doc_hieu.quyet(sk_id, chon, toi["ho_ten"], gia_tri)
    except ValueError as e:
        return RedirectResponse(f"{quay_lai}{noi}loi={quote(str(e))}", status_code=303)
    kho_db.ghi_thao_tac(toi, "su_kien", None, f"sự kiện {sk_id}: {chon} {gia_tri}"[:200])
    return RedirectResponse(f"{quay_lai}{noi}bao={quote(bao)}", status_code=303)


@app.post("/so-su-kien/doc-hieu")
def so_su_kien_doc_hieu(request: Request, bat: int = Form(...)):
    """Bắt đầu (sau khi xem báo giá) hoặc tạm dừng việc AI đọc hiểu hồ sơ. Chỉ quản trị (người cầm khóa AI)."""
    toi = yeu_cau(request, "quan_ly_tai_khoan")
    doc_hieu.bat(bool(bat))
    bao = "Đã bắt đầu cho AI đọc hiểu hồ sơ chờ." if bat else "Đã tạm dừng AI đọc hiểu."
    kho_db.ghi_thao_tac(toi, "doc_hieu", None, bao)
    return RedirectResponse(f"/so-su-kien?tab=con-so&bao={quote(bao)}", status_code=303)


@app.post("/ho-so/{ho_so_id}/doc-lai")
def ho_so_doc_lai(request: Request, ho_so_id: int):
    toi = yeu_cau(request, "quan_ly_kho")
    can_ho_so(toi, ho_so_id)
    doc_hieu.xep_hang(ho_so_id, xoa_cu=True)
    bao = "Đã xếp hồ sơ vào hàng chờ AI đọc lại." + ("" if doc_hieu.dang_bat() else
                                                    " (AI đọc hiểu đang tạm dừng: quản trị bật ở mục Con số AI ghi nhớ.)")
    return RedirectResponse(f"/ho-so/{ho_so_id}?bao={quote(bao)}", status_code=303)


@app.get("/ho-so/{ho_so_id}/anh/{tin_id}.zip")
def ho_so_anh_zip(request: Request, ho_so_id: int, tin_id: int):
    """Tải mọi ảnh minh chứng của một tin đã gắn với hồ sơ: lấy ảnh gốc từ website trường ngay lúc bấm, không giữ lại trên Tủ Mây."""
    import tempfile
    import zipfile
    from concurrent.futures import ThreadPoolExecutor
    from starlette.background import BackgroundTask
    toi = yeu_cau(request, "nop_ho_so")
    h = can_ho_so(toi, ho_so_id)
    if not any(t["tin_id"] == tin_id for t in ghep_anh.tin_cua_ho_so(ho_so_id)):
        raise HTTPException(404, "Tin này không gắn với hồ sơ")
    ds = web_truong.anh_cua_tin(tin_id)

    def tai(a):
        try:
            return web_truong.tai_anh(a["url"])
        except Exception:
            cu = _anh_cu(web_truong.lay_anh(a["id"]))       # link hỏng mà còn bản tải từ trước thì dùng
            return open(cu, "rb").read() if cu else None
    tep = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    so = 0
    with tep, zipfile.ZipFile(tep, "w", zipfile.ZIP_STORED) as z, ThreadPoolExecutor(4) as nhom:
        for dau in range(0, len(ds), 8):                    # từng 8 ảnh để không giữ hết trong bộ nhớ
            for i, (a, du_lieu) in enumerate(zip(ds[dau:dau + 8], nhom.map(tai, ds[dau:dau + 8])), dau + 1):
                if du_lieu:
                    z.writestr(f"anh-{i:03d}{os.path.splitext(a['url'])[1].lower()[:5] or '.jpg'}", du_lieu)
                    so += 1
    if not so:
        os.unlink(tep.name)
        return _quay_ve(f"/ho-so/{ho_so_id}", loi="Website trường không trả ảnh nào của tin này. Thử lại sau.")
    ten = f"{(h['ten_luu'] or 'ho-so')[:80]}-anh-minh-chung.zip"
    kho_db.ghi_thao_tac(toi, "tai", ho_so_id, f"ảnh minh chứng tin {tin_id}")
    return FileResponse(tep.name, media_type="application/zip", filename=ten, background=BackgroundTask(os.unlink, tep.name))


@app.post("/so-su-kien/doc-lai")
def so_su_kien_doc_lai(request: Request):
    toi = yeu_cau(request, "quan_ly_kho")
    bao = web_truong.bat_dau(toi["ho_ten"], chi_moi=True)
    kho_db.ghi_thao_tac(toi, "web_truong", None, bao)
    return RedirectResponse(f"/so-su-kien?bao={quote(bao)}", status_code=303)


@app.get("/so-su-kien/muc", response_class=HTMLResponse)
def so_su_kien_muc(request: Request, bao: str = "", loi: str = ""):
    """Chọn các mục trên website trường để đọc tin."""
    yeu_cau(request, "quan_ly_kho")
    return trang(request, "web_muc.html", ds=web_truong.cac_muc(), goc_web=web_truong.GOC, tt=web_truong.TRANG_THAI, bao=bao[:300] or None, loi=loi[:300] or None)


@app.post("/so-su-kien/muc")
def so_su_kien_muc_luu(request: Request, viec: str = Form(...), ma: list[str] = Form([])):
    """viec: cap_nhat (đọc lại menu) | luu (lưu các mục đã chọn rồi đọc)."""
    toi = yeu_cau(request, "quan_ly_kho")
    try:
        if viec == "cap_nhat":
            bao, ve = web_truong.cap_nhat_muc(), "/so-su-kien/muc"
        else:
            bao, ve = web_truong.chon_muc(ma) + " " + web_truong.bat_dau(toi["ho_ten"], chi_moi=True), "/so-su-kien?tab=tin"
    except ValueError as e:
        return _quay_ve("/so-su-kien/muc", loi=str(e))
    except Exception as e:
        return _quay_ve("/so-su-kien/muc", loi=f"Chưa đọc được danh sách mục: {e}")
    kho_db.ghi_thao_tac(toi, "web_truong", None, f"{viec}: {', '.join(ma)}"[:200])
    return _quay_ve(ve, bao=bao)


@app.post("/so-su-kien/xoa-anh-cu")
def so_su_kien_xoa_anh_cu(request: Request):
    """Xóa ảnh website trường đã tải về từ trước khi chuyển sang lưu link."""
    toi = yeu_cau(request, "quan_ly_tai_khoan")
    bao = web_truong.xoa_anh_cu()
    kho_db.ghi_thao_tac(toi, "web_truong", None, f"xóa ảnh cũ: {bao}"[:200])
    return _quay_ve("/so-su-kien?tab=tin", bao=bao)


@app.get("/so-su-kien/trang-thai")
def so_su_kien_tt(request: Request):
    yeu_cau(request, "quan_ly_kho")
    tt = web_truong.TRANG_THAI
    return JSONResponse({k: tt[k] for k in ("dang_chay", "buoc", "da_doc", "tong", "bai_moi", "anh_moi", "thong_bao")}
                        | {"so_loi": len(tt["loi"])})


def _anh_cu(a, nho: int = 0) -> str | None:
    """Tệp ảnh đã tải từ trước khi chuyển sang lưu link (nếu còn)."""
    duong = a and ((nho and a["duong_dan_nho"]) or a["duong_dan"])
    that = os.path.realpath(os.path.join(kho_db.THU_MUC_KHO, duong)) if duong else ""
    return that if that.startswith(os.path.realpath(web_truong.THU_MUC_ANH) + os.sep) and os.path.isfile(that) else None


@app.get("/anh-web/{anh_id}")
def anh_web(request: Request, anh_id: int, nho: int = 0):
    """Ảnh hoạt động: chuyển thẳng tới ảnh trên website trường (nho=1: bản nhỏ 400px). Link hỏng thì dùng bản tải từ trước nếu còn."""
    yeu_cau(request)
    a = web_truong.lay_anh(anh_id)
    if not a or not re.match(r"https?://", a["url"]):
        raise HTTPException(404, "Không có ảnh này")
    if a["hong"]:
        cu = _anh_cu(a, nho)
        if not cu:
            raise HTTPException(404, "Ảnh không còn trên website trường")
        return FileResponse(cu, headers={"Cache-Control": "private, max-age=86400"})
    return RedirectResponse(a["url"] + ("?w=400" if nho else ""), status_code=302,
                            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "private, max-age=3600"})


# ---------- GĐ13: Mẫu báo cáo – tải mẫu bất kỳ, AI lập công thức từng ô, người duyệt ----------

TEP_TOI_DA = 20 * 1024 * 1024


def _quay_ve(duong: str, bao: str = "", loi: str = ""):
    noi = "&" if "?" in duong else "?"
    if loi:
        return RedirectResponse(f"{duong}{noi}loi={quote(loi[:300])}", status_code=303)
    return RedirectResponse(f"{duong}{noi}bao={quote(bao[:300])}" if bao else duong, status_code=303)


def _nam_hoc_chon():
    cac = sorted(set(dlt.cac_nam_hoc() + [n for n in [hoi_du_lieu.nam_hoc_hien_tai()] if n]), reverse=True)
    return cac, hoi_du_lieu.nam_hoc_hien_tai()


# ---------- Mục "Làm báo cáo" (28/12): một cửa cho mẫu điền và thông tư theo tiêu chí ----------

@app.get("/bao-cao", response_class=HTMLResponse)
def bao_cao_chung(request: Request, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    return trang(request, "bao_cao.html", ds=mot_cua.danh_sach(), bao=bao[:300] or None, loi=loi[:300] or None)


@app.get("/bao-cao/moi", response_class=HTMLResponse)
def bao_cao_moi(request: Request, loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    cac_nam, hien = _nam_hoc_chon()
    with kho_db.ket_noi() as c:
        ho_so = [dict(r) for r in c.execute("SELECT id, ten_hien_thi, ten_goc, duoi FROM ho_so WHERE trang_thai='xong' AND an=0 "
                                            "ORDER BY nap_luc DESC LIMIT 300")]
    return trang(request, "bao_cao_moi.html", cac_nam=cac_nam, nam_hien=hien, ho_so=ho_so,
                 mau_ho_so=[h for h in ho_so if h["duoi"] in (".docx", ".xlsx")], co_ai=kho_ai.co_ai(), loi=loi[:300] or None)


@app.post("/bao-cao/nhan")
async def bao_cao_nhan(request: Request, tep: UploadFile | None = File(None), ho_so_id: int = Form(0),
                       huong_dan_ho_so: int = Form(0), ten: str = Form(""), nam_hoc: str = Form(""),
                       ky_tu: str = Form(""), ky_den: str = Form(""), ghi_chu: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    try:
        if tep is not None and tep.filename:
            du_lieu = await tep.read(TEP_TOI_DA + 1)
            ten_tep = os.path.basename(tep.filename)
            if len(du_lieu) > TEP_TOI_DA:
                raise ValueError("Tệp quá 20 MB.")
        elif ho_so_id:
            h = kho_db.lay(ho_so_id)
            if not h or h["trang_thai"] != "xong" or not os.path.isfile(kho_db.duong_dan_that(h["duong_dan"])):
                raise ValueError("Không mở được hồ sơ này.")
            with open(kho_db.duong_dan_that(h["duong_dan"]), "rb") as f:
                du_lieu = f.read()
            ten_tep = (h["ten_hien_thi"] or os.path.splitext(h["ten_goc"])[0])[:150] + h["duoi"]
        else:
            raise ValueError("Thả hoặc chọn một tệp mẫu.")
        if not du_lieu:
            raise ValueError("Tệp trống.")
        ten_hd = chu_hd = ""
        if huong_dan_ho_so:
            hd = kho_db.lay(huong_dan_ho_so)
            if not hd or hd["trang_thai"] != "xong":
                raise ValueError("Không thấy văn bản hướng dẫn.")
            with kho_db.ket_noi() as c:
                chu_hd = "\n".join(r[0] for r in c.execute("SELECT noi_dung FROM doan WHERE ho_so_id=? ORDER BY thu_tu",
                                                           (huong_dan_ho_so,)))
            ten_hd = hd["ten_hien_thi"] or hd["ten_goc"]
        duong, bao = mot_cua.nhan(ten, ten_tep, du_lieu, toi["ho_ten"], nam_hoc.strip(), ky_tu.strip(), ky_den.strip(),
                                  ten_hd, chu_hd, ghi_chu, co_ai=kho_ai.co_ai())
    except ValueError as e:
        return _quay_ve("/bao-cao/moi", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"báo cáo từ mẫu: nhận {ten_tep}"[:200])
    return _quay_ve(duong, bao=bao)


@app.get("/mau-bao-cao")
def mau_bao_cao_ds(request: Request, bao: str = "", loi: str = ""):
    """Trang cũ: nay gộp vào Làm báo cáo."""
    yeu_cau(request, "bao_cao_mau")
    return _quay_ve("/bao-cao", bao=bao, loi=loi)


@app.get("/mau-bao-cao/moi")
def mau_bao_cao_moi(request: Request, loi: str = ""):
    """Trang cũ: nay là Tạo báo cáo mới."""
    yeu_cau(request, "bao_cao_mau")
    return _quay_ve("/bao-cao/moi", loi=loi)


@app.post("/mau-bao-cao/moi")
async def mau_bao_cao_tao(request: Request, tep: UploadFile = File(...), huong_dan: UploadFile | None = File(None),
                          huong_dan_ho_so: int = Form(0), ten: str = Form(""), nam_hoc: str = Form(""),
                          ky_tu: str = Form(""), ky_den: str = Form(""), nop_cho: str = Form(""), han_nop: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    if not kho_ai.co_ai():
        return _quay_ve("/bao-cao/moi", loi="Chưa bật AI: quản trị dán khóa ở trang Cài đặt AI.")
    du_lieu = await tep.read(TEP_TOI_DA + 1)
    if len(du_lieu) > TEP_TOI_DA:
        return _quay_ve("/bao-cao/moi", loi="Tệp mẫu quá 20 MB.")
    ten_hd, chu_hd = "", ""
    try:
        if huong_dan is not None and huong_dan.filename:
            hd = await huong_dan.read(TEP_TOI_DA + 1)
            if len(hd) > TEP_TOI_DA:
                raise ValueError("Tệp hướng dẫn quá 20 MB.")
            import tempfile
            duoi_hd = os.path.splitext(huong_dan.filename.lower())[1]
            with tempfile.NamedTemporaryFile(suffix=duoi_hd) as f:
                f.write(hd)
                f.flush()
                kq = kho_lay_chu.lay(f.name, duoi_hd)
            chu_hd, ten_hd = kq.chu, huong_dan.filename
            if not chu_hd.strip():
                raise ValueError("Không đọc được chữ trong văn bản hướng dẫn (ảnh scan?). Nộp nó vào kho trước rồi chọn từ Hồ sơ.")
        elif huong_dan_ho_so:
            h = kho_db.lay(huong_dan_ho_so)
            if not h or h["trang_thai"] != "xong":
                raise ValueError("Không thấy hồ sơ hướng dẫn.")
            with kho_db.ket_noi() as c:
                chu_hd = "\n".join(r[0] for r in c.execute("SELECT noi_dung FROM doan WHERE ho_so_id=? ORDER BY thu_tu",
                                                           (huong_dan_ho_so,)))
            ten_hd = h["ten_hien_thi"] or h["ten_goc"]
        mau_id = bao_cao_mau.tao(ten.strip(), os.path.basename(tep.filename or "mau"), du_lieu, toi["ho_ten"],
                                 nam_hoc.strip(), ky_tu.strip(), ky_den.strip(), nop_cho.strip(), han_nop.strip(),
                                 ten_hd, chu_hd)
    except ValueError as e:
        return _quay_ve("/bao-cao/moi", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"tải mẫu #{mau_id}: {tep.filename}"[:200])
    bao_cao_mau.bat_dau_doc(mau_id)
    return RedirectResponse(f"/mau-bao-cao/{mau_id}", status_code=303)


def _can_mau(mau_id: int) -> dict:
    m = bao_cao_mau.lay(mau_id)
    if not m:
        raise HTTPException(404, "Không thấy mẫu báo cáo")
    return m


@app.get("/mau-bao-cao/{mau_id}", response_class=HTMLResponse)
def mau_bao_cao_xem(request: Request, mau_id: int, loc: str = "can_xem", bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    m = _can_mau(mau_id)
    ds = bao_cao_mau.cac_o(mau_id, loc)
    cac_nam, _ = _nam_hoc_chon()
    return trang(request, "cong_thuc.html", m=m, ds=ds, tk=bao_cao_mau.tong_ket(bao_cao_mau.cac_o(mau_id)), loc=loc,
                 NGUON=bao_cao_mau.NGUON, ten_ky=bao_cao_mau.ten_ky(m), cac_nam=cac_nam, bao=bao[:300] or None,
                 loi=loi[:300] or None, co_dl=(m["nam_hoc"] or "") in dlt.cac_nam_hoc(),
                 cac_ky=[{**k, "ten_ky": bao_cao_mau.ten_ky(dien_mau.ky_cua(k, m))} for k in dien_mau.cac_ky(mau_id)],
                 hom_nay=bao_cao_mau.hom_nay(), doi_gi=mot_cua.doi_gi(mau_id) if m["trang_thai"] != "dang_doc" else [])


@app.get("/mau-bao-cao/{mau_id}/trang-thai")
def mau_bao_cao_tt(request: Request, mau_id: int):
    yeu_cau(request, "bao_cao_mau")
    m = _can_mau(mau_id)
    return JSONResponse({"trang_thai": m["trang_thai"], "buoc": m["buoc"], "loi": m["loi"]})


@app.get("/mau-bao-cao/{mau_id}/tep")
def mau_bao_cao_tep(request: Request, mau_id: int):
    yeu_cau(request, "bao_cao_mau")
    m = _can_mau(mau_id)
    that = os.path.realpath(os.path.join(kho_db.THU_MUC_KHO, m["duong_dan"]))
    if not that.startswith(os.path.realpath(bao_cao_mau.thu_muc_mau()) + os.sep) or not os.path.isfile(that):
        raise HTTPException(404, "Không thấy tệp mẫu")
    return FileResponse(that, filename=m["ten_tep"])


@app.post("/mau-bao-cao/{mau_id}/o/{o_id}")
def mau_bao_cao_o(request: Request, mau_id: int, o_id: int, chon: str = Form(...), gia_tri: str = Form(""),
                  goi_y: str = Form(""), loc: str = Form("can_xem")):
    toi = yeu_cau(request, "bao_cao_mau")
    _can_mau(mau_id)
    duong = f"/mau-bao-cao/{mau_id}?loc={quote(loc)}"
    try:
        if chon == "hoi_lai":
            bao = bao_cao_mau.hoi_lai_o(mau_id, o_id, goi_y, toi["ho_ten"])
        else:
            bao = bao_cao_mau.quyet_o(mau_id, o_id, chon, toi["ho_ten"], gia_tri)
    except ValueError as e:
        return _quay_ve(duong + f"#o{o_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"mẫu #{mau_id} ô {o_id}: {chon} {goi_y or gia_tri}"[:200])
    return _quay_ve(duong, bao=bao)


@app.post("/mau-bao-cao/{mau_id}/ky")
def mau_bao_cao_ky(request: Request, mau_id: int, nam_hoc: str = Form(""), ky_tu: str = Form(""), ky_den: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    _can_mau(mau_id)
    try:
        bao = bao_cao_mau.doi_ky(mau_id, nam_hoc.strip(), ky_tu.strip(), ky_den.strip())
    except ValueError as e:
        return _quay_ve(f"/mau-bao-cao/{mau_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"mẫu #{mau_id}: đổi kỳ {nam_hoc} {ky_tu}–{ky_den}")
    return _quay_ve(f"/mau-bao-cao/{mau_id}", bao=bao)


@app.post("/mau-bao-cao/{mau_id}/viec")
def mau_bao_cao_viec(request: Request, mau_id: int, viec: str = Form(...)):
    """viec: duyet | thu_lai | doc_lai | xoa."""
    toi = yeu_cau(request, "bao_cao_mau")
    m = _can_mau(mau_id)
    try:
        if viec == "duyet":
            bao = bao_cao_mau.duyet(mau_id, toi["ho_ten"])
        elif viec == "thu_lai":
            bao = bao_cao_mau.thu_lai(mau_id)
        elif viec == "doc_lai":
            if m["trang_thai"] == "dang_doc":
                raise ValueError("AI đang đọc mẫu này.")
            bao_cao_mau.bat_dau_doc(mau_id)
            bao = "Đã cho AI đọc lại mẫu (công thức cũ bỏ)."
        elif viec == "xoa":
            yeu_cau(request, "quan_ly_tai_khoan")
            bao_cao_mau.xoa(mau_id)
            kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"xóa mẫu #{mau_id}: {m['ten']}"[:200])
            return _quay_ve("/bao-cao", bao=f"Đã xóa mẫu “{m['ten']}”.")
        else:
            raise ValueError("Việc không hợp lệ.")
    except ValueError as e:
        return _quay_ve(f"/mau-bao-cao/{mau_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"mẫu #{mau_id}: {viec}")
    return _quay_ve(f"/mau-bao-cao/{mau_id}", bao=bao)


# ---------- GĐ14: làm báo cáo một kỳ từ mẫu đã duyệt ----------

@app.post("/mau-bao-cao/{mau_id}/lam")
def mau_bao_cao_lam(request: Request, mau_id: int, nam_hoc: str = Form(""), ky_tu: str = Form(""), ky_den: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    _can_mau(mau_id)
    try:
        bc_id = dien_mau.tao_ky(mau_id, nam_hoc.strip(), ky_tu.strip(), ky_den.strip(), toi["ho_ten"])
    except ValueError as e:
        return _quay_ve(f"/mau-bao-cao/{mau_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"mẫu #{mau_id}: làm báo cáo kỳ {nam_hoc} {ky_tu}–{ky_den} (#{bc_id})")
    return RedirectResponse(f"/bao-cao-ky/{bc_id}", status_code=303)


def _can_bc(bc_id: int) -> tuple[dict, dict]:
    bc = dien_mau.lay(bc_id)
    m = bao_cao_mau.lay(bc["mau_id"]) if bc else None
    if not bc or not m:
        raise HTTPException(404, "Không thấy báo cáo")
    return bc, m


@app.get("/bao-cao-ky/{bc_id}", response_class=HTMLResponse)
def bao_cao_ky_xem(request: Request, bc_id: int, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    bc, m = _can_bc(bc_id)
    ds = dien_mau.cac_o(bc_id)
    for o in ds:
        o["can_bgh"] = mot_cua.can_bgh(o)
    return trang(request, "ban_nhap.html", bc=bc, m=m, ds=ds, kt=dien_mau.kiem_tra(ds), NGUON=bao_cao_mau.NGUON,
                 lech=mot_cua.lua_chon_lech,
                 ten_ky=bao_cao_mau.ten_ky(dien_mau.ky_cua(bc, m)), xem=dien_mau.xem_truoc(bc_id, ds),
                 bao=bao[:300] or None, loi=loi[:300] or None)


@app.get("/bao-cao-ky/{bc_id}/trang-thai")
def bao_cao_ky_tt(request: Request, bc_id: int):
    yeu_cau(request, "bao_cao_mau")
    bc, _ = _can_bc(bc_id)
    return JSONResponse({"trang_thai": bc["trang_thai"], "buoc": bc["buoc"]})


@app.get("/bao-cao-ky/{bc_id}/tep")
def bao_cao_ky_tep(request: Request, bc_id: int):
    yeu_cau(request, "bao_cao_mau")
    _can_bc(bc_id)
    ten, du_lieu = dien_mau.tao_tep(bc_id)
    kieu = ("application/vnd.openxmlformats-officedocument.wordprocessingml.document" if ten.endswith(".docx") else
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return Response(du_lieu, media_type=kieu,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(ten)}"})


@app.post("/bao-cao-ky/{bc_id}/o/{o_id}")
def bao_cao_ky_o(request: Request, bc_id: int, o_id: int, gia_tri: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    _can_bc(bc_id)
    try:
        bao = dien_mau.sua_o(bc_id, o_id, gia_tri, toi["ho_ten"])
    except ValueError as e:
        return _quay_ve(f"/bao-cao-ky/{bc_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"báo cáo #{bc_id} ô {o_id}: {gia_tri}"[:200])
    return _quay_ve(f"/bao-cao-ky/{bc_id}", bao=bao)


@app.post("/bao-cao-ky/{bc_id}/viec")
def bao_cao_ky_viec(request: Request, bc_id: int, viec: str = Form(...)):
    """viec: lay_lai | viet_lai | luu_kho | xoa."""
    toi = yeu_cau(request, "bao_cao_mau")
    bc, m = _can_bc(bc_id)
    try:
        if viec == "lay_lai":
            if bc["trang_thai"] == "da_luu":
                raise ValueError("Báo cáo đã lưu vào kho, không sửa được nữa.")
            bao = dien_mau.lay_so(bc_id)
        elif viec == "viet_lai":
            if not kho_ai.co_ai():
                raise ValueError("Chưa bật AI: quản trị dán khóa ở trang Cài đặt AI.")
            bao = dien_mau.viet_lai(bc_id)
        elif viec == "luu_kho":
            bao = dien_mau.luu_kho(bc_id, toi)
        elif viec == "xoa":
            if bc["trang_thai"] == "da_luu":
                yeu_cau(request, "quan_ly_tai_khoan")
            dien_mau.xoa(bc_id)
            kho_db.ghi_thao_tac(toi, "mau_bao_cao", None, f"xóa báo cáo #{bc_id} của mẫu #{m['id']}")
            return _quay_ve("/bao-cao", bao="Đã xóa bản nháp.")
        else:
            raise ValueError("Việc không hợp lệ.")
    except ValueError as e:
        return _quay_ve(f"/bao-cao-ky/{bc_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "mau_bao_cao", bc.get("ho_so_id"), f"báo cáo #{bc_id}: {viec}")
    return _quay_ve(f"/bao-cao-ky/{bc_id}", bao=bao)


# ---------- GĐ15: báo cáo tự đánh giá theo từng ý của tiêu chí ----------

def _tdg_ai():
    if not kho_ai.co_ai():
        raise ValueError("Chưa bật AI: quản trị dán khóa ở trang Cài đặt AI.")


def _can_tc(tc_id: int) -> dict:
    tc = tdg.lay_tc(tc_id)
    if not tc:
        raise HTTPException(404, "Không thấy tiêu chí")
    return tc


def _can_lam(lam_id: int) -> tuple[dict, dict]:
    lam = tdg.lay(lam_id)
    if not lam:
        raise HTTPException(404, "Không thấy báo cáo")
    return lam, tdg.lay_tc(lam["tc_id"])


@app.get("/bao-cao/thong-tu", response_class=HTMLResponse)
@app.get("/tu-danh-gia", response_class=HTMLResponse)
def tdg_ds(request: Request, bao: str = "", loi: str = "", vb: str = ""):
    yeu_cau(request, "bao_cao_mau")
    with kho_db.ket_noi() as c:
        ho_so = [dict(r) for r in c.execute("SELECT id, ten_hien_thi, ten_goc FROM ho_so WHERE trang_thai='xong' AND an=0 "
                                            "AND duoi='.docx' ORDER BY (loai='TT') DESC, nap_luc DESC LIMIT 200")]
    ds = tdg.danh_sach()
    if vb:
        ds = [t for t in ds if t["van_ban"] == vb] or ds
    for t in ds:
        for l in t["lam"]:
            l["trong"] = len(tdg.can_dien(tdg.ket_qua(l["id"]))) if l["trang_thai"] == "da_viet" else 0
    return trang(request, "tdg_ds.html", ds=ds, vb=vb, ho_so=ho_so, MUC_DO=tdg.MUC_DO, bao=bao[:300] or None, loi=loi[:300] or None)


@app.post("/tu-danh-gia/thong-tu")
async def tdg_thong_tu(request: Request, tep: UploadFile | None = File(None), ho_so_id: int = Form(0), van_ban: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    try:
        if tep is not None and tep.filename:
            du_lieu = await tep.read(TEP_TOI_DA + 1)
            if len(du_lieu) > TEP_TOI_DA:
                raise ValueError("Tệp quá 20 MB.")
        elif ho_so_id:
            h = kho_db.lay(ho_so_id)
            if not h or h["duoi"] != ".docx" or not os.path.isfile(kho_db.duong_dan_that(h["duong_dan"])):
                raise ValueError("Không mở được hồ sơ này.")
            with open(kho_db.duong_dan_that(h["duong_dan"]), "rb") as f:
                du_lieu = f.read()
        else:
            raise ValueError("Chọn tệp Word của thông tư.")
        bao = tdg.them_thong_tu(van_ban, du_lieu, toi["ho_ten"])
    except ValueError as e:
        return _quay_ve("/tu-danh-gia", loi=str(e))
    kho_db.ghi_thao_tac(toi, "tu_danh_gia", None, bao[:200])
    return _quay_ve("/tu-danh-gia", bao=bao)


@app.get("/tu-danh-gia/tieu-chi/{tc_id}", response_class=HTMLResponse)
def tdg_tieu_chi(request: Request, tc_id: int, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    tc, ds = _can_tc(tc_id), tdg.cac_y(tc_id)
    cac_nam, hien = _nam_hoc_chon()
    lam = next((t["lam"] for t in tdg.danh_sach() if t["id"] == tc_id), [])
    return trang(request, "tdg_tach.html", tc=tc, ds=ds, to=tdg.to_mau(tc, ds), cac_nam=cac_nam, nam_hien=hien, lam=lam,
                 uoc=tdg.uoc_tinh(len(ds)), nao=kho_ai.mo_ta_nao(), bao=bao[:300] or None, loi=loi[:300] or None)


@app.get("/tu-danh-gia/tieu-chi/{tc_id}/trang-thai")
def tdg_tieu_chi_tt(request: Request, tc_id: int):
    yeu_cau(request, "bao_cao_mau")
    return JSONResponse({"ban": _can_tc(tc_id)["trang_thai"] == "dang_tach"})


@app.post("/tu-danh-gia/tieu-chi/{tc_id}/viec")
def tdg_tieu_chi_viec(request: Request, tc_id: int, viec: str = Form(...), nam_hoc: str = Form("")):
    """viec: tach | lam (duyệt bộ ý nếu chưa, rồi tìm minh chứng cho năm học)."""
    toi = yeu_cau(request, "bao_cao_mau")
    tc = _can_tc(tc_id)
    duong = f"/tu-danh-gia/tieu-chi/{tc_id}"
    try:
        _tdg_ai()
        if viec == "tach":
            tdg.bat_dau_tach(tc_id)
        elif viec == "lam":
            if tc["trang_thai"] != "da_duyet":
                tdg.duyet_y(tc_id, toi["ho_ten"])
            duong = f"/tu-danh-gia/{tdg.tao(tc_id, nam_hoc.strip(), toi['ho_ten'])}"
        else:
            raise ValueError("Việc không hợp lệ.")
    except ValueError as e:
        return _quay_ve(duong, loi=str(e))
    kho_db.ghi_thao_tac(toi, "tu_danh_gia", None, f"tiêu chí {tc['ma']}: {viec} {nam_hoc}"[:200])
    return _quay_ve(duong)


@app.post("/tu-danh-gia/tieu-chi/{tc_id}/y/{y_id}")
def tdg_sua_y(request: Request, tc_id: int, y_id: int, viec: str = Form(...), ten: str = Form(""), can: str = Form(""), ten_2: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    _can_tc(tc_id)
    try:
        bao = tdg.sua_y(tc_id, y_id, viec, ten, can, ten_2)
    except ValueError as e:
        return _quay_ve(f"/tu-danh-gia/tieu-chi/{tc_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "tu_danh_gia", None, bao[:200])
    return _quay_ve(f"/tu-danh-gia/tieu-chi/{tc_id}", bao=bao)


@app.get("/tu-danh-gia/{lam_id}", response_class=HTMLResponse)
def tdg_xem(request: Request, lam_id: int, buoc: int = 0, bao: str = "", loi: str = ""):
    """Bước 2 (bảng minh chứng) hoặc bước 3 (bản viết). Không chỉ rõ: đã viết thì mở bản viết."""
    yeu_cau(request, "bao_cao_mau")
    lam, tc = _can_lam(lam_id)
    ds = tdg.ket_qua(lam_id)
    buoc = buoc if buoc in (2, 3) else 3 if lam["trang_thai"] == "da_viet" else 2
    mc = tdg.cac_mc(lam_id, ds)
    ten_mc = {m["ma"]: m["ten"] for m in mc}
    chung = dict(lam=lam, tc=tc, ds=ds, dem=tdg.dem(ds), MUC_DO=tdg.MUC_DO, bao=bao[:300] or None, loi=loi[:300] or None,
                 moi=tdg.ho_so_moi(lam_id, ds) if lam["trang_thai"] != "ban" else [], de_nghi=[y for y in ds if y["de_nghi"]],
                 van_html=lambda v: tdg.van_html(v, ten_mc))
    if buoc == 2:
        return trang(request, "tdg_minh_chung.html", **chung)
    return trang(request, "tdg_viet.html", **chung, mc=mc, kt=tdg.kiem_tra(ds), dg=tdg.danh_gia(ds),
                 dl=tdg.xem_doc_lai(lam, ds), uoc_dl=tdg.uoc_doc_lai(sum(bool(y["van"]) for y in ds)))


@app.get("/tu-danh-gia/{lam_id}/trang-thai")
def tdg_tt(request: Request, lam_id: int):
    yeu_cau(request, "bao_cao_mau")
    lam, _ = _can_lam(lam_id)
    return JSONResponse({"ban": lam["trang_thai"] == "ban", "buoc": lam["buoc"]})


@app.get("/tu-danh-gia/{lam_id}/tep")
def tdg_tep(request: Request, lam_id: int, danh_muc: int = 0):
    yeu_cau(request, "bao_cao_mau")
    _can_lam(lam_id)
    ten, du_lieu = tdg.tao_word(lam_id, bool(danh_muc))
    return Response(du_lieu, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(ten)}"})


@app.get("/tu-danh-gia/{lam_id}/y/{y_id}", response_class=HTMLResponse)
def tdg_mot_y(request: Request, lam_id: int, y_id: int, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    lam, tc = _can_lam(lam_id)
    ds = tdg.ket_qua(lam_id)
    y = next((x for x in ds if x["id"] == y_id), None)
    if not y:
        raise HTTPException(404, "Không thấy ý này")
    with kho_db.ket_noi() as c:
        ho_so = sorted(tdg._ho_so_dung_duoc(c, lam["nam_hoc"]).values(), key=lambda h: -h["id"])[:300]
    ten_mc = {m["ma"]: m["ten"] for m in tdg.cac_mc(lam_id, ds)}
    da_chon = {a["anh_id"] for a in tdg.anh_da_chon(lam_id, y_id)}
    anh_tin = {n["tin_id"]: [{**a, "chon": a["id"] in da_chon} for a in web_truong.anh_cua_tin(n["tin_id"]) if not a["hong"] or a["id"] in da_chon]
               for n in y["can_cu"] if n["loai"] == "tin"}
    return trang(request, "tdg_y.html", anh_tin=anh_tin, ANH_MOT_TIN=tdg.ANH_MOT_TIN, lam=lam, tc=tc, y=y, ho_so=ho_so, MUC_DO=tdg.MUC_DO, van_html=lambda v: tdg.van_html(v, ten_mc),
                 bao=bao[:300] or None, loi=loi[:300] or None)


@app.post("/tu-danh-gia/{lam_id}/viec")
def tdg_viec(request: Request, lam_id: int, viec: str = Form(...), y: list[int] = Form([]), loai: list[str] = Form([]),
             chon: list[str] = Form([]), chu: list[str] = Form([])):
    """viec: tim_lai | viet | doc_lai | xet_moi | dien | luu_kho | xoa. Bốn danh sách y, loai, chon, chu: mỗi vị trí là một dòng của "Chỗ cần điền"."""
    toi = yeu_cau(request, "bao_cao_mau")
    lam, tc = _can_lam(lam_id)
    duong, bao = f"/tu-danh-gia/{lam_id}", ""
    try:
        if viec in ("tim_lai", "viet", "doc_lai", "xet_moi"):
            _tdg_ai()
        if viec == "tim_lai":
            tdg.tim_lai(lam_id)
            duong += "?buoc=2"
        elif viec == "viet":
            tdg.viet(lam_id)
            duong += "?buoc=3"
        elif viec == "doc_lai":
            tdg.doc_lai(lam_id)
            duong += "?buoc=3"
        elif viec == "xet_moi":
            tdg.xet_ho_so_moi(lam_id)
        elif viec == "dien":
            duong += "?buoc=3"
            if not len(y) == len(loai) == len(chon) == len(chu):
                raise ValueError("Trang gửi thiếu ô. Tải lại trang rồi điền lại.")
            bao = tdg.dien(lam_id, list(zip(y, loai, chon, chu)), toi["ho_ten"])
        elif viec == "luu_kho":
            bao = tdg.luu_kho(lam_id, toi)
        elif viec == "xoa":
            if lam["trang_thai"] == "ban":
                raise ValueError("AI đang làm, chờ xong rồi xóa.")
            tdg.xoa(lam_id)
            duong, bao = f"/tu-danh-gia/tieu-chi/{tc['id']}", f"Đã xóa báo cáo tiêu chí {tc['ma']} năm học {lam['nam_hoc']} (bản đã lưu trong kho, nếu có, vẫn còn)."
        else:
            raise ValueError("Việc không hợp lệ.")
    except ValueError as e:
        return _quay_ve(duong, loi=str(e))
    kho_db.ghi_thao_tac(toi, "tu_danh_gia", None, f"tiêu chí {tc['ma']} năm học {lam['nam_hoc']}: {viec}")
    return _quay_ve(duong, bao=bao)


@app.post("/tu-danh-gia/{lam_id}/y/{y_id}")
def tdg_y_viec(request: Request, lam_id: int, y_id: int, viec: str = Form(...), so: int = Form(0), muc_do: str = Form(""),
               thieu: str = Form(""), van: str = Form(""), ho_so_id: int = Form(0), ve: str = Form("y"),
               tin_id: int = Form(0), anh: list[int] = Form([]), gia_tri: str = Form("")):
    """viec: chon_anh | chon_lech | bo | muc_do | sua_van | viet_lai | them_ho_so | tra_lai | nhan | sua | giu. ve: quay về trang ý (y) hay trang báo cáo (bc)."""
    toi = yeu_cau(request, "bao_cao_mau")
    _, tc = _can_lam(lam_id)
    duong = f"/tu-danh-gia/{lam_id}/y/{y_id}" if ve == "y" else f"/tu-danh-gia/{lam_id}"
    bao = ""
    try:
        if viec in ("viet_lai", "them_ho_so"):
            _tdg_ai()
        if viec == "chon_lech":
            bao = tdg.chon_lech(lam_id, y_id, so, toi["ho_ten"], gia_tri)
        elif viec == "bo":
            bao = tdg.bo_can_cu(lam_id, y_id, so)
        elif viec == "muc_do":
            bao = tdg.sua_muc_do(lam_id, y_id, muc_do, thieu)
        elif viec == "sua_van":
            bao = tdg.sua_van(lam_id, y_id, van, toi["ho_ten"])
        elif viec == "viet_lai":
            tdg.viet(lam_id, y_id)
        elif viec == "them_ho_so":
            tdg.them_ho_so(lam_id, y_id, ho_so_id)
        elif viec == "chon_anh":
            bao = tdg.chon_anh(lam_id, y_id, tin_id, anh, toi["ho_ten"])
        elif viec == "tra_lai":
            bao = tdg.tra_lai(lam_id, y_id)
        else:
            bao = tdg.quyet_de_nghi(lam_id, y_id, viec, toi["ho_ten"], van)
    except ValueError as e:
        return _quay_ve(duong, loi=str(e))
    kho_db.ghi_thao_tac(toi, "tu_danh_gia", ho_so_id or None, f"tiêu chí {tc['ma']}: {viec}. {bao}"[:200])
    return _quay_ve(duong, bao=bao)


# ---------- GĐ16: soát trước khi nộp ----------

SOAT = "/soat-truoc-khi-nop"
KIEU_XEM = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}   # mở ngay trên trình duyệt; loại khác thì tải về


def _can_bo(bo_id: int) -> dict:
    bo = soat.lay(bo_id)
    if not bo:
        raise HTTPException(404, "Không thấy bộ hồ sơ")
    return bo


def _trang_chon_tep(request: Request, bo: dict | None, loi: str = "", bao: str = ""):
    cac_nam, hien = _nam_hoc_chon()
    with kho_db.ket_noi() as c:
        ho_so = [dict(r) for r in c.execute("SELECT id, ten_hien_thi, ten_goc FROM ho_so WHERE trang_thai='xong' AND an=0 ORDER BY nap_luc DESC LIMIT 300")]
        can_bo = sorted({r[0] for r in c.execute("SELECT DISTINCT ho_ten FROM dl_giao_vien WHERE ho_ten<>''")})
    return trang(request, "soat_chon.html", bo=bo, tep=soat.cac_tep(bo["id"]) if bo else [], ho_so=ho_so,
                 can_bo=can_bo, cac_nam=cac_nam, nam_hien=hien, co_ai=kho_ai.co_ai(), nao=kho_ai.mo_ta_nao(), dong=soat.DONG_MOT_VAN_BAN,
                 bao=bao[:300] or None, loi=loi[:300] or None)


@app.get(SOAT, response_class=HTMLResponse)
def soat_ds(request: Request, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    return trang(request, "soat_ds.html", ds=soat.danh_sach(), bao=bao[:300] or None, loi=loi[:300] or None)


@app.get(SOAT + "/moi", response_class=HTMLResponse)
def soat_moi_xem(request: Request):
    yeu_cau(request, "bao_cao_mau")
    return _trang_chon_tep(request, None)


@app.post(SOAT + "/moi")
def soat_moi(request: Request, ten: str = Form(""), nam_hoc: str = Form("")):
    toi = yeu_cau(request, "bao_cao_mau")
    try:
        bo_id = soat.tao(ten, nam_hoc.strip(), toi["ho_ten"])
    except ValueError as e:
        return JSONResponse({"loi": str(e)}, status_code=400)
    kho_db.ghi_thao_tac(toi, "soat", None, f"tạo bộ #{bo_id}: {ten}"[:200])
    return JSONResponse({"id": bo_id})


@app.get(SOAT + "/{bo_id}", response_class=HTMLResponse)
def soat_xem(request: Request, bo_id: int, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    bo = _can_bo(bo_id)
    if bo["trang_thai"] == "cho":
        return _trang_chon_tep(request, bo, loi or bo["loi"] or "", bao)
    ds, tep = soat.cac_cho(bo_id), soat.cac_tep(bo_id)
    return trang(request, "soat_ket_qua.html", bo=bo, ds=ds, dem=soat.dem(ds), MUC=soat.MUC, so_nop=sum(t["vai"] == "nop" for t in tep),
                 so_mc=sum(t["vai"] == "mc" for t in tep), bao=bao[:300] or None, loi=loi[:300] or None)


@app.get(SOAT + "/{bo_id}/tep-ho-so", response_class=HTMLResponse)
def soat_doi_tep(request: Request, bo_id: int, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    bo = _can_bo(bo_id)
    if bo["trang_thai"] == "ban":
        return _quay_ve(f"{SOAT}/{bo_id}")
    return _trang_chon_tep(request, bo, loi, bao)


@app.get(SOAT + "/{bo_id}/trang-thai")
def soat_tt(request: Request, bo_id: int):
    yeu_cau(request, "bao_cao_mau")
    bo = _can_bo(bo_id)
    return JSONResponse({"ban": bo["trang_thai"] == "ban", "buoc": bo["buoc"]})


@app.post(SOAT + "/{bo_id}/manh")
async def soat_manh(request: Request, bo_id: int, manh: UploadFile = File(...), ma: str = Form(...), stt: int = Form(...), tong: int = Form(...),
                    ten: str = Form(...), vai: str = Form("nop"), duong: str = Form(""), so_ten: int = Form(0), thay: int = Form(0)):
    """Nhận tệp của bộ soát theo từng mảnh. Tệp đã được che tên học sinh trên máy trường (static/che-ten/soat-chon.js)."""
    toi = yeu_cau(request, "bao_cao_mau")
    _can_bo(bo_id)
    try:
        du_lieu = await _ghep_manh(toi, manh, ma, stt, tong)
        if du_lieu is None:
            return JSONResponse({"xong": False})
        return JSONResponse({"xong": True, "id": soat.them_tep(bo_id, vai, ten, du_lieu, duong, so_ten, thay)})
    except ValueError as e:              # gồm cả nhan_tep.TuChoi
        return JSONResponse({"loi": str(e)}, status_code=400)


@app.post(SOAT + "/{bo_id}/viec")
def soat_viec(request: Request, bo_id: int, viec: str = Form(...), dung_ai: str = Form(""), ho_so_id: int = Form(0), vai: str = Form("nop"), tep_id: int = Form(0)):
    """viec: soat | tu_kho | bo_tep | xoa."""
    toi = yeu_cau(request, "bao_cao_mau")
    bo, bao, duong = _can_bo(bo_id), "", f"{SOAT}/{bo_id}"
    try:
        if viec == "soat":
            soat.bat_dau(bo_id, dung_ai == "1")
        elif viec == "tu_kho":
            soat.them_tu_kho(bo_id, vai, ho_so_id)
        elif viec == "bo_tep":
            duong += "/tep-ho-so"
            bao = soat.bo_tep(bo_id, tep_id)
        elif viec == "xoa":
            soat.xoa(bo_id)
            duong, bao = SOAT, f"Đã xóa bộ “{bo['ten']}” và các tệp đã tải lên."
        else:
            raise ValueError("Việc không hợp lệ.")
    except ValueError as e:
        if request.headers.get("x-js"):
            return JSONResponse({"loi": str(e)}, status_code=400)
        return _quay_ve(duong if viec != "soat" else f"{SOAT}/{bo_id}/tep-ho-so", loi=str(e))
    kho_db.ghi_thao_tac(toi, "soat", ho_so_id or None, f"bộ #{bo_id} {bo['ten']}: {viec}"[:200])
    return JSONResponse({"xong": True}) if request.headers.get("x-js") else _quay_ve(duong, bao=bao)


@app.get(SOAT + "/{bo_id}/danh-sach.docx")
def soat_word(request: Request, bo_id: int):
    yeu_cau(request, "bao_cao_mau")
    _can_bo(bo_id)
    ten, du_lieu = soat.tao_word(bo_id)
    return Response(du_lieu, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(ten)}"})


@app.get(SOAT + "/{bo_id}/tep/{tep_id}")
def soat_tep(request: Request, bo_id: int, tep_id: int):
    yeu_cau(request, "bao_cao_mau")
    t = soat.lay_tep(bo_id, tep_id)
    if not t or not os.path.isfile(kho_db.duong_dan_that(t["duong_dan"])):
        raise HTTPException(404, "Không thấy tệp")
    kieu = KIEU_XEM.get(t["duoi"])
    return FileResponse(kho_db.duong_dan_that(t["duong_dan"]), media_type=kieu or "application/octet-stream", filename=t["ten"],
                        content_disposition_type="inline" if kieu else "attachment", headers={"X-Content-Type-Options": "nosniff"})


@app.get(SOAT + "/{bo_id}/cho/{cho_id}", response_class=HTMLResponse)
def soat_mot_cho(request: Request, bo_id: int, cho_id: int, bao: str = "", loi: str = ""):
    yeu_cau(request, "bao_cao_mau")
    bo, ds = _can_bo(bo_id), soat.cac_cho(bo_id)
    i = next((i for i, x in enumerate(ds) if x["id"] == cho_id), None)
    if i is None:
        raise HTTPException(404, "Không thấy chỗ này")
    return trang(request, "soat_mot_cho.html", bo=bo, x=ds[i], so=i + 1, tong=len(ds), truoc=ds[i - 1] if i else None,
                 sau=ds[i + 1] if i + 1 < len(ds) else None, MUC=soat.MUC, bao=bao[:300] or None, loi=loi[:300] or None)


@app.post(SOAT + "/{bo_id}/cho/{cho_id}")
def soat_quyet(request: Request, bo_id: int, cho_id: int, viec: str = Form(...), sau: int = Form(0)):
    toi = yeu_cau(request, "bao_cao_mau")
    _can_bo(bo_id)
    try:
        bao = soat.quyet(bo_id, cho_id, viec, toi["ho_ten"])
    except ValueError as e:
        return _quay_ve(f"{SOAT}/{bo_id}", loi=str(e))
    kho_db.ghi_thao_tac(toi, "soat", None, f"bộ #{bo_id}, chỗ #{cho_id}: {viec}")
    return _quay_ve(f"{SOAT}/{bo_id}/cho/{sau}" if sau and viec != "mo" else f"{SOAT}/{bo_id}/cho/{cho_id}" if viec == "mo" else f"{SOAT}/{bo_id}", bao=bao)


# ---------- GĐ9: cập nhật từ Google Drive (BGH, quản trị) ----------

@app.post("/quan-ly-kho/drive")
def quan_ly_drive(request: Request):
    toi = yeu_cau(request, "quan_ly_kho")
    return RedirectResponse(f"/ho-so?tab=toan-kho&bao={quote(dong_bo_drive.bat_dau(toi))}", status_code=303)


@app.get("/quan-ly-kho/drive/trang-thai")
def quan_ly_drive_tt(request: Request):
    yeu_cau(request, "quan_ly_kho")
    return JSONResponse(dong_bo_drive.TRANG_THAI)


# ---------- GĐ9: cổng hỏi kho cho Hermes (kỹ năng ky-nang/kho-ho-so) ----------

HERMES_TOI = {"id": 0, "ho_ten": "Hermes", "vai_tro": "bgh", "hoat_dong": 1, "to_chuyen_mon": ""}


@app.get("/api/hoi")
def api_hoi(request: Request, q: str = "", ai: int = 1):
    """Hermes gọi: Authorization: Bearer <KHO_API_KHOA>. Trả kết quả gọn (tên hồ sơ, link tải, số liệu + nguồn)."""
    khoa = os.environ.get("KHO_API_KHOA", "")
    if not khoa or not secrets.compare_digest(request.headers.get("authorization", ""), f"Bearer {khoa}"):
        raise HTTPException(401, "Sai hoặc thiếu khóa")
    q = q.strip()[:300]
    if not q:
        raise HTTPException(400, "Thiếu câu hỏi q")
    goc = str(request.base_url).rstrip("/")
    if kho_so_lieu.la_cau_so_lieu(q):
        sl = kho_so_lieu.lay(q, HERMES_TOI, True, dung_ai=bool(ai))
        if sl["hang"]:
            return JSONResponse({"loai": "so_lieu", "cau": q, **sl})
    kq = kho_tim.hoi(q, HERMES_TOI, True)
    ra = {"loai": "ho_so", "cau": q, "ket_luan": kq["ket_luan"],
          "ho_so": [{"id": u["h"]["id"], "ten": u["h"]["ten_hien_thi"] or u["h"]["ten_goc"],
                     "nam_hoc": u["h"]["nam_hoc"], "loai": kho_tim.TEN_LOAI.get(u["h"]["loai"], ""),
                     "xem": f"{goc}/ho-so/{u['h']['id']}"} for u in kq["ung_vien"]]}
    if ai and kq["ung_vien"]:
        x = kho_hoi.xac_nhan(q, HERMES_TOI, True, kq["nk_id"])
        if x.get("trang_thai") == "xong":
            ra.update(ket_luan=x["ket_luan"], nhan_xet=x["nhan_xet"], dung=[d["id"] for d in x["dung"]])
    return JSONResponse(ra)
