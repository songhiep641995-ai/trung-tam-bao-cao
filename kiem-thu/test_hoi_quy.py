"""Chạy lại toàn bộ kịch bản cũ trong thu-nghiem/ (GĐ1–9) mỗi lần đổi code.

Mục đích: sửa chỗ này không được làm hỏng chỗ khác (kiểm thử hồi quy).
Mỗi kịch bản chạy trên một website riêng, dữ liệu trống, AI và Hermes giả.
"""
import os
import shutil
import subprocess
import sys
import time

import pytest

from conftest import GOC_REPO, cho, cong_trong, dung_web

TN = os.path.join(GOC_REPO, "thu-nghiem")


def chay(item, kich_ban, *doi_so, env_web=None, truoc=None):
    """Dựng website, chạy kịch bản, đếm ĐẠT/TRƯỢT."""
    phu = []
    gemma = cong_trong()
    phu.append(subprocess.Popen([sys.executable, os.path.join(TN, "gemma_gia.py"), str(gemma)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    env = {"KHO_AI_GOOGLE_URL": f"http://127.0.0.1:{gemma}/v1beta", **(env_web or {})}
    if truoc:
        phu += truoc(env)
    goc, web, thu_muc = dung_web(them_env=env)
    try:
        args = [a.format(goc=goc, gemma=f"http://127.0.0.1:{gemma}", thu_muc=thu_muc) for a in doi_so]
        r = subprocess.run([sys.executable, os.path.join(TN, kich_ban), goc, "thu-nghiem-123", *args],
                           capture_output=True, text=True, timeout=900, cwd=GOC_REPO,
                           env=dict(os.environ, PYTHONPATH=GOC_REPO))
        dong = r.stdout.splitlines()
        dat = sum(d.startswith("ĐẠT") for d in dong)
        truot = [d[6:].strip() for d in dong if d.startswith("TRƯỢT")]
        item.ghi_chu = f"{dat} bước đạt" + (f"; trượt: {'; '.join(truot)[:300]}" if truot else "")
        assert r.returncode == 0 and not truot and dat > 0, item.ghi_chu + (r.stderr[-300:] if not dat else "")
    finally:
        for p in [web, *phu]:
            p.terminate()


def hermes_gia(env):
    cong = cong_trong()
    env.update(HERMES_URL=f"http://127.0.0.1:{cong}", TAT_THO_LAM="0")
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "--app-dir", TN, "hermes_gia:app", "--port", str(cong)],
                         env=dict(os.environ, HERMES_API_KEY="thu"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cho(f"http://127.0.0.1:{cong}/", 30)
    return [p]


MAU = os.path.join("/tmp", f"mau-kiem-thu-{os.getpid()}")


def ho_so_mau(env):
    if not os.path.isdir(MAU):
        subprocess.run([sys.executable, os.path.join(TN, "tao_ho_so_mau.py"), MAU], check=True, cwd=GOC_REPO,
                       capture_output=True)
    env["KHO_LINK_NOI_BO"] = "1"
    p = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "-d", MAU],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    return [p]


tc = pytest.mark.tieu_chi


@tc("CL1")
def test_gd0_nam_man_hinh(request):
    """Kịch bản cũ: đủ 5 màn hình giao việc → tiến độ → chờ duyệt → kho (Hermes giả)"""
    chay(request.node, "chay_thu.py", truoc=hermes_gia)


@tc("BM1")
def test_gd1_tai_khoan_phan_quyen(request):
    """Kịch bản cũ GĐ1: tài khoản và phân quyền"""
    chay(request.node, "chay_thu_gd1.py")


@tc("CL1")
def test_gd2_nop_ho_so(request):
    """Kịch bản cũ GĐ2: nộp hồ sơ, tự đặt tên"""
    chay(request.node, "chay_thu_gd2.py", MAU, truoc=ho_so_mau)


@tc("CL1")
def test_gd3_quan_ly_kho(request):
    """Kịch bản cũ GĐ3: BGH quản lý kho, nhật ký"""
    chay(request.node, "chay_thu_gd3.py", MAU, truoc=ho_so_mau)


@tc("CL1")
def test_gd4_hoi_kho(request):
    """Kịch bản cũ GĐ4: hỏi kho bằng lời"""
    chay(request.node, "chay_thu_gd4.py")


@tc("CL1")
def test_gd5_ai_xac_nhan(request):
    """Kịch bản cũ GĐ5: AI xác nhận kết quả hỏi kho"""
    chay(request.node, "chay_thu_gd5.py", "{gemma}", env_web={"KHO_MO_HINH_PHU": "gemini-3.5-flash-lite"})


@tc("BM7")
@pytest.mark.skipif(not shutil.which("tesseract"), reason="Máy này chưa cài Tesseract (GitHub có cài)")
def test_gd6_9_ocr_che_ten_so_lieu_drive(request):
    """Kịch bản cũ GĐ6–9: đọc ảnh scan, che tên HS trước khi gửi AI, lấy số liệu, Drive"""
    chay(request.node, "chay_thu_gd6_9.py", "{gemma}", "{thu_muc}",
         env_web={"DRIVE_THU_MUC_ID": "goc", "DRIVE_API_URL": "http://127.0.0.1:8767/drive/v3",
                  "DRIVE_TAI_KHOAN_DV": "__thu_muc__/drive.json"})
