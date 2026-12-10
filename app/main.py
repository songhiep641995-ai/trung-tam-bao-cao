"""Website trung tâm điều khiển: 5 màn hình.

  /dang-nhap   1. Đăng nhập
  /giao-viec   2. Giao việc (tải thông tư/mẫu + lời dặn)
  /tien-do     3. Tiến độ (7 bước, trả lời câu hỏi của Hermes)
  /cho-duyet   4. Chờ duyệt (xem bản nháp, ô lệch, nguồn; duyệt hoặc trả lại)
  /kho         5. Báo cáo đã duyệt (tìm, tải bản đã duyệt, xem nhật ký)
  /tai-khoan   Quản trị: thêm tài khoản, đặt vai trò, khóa, đặt lại mật khẩu
  /doi-mat-khau  Mọi người tự đổi mật khẩu

Ai được vào trang nào: xem phan_quyen.py.

Chạy thử:  uvicorn app.main:app --reload
"""
import json
import os
import secrets
import time
from datetime import datetime, timezone, timedelta

from fastapi import FastAPI, Form, Request, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import db, kho_tep, mat_khau, phan_quyen, tho_lam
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
mau.env.globals["ten_vai_tro"] = phan_quyen.ten_vai_tro
mau.env.globals["VAI_TRO"] = phan_quyen.VAI_TRO

_lan_sai: dict[str, list[float]] = {}  # chống dò mật khẩu: tối đa 5 lần sai / 15 phút


@app.on_event("startup")
def _bat_dau():
    db.khoi_tao()
    if os.environ.get("TAT_THO_LAM") != "1":
        tho_lam.khoi_dong()


def nguoi_dung(request: Request):
    """Tài khoản đang đăng nhập, hoặc None. Tài khoản vừa bị khóa thì coi như đã đăng xuất."""
    tk_id = request.session.get("tk")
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
        return trang(request, "dang_nhap.html", loi="Sai tên đăng nhập hoặc mật khẩu.", toi=None)
    _lan_sai.pop(ip, None)
    request.session.clear()
    request.session["tk"] = tk["id"]
    return RedirectResponse("/", status_code=303)


@app.post("/dang-xuat")
def dang_xuat(request: Request):
    request.session.clear()
    return ve_dang_nhap()


@app.get("/", response_class=HTMLResponse)
def tong_quan(request: Request):
    """Trang chính. BGH, quản trị: các ô đếm, câu Hermes đang hỏi, việc gần đây. Giáo viên: trang chào."""
    toi = yeu_cau(request)
    if not phan_quyen.co_quyen(toi, "bao_cao"):
        return trang(request, "tong_quan_gv.html")
    tat_ca = db.danh_sach_viec()
    dem = {k: sum(1 for v in tat_ca if v["trang_thai"] in nhom) for k, nhom in {
        "can_hoi": ("can_hoi", "loi"), "dang_lam": ("cho_chay", "dang_chay", "tra_lai"),
        "cho_duyet": ("cho_duyet",), "da_duyet": ("da_duyet",)}.items()}
    gan_day = [(v, _buoc(v)[0]) for v in tat_ca[:6]]
    dang_hoi = [v for v in tat_ca if v["trang_thai"] == "can_hoi"][:3]
    thu = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    bay_gio = datetime.now(GIO_VN)
    return trang(request, "tong_quan.html", dem=dem, gan_day=gan_day, dang_hoi=dang_hoi,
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
    r = trang(request, "tai_khoan.html", ds=db.danh_sach_tai_khoan(), loi=loi, bao=bao,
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
