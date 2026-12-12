"""Trang điều khiển của công cụ, chỉ mở được trên chính máy này (http://127.0.0.1:...).

3 mục: Che tệp · Học sinh & mã · Cài đặt. Bảng mã mở bằng mật khẩu và chỉ giữ trong bộ nhớ khi đang chạy.
Chống trang web lạ gọi vào: mỗi lần chạy có một "vé" ngẫu nhiên, trình duyệt nhận vé qua đường dẫn mở đầu.
"""
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import PHIEN_BAN, che_anh
from .bang_ma import BangMa, SaiMatKhau
from .che_tep import NHAN, che_mot_tep
from .tim_ten import BoTimTen


def _goc():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def thu_muc_du_lieu():
    p = os.environ.get("CHE_TEN_DU_LIEU")
    if not p:
        nen = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        p = os.path.join(nen, "CheTenTaiTruong")
    os.makedirs(p, exist_ok=True)
    return p


def _thu_muc_ra_mac_dinh():
    for p in (r"G:\My Drive", r"G:\Drive của tôi", os.path.expanduser("~/Google Drive")):
        if os.path.isdir(p):
            return os.path.join(p, "Kho ho so (da che ten)")
    return os.path.join(os.path.expanduser("~"), "Documents", "Ho so da che ten")


VE = os.environ.get("CHE_TEN_VE") or secrets.token_urlsafe(24)
app = FastAPI(title="Che tên tại trường", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=os.path.join(_goc(), "static")), name="static")
mau = Jinja2Templates(directory=os.path.join(_goc(), "templates"))
BANG = BangMa(os.path.join(thu_muc_du_lieu(), "bang-ma.enc"))
LAN_CHE: list = []          # kết quả lần che gần nhất (chỉ trong bộ nhớ, tắt công cụ là mất)


def cai_dat() -> dict:
    p = os.path.join(thu_muc_du_lieu(), "cai-dat.json")
    cd = {"thu_muc_ra": _thu_muc_ra_mac_dinh()}
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            cd.update(json.load(f))
    return cd


def luu_cai_dat(cd: dict):
    with open(os.path.join(thu_muc_du_lieu(), "cai-dat.json"), "w", encoding="utf-8") as f:
        json.dump(cd, f, ensure_ascii=False, indent=1)


@app.middleware("http")
async def chi_may_nay(request: Request, call_next):
    if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
        return Response("Chỉ mở được trên chính máy này", status_code=403)
    if request.url.path.startswith("/static") or request.url.path == "/vao":
        return await call_next(request)
    if request.cookies.get("ve") != VE:
        return HTMLResponse("<p style='font:16px sans-serif;margin:40px'>Hãy mở công cụ bằng biểu tượng "
                            "<b>CheTen</b> trên màn hình (không gõ địa chỉ trực tiếp).</p>", status_code=403)
    if request.method == "POST":                  # chặn trang lạ gửi biểu mẫu vào
        nguon = request.headers.get("origin") or request.headers.get("referer") or ""
        if nguon and not nguon.startswith(f"{request.url.scheme}://{request.url.netloc}"):
            return Response("Yêu cầu không hợp lệ", status_code=403)
    if not BANG.dang_mo and request.url.path not in ("/mo-khoa", "/tao-mat-khau"):
        return RedirectResponse("/mo-khoa" if BANG.da_co() else "/tao-mat-khau", status_code=303)
    return await call_next(request)


def trang(request, ten, **kw):
    return mau.TemplateResponse(request, ten, {"duong_dan": request.url.path, "phien_ban": PHIEN_BAN,
                                               "dang_mo": BANG.dang_mo, "so_hs": len(BANG.hs), **kw})


@app.get("/vao")
def vao(ve: str = ""):
    if ve != VE:
        return Response("Vé không đúng", status_code=403)
    r = RedirectResponse("/", status_code=303)
    r.set_cookie("ve", VE, httponly=True, samesite="strict")
    return r


# ---------- mật khẩu ----------
@app.get("/tao-mat-khau", response_class=HTMLResponse)
def tao_mk_trang(request: Request, loi: str = ""):
    if BANG.da_co():
        return RedirectResponse("/mo-khoa", status_code=303)
    return trang(request, "mat_khau.html", lan_dau=True, loi=loi)


@app.post("/tao-mat-khau")
def tao_mk(mat_khau: str = Form(...), nhap_lai: str = Form(...)):
    if BANG.da_co():
        return RedirectResponse("/mo-khoa", status_code=303)
    if mat_khau != nhap_lai:
        return RedirectResponse("/tao-mat-khau?loi=" + quote("Hai lần nhập không giống nhau"), status_code=303)
    try:
        BANG.tao_moi(mat_khau)
    except ValueError as e:
        return RedirectResponse("/tao-mat-khau?loi=" + quote(str(e)), status_code=303)
    return RedirectResponse("/hoc-sinh", status_code=303)


