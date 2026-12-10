"""GĐ2 – kiểm tra nộp hồ sơ và tự đặt tên. In ĐẠT/TRƯỢT từng bước.

  python thu-nghiem/tao_ho_so_mau.py /tmp/mau
  python -m http.server 8765 -d /tmp/mau &          # để thử nộp bằng đường link
  (website chạy với KHO_LINK_NOI_BO=1 để được tải link từ máy mình)
  python thu-nghiem/chay_thu_gd2.py [địa chỉ website] [mật khẩu quản trị] [thư mục mẫu]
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
for ten, vt in [(f"gva{DUOI}", "giao_vien"), (f"gvb{DUOI}", "giao_vien"), (f"bgh2{DUOI}", "bgh")]:
    qt.post("/tai-khoan", data={"ten": ten, "ho_ten": ten, "vai_tro": vt, "to_chuyen_mon": "Tổ 3", "mk": MK, "mk2": MK})
a, b, bgh = phien(f"gva{DUOI}", MK), phien(f"gvb{DUOI}", MK), phien(f"bgh2{DUOI}", MK)

kt("Nộp hồ sơ" in a.get("/").text, "Giáo viên thấy mục Nộp hồ sơ")
mo = lambda t: (t, open(os.path.join(MAU, t), "rb").read())
cac_tep = ["ke-hoach-ngay-sach.docx", "BC thu vien HK1.docx", "cong van trien khai.docx", "thong-ke-LMS-thang-10.xlsx",
           "chuyen-de-doc-sach.pptx", "Thong bao lich hop thang 11.pdf", "461-KH-ĐĐ Ke-hoach-trai-nghiem-nam-hoc-2026-2027.txt",
           "anh-scan-bien-ban.jpg", "bao-cao-cu.doc"]
r = a.post("/nop-ho-so", data={"pham_vi": "rieng", "link": "http://127.0.0.1:8765/trang.html"},
           files=[("tep", mo(t)) for t in cac_tep + ["virus.exe", "gia-mao.pdf"]])
kt(r.text.count("Đã nhận</span>") == 10, "Nộp 9 tệp + 1 link: đủ 10 hồ sơ được nhận")
kt("Không nhận loại tệp .exe" in r.text, "Chặn tệp .exe")
kt("không phải tệp .pdf" in r.text, "Chặn tệp giả đuôi .pdf")

trung = a.post("/nop-ho-so", data={"pham_vi": "rieng"}, files=[("tep", ("ten-khac.docx", mo("ke-hoach-ngay-sach.docx")[1]))])
kt("Trùng với hồ sơ đã có" in trung.text, "Tệp trùng nội dung (dù khác tên) không lưu lần hai")

bat_dau = time.time()
while "Chờ nạp" in a.get("/ho-so-cua-toi").text or "Đang nạp" in a.get("/ho-so-cua-toi").text:
    if time.time() - bat_dau > 60:
        break
    time.sleep(1)
trang = a.get("/ho-so-cua-toi").text
kt("Chờ nạp" not in trang and "Đang nạp" not in trang, f"Thợ nạp xử lý xong 10 hồ sơ trong {time.time() - bat_dau:.1f} giây")
kt("Bị lỗi" not in trang, "Không hồ sơ nào bị lỗi")

mong_doi = [
    "460/KH-ĐĐ Kế hoạch tổ chức Ngày hội đọc sách năm học 2026-2027",
    "45/BC-THĐĐ Báo cáo sơ kết học kỳ I công tác thư viện năm học 2025-2026",
    "102/THĐĐ-VP Công văn V/v triển khai sổ điểm điện tử",
    "Thống kê hoàn thành bài giảng LMS tháng 10/2026",
    "Chuyên đề: Đọc sách cùng con",
    "461/KH-ĐĐ Ke hoach trai nghiem nam hoc 2026-2027",
    "Hướng dẫn kiểm định chất lượng",
]
for m in mong_doi:
    kt(m in trang, f"Đặt tên đúng: {m}")
import shutil
kt(("Chờ đọc ảnh (OCR)" in trang) != bool(shutil.which("tesseract")),
   "Ảnh scan: có Tesseract thì đọc ngay (GĐ6), chưa có thì chờ OCR")
kt("Định dạng cũ .doc" in trang, "Tệp .doc cũ: giữ bản gốc, báo chưa đọc được nội dung")

id_cua = lambda ten, t: int(re.search(r'href="/ho-so/(\d+)" title="' + re.escape(ten), t).group(1))
kh = id_cua(mong_doi[0], trang)
ct = a.get(f"/ho-so/{kh}").text
kt("460-KH-ĐĐ Ke-hoach-to-chuc-Ngay-hoi-doc-sach-nam-hoc-2026-2027.docx" in ct, "Tên lưu trong kho đúng kiểu 460-KH-ĐĐ Ke-hoach-...")
kt("15/10/2026" in ct and "2026-2027" in ct, "Đọc đúng ngày văn bản và năm học")
r = a.get(f"/ho-so/{kh}/tai")
kt(r.content == mo("ke-hoach-ngay-sach.docx")[1], "Tải bản gốc: đúng từng byte")
kt("460-KH-%C4%90%C4%90" in r.headers.get("content-disposition", "") or "460-KH-ĐĐ" in r.headers.get("content-disposition", ""),
   "Tệp tải về mang tên mới")

lms = a.get(f"/ho-so/{id_cua(mong_doi[3], trang)}").text
kt("87,35%" in lms and "12,3456%" in lms, "Excel: giữ đúng tỉ lệ gốc, không làm tròn (87,35% và 12,3456%)")

# Phân quyền xem
kt(b.get(f"/ho-so/{kh}").status_code == 403, "Giáo viên khác KHÔNG xem được hồ sơ riêng")
kt(b.get(f"/ho-so/{kh}/tai").status_code == 403, "Giáo viên khác KHÔNG tải được hồ sơ riêng")
kt(bgh.get(f"/ho-so/{kh}").status_code == 200, "BGH xem được hồ sơ riêng của giáo viên")
r = a.post(f"/ho-so/{kh}/sua", data={"so_hieu": "460/KH-ĐĐ", "tieu_de": "Kế hoạch tổ chức Ngày hội đọc sách năm học 2026-2027",
                                     "nam_hoc": "2026-2027", "pham_vi": "chung"})
kt(b.get(f"/ho-so/{kh}").status_code == 200, "Chuyển sang Chung: giáo viên khác xem được")
kt(b.post(f"/ho-so/{kh}/sua", data={"tieu_de": "phá", "pham_vi": "rieng"}).status_code == 403,
   "Giáo viên khác không sửa được hồ sơ người khác")

# Sửa tên tay
pdf = id_cua("Thong bao lich hop thang 11", trang)
r = a.post(f"/ho-so/{pdf}/sua", data={"so_hieu": "12/TB-ĐĐ", "tieu_de": "Thông báo lịch họp hội đồng sư phạm tháng 11",
                                      "nam_hoc": "2026-2027", "pham_vi": "rieng"})
kt("Đã lưu" in r.text and "12-TB-ĐĐ Thong-bao-lich-hop-hoi-dong-su-pham-thang-11.pdf" in r.text, "Sửa tay: đặt lại tên tệp trong kho")
kt(a.get(f"/ho-so/{pdf}/tai").content[:4] == b"%PDF", "Sau khi đổi tên vẫn tải được bản gốc")
r = a.post(f"/ho-so/{pdf}/sua", data={"so_hieu": "12/TB-ĐĐ", "tieu_de": "x", "nam_hoc": "2026", "pham_vi": "rieng"})
kt("Năm học viết dạng" in r.text, "Sửa tay: kiểm năm học sai dạng")
kt("Ai được xem" in a.get(f"/ho-so/{pdf}").text and "Thông báo lịch họp" in a.get("/ho-so-cua-toi").text, "Danh sách cập nhật tên mới")
kt(a.get("/ho-so/999999").status_code == 404, "Hồ sơ không tồn tại: 404")

print(f"\n{'TẤT CẢ ĐẠT' if not loi else f'{loi} bước TRƯỢT'}")
sys.exit(1 if loi else 0)
