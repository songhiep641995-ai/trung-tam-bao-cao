"""Trang chính của BGH, quản trị: gom mọi việc đang chờ người quyết về một danh sách (29/12).

Chương trình đếm từ các bảng đã có, không gọi AI. Mỗi việc: ten, phu (đang chờ gì), nut, link.
"""
from . import bao_cao_mau as bcm, csdl, dien_mau, doc_hieu, soat, tu_danh_gia as tdg


def danh_sach(quan_tri: bool = False) -> list[dict]:
    ra = []

    def them(ten, phu, nut, link):
        ra.append({"ten": ten, "phu": phu, "nut": nut, "link": link})

    with csdl.ket_noi() as c:
        nhap = [dict(r) for r in c.execute("SELECT id, mau_id FROM bao_cao_ky WHERE trang_thai='nhap' ORDER BY tao_luc DESC LIMIT 20")]
        cho_ghep = c.execute("SELECT COUNT(*) FROM ghep_anh g JOIN tin_web t ON t.id=g.tin_id "
                             "WHERE g.trang_thai='cho' AND g.nguoi IS NOT 'Tin cũ'").fetchone()[0]
        loi = c.execute("SELECT id, ten_hien_thi, ten_goc, loi FROM ho_so WHERE trang_thai='loi' ORDER BY nap_luc DESC").fetchall()
    cac_mau = {m["id"]: m for m in bcm.danh_sach()}
    for b in nhap:
        if b["mau_id"] not in cac_mau:
            continue
        kt = dien_mau.kiem_tra(dien_mau.cac_o(b["id"]))
        trong = len(kt["trong"]) + kt["nx"] - kt["nx_co"]
        them(cac_mau[b["mau_id"]]["ten"], f"còn {trong} chỗ trống" if trong else "bản nháp đã điền đủ, chờ xem và lưu",
             "Điền" if trong else "Xem", f"/bao-cao-ky/{b['id']}")
    for m in cac_mau.values():
        if m["trang_thai"] == "cho_duyet":
            them(m["ten"], "AI đã đọc xong mẫu" + (f", {m['can_xem']} chỗ chưa chắc" if m["can_xem"] else ", chờ duyệt để điền"),
                 "Xem", f"/mau-bao-cao/{m['id']}")
        elif m["trang_thai"] == "loi":
            them(m["ten"], "AI đọc mẫu bị lỗi", "Xem", f"/mau-bao-cao/{m['id']}")
    for t in tdg.danh_sach():
        for l in t["lam"]:
            if l["trang_thai"] == "da_viet" and not l.get("ho_so_id"):
                trong = len(tdg.can_dien(tdg.ket_qua(l["id"])))
                them(f"Tiêu chí {t['ma']}. {t['ten']}", f"{t['van_ban']}, năm học {l['nam_hoc']}: "
                     + (f"còn {trong} chỗ trống" if trong else "đã viết xong, chờ xem và lưu"),
                     "Điền" if trong else "Xem", f"/tu-danh-gia/{l['id']}")
    for b in soat.danh_sach():
        if b["lan"] and b["trang_thai"] != "ban" and b["dem"].get("sua"):
            them(f"Hồ sơ {b['ten']}", f"{b['dem']['sua']} chỗ phải sửa trước khi nộp", "Xem", f"/soat-truoc-khi-nop/{b['id']}")
    if cho_ghep:
        them("Ảnh hoạt động", f"{cho_ghep} tin chưa chắc thuộc kế hoạch nào", "Chọn", "/so-su-kien/xac-nhan")
    dh = doc_hieu.tong_quan()
    if dh["mau_thuan"]:
        them("Con số lệch nhau", f"{dh['mau_thuan']} con số mà các hồ sơ ghi khác nhau", "Chọn", "/so-su-kien?tab=con-so&trang_thai=can_xem")
    if quan_tri and dh["cho"] and not dh["bat"]:
        them("Hồ sơ mới", f"{dh['cho']} hồ sơ AI chưa đọc con số", "Xem giá", "/so-su-kien?tab=con-so")
    if len(loi) == 1:
        them(loi[0]["ten_hien_thi"] or loi[0]["ten_goc"], "tệp không đọc được", "Xem", f"/ho-so/{loi[0]['id']}")
    elif loi:
        them("Tệp không đọc được", f"{len(loi)} hồ sơ bị lỗi khi nạp", "Xem", "/ho-so?tab=toan-kho&trang_thai=loi")
    return ra