@app.get("/mo-khoa", response_class=HTMLResponse)
def mo_khoa_trang(request: Request, loi: str = ""):
    return trang(request, "mat_khau.html", lan_dau=False, loi=loi)


@app.post("/mo-khoa")
def mo_khoa(mat_khau: str = Form(...)):
    try:
        BANG.mo(mat_khau)
    except SaiMatKhau:
        time.sleep(1)
        return RedirectResponse("/mo-khoa?loi=" + quote("Sai mật khẩu"), status_code=303)
    return RedirectResponse("/", status_code=303)


@app.post("/khoa")
def khoa():
    BANG.khoa()
    LAN_CHE.clear()
    return RedirectResponse("/mo-khoa", status_code=303)


# ---------- che tệp ----------
@app.get("/", response_class=HTMLResponse)
def che_trang(request: Request):
    return trang(request, "che_tep.html", ket_qua=LAN_CHE, cd=cai_dat(), co_ocr=che_anh.co_ocr(),
                 nhan=",".join(NHAN), trung=len(BANG.trung_ten()))


@app.post("/che")
async def che(tep: list[UploadFile] = File(...)):
    cd = cai_dat()
    bo = BoTimTen(BANG.hs, BANG.bo_qua)
    tam = tempfile.mkdtemp(prefix="che-ten-")
    LAN_CHE.clear()
    try:
        for t in tep:
            ten = os.path.basename((t.filename or "tep").replace("\\", "/"))
            p = os.path.join(tam, secrets.token_hex(6) + os.path.splitext(ten)[1])
            with open(p, "wb") as f:
                shutil.copyfileobj(t.file, f)
            kq = che_mot_tep(bo, p, thu_muc_cho(), ten)
            os.remove(p)
            kq.da_dua = False
            if kq.ten_ra and kq.tot:               # sạch: đưa thẳng vào thư mục kho (Drive tự tải lên)
                _dua_len(kq, cd["thu_muc_ra"])
            LAN_CHE.append(kq)
    finally:
        shutil.rmtree(tam, ignore_errors=True)     # bản gốc tải tạm vào đây: xóa ngay
    return RedirectResponse("/#ket-qua", status_code=303)


def thu_muc_cho():
    """Tệp cần xem lại nằm ở đây (trên máy, NGOÀI thư mục Drive) cho tới khi cô bấm "Đưa lên kho"."""
    p = os.path.join(thu_muc_du_lieu(), "cho-xem-lai")
    os.makedirs(p, exist_ok=True)
    return p


def _dua_len(kq, thu_muc_ra):
    from .che_tep import ten_ra as dat_ten
    os.makedirs(thu_muc_ra, exist_ok=True)
    goc = os.path.join(thu_muc_cho(), kq.ten_ra)
    ten = kq.ten_ra
    if os.path.exists(os.path.join(thu_muc_ra, ten)):
        ten = dat_ten(BoTimTen([], []), ten, thu_muc_ra)
    shutil.move(goc, os.path.join(thu_muc_ra, ten))
    kq.ten_ra, kq.da_dua = ten, True


def _mo(p):
    if hasattr(os, "startfile") and os.path.exists(p):
        os.startfile(p)                            # chỉ có trên Windows: mở bằng Word/Excel/trình xem ảnh


@app.post("/che/{i}/dua-len")
def dua_len(i: int):
    if 0 <= i < len(LAN_CHE) and LAN_CHE[i].ten_ra and not LAN_CHE[i].da_dua:
        _dua_len(LAN_CHE[i], cai_dat()["thu_muc_ra"])
    return RedirectResponse("/#ket-qua", status_code=303)


@app.post("/che/{i}/xem")
def xem(i: int):
    if 0 <= i < len(LAN_CHE) and LAN_CHE[i].ten_ra:
        k = LAN_CHE[i]
        _mo(os.path.join(cai_dat()["thu_muc_ra"] if k.da_dua else thu_muc_cho(), k.ten_ra))
    return RedirectResponse("/#ket-qua", status_code=303)


@app.post("/che/{i}/bo")
def bo_tep(i: int):
    if 0 <= i < len(LAN_CHE) and LAN_CHE[i].ten_ra and not LAN_CHE[i].da_dua:
        p = os.path.join(thu_muc_cho(), LAN_CHE[i].ten_ra)
        if os.path.exists(p):
            os.remove(p)
        LAN_CHE[i].ten_ra, LAN_CHE[i].loi = "", "Đã bỏ, không đưa lên kho"
    return RedirectResponse("/#ket-qua", status_code=303)


