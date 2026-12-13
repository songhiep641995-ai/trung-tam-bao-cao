"""GĐ4 – kiểm tra Hỏi kho (chưa dùng AI). In ĐẠT/TRƯỢT từng bước.

  python thu-nghiem/chay_thu_gd4.py [địa chỉ website] [mật khẩu quản trị]
Cần sẵn tài khoản quản trị "hiep". Kịch bản tự tạo 2 giáo viên + 1 BGH, nộp 4 văn bản thử có mã riêng.
"""
import io
import re
import sys
import time

import httpx
from docx import Document

GOC = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
MK_QT = sys.argv[2] if len(sys.argv) > 2 else "thu-nghiem-123"
DUOI = str(int(time.time()))[-5:]
MA = "".join("bcdfghjklmnpqrstvx"[int(c)] for c in DUOI)   # mã chữ riêng của lần chạy, vd "fhkbd"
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


def van_ban(so, loai, trich_yeu, nam_hoc, than):
    d = Document()
    d.add_paragraph(f"Số: {so}")
    d.add_paragraph(f"Đống Đa, ngày 10 tháng 12 năm {nam_hoc[:4]}")
    d.add_paragraph(loai)
    d.add_paragraph(f"{trich_yeu} năm học {nam_hoc}")
    d.add_paragraph(than)
    f = io.BytesIO(); d.save(f); return f.getvalue()


qt = phien("hiep", MK_QT)
GV1, GV2, BGH = f"g4a{DUOI}", f"g4b{DUOI}", f"g4bgh{DUOI}"
for ten, ho_ten, vt in [(GV1, f"Cô Lan {DUOI}", "giao_vien"), (GV2, f"Cô Mai {DUOI}", "giao_vien"), (BGH, f"Hiệu trưởng {DUOI}", "bgh")]:
    qt.post("/tai-khoan", data={"ten": ten, "ho_ten": ho_ten, "vai_tro": vt, "to_chuyen_mon": "Tổ 4", "mk": MK, "mk2": MK})
a, b, bgh = phien(GV1, MK), phien(GV2, MK), phien(BGH, MK)

S = DUOI[-3:]
a.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("bc-tv.docx", van_ban(
    f"5{S}/BC-ĐĐ", "BÁO CÁO", f"Sơ kết công tác thư viện {MA}", "2025-2026",
    f"Trong học kỳ I, thư viện {MA} đã tổ chức 12 buổi đọc sách cho học sinh khối 3.")))])
a.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("bc-tv-cu.docx", van_ban(
    f"6{S}/BC-ĐĐ", "BÁO CÁO", f"Sơ kết công tác thư viện {MA}", "2024-2025", "Năm học trước.")))])
a.post("/nop-ho-so", data={"pham_vi": "rieng"}, files=[("tep", ("kh-rieng.docx", van_ban(
    f"7{S}/KH-ĐĐ", "KẾ HOẠCH", f"Bồi dưỡng học sinh {MA}", "2026-2027", f"Nội dung riêng {MA} của cô Lan.")))])
b.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("kh-thu.docx", van_ban(
    f"8{S}/KH-ĐĐ", "KẾ HOẠCH", f"Ngày hội thử thách {MA}", "2026-2027", "Hoạt động trải nghiệm.")))])
time.sleep(4)

kt('href="/ho-so"' in a.get("/").text, "Menu giáo viên có Hồ sơ (gồm tra cứu kho)")
kt('id="tro-ly"' in bgh.get("/").text, "Tổng quan BGH có bong bóng Trợ lý số để hỏi kho")

r = bgh.get("/hoi-kho", params={"q": f"Báo cáo sơ kết thư viện {MA} 2025-2026"})
kt("Có trong kho" in r.text, "Hỏi đúng tên + năm học: trả lời Có")
dau = r.text.split('class="hop ket-qua-chinh"')[1][:1500] if 'ket-qua-chinh' in r.text else ""
kt(f"5{S}/BC-ĐĐ" in dau, "Hồ sơ đúng năm học đứng đầu")
kt("năm học 2024-2025" in r.text, "Hồ sơ năm học khác hiện ở mục gần giống, có ghi lý do")
kt("Tải bản gốc" in dau and "/tai\"" in dau, "Có nút Tải bản gốc")
kt("Mở đầu:" in dau and "12 buổi đọc sách" in dau, "Có đoạn mở đầu của hồ sơ")
kt("<mark>" in dau, "Từ khóa được tô sáng")

r = bgh.get("/hoi-kho", params={"q": f"bao cao so ket thu vien {MA} 2025-2026"})
kt("Có trong kho" in r.text and f"5{S}/BC-ĐĐ" in r.text, "Gõ không dấu vẫn tìm ra")

r = bgh.get("/hoi-kho", params={"q": f"5{S}/BC-ĐĐ"})
kt("Có trong kho" in r.text and f"5{S}/BC-ĐĐ" in r.text.split('ket-qua-chinh')[1][:800], "Hỏi bằng số hiệu")

r = bgh.get("/hoi-kho", params={"q": f"Biên bản họp phụ huynh {MA}"})
kt("Không có trong kho" in r.text, "Hồ sơ không có: trả lời Không có")

r = bgh.get("/hoi-kho", params={"q": f"Báo cáo sơ kết thư viện {MA} 2023-2024"})
kt("Chưa chắc" in r.text and "Có trong kho" not in r.text, "Sai năm học: không nói bừa là Có")

r = bgh.get("/hoi-kho", params={"q": f"thư viện {MA}"})
kt("Ngày hội thử thách" not in r.text, "Gõ có dấu “thư” không lẫn với “thử”")

# Quyền xem
r = b.get("/hoi-kho", params={"q": f"Bồi dưỡng học sinh {MA}"})
kt("Có trong kho" not in r.text and f"7{S}/KH" not in r.text and "Nội dung riêng" not in r.text, "Giáo viên khác không thấy hồ sơ RIÊNG")
r = a.get("/hoi-kho", params={"q": f"Bồi dưỡng học sinh {MA}"})
kt("Có trong kho" in r.text, "Người nộp hỏi thấy hồ sơ riêng của mình")
r = bgh.get("/hoi-kho", params={"q": f"Bồi dưỡng học sinh {MA}"})
kt("Có trong kho" in r.text, "BGH thấy hồ sơ riêng của giáo viên")
r = b.get("/hoi-kho", params={"q": f"sơ kết thư viện {MA}"})
kt("Có trong kho" in r.text, "Giáo viên khác thấy hồ sơ CHUNG")

# Tốc độ + nhật ký
t0 = time.perf_counter(); bgh.get("/hoi-kho", params={"q": f"kế hoạch {MA}"}); giay = time.perf_counter() - t0
kt(giay < 1, f"Trả lời dưới 1 giây ({giay:.2f} s)")
r = bgh.get("/nhat-ky", params={"hanh_dong": "hoi"})
kt(f"Biên bản họp phụ huynh {MA}" in r.text and "Không có" in r.text, "Nhật ký ghi câu hỏi và kết luận")
kt(a.get("/nhat-ky", params={"hanh_dong": "hoi"}).status_code == 403, "Giáo viên không xem được nhật ký câu hỏi")
kt(httpx.get(GOC + "/hoi-kho", params={"q": "abc"}, follow_redirects=False).status_code in (302, 303), "Chưa đăng nhập thì không hỏi được")

print("TẤT CẢ ĐẠT" if not loi else f"{loi} bước TRƯỢT")
sys.exit(1 if loi else 0)
