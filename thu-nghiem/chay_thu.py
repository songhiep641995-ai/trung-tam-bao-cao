"""Kịch bản chạy thử đủ 5 màn hình với Hermes giả. In ĐẠT/TRƯỢT từng bước."""
import io, sys, time
import httpx
from docx import Document

GOC = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
MK = sys.argv[2] if len(sys.argv) > 2 else "thu-nghiem-123"
c = httpx.Client(base_url=GOC, follow_redirects=True, timeout=30)
loi = 0

def kt(dk, ten):
    global loi
    print(("ĐẠT   " if dk else "TRƯỢT ") + ten)
    loi += 0 if dk else 1

r = c.get("/tien-do"); kt("Đăng nhập" in r.text, "Chưa đăng nhập thì bị đưa về trang đăng nhập")
r = c.post("/dang-nhap", data={"ten": "hiep", "mk": "sai-mat-khau"}); kt("Sai tên đăng nhập" in r.text, "Sai mật khẩu bị từ chối")
r = c.post("/dang-nhap", data={"ten": "hiep", "mk": MK}); kt("Tổng quan" in r.text and "Thầy Hiệp" in r.text, "1. Đăng nhập đúng")

mau = io.BytesIO(); d = Document(); d.add_paragraph("Mẫu thống kê LMS"); d.save(mau)
r = c.post("/giao-viec", data={"tieu_de": "Thống kê LMS tháng 12", "ky_so_lieu": "Tháng 12/2026", "loi_dan": "Thiếu số thì hỏi"},
           files={"tep": ("mau-lms.docx", mau.getvalue())})
kt("Cần xác nhận tệp đã ẩn danh" in r.text, "2. Giao việc: bắt buộc xác nhận ẩn danh")
r = c.post("/giao-viec", data={"tieu_de": "Thống kê LMS tháng 12", "ky_so_lieu": "Tháng 12/2026", "xac_nhan_an_danh": "co"},
           files={"tep": ("virus.exe", b"x")})
kt("Không nhận loại tệp" in r.text, "2. Giao việc: chặn tệp .exe")
r = c.post("/giao-viec", data={"tieu_de": "Thống kê LMS tháng 12", "ky_so_lieu": "Tháng 12/2026", "loi_dan": "Thiếu số thì hỏi",
           "xac_nhan_an_danh": "co"}, files={"tep": ("mau-lms.docx", mau.getvalue())})
viec = int(str(r.url).rstrip("/").split("/")[-1]); kt(r.status_code == 200, f"2. Giao việc thành công (việc số {viec})")

def cho(trang_thai, giay=30):
    for _ in range(giay * 2):
        tt = c.get(f"/tien-do/{viec}/trang-thai").json()["trang_thai"]
        if tt == trang_thai: return True
        time.sleep(0.5)
    print("   trạng thái cuối:", tt); return False

kt(cho("can_hoi"), "3. Tiến độ: Hermes hỏi lại khi thiếu số")
r = c.get(f"/tien-do/{viec}"); kt("Khối 5 có mấy lớp" in r.text, "3. Câu hỏi hiện trên trang")
c.post(f"/tien-do/{viec}/tra-loi", data={"noi_dung": "Khối 5 có 3 lớp"})
kt(cho("cho_duyet"), "3. Sau khi trả lời, Hermes nộp bản nháp")

r = c.get(f"/cho-duyet/{viec}")
kt("BẢN NHÁP – CHƯA DUYỆT" in r.text and "5C" in r.text, "4. Xem trước bản nháp Word trên web")
kt("18%" in r.text and "LMS &gt; Thống kê" in r.text, "4. Hiện ô lệch và nguồn số liệu")
r = c.get(f"/tai/{viec}/nhap"); kt(r.content[:2] == b"PK", "4. Tải bản nháp Word")
r = c.post(f"/cho-duyet/{viec}", data={"hanh_dong": "tra_lai", "ghi_chu": ""}); kt("cần ghi rõ" in r.text, "4. Trả lại bắt buộc ghi chú")
c.post(f"/cho-duyet/{viec}", data={"hanh_dong": "tra_lai", "ghi_chu": "Xem lại ô 5C"})
kt(cho("cho_duyet"), "4. Trả lại → Hermes sửa → nộp lại")
r = c.post(f"/cho-duyet/{viec}", data={"hanh_dong": "duyet", "ghi_chu": "Đồng ý"})
kt("duyệt bởi Thầy Hiệp" in r.text, "4. Duyệt")

r = c.get("/kho", params={"tim": "LMS"}); kt("Thống kê LMS tháng 12" in r.text, "5. Kho: tìm thấy hồ sơ")
r = c.get(f"/kho/{viec}"); kt("Trả lại: Xem lại ô 5C" in r.text and "Duyệt bản nháp" in r.text, "5. Nhật ký đầy đủ")
r = c.get(f"/tai/{viec}/duyet"); kt(r.content[:2] == b"PK", "5. Tải bản đã duyệt")
r = c.get(f"/tai/{viec}/..%2F..%2Fweb.sqlite3"); kt(r.status_code == 404, "An toàn: không tải được tệp ngoài kho")

c.post("/dang-xuat"); r = c.get(f"/tai/{viec}/duyet"); kt(r.content[:2] != b"PK", "An toàn: đăng xuất rồi thì không tải được")
print(f"\n{'TẤT CẢ ĐẠT' if not loi else f'{loi} bước TRƯỢT'}")
sys.exit(1 if loi else 0)
