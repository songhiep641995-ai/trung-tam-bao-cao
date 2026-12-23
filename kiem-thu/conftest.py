"""Bộ kiểm thử tự động – dựng website thật trên máy (dữ liệu tạm, AI giả) rồi thử như người dùng.

Chạy:  pip install -r requirements.txt -r kiem-thu/yeu-cau.txt && python -m playwright install chromium
       pytest kiem-thu
Kết quả và ảnh chụp: kiem-thu/ket-qua/ (bao-cao.md + anh/).
Mỗi bài thử gắn mã tiêu chí trong bảng tự đánh giá (BM1, CL3, GD1...) bằng @pytest.mark.tieu_chi("...").
"""
import os
import socket
import subprocess
import sys
import tempfile
import time

import httpx
import pytest

GOC_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KET_QUA = os.path.join(GOC_REPO, "kiem-thu", "ket-qua")
MK = "mat-khau-thu-123"
TAI_KHOAN = {"giao_vien": "gv_thu", "bgh": "bgh_thu", "quan_tri": "qt_thu"}


def cong_trong():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def cho(url, giay=40):
    het = time.time() + giay
    while time.time() < het:
        try:
            httpx.get(url, timeout=2); return
        except httpx.HTTPError:
            time.sleep(0.3)
    raise RuntimeError(f"Không khởi động được {url}")


def dung_web(chi_https="0", them_env=None):
    """Khởi động một website riêng với thư mục dữ liệu tạm. Trả (địa chỉ, tiến trình, thư mục)."""
    thu_muc = tempfile.mkdtemp(prefix="kiem-thu-")
    cong = cong_trong()
    env = dict(os.environ,
               THU_MUC_DU_LIEU=thu_muc, CHI_HTTPS=chi_https, KHOA_PHIEN="khoa-phien-kiem-thu",
               KHO_AI_GOOGLE_URL=f"http://127.0.0.1:{GEMMA_CONG}/v1beta", GOOGLE_API_KEY="gia",
               KHO_API_KHOA="khoa-thu", PYTHONPATH=GOC_REPO,
               TAT_WEB_TRUONG="1",   # không tự vào website trường thật khi kiểm thử
               OCR_BO_CHU="rut-gon")  # không tải bộ chữ 12 MB mỗi lần dựng web thử
    env.update({k: v.replace("__thu_muc__", thu_muc) for k, v in (them_env or {}).items()})
    # Tạo sẵn 3 tài khoản thử (giáo viên, BGH, quản trị) thẳng vào CSDL
    ma = ("from app import db, mat_khau\n"
          "db.khoi_tao()\n"
          + "".join(f"db.tao_tai_khoan('{ten}', 'Người thử {vt}', mat_khau.bam('{MK}'), '{vt}')\n"
                    for vt, ten in TAI_KHOAN.items())
          # tài khoản quản trị "hiep" mà các kịch bản cũ trong thu-nghiem/ cần
          + "db.tao_tai_khoan('hiep', 'Thầy Hiệp', mat_khau.bam('thu-nghiem-123'), 'quan_tri')\n")
    subprocess.run([sys.executable, "-c", ma], env=env, cwd=GOC_REPO, check=True)
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(cong)],
                         env=env, cwd=GOC_REPO, stdout=subprocess.DEVNULL, stderr=open(os.path.join(thu_muc, "web.log"), "w"))
    goc = f"http://127.0.0.1:{cong}"
    cho(goc + "/dang-nhap")
    return goc, p, thu_muc


GEMMA_CONG = cong_trong()


@pytest.fixture(scope="session", autouse=True)
def gemma_gia():
    p = subprocess.Popen([sys.executable, os.path.join(GOC_REPO, "thu-nghiem", "gemma_gia.py"), str(GEMMA_CONG)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    yield
    p.terminate()


@pytest.fixture(scope="session")
def web(gemma_gia):
    goc, p, thu_muc = dung_web()
    yield {"goc": goc, "thu_muc": thu_muc}
    p.terminate(); p.wait(10)


def dang_nhap(goc, vai_tro):
    c = httpx.Client(base_url=goc, follow_redirects=True, timeout=60)
    r = c.post("/dang-nhap", data={"ten": TAI_KHOAN[vai_tro], "mk": MK})
    assert "Sai tên" not in r.text, f"Không đăng nhập được {vai_tro}"
    return c


@pytest.fixture(scope="session")
def gv(web):
    return dang_nhap(web["goc"], "giao_vien")


@pytest.fixture(scope="session")
def bgh(web):
    return dang_nhap(web["goc"], "bgh")


@pytest.fixture(scope="session")
def qt(web):
    return dang_nhap(web["goc"], "quan_tri")


@pytest.fixture
def khach(web):
    return httpx.Client(base_url=web["goc"], follow_redirects=False, timeout=30)


# ---------- Báo cáo bằng chứng ----------
def pytest_configure(config):
    config.addinivalue_line("markers", "tieu_chi(ma): mã tiêu chí trong bảng tự đánh giá")
    os.makedirs(os.path.join(KET_QUA, "anh"), exist_ok=True)
    config._ket_qua = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    kq = yield
    r = kq.get_result()
    if r.when == "call" or (r.when == "setup" and r.outcome != "passed"):
        m = item.get_closest_marker("tieu_chi")
        ten = (item.function.__doc__ or item.name).strip().splitlines()[0]
        if hasattr(item, "callspec"):
            ten += f" [{item.callspec.id}]"
        if hasattr(r, "wasxfail"):
            tt = "LỖI ĐÃ BIẾT"
        else:
            tt = {"passed": "ĐẠT", "failed": "TRƯỢT", "skipped": "BỎ QUA"}[r.outcome]
        ghi = ""
        if r.outcome == "failed" and not hasattr(r, "wasxfail"):
            ghi = str(call.excinfo.value).splitlines()[0][:200] if call.excinfo else ""
        elif hasattr(r, "wasxfail"):
            ghi = r.wasxfail
        ghi = getattr(item, "ghi_chu", "") or ghi
        item.config._ket_qua.append((m.args[0] if m else "-", ten, tt, ghi))


def pytest_sessionfinish(session):
    ds = sorted(session.config._ket_qua)
    dem = {}
    for _, _, tt, _ in ds:
        dem[tt] = dem.get(tt, 0) + 1
    dong = ["# Báo cáo kiểm thử tự động", "",
            f"Thời điểm: {time.strftime('%H:%M %d/%m/%Y')}. " + ", ".join(f"{k}: {v}" for k, v in dem.items()), "",
            "LỖI ĐÃ BIẾT = máy đã tìm ra điểm yếu thật, chưa sửa; bài thử sẽ tự báo khi đã sửa xong.", "",
            "| Mã | Bài thử | Kết quả | Ghi chú |", "| --- | --- | --- | --- |"]
    dong += [f"| {a} | {b} | {c} | {d.replace('|', '/')} |" for a, b, c, d in ds]
    anh = sorted(os.listdir(os.path.join(KET_QUA, "anh")))
    if anh:
        dong += ["", "Ảnh chụp bằng chứng (thư mục anh/): " + ", ".join(anh)]
    noi_dung = "\n".join(dong) + "\n"
    with open(os.path.join(KET_QUA, "bao-cao.md"), "w", encoding="utf-8") as f:
        f.write(noi_dung)
    tom = os.environ.get("GITHUB_STEP_SUMMARY")
    if tom:
        with open(tom, "a", encoding="utf-8") as f:
            f.write(noi_dung)