@app.post("/bo-qua")
def them_bo_qua(ten: str = Form(...)):
    """Tên này không phải học sinh (vd tên giáo viên): lần sau không báo nữa."""
    if ten.strip() and ten.strip() not in BANG.bo_qua:
        BANG.bo_qua.append(ten.strip())
        BANG.luu()
    for k in LAN_CHE:
        k.bao_cao.nghi = [x for x in k.bao_cao.nghi if x != ten.strip()]
    return RedirectResponse("/#ket-qua", status_code=303)


@app.post("/mo-thu-muc")
def mo_thu_muc():
    _mo(cai_dat()["thu_muc_ra"])
    return RedirectResponse("/", status_code=303)


# ---------- học sinh & mã ----------
@app.get("/hoc-sinh", response_class=HTMLResponse)
def hoc_sinh(request: Request, q: str = "", bao: str = "", loi: str = "", trang_so: int = 1):
    ds = BANG.tra(q) if q else sorted(BANG.hs, key=lambda h: (h.get("lop", ""), h["ten"].split()[-1], h["ten"]))
    moi_trang = 30
    so_trang = max(1, (len(ds) + moi_trang - 1) // moi_trang)
    trang_so = min(max(1, trang_so), so_trang)
    return trang(request, "hoc_sinh.html", ds=ds[(trang_so - 1) * moi_trang: trang_so * moi_trang], tong=len(ds),
                 q=q, bao=bao, loi=loi, trang_so=trang_so, so_trang=so_trang, trung=BANG.trung_ten(),
                 lop=sorted({h.get("lop", "") for h in BANG.hs if h.get("lop")}))


@app.post("/hoc-sinh/nap")
async def nap(tep: UploadFile = File(...)):
    try:
        kq = BANG.nap_danh_sach(await tep.read(), tep.filename or "")
    except ValueError as e:
        return RedirectResponse("/hoc-sinh?loi=" + quote(str(e)), status_code=303)
    bao = f"Đã nạp: {kq['moi']} em mới được cấp mã, {kq['giu_ma']} em giữ mã cũ. Bảng hiện có {kq['tong']} em."
    if kq["bo_qua_dong"]:
        bao += f" Bỏ qua {kq['bo_qua_dong']} dòng không phải tên (dòng tổng, ghi chú…)."
    return RedirectResponse("/hoc-sinh?bao=" + quote(bao), status_code=303)


# ---------- cài đặt ----------
@app.get("/cai-dat", response_class=HTMLResponse)
def cai_dat_trang(request: Request, bao: str = "", loi: str = ""):
    return trang(request, "cai_dat.html", cd=cai_dat(), bo_qua="\n".join(BANG.bo_qua), bao=bao, loi=loi,
                 co_ocr=che_anh.co_ocr(), tesseract=che_anh.tim_tesseract() or "", du_lieu=thu_muc_du_lieu())


@app.post("/cai-dat")
def cai_dat_luu(thu_muc_ra: str = Form(...), bo_qua: str = Form("")):
    thu_muc_ra = thu_muc_ra.strip().strip('"')
    try:
        os.makedirs(thu_muc_ra, exist_ok=True)
    except OSError:
        return RedirectResponse("/cai-dat?loi=" + quote("Không tạo được thư mục " + thu_muc_ra), status_code=303)
    cd = cai_dat()
    cd["thu_muc_ra"] = thu_muc_ra
    luu_cai_dat(cd)
    BANG.bo_qua = [x.strip() for x in bo_qua.splitlines() if x.strip()]
    BANG.luu()
    return RedirectResponse("/cai-dat?bao=" + quote("Đã lưu"), status_code=303)


@app.post("/cai-dat/mat-khau")
def doi_mk(cu: str = Form(...), moi: str = Form(...), nhap_lai: str = Form(...)):
    thu = BangMa(BANG.duong_dan)
    try:
        thu.mo(cu)
    except SaiMatKhau:
        return RedirectResponse("/cai-dat?loi=" + quote("Mật khẩu cũ không đúng"), status_code=303)
    if moi != nhap_lai:
        return RedirectResponse("/cai-dat?loi=" + quote("Hai lần nhập mật khẩu mới không giống nhau"), status_code=303)
    try:
        BANG.doi_mat_khau(moi)
    except ValueError as e:
        return RedirectResponse("/cai-dat?loi=" + quote(str(e)), status_code=303)
    return RedirectResponse("/cai-dat?bao=" + quote("Đã đổi mật khẩu. Nhớ báo BGH và sao lưu lại tệp bảng mã."), status_code=303)


@app.get("/cai-dat/sao-luu")
def sao_luu():
    with open(BANG.duong_dan, "rb") as f:
        return Response(f.read(), media_type="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="bang-ma-{time.strftime("%Y-%m-%d")}.enc"'})


@app.get("/cai-dat/in-bang")
def in_bang():
    return Response(BANG.xuat_csv(), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="bang-ma-ban-ro-IN-XONG-XOA.csv"'})
