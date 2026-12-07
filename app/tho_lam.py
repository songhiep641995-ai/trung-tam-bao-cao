"""Thợ làm nền: một luồng chạy ngầm, lần lượt đưa từng việc cho Hermes.

Chỉ một việc chạy một lúc, để VPS nhỏ (KVM 2) và hạn mức miễn phí của Google không bị quá tải.
"""
import json
import threading
import time
import traceback

from . import db, hermes, kho_tep


def xu_ly(viec_id: int):
    viec = db.lay_viec(viec_id)
    hoi_thoai = json.loads(viec["hoi_thoai"])
    if not hoi_thoai:
        hoi_thoai = hermes.tin_nhan_dau(viec, kho_tep.thu_muc_hermes(viec_id))
    # Lưu lại bản nháp cũ trước khi Hermes làm lại
    kho_tep.cat_ban_cu(viec_id)
    db.cap_nhat_viec(viec_id, trang_thai="dang_chay", cau_hoi=None, buoc_hien_tai="1|Đọc|Hermes bắt đầu nhận việc")
    db.ghi_nhat_ky(viec_id, "Hệ thống", "Đã gửi việc cho Hermes")

    tra_loi = hermes.gui(hoi_thoai)
    hoi_thoai.append({"role": "assistant", "content": tra_loi})
    kl = hermes.doc_ket_luan(tra_loi)
    td = kho_tep.tien_do(viec_id)  # giữ lại bước cuối Hermes đã báo
    if td:
        db.cap_nhat_viec(viec_id, buoc_hien_tai="|".join(map(str, td)))

    if kl["trang_thai"] == "cho_duyet" and kho_tep.co_ban_nhap(viec_id):
        db.cap_nhat_viec(viec_id, trang_thai="cho_duyet", hoi_thoai=json.dumps(hoi_thoai, ensure_ascii=False),
                         buoc_hien_tai="6|Chờ duyệt|Bản nháp đã sẵn sàng")
        db.ghi_nhat_ky(viec_id, "Hermes", "Nộp bản nháp. " + kl.get("tom_tat", ""))
    else:
        cau_hoi = kl.get("cau_hoi") or "Hermes chưa tạo được bản nháp. Anh/chị xem lại tệp đầu vào."
        db.cap_nhat_viec(viec_id, trang_thai="can_hoi", cau_hoi=cau_hoi,
                         hoi_thoai=json.dumps(hoi_thoai, ensure_ascii=False))
        db.ghi_nhat_ky(viec_id, "Hermes", "Hỏi: " + cau_hoi)


def vong_lap():
    while True:
        hang = db.lay_viec_can_chay()
        if not hang:
            time.sleep(3)
            continue
        try:
            xu_ly(hang["id"])
        except Exception as e:  # ghi lỗi, không để luồng chết
            traceback.print_exc()
            db.cap_nhat_viec(hang["id"], trang_thai="loi", cau_hoi=str(e)[:500])
            db.ghi_nhat_ky(hang["id"], "Hệ thống", f"Lỗi: {e}")


def khoi_dong():
    # Việc đang chạy dở lúc tắt máy: cho chạy lại
    for v in db.danh_sach_viec(["dang_chay"]):
        db.cap_nhat_viec(v["id"], trang_thai="cho_chay")
    threading.Thread(target=vong_lap, daemon=True, name="tho-lam").start()
