"""Thợ nạp: chạy ngầm, lần lượt nạp từng hồ sơ trong hàng chờ (một hồ sơ một lúc, để VPS nhỏ không quá tải).

Giai đoạn này thợ nạp chạy chung trong website (một luồng phụ). Khi có OCR (GĐ6) sẽ tách ra container riêng:
    python -m app.tho_nap
"""
import threading
import time
import traceback

from .kho import csdl, nap, ocr


def vong_lap():
    while True:
        try:
            hang = csdl.lay_viec_cho_nap() or (ocr.co_ocr() and csdl.lay_viec_cho_ocr())
            if not hang:
                time.sleep(2)
                continue
            nap.nap_mot(hang["id"])
        except Exception:
            traceback.print_exc()
            time.sleep(5)


def khoi_dong():
    csdl.khoi_tao()
    ocr.khoi_dong_bo_chu()          # tải bộ chữ Tesseract tốt nhất một lần (chạy nền)
    csdl.dat_lai_dang_nap()
    threading.Thread(target=vong_lap, daemon=True, name="tho-nap").start()


if __name__ == "__main__":
    csdl.khoi_tao()
    csdl.dat_lai_dang_nap()
    vong_lap()
