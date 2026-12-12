"""Mở công cụ "Che tên tại trường": chạy máy chủ nhỏ trên 127.0.0.1 rồi mở trình duyệt.

Bản đóng gói cho Windows (CheTen.exe) chạy đúng tệp này. Chạy từ mã nguồn:
    pip install -r requirements.txt
    python chay.py
"""
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser


def cong_trong(bat_dau=8765):
    for c in range(bat_dau, bat_dau + 50):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", c))
                return c
            except OSError:
                continue
    raise SystemExit("Không tìm được cổng trống")


def main():
    os.environ.setdefault("CHE_TEN_VE", secrets.token_urlsafe(24))
    import uvicorn
    from che_ten_truong.giao_dien import app, VE
    cong = cong_trong()
    dia_chi = f"http://127.0.0.1:{cong}/vao?ve={VE}"
    print("Công cụ Che tên tại trường đang chạy.")
    print("Nếu trình duyệt không tự mở, dán địa chỉ này vào trình duyệt:\n  " + dia_chi)
    print("Đóng cửa sổ này để tắt công cụ.")
    if "--khong-mo" not in sys.argv:
        threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(dia_chi)), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=cong, log_level="warning")


if __name__ == "__main__":
    main()
