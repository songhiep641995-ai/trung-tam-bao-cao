"""GĐ3 – kiểm tra BGH quản lý kho. In ĐẠT/TRƯỢT từng bước.

  python thu-nghiem/tao_ho_so_mau.py /tmp/mau
  python thu-nghiem/chay_thu_gd3.py [địa chỉ website] [mật khẩu quản trị] [thư mục mẫu]
"""
import os
import re
import sys
import time

import httpx

GOC = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
MK_QT = sys.argv[2] if len(sys.argv) > 2 else "thu-nghiem-123"
MAU = sys.argv[3] if len(sys.argv) > 3 else "/tmp/mau"
DUOI = str(int(time.time()))[-5:]
MK = "mat-khau-thu-1"
loi = 0


def kt(dk, ten):
    global loi
    print(("ĐẠT   " if dk else "TRƯỢT ") + ten)
    loi += 0 if dk else 1


def phien(ten, mk):
    c = httpx.Client(base_url=GOC, follow_redirects=True, timeout=60)
    c.post("/dang-nhap", data={"ten": ten, "mk": mk})
    return c


qt = phien("hiep", MK_QT)
GV1, GV2, GV3, BGH = f"g3a{DUOI}", f"g3b{DUOI}", f"g3c{DUOI}", f"g3bgh{DUOI}"
for ten, ho_ten, vt, to in [(GV1, f"Cô A {DUOI}", "giao_vien", f"Tổ 1-{DUOI}"), (GV2, f"Cô B {DUOI}", "giao_vien", f"Tổ 2-{DUOI}"),
                            (GV3, f"Thầy C {DUOI}", "giao_vien", f"Tổ 2-{DUOI}"), (BGH, f"Hiệu phó {DUOI}", "bgh", "")]:
    qt.post("/tai-khoan", data={"ten": ten, "ho_ten": ho_ten, "vai_tro": vt, "to_chuyen_mon": to, "mk": MK, "mk2": MK})
a, b, c3, bgh = phien(GV1, MK), phien(GV2, MK), phien(GV3, MK), phien(BGH, MK)

# Mỗi giáo viên nộp tệp riêng (thêm một dòng để khác dấu vân tay với lần chạy trước)
def tep_moi(ten, them):
    du_lieu = open(os.path.join(MAU, ten), "rb").read()
    if ten.endswith(".txt"):
        return (ten, du_lieu + them.encode())
    return (ten, du_lieu)

import io
from docx import Document
def van_ban(so, loai, trich_yeu, nam_hoc):
    d = Document(); d.add_paragraph(f"Số: {so}"); d.add_paragraph(f"Đống Đa, ngày 10 tháng 12 năm {nam_hoc[:4]}")
    d.add_paragraph(loai); d.add_paragraph(f"{trich_yeu} năm học {nam_hoc}"); d.add_paragraph(f"Mã chạy thử {DUOI}")
    f = io.BytesIO(); d.save(f); return f.getvalue()

a.post("/nop-ho-so", data={"pham_vi": "rieng"}, files=[("tep", ("kh1.docx", van_ban(f"7{DUOI[-2:]}/KH-ĐĐ", "KẾ HOẠCH", f"Dạy học tổ 1 thử {DUOI}", "2026-2027")))])
a.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("bc1.docx", van_ban(f"8{DUOI[-2:]}/BC-ĐĐ", "BÁO CÁO", f"Sơ kết thư viện thử {DUOI}", "2025-2026")))])
b.post("/nop-ho-so", data={"pham_vi": "rieng"}, files=[("tep", ("kh2.docx", van_ban(f"9{DUOI[-2:]}/KH-ĐĐ", "KẾ HOẠCH", f"Chuyên đề tổ 2 thử {DUOI}", "2026-2027")))])
time.sleep(4)

r = a.get("/quan-ly-kho"); kt(r.status_code == 403, "Giáo viên bị chặn ở Quản lý kho")
kt(a.get("/ai-chua-nop").status_code == 403 and a.get("/nhat-ky").status_code == 403, "Giáo viên bị chặn ở Ai chưa nộp, Nhật ký")
r = bgh.get("/"); kt("Quản lý kho" in r.text and "Tổng số hồ sơ" in r.text, "BGH thấy menu Quản lý kho và ô đếm kho trên Tổng quan")

r = bgh.get("/quan-ly-kho", params={"tim": f"thu {DUOI}"})
kt(r.status_code == 200 and r.text.count(f"thử {DUOI}") >= 3, "BGH thấy cả hồ sơ RIÊNG của mọi giáo viên")
r = bgh.get("/quan-ly-kho", params={"tim": f"so ket thu vien thu {DUOI}"})
kt(f"sơ kết thư viện thử {DUOI}" in r.text and f"dạy học tổ 1" not in r.text, "Tìm không dấu: 'so ket thu vien' ra đúng hồ sơ")
r = bgh.get("/quan-ly-kho", params={"tim": f"{DUOI}", "to": f"Tổ 2-{DUOI}"})
kt(f"chuyên đề tổ 2 thử {DUOI}" in r.text and "dạy học tổ 1" not in r.text, "Lọc theo tổ")
r = bgh.get("/quan-ly-kho", params={"tim": f"{DUOI}", "nam_hoc": "2025-2026"})
kt(f"sơ kết thư viện thử {DUOI}" in r.text and "dạy học tổ 1" not in r.text, "Lọc theo năm học")
r = bgh.get("/quan-ly-kho", params={"tim": f"{DUOI}", "loai": "KH"})
kt("dạy học tổ 1" in r.text and "sơ kết thư viện thử" not in r.text, "Lọc theo loại văn bản")

