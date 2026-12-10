"""GĐ1 – kiểm tra tài khoản và phân quyền. In ĐẠT/TRƯỢT từng bước.

  python thu-nghiem/chay_thu_gd1.py [địa chỉ website] [mật khẩu quản trị]

Cần sẵn một tài khoản quản trị tên "hiep" (tạo bằng python -m app.tao_tai_khoan).
Kịch bản tự tạo thêm tài khoản giáo viên và BGH có tên bắt đầu bằng "thu-".
"""
import sys
import time

import httpx

GOC = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
MK_QT = sys.argv[2] if len(sys.argv) > 2 else "thu-nghiem-123"
DUOI = str(int(time.time()))[-5:]
GV, BGH, MK = f"thu-gv{DUOI}", f"thu-bgh{DUOI}", "mat-khau-thu-1"
loi = 0


def kt(dk, ten):
    global loi
    print(("ĐẠT   " if dk else "TRƯỢT ") + ten)
    loi += 0 if dk else 1


def phien(ten, mk):
    c = httpx.Client(base_url=GOC, follow_redirects=True, timeout=30)
    c.post("/dang-nhap", data={"ten": ten, "mk": mk})
    return c


qt = phien("hiep", MK_QT)
r = qt.get("/tai-khoan"); kt(r.status_code == 200 and "Thêm tài khoản" in r.text, "Quản trị mở được trang Tài khoản")
r = qt.post("/tai-khoan", data={"ten": GV, "ho_ten": "Cô Linh Thử", "vai_tro": "giao_vien", "to_chuyen_mon": "Tổ 3",
                                "mk": MK, "mk2": MK})
kt("Đã thêm tài khoản" in r.text, "Thêm tài khoản giáo viên")
r = qt.post("/tai-khoan", data={"ten": BGH, "ho_ten": "Thầy BGH Thử", "vai_tro": "bgh", "mk": MK, "mk2": MK})
kt("Đã thêm tài khoản" in r.text, "Thêm tài khoản BGH")
r = qt.post("/tai-khoan", data={"ten": GV, "ho_ten": "Trùng", "vai_tro": "giao_vien", "mk": MK, "mk2": MK})
kt(r.status_code == 400 and "đã có" in r.text, "Không cho trùng tên đăng nhập")
r = qt.post("/tai-khoan", data={"ten": "ngan", "ho_ten": "X", "vai_tro": "giao_vien", "mk": "123", "mk2": "123"})
kt(r.status_code == 400 and "ít nhất 10" in r.text, "Mật khẩu ngắn bị từ chối")
r = qt.post("/tai-khoan", data={"ten": "Cô Linh", "ho_ten": "X", "vai_tro": "giao_vien", "mk": MK, "mk2": MK})
kt(r.status_code == 400, "Tên đăng nhập có dấu, có khoảng trắng bị từ chối")

gv = phien(GV, MK)
r = gv.get("/"); kt("Cô Linh Thử" in r.text and "Giáo viên" in r.text and "Tổ 3" in r.text, "Giáo viên đăng nhập, thấy trang chào")
kt("Giao việc" not in r.text and "Tài khoản</a>" not in r.text, "Menu giáo viên không có Giao việc, Tài khoản")
for duong in ["/giao-viec", "/tien-do", "/cho-duyet", "/kho", "/tai-khoan", "/tai/1/duyet", "/tien-do/1/trang-thai"]:
    r = gv.get(duong)
    kt(r.status_code == 403, f"Giáo viên bị chặn ở {duong}")
r = gv.post("/tai-khoan", data={"ten": "hack", "ho_ten": "X", "vai_tro": "quan_tri", "mk": MK, "mk2": MK})
kt(r.status_code == 403, "Giáo viên không tự tạo được tài khoản quản trị (gửi thẳng form)")

bgh = phien(BGH, MK)
r = bgh.get("/"); kt("Quản lý kho" in r.text and "Tài khoản</a>" not in r.text, "BGH thấy Quản lý kho, không thấy Tài khoản")
kt(bgh.get("/giao-viec").status_code == 200 and bgh.get("/kho").status_code == 200, "BGH vào được Giao việc, Báo cáo đã duyệt")
kt(bgh.get("/tai-khoan").status_code == 403, "BGH bị chặn ở Tài khoản")

r = bgh.post("/doi-mat-khau", data={"mk_cu": "sai-mat-khau-1", "mk": "mat-khau-moi-2", "mk2": "mat-khau-moi-2"})
kt(r.status_code == 400 and "không đúng" in r.text, "Đổi mật khẩu: sai mật khẩu cũ bị từ chối")
r = bgh.post("/doi-mat-khau", data={"mk_cu": MK, "mk": "mat-khau-moi-2", "mk2": "mat-khau-moi-2"})
kt("Đã đổi mật khẩu" in r.text, "Đổi mật khẩu thành công")
kt("Quản lý kho" in phien(BGH, "mat-khau-moi-2").get("/").text, "Đăng nhập bằng mật khẩu mới")

ds = qt.get("/tai-khoan").text
import re
def id_cua(ten):
    return int(re.search(rf'data-tk="(\d+)"[^>]*>\s*<td><b>{re.escape(ten)}</b>', ds).group(1))
gv_id = id_cua(GV)
r = qt.post(f"/tai-khoan/{gv_id}", data={"hanh_dong": "sua", "ho_ten": "Cô Linh Thử", "vai_tro": "bgh", "to_chuyen_mon": "Tổ 3"})
kt("Đã lưu" in r.text, "Quản trị đổi vai trò giáo viên → BGH")
kt(gv.get("/giao-viec").status_code == 200, "Đổi vai trò có hiệu lực ngay, không cần đăng nhập lại")
qt.post(f"/tai-khoan/{gv_id}", data={"hanh_dong": "sua", "ho_ten": "Cô Linh Thử", "vai_tro": "giao_vien", "to_chuyen_mon": "Tổ 3"})
r = qt.post(f"/tai-khoan/{gv_id}", data={"hanh_dong": "khoa"}); kt("Đã khóa" in r.text, "Khóa tài khoản")
kt("Đăng nhập" in gv.get("/").text and "Cô Linh Thử" not in gv.get("/").text, "Bị khóa: phiên đang mở bị đẩy ra ngay")
kt("Sai tên đăng nhập" in phien(GV, MK).get("/dang-nhap").text or "Cô Linh" not in phien(GV, MK).get("/").text,
   "Bị khóa: không đăng nhập lại được")
qt.post(f"/tai-khoan/{gv_id}", data={"hanh_dong": "mo_khoa"})
r = qt.post(f"/tai-khoan/{gv_id}", data={"hanh_dong": "dat_mat_khau", "mk": "mat-khau-cap-lai", "mk2": "mat-khau-cap-lai"})
kt("Đã đặt lại mật khẩu" in r.text, "Mở khóa và đặt lại mật khẩu")
kt("Cô Linh Thử" in phien(GV, "mat-khau-cap-lai").get("/").text, "Giáo viên đăng nhập bằng mật khẩu được cấp lại")

qt_id = id_cua("hiep")
r = qt.post(f"/tai-khoan/{qt_id}", data={"hanh_dong": "khoa"})
kt(r.status_code == 400, "Quản trị không tự khóa mình được")

print(f"\n{'TẤT CẢ ĐẠT' if not loi else f'{loi} bước TRƯỢT'}")
sys.exit(1 if loi else 0)
