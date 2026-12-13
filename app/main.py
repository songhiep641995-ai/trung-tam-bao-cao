"""Website trung tâm điều khiển: 5 màn hình.

  /dang-nhap   1. Đăng nhập
  /giao-viec   2. Giao việc (tải thông tư/mẫu + lời dặn)
  /tien-do     3. Tiến độ (7 bước, trả lời câu hỏi của Hermes)
  /cho-duyet   4. Chờ duyệt (xem bản nháp, ô lệch, nguồn; duyệt hoặc trả lại)
  /kho         5. Báo cáo đã duyệt (tìm, tải bản đã duyệt, xem nhật ký)
  /tai-khoan   Quản trị: thêm tài khoản, đặt vai trò, khóa, đặt lại mật khẩu
  /doi-mat-khau  Mọi người tự đổi mật khẩu
  /nop-ho-so, /ho-so-cua-toi, /ho-so/<số>   Kho hồ sơ: nộp tệp hoặc link, xem, sửa tên, tải bản gốc
  /quan-ly-kho, /nhat-ky                     BGH: quản lý toàn kho, nhật ký thao tác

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
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import db, kho_tep, mat_khau, phan_quyen, tho_lam, tho_nap
from .kho import csdl as kho_db
from .kho import nap as kho_nap, nhan_tep
from .kho import chu as kho_chu
from .kho import tim as kho_tim
from .kho import hoi as kho_hoi
from .kho import che_ten, so_lieu as kho_so_lieu, dong_bo_drive
from .kho import du_lieu_truong as dlt, hoi_du_lieu, hoi_sql, ai as kho_ai
from .hermes import BAY_BUOC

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
mau.env.globals["TRANG_THAI"] = db.TRANG_THAI
mau.env.globals["BAY_BUOC"] = BAY_BUOC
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
                                  "dang_nhap_sai": "đăng nhập sai"}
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
    if os.environ.get("TAT_THO_LAM") != "1":
        tho_lam.khoi_dong()
    if os.environ.get("TAT_THO_NAP") != "1":
        tho_nap.khoi_dong()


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
    if phan_quyen.co_quyen(du_lieu["toi"], "bao_cao"):
        du_lieu["so_cho_duyet"] = len(db.danh_sach_viec(["cho_duyet"]))
        du_lieu["so_can_hoi"] = len(db.danh_sach_viec(["can_hoi", "loi"]))
    du_lieu["duong_dan"] = request.url.path
    return mau.TemplateResponse(request, ten, du_lieu)


def ve_dang_nhap():
    return RedirectResponse("/dang-nhap", status_code=303)


def can_viec(viec_id: int):
    viec = db.lay_viec(viec_id)
    if not viec:
        raise_404()
    return viec


def raise_404():
    raise HTTPException(404, "Không tìm thấy việc")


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
    """Trang chính. BGH, quản trị: các ô đếm, câu Hermes đang hỏi, việc gần đây. Giáo viên: trang chào."""
    toi = yeu_cau(request)
    if not phan_quyen.co_quyen(toi, "quan_ly_kho"):
        return trang(request, "tong_quan_gv.html")
    thu = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    bay_gio = datetime.now(GIO_VN)
    return trang(request, "tong_quan.html", dem_kho=kho_db.dem_tong_quan(), gan_day=kho_db.nhat_ky_gan_day(3),
                 hom_nay=f"{thu[bay_gio.weekday()]}, {bay_gio:%d/%m/%Y}")


# ---------- 2. Giao việc ----------

@app.get("/giao-viec", response_class=HTMLResponse)
def giao_viec_form(request: Request):
    yeu_cau(request, "bao_cao")
    return trang(request, "giao_viec.html", loi=None, so_lieu=ds_so_lieu())


def ds_so_lieu():
    ra = []
    for khoa, vid in kho_tep.so_lieu_co_san():
        v = db.lay_viec(int(vid))
        ra.append((khoa, f"{khoa.split('/', 1)[1]} (từ việc {vid}: {v['tieu_de'] if v else ''})"))
    return ra


@app.post("/giao-viec")
async def giao_viec(request: Request, tieu_de: str = Form(...), ky_so_lieu: str = Form(""),
                    loi_dan: str = Form(""), xac_nhan_an_danh: str = Form(""), so_lieu_co_san: str = Form(""),
                    tep: list[UploadFile] = File(default=[])):
    toi = yeu_cau(request, "bao_cao")
    tep = [t for t in tep if t.filename]
    loi = None
    if not tep and not so_lieu_co_san:
        loi = "Cần tải lên ít nhất một tệp, hoặc chọn số liệu có sẵn."
    elif not tep and not loi_dan.strip():
        loi = "Không có mẫu thì ghi rõ yêu cầu ở ô Lời dặn (ví dụ: lập danh sách các lớp có tỉ lệ trên 50%)."
    elif xac_nhan_an_danh != "co":
        loi = "Cần xác nhận tệp đã ẩn danh (không có tên học sinh, giáo viên)."
    if loi:
        return trang(request, "giao_viec.html", loi=loi, so_lieu=ds_so_lieu())
    viec_id = db.tao_viec(tieu_de.strip()[:200], ky_so_lieu.strip()[:100], loi_dan.strip()[:4000], [], toi["id"])
    ten_tep = []
    try:
        for t in tep:
            ten_tep.append(kho_tep.luu_dau_vao(viec_id, t.filename, await t.read()))
        if so_lieu_co_san:
            ten_tep.append(kho_tep.chep_so_lieu(viec_id, so_lieu_co_san))
    except ValueError as e:
        db.cap_nhat_viec(viec_id, trang_thai="loi", cau_hoi=str(e))
        return trang(request, "giao_viec.html", loi=str(e), so_lieu=ds_so_lieu())
    kho_tep.luu_yeu_cau(viec_id, tieu_de.strip(), loi_dan.strip())
    db.cap_nhat_viec(viec_id, tep_dau_vao=json.dumps(ten_tep, ensure_ascii=False))
    db.ghi_nhat_ky(viec_id, toi["ho_ten"], f"Giao việc, {len(ten_tep)} tệp: {', '.join(ten_tep)}")
    return RedirectResponse(f"/tien-do/{viec_id}", status_code=303)


# ---------- 3. Tiến độ ----------

@app.get("/tien-do", response_class=HTMLResponse)
def tien_do_ds(request: Request):
    yeu_cau(request, "bao_cao")
    ds = db.danh_sach_viec(["cho_chay", "dang_chay", "can_hoi", "tra_lai", "loi"])
    return trang(request, "tien_do_ds.html", ds=ds)


def _buoc(viec):
    tt = kho_tep.tien_do(viec["id"]) if viec["trang_thai"] == "dang_chay" else None
    if tt:
        return tt
    if viec["buoc_hien_tai"]:
        so, ten, mo_ta = (viec["buoc_hien_tai"].split("|", 2) + ["", ""])[:3]
        return int(so), ten, mo_ta
    return 0, "", "Đang chờ đến lượt"


@app.get("/tien-do/{viec_id}", response_class=HTMLResponse)
def tien_do(request: Request, viec_id: int):
    yeu_cau(request, "bao_cao")
    viec = can_viec(viec_id)
    if viec["trang_thai"] == "cho_duyet":
        return RedirectResponse(f"/cho-duyet/{viec_id}", status_code=303)
    return trang(request, "tien_do.html", v=viec, buoc=_buoc(viec), nhat_ky=db.nhat_ky_cua(viec_id))


@app.get("/tien-do/{viec_id}/trang-thai")
def tien_do_json(request: Request, viec_id: int):
    """Trang tiến độ hỏi lại mỗi 5 giây để cập nhật mà không phải tải lại."""
    yeu_cau(request, "bao_cao")
    viec = can_viec(viec_id)
    so, ten, mo_ta = _buoc(viec)
    return {"trang_thai": viec["trang_thai"], "buoc": so, "ten_buoc": ten, "mo_ta": mo_ta}


@app.post("/tien-do/{viec_id}/tra-loi")
def tra_loi(request: Request, viec_id: int, noi_dung: str = Form(...)):
    toi = yeu_cau(request, "bao_cao")
    viec = can_viec(viec_id)
    if viec["trang_thai"] not in ("can_hoi", "loi"):
        return RedirectResponse(f"/tien-do/{viec_id}", status_code=303)
    hoi_thoai = json.loads(viec["hoi_thoai"])
    if hoi_thoai:
        hoi_thoai.append({"role": "user", "content": f"{toi['ho_ten']} trả lời: {noi_dung.strip()[:4000]}"})
    db.cap_nhat_viec(viec_id, trang_thai="cho_chay", cau_hoi=None,
                     hoi_thoai=json.dumps(hoi_thoai, ensure_ascii=False))
    kho_tep.them_tra_loi(viec_id, noi_dung.strip()[:4000])
    db.ghi_nhat_ky(viec_id, toi["ho_ten"], "Trả lời: " + noi_dung.strip()[:500])
    return RedirectResponse(f"/tien-do/{viec_id}", status_code=303)


# ---------- 4. Chờ duyệt ----------

@app.get("/cho-duyet", response_class=HTMLResponse)
def cho_duyet_ds(request: Request):
    yeu_cau(request, "bao_cao")
    return trang(request, "cho_duyet_ds.html", ds=db.danh_sach_viec(["cho_duyet"]))


@app.get("/cho-duyet/{viec_id}", response_class=HTMLResponse)
def cho_duyet(request: Request, viec_id: int):
    yeu_cau(request, "bao_cao")
    viec = can_viec(viec_id)
    return trang(request, "cho_duyet.html", v=viec, html=kho_tep.xem_truoc_html(viec_id),
                 kq=kho_tep.ket_qua(viec_id), nhat_ky=db.nhat_ky_cua(viec_id))


@app.post("/cho-duyet/{viec_id}")
def quyet_dinh(request: Request, viec_id: int, hanh_dong: str = Form(...), ghi_chu: str = Form("")):
    toi = yeu_cau(request, "bao_cao")
    viec = can_viec(viec_id)
    if viec["trang_thai"] != "cho_duyet":
        return RedirectResponse(f"/tien-do/{viec_id}", status_code=303)
    ghi_chu = ghi_chu.strip()[:4000]
    if hanh_dong == "duyet":
        kho_tep.duyet(viec_id)
        db.cap_nhat_viec(viec_id, trang_thai="da_duyet", nguoi_duyet=toi["id"], ghi_chu_duyet=ghi_chu,
                         duyet_luc=time.time(), buoc_hien_tai="7|Ghi nhớ|Đã duyệt và lưu kho")
        db.ghi_nhat_ky(viec_id, toi["ho_ten"], "Duyệt bản nháp. " + ghi_chu)
        return RedirectResponse(f"/kho/{viec_id}", status_code=303)
    if hanh_dong == "tra_lai":
        if not ghi_chu:
            return RedirectResponse(f"/cho-duyet/{viec_id}?can_ghi_chu=1", status_code=303)
        hoi_thoai = json.loads(viec["hoi_thoai"])
        hoi_thoai.append({"role": "user", "content":
                          f"{toi['ho_ten']} TRẢ LẠI bản nháp, yêu cầu sửa: {ghi_chu}. Hãy sửa và nộp lại."})
        db.cap_nhat_viec(viec_id, trang_thai="tra_lai", hoi_thoai=json.dumps(hoi_thoai, ensure_ascii=False))
        db.ghi_nhat_ky(viec_id, toi["ho_ten"], "Trả lại: " + ghi_chu)
        return RedirectResponse(f"/tien-do/{viec_id}", status_code=303)
    return RedirectResponse(f"/cho-duyet/{viec_id}", status_code=303)


# ---------- 5. Kho hồ sơ ----------

@app.get("/kho", response_class=HTMLResponse)
def kho(request: Request, tim: str = ""):
    yeu_cau(request, "bao_cao")
    return trang(request, "kho.html", ds=db.danh_sach_viec(["da_duyet"], tim.strip()), tim=tim)


@app.get("/kho/{viec_id}", response_class=HTMLResponse)
def kho_chi_tiet(request: Request, viec_id: int):
    yeu_cau(request, "bao_cao")
    viec = can_viec(viec_id)
    return trang(request, "kho_chi_tiet.html", v=viec, kq=kho_tep.ket_qua(viec_id),
                 nhat_ky=db.nhat_ky_cua(viec_id))


@app.get("/tai/{viec_id}/{loai}")
def tai_ve(request: Request, viec_id: int, loai: str):
    yeu_cau(request, "bao_cao")
    viec = can_viec(viec_id)
    p = kho_tep.duong_dan_tai(viec_id, loai)
    if not p:
        raise_404()
    hau_to = "da-duyet" if loai == "duyet" else "ban-nhap"
    duoi = kho_tep.loai_that(p)
    return FileResponse(p, filename=f"viec-{viec['id']}-{hau_to}{duoi}")


# ---------- Tài khoản (chỉ quản trị) ----------

def _kiem_mat_khau(mk: str, mk2: str) -> str | None:
    if len(mk) < 10:
        return "Mật khẩu cần ít nhất 10 ký tự."
    if mk != mk2:
        return "Hai lần gõ mật khẩu không khớp."
    return None


def _trang_tai_khoan(request: Request, loi=None, bao=None, status_code=200):
    ts = request.query_params.get("trang_so", "1")
    t = _cat_trang(list(db.danh_sach_tai_khoan()), int(ts) if ts.isdigit() else 1, TAI_KHOAN_MOT_TRANG)
    r = trang(request, "tai_khoan.html", ds=t.pop("phan"), loi=loi, bao=bao, goc="?", **t,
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
        loi = f"Tên đăng nhập \"{ten}\" đã có. Chọn tên khác, hoặc sửa tài khoản đó ở bảng bên dưới."
    if loi:
        return _trang_tai_khoan(request, loi=loi, status_code=400)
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

def _trang_cai_dat_ai(request, bao=None, loi=None, ket_qua=None):
    cd = kho_ai.cai_dat()
    khoa = cd.get("khoa_claude") or os.environ.get("ANTHROPIC_API_KEY") or ""
    return trang(request, "cai_dat_ai.html", cd=cd, nao=kho_ai.mo_ta_nao(), mo_hinh=kho_ai.MO_HINH_CLAUDE,
                 mo_hinh_chon=kho_ai.mo_hinh_claude(), co_khoa=bool(khoa), duoi_khoa=khoa[-4:],
                 ban_do=cd.get("ban_do") or hoi_sql.BAN_DO_MAC_DINH, so_cau=len(hoi_sql.BO_THU),
                 ten_tro_ly=os.environ.get("TEN_TRO_LY", "Bé Mây"), bao=bao, loi=loi, ket_qua=ket_qua)


@app.get("/cai-dat-ai", response_class=HTMLResponse)
def cai_dat_ai(request: Request, bao: str = ""):
    yeu_cau(request, "quan_ly_tai_khoan")
    return _trang_cai_dat_ai(request, bao={"luu": "Đã lưu cài đặt AI."}.get(bao))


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
        return _trang_cai_dat_ai(request, loi="Cần có khóa Claude và đã nạp dữ liệu trường.")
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


@app.get("/nop-ho-so", response_class=HTMLResponse)
def nop_ho_so_form(request: Request):
    yeu_cau(request, "nop_ho_so")
    return trang(request, "nop_ho_so.html", ket_qua=None, nhan=nhan_tep.NHAN_CHO_NGUOI_DUNG)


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
    return trang(request, "nop_ho_so.html", ket_qua=ket_qua, nhan=nhan_tep.NHAN_CHO_NGUOI_DUNG)


MANH_TOI_DA = 4 * 1024 * 1024   # mỗi mảnh 4 MB: mạng chậm vẫn gửi xong trong 60 giây (giới hạn của cổng Traefik)


@app.post("/nop-ho-so/manh")
async def nop_ho_so_manh(request: Request, manh: UploadFile = File(...), ma: str = Form(...), stt: int = Form(...),
                         tong: int = Form(...), ten: str = Form(...), pham_vi: str = Form("rieng")):
    """Nhận tệp lớn theo từng mảnh. Mảnh cuối thì ghép lại và nộp như tệp thường."""
    import re as _re
    import shutil
    toi = yeu_cau(request, "nop_ho_so")
    if not _re.fullmatch(r"[A-Za-z0-9-]{8,40}", ma) or not (1 <= tong <= nhan_tep.CO_TOI_DA // MANH_TOI_DA + 2) \
            or not (0 <= stt < tong):
        return JSONResponse({"loi": "Mảnh tệp không hợp lệ."}, status_code=400)
    thu_muc = os.path.join(kho_db.THU_MUC_KHO, "dang-tai", f"{toi['id']}-{ma}")
    os.makedirs(thu_muc, exist_ok=True)
    du_lieu = await manh.read(MANH_TOI_DA + 1)
    if len(du_lieu) > MANH_TOI_DA:
        return JSONResponse({"loi": "Mảnh tệp quá lớn."}, status_code=400)
    with open(os.path.join(thu_muc, f"{stt:04d}"), "wb") as f:
        f.write(du_lieu)
    if stt < tong - 1:
        return JSONResponse({"xong": False})
    try:
        phan = [os.path.join(thu_muc, f"{i:04d}") for i in range(tong)]
        if not all(os.path.isfile(x) for x in phan):
            return JSONResponse({"loi": "Thiếu mảnh tệp, hãy nộp lại."}, status_code=400)
        if sum(os.path.getsize(x) for x in phan) > nhan_tep.CO_TOI_DA:
            kq = {"ten": ten, "loai": "tu_choi", "noi": "Tệp quá lớn (tối đa 50 MB)."}
        else:
            toan_bo = b"".join(open(x, "rb").read() for x in phan)
            kq = _nhan_mot(toi, ten, lambda: nhan_tep.luu(ten, toan_bo, toi, pham_vi))
    finally:
        shutil.rmtree(thu_muc, ignore_errors=True)
    request.session["ket_qua_manh"] = (request.session.get("ket_qua_manh", []) + [kq])[-20:]
    return JSONResponse({"xong": True, "ket_qua": kq})


@app.get("/ho-so-cua-toi", response_class=HTMLResponse)
def ho_so_cua_toi(request: Request):
    toi = yeu_cau(request, "nop_ho_so")
    ds = kho_db.cua_nguoi(toi["id"])
    dang_cho = any(h["trang_thai"] in ("cho_nap", "dang_nap") for h in ds)
    return trang(request, "ho_so_cua_toi.html", ds=ds, dang_cho=dang_cho)


@app.get("/ho-so/{ho_so_id}", response_class=HTMLResponse)
def ho_so_chi_tiet(request: Request, ho_so_id: int, bao: str = "", loi: str = ""):
    toi = yeu_cau(request, "nop_ho_so")
    h = can_ho_so(toi, ho_so_id)
    return trang(request, "ho_so.html", h=h, sua=duoc_sua(toi, h), so_o=kho_db.so_o_bang(ho_so_id),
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
    toi = yeu_cau(request, "hoi_kho")
    q = q.strip()[:300]
    kq = kho_tim.hoi(q, toi, phan_quyen.co_quyen(toi, "xem_toan_kho")) if q else None
    return trang(request, "hoi_kho.html", q=q, kq=kq, ten_loai=kho_tim.TEN_LOAI)


@app.get("/tro-ly/hoi")
def tro_ly_hoi(request: Request, q: str = "", truoc: str = "", truoc_sql: str = "", kho: int = 0):
    """Bong bóng Trợ lý số: kết quả của chương trình dạng JSON (dưới 1 giây). Xác nhận AI gọi tiếp /hoi-kho/ai."""
    toi = yeu_cau(request, "hoi_kho")
    q = q.strip()[:300]
    if not q:
        return JSONResponse({"ket_luan": "trong"})
    if not kho and hoi_sql.dung_duoc() and not hoi_sql.la_cau_ho_so(q):
        # GĐ10 (13/12): AI (Claude Haiku) tự hiểu câu hỏi, viết SQL chỉ đọc, chương trình chạy. Câu đã hỏi thì trả ngay.
        dl = hoi_sql.tra_loi(q, hoi_du_lieu._nam_hoc(kho_chu.bo_dau(q)), truoc, truoc_sql, dung_ai=False)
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
        return JSONResponse(hoi_sql.tra_loi(q, hoi_du_lieu._nam_hoc(kho_chu.bo_dau(q)), truoc, truoc_sql))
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


# ---------- Quản lý kho: chỉ BGH và quản trị (GĐ3) ----------

LOC = ("tim", "nguoi_nop", "to", "nam_hoc", "loai", "trang_thai", "pham_vi", "an")
HANH_DONG_HANG_LOAT = {"an": "Ẩn", "hien": "Hiện lại", "chung": "Chuyển sang Chung", "rieng": "Chuyển sang Riêng",
                       "xoa": "Xóa khỏi kho"}


@app.get("/quan-ly-kho", response_class=HTMLResponse)
def quan_ly_kho(request: Request, trang_so: int = 1, bao: str = ""):
    yeu_cau(request, "quan_ly_kho")
    loc = {k: request.query_params.get(k, "").strip() for k in LOC}
    ds, tong = kho_db.danh_sach(loc, trang_so)
    from urllib.parse import urlencode
    chuoi_loc = urlencode({k: v for k, v in loc.items() if v})
    return trang(request, "quan_ly_kho.html", ds=ds, tong=tong, loc=loc, gtl=kho_db.gia_tri_loc(),
                 dem=kho_db.dem_tong_quan(), trang_so=max(trang_so, 1), mot_trang=kho_db.TRANG_MOT_LAN, so_trang=max(1, -(-tong // kho_db.TRANG_MOT_LAN)),
                 chuoi_loc=chuoi_loc, hanh_dong=HANH_DONG_HANG_LOAT, bao=bao[:200] or None,
                 drive=dong_bo_drive.TRANG_THAI, drive_da_cai=dong_bo_drive.da_cai())


@app.post("/quan-ly-kho/hang-loat")
def quan_ly_hang_loat(request: Request, ids: list[int] = Form(default=[]), hanh_dong: str = Form(...),
                      xac_nhan: str = Form(""), quay_lai: str = Form("/quan-ly-kho")):
    from urllib.parse import quote
    toi = yeu_cau(request, "quan_ly_kho")
    if not quay_lai.startswith("/quan-ly-kho") and not quay_lai.startswith("/ho-so/"):
        quay_lai = "/quan-ly-kho"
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
            quay_lai = "/quan-ly-kho" if quay_lai.startswith("/ho-so/") else quay_lai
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


# ---------- Mã hóa danh sách HS: bảng tên ↔ mã nằm trong trình duyệt của máy trường (static/che-ten/) ----------
# Máy chủ không nhận danh sách nữa. Danh sách cũ (cách làm GĐ7, mã hóa trên máy chủ) chỉ còn nút xóa.

@app.get("/danh-sach-hs", response_class=HTMLResponse)
def danh_sach_hs(request: Request, bao: str = ""):
    yeu_cau(request, "quan_ly_tai_khoan")
    return trang(request, "danh_sach_hs.html", so_may_chu=len(che_ten.danh_sach()), bao=bao[:200] or None)


@app.post("/danh-sach-hs/xoa")
def danh_sach_hs_xoa(request: Request):
    toi = yeu_cau(request, "quan_ly_tai_khoan")
    che_ten.xoa_danh_sach()
    kho_db.ghi_thao_tac(toi, "ds_hs", None, "xóa danh sách cũ trên máy chủ")
    return RedirectResponse(f"/danh-sach-hs?bao={quote('Đã xóa danh sách cũ khỏi máy chủ.')}", status_code=303)


# ---------- Dữ liệu trường: HS (chỉ mã + cột thống kê), giáo viên, lớp. Chưa có trên menu (chờ duyệt giao diện) ----------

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


# ---------- GĐ9: cập nhật từ Google Drive (BGH, quản trị) ----------

@app.post("/quan-ly-kho/drive")
def quan_ly_drive(request: Request):
    toi = yeu_cau(request, "quan_ly_kho")
    return RedirectResponse(f"/quan-ly-kho?bao={quote(dong_bo_drive.bat_dau(toi))}", status_code=303)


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