ids = {m.group(2): int(m.group(1)) for m in re.finditer(r'href="/ho-so/(\d+)" title="[^"]*?(dạy học tổ 1|sơ kết thư viện|chuyên đề tổ 2)',
                                                        bgh.get("/quan-ly-kho", params={"tim": f"thu {DUOI}"}).text)}
kt(len(ids) == 3, "Lấy được số của 3 hồ sơ thử")
bc = ids["sơ kết thư viện"]
kt(b.get(f"/ho-so/{bc}").status_code == 200, "Hồ sơ Chung: giáo viên khác xem được")
r = bgh.post("/quan-ly-kho/hang-loat", data={"ids": [bc], "hanh_dong": "an", "quay_lai": "/quan-ly-kho"})
kt("Ẩn: 1 hồ sơ" in r.text, "BGH ẩn hồ sơ")
kt(b.get(f"/ho-so/{bc}").status_code == 403, "Hồ sơ đã ẩn: giáo viên khác không xem được")
kt(a.get(f"/ho-so/{bc}").status_code == 200 and "Đang ẩn" in a.get(f"/ho-so/{bc}").text, "Người nộp vẫn xem được hồ sơ của mình (thấy nhãn Đang ẩn)")
bgh.post("/quan-ly-kho/hang-loat", data={"ids": [bc], "hanh_dong": "hien"})
kt(b.get(f"/ho-so/{bc}").status_code == 200, "Hiện lại: giáo viên khác xem được")

kh1, kh2 = ids["dạy học tổ 1"], ids["chuyên đề tổ 2"]
r = bgh.post("/quan-ly-kho/hang-loat", data={"ids": [kh1, kh2], "hanh_dong": "chung", "quay_lai": f"/quan-ly-kho?tim={DUOI}"})
kt("Chuyển sang Chung: 2 hồ sơ" in r.text, "Thao tác hàng loạt: chuyển 2 hồ sơ sang Chung")
kt(c3.get(f"/ho-so/{kh1}").status_code == 200, "Sau khi chuyển Chung, giáo viên khác xem được")

r = bgh.post("/quan-ly-kho/hang-loat", data={"ids": [kh2], "hanh_dong": "xoa"})
kt("đánh dấu ô xác nhận" in r.text and bgh.get(f"/ho-so/{kh2}").status_code == 200, "Xóa mà chưa xác nhận: không xóa")
r = bgh.post("/quan-ly-kho/hang-loat", data={"ids": [kh2], "hanh_dong": "xoa", "xac_nhan": "co", "quay_lai": f"/ho-so/{kh2}"})
kt("Xóa khỏi kho: 1 hồ sơ" in r.text and "Quản lý kho hồ sơ" in r.text, "Xóa từ trang chi tiết: về lại Quản lý kho")
kt(bgh.get(f"/ho-so/{kh2}").status_code == 404, "Hồ sơ đã xóa không còn mở được")
kt(f"chuyên đề tổ 2 thử {DUOI}" not in bgh.get("/quan-ly-kho", params={"tim": f"chuyen de to 2 thu {DUOI}"}).text, "Hồ sơ đã xóa không còn trong tìm kiếm")
kt(a.post("/quan-ly-kho/hang-loat", data={"ids": [kh1], "hanh_dong": "xoa", "xac_nhan": "co"}).status_code == 403,
   "Giáo viên gửi thẳng lệnh xóa: bị chặn")

r = bgh.get("/ai-chua-nop", params={"nam_hoc": "2026-2027"})
hang = lambda ten: re.search(rf"<b>{re.escape(ten)}</b>.*?</tr>", r.text, re.S).group(0)
kt("Chưa nộp" in hang(f"Thầy C {DUOI}"), "Ai chưa nộp: Thầy C (chưa nộp gì) hiện Chưa nộp")
kt("Chưa nộp" not in hang(f"Cô A {DUOI}") and ">2<" in hang(f"Cô A {DUOI}"), "Ai chưa nộp: Cô A đã nộp 2 hồ sơ")
kt("Chưa nộp" in hang(f"Cô B {DUOI}"), "Hồ sơ đã xóa không còn được tính là đã nộp")
r = bgh.get("/ai-chua-nop", params={"nam_hoc": "2026-2027", "loai": "BC"})
kt(">1<" in hang(f"Cô A {DUOI}"), "Ai chưa nộp: chỉ đếm loại Báo cáo")

r = bgh.get("/nhat-ky")
kt("xóa khỏi kho" in r.text and "ẩn" in r.text and "chuyển sang Chung" in r.text, "Nhật ký ghi ẩn, chuyển Chung, xóa")
r = bgh.get("/nhat-ky", params={"hanh_dong": "xoa"})
kt(f"chuyên đề tổ 2 thử {DUOI}" in r.text, "Nhật ký giữ tên hồ sơ đã xóa")
print(f"\n{'TẤT CẢ ĐẠT' if not loi else f'{loi} bước TRƯỢT'}")
sys.exit(1 if loi else 0)
