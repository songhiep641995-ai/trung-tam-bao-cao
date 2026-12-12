"""GĐ5 – kiểm tra Gemma xác nhận kết quả Hỏi kho. In ĐẠT/TRƯỢT từng bước.

  python thu-nghiem/gemma_gia.py 8766 &
  KHO_AI_GOOGLE_URL=http://127.0.0.1:8766/v1beta GOOGLE_API_KEY=gia KHO_MO_HINH_PHU=gemini-3.5-flash-lite uvicorn app.main:app ...
  python thu-nghiem/chay_thu_gd5.py [địa chỉ website] [mật khẩu quản trị] [địa chỉ Gemma giả]
Cần sẵn tài khoản quản trị "hiep".
"""
import io
import sys
import time

import httpx
from docx import Document

GOC = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
MK_QT = sys.argv[2] if len(sys.argv) > 2 else "thu-nghiem-123"
GIA = sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:8766"
DUOI = str(int(time.time()))[-5:]
MA = "".join("bcdfghjklmnpqrstvx"[int(c)] for c in DUOI)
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
    for dong in (f"Số: {so}", f"Đống Đa, ngày 10 tháng 12 năm {nam_hoc[:4]}", loai, f"{trich_yeu} năm học {nam_hoc}", than):
        d.add_paragraph(dong)
    f = io.BytesIO(); d.save(f); return f.getvalue()


def dem():
    return httpx.get(GIA + "/dem").json()["dem"]


def ai(c, q, n=0):
    return c.get("/hoi-kho/ai", params={"q": q, "n": n}).json()


qt = phien("hiep", MK_QT)
GV1, GV2, BGH = f"g5a{DUOI}", f"g5b{DUOI}", f"g5bgh{DUOI}"
for ten, vt in [(GV1, "giao_vien"), (GV2, "giao_vien"), (BGH, "bgh")]:
    qt.post("/tai-khoan", data={"ten": ten, "ho_ten": f"Người {ten}", "vai_tro": vt, "to_chuyen_mon": "Tổ 5", "mk": MK, "mk2": MK})
a, b, bgh = phien(GV1, MK), phien(GV2, MK), phien(BGH, MK)
S = DUOI[-3:]
a.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("lms10.docx", van_ban(
    f"5{S}/BC-ĐĐ", "BÁO CÁO", f"Thống kê LMS {MA} tháng 10", "2026-2027", "Tỉ lệ hoàn thành bài giảng.")))])
a.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("tv.docx", van_ban(
    f"6{S}/BC-ĐĐ", "BÁO CÁO", f"Sơ kết thư viện {MA}", "2025-2026", "Thư viện đọc sách.")))])
a.post("/nop-ho-so", data={"pham_vi": "rieng"}, files=[("tep", ("rieng.docx", van_ban(
    f"7{S}/KH-ĐĐ", "KẾ HOẠCH", f"Bồi dưỡng riêng {MA}", "2026-2027", "Riêng cô giáo.")))])
time.sleep(4)

q = f"Thống kê LMS {MA} tháng 10"
r = bgh.get("/hoi-kho", params={"q": q})
kt('id="gemma"' in r.text and "Đang kiểm tra lại" in r.text, "Trang hiện kết quả ngay, ô Gemma chờ ở phía sau")
n = int(r.text.split('data-n="')[1].split('"')[0] or 0)
d0 = dem()
t = ai(bgh, q, n)
kt(t.get("trang_thai") == "xong" and t.get("ket_luan") == "co", "Gemma xác nhận: đúng hồ sơ cần tìm")
kt(t["dung"] and f"5{S}/BC-ĐĐ" in t["dung"][0]["ten"] and not t["khac_chuong_trinh"], "Gemma chọn đúng hồ sơ chương trình xếp đầu")
kt(dem() == d0 + 1, "Chỉ gọi Gemma 1 lần")
t2 = ai(bgh, q.lower())
kt(t2.get("tu_bo_nho") and dem() == d0 + 1, "Hỏi lặp lại: dùng lại nhận định cũ, không gọi AI")

t = ai(bgh, f"Thống kê LMS {MA} tháng 11")
kt(t.get("ket_luan") == "gan_giong" and not t["dung"] and t["gan"], "Hỏi tháng 11 (kho chỉ có tháng 10): Gemma nói chỉ gần giống")

d1 = dem()
kt(ai(bgh, f"5{S}/BC-ĐĐ").get("trang_thai") == "khong_can" and dem() == d1, "Hỏi bằng số hiệu: khỏi gọi AI")
r = bgh.get("/hoi-kho", params={"q": f"Biên bản họp phụ huynh {MA}"})
kt('id="gemma"' not in r.text, "Không có trong kho: không hiện ô Gemma")
kt(ai(bgh, f"Biên bản họp phụ huynh {MA}").get("trang_thai") == "khong_can" and dem() == d1, "Không có trong kho: khỏi gọi AI")

d2 = dem()
t = ai(b, f"Bồi dưỡng riêng {MA}")
kt(t.get("trang_thai") == "khong_can" and dem() == d2, "Giáo viên khác hỏi hồ sơ Riêng: AI không được thấy, không lộ tên")

r = bgh.get("/hoi-kho", params={"q": f"Sơ kết thư viện {MA} quatai"})
n = int(r.text.split('data-n="')[1].split('"')[0] or 0) if 'data-n="' in r.text else 0
t = ai(bgh, f"Sơ kết thư viện {MA} quatai", n)
kt(t.get("trang_thai") == "loi" and "bận" in t.get("ly_do", ""), "Google bận (503): báo Gemma đang bận, trang vẫn có kết quả chương trình")
kt("Có trong kho" in r.text or "Chưa chắc" in r.text, "Kết quả chương trình vẫn hiện khi AI bận")
t = ai(bgh, f"Sơ kết thư viện {MA} gemmaban")
kt(t.get("trang_thai") == "xong" and t.get("mo_hinh") != "gemma-4-31b-it", f"Chỉ Gemma bận: mô hình phụ trả lời thay ({t.get('mo_hinh')})")

nk = qt.get("/nhat-ky", params={"hanh_dong": "hoi"}).text
kt("AI xác nhận" in nk and ">Đúng<" in nk and ">Bận<" in nk, "Nhật ký Câu hỏi kho có cột Gemma (Đúng / Bận)")
kt(httpx.get(GOC + "/hoi-kho/ai", params={"q": q}, follow_redirects=False).status_code in (302, 303, 307, 401),
   "Chưa đăng nhập thì không gọi được AI")

# Bong bóng Trợ lý số
tq = bgh.get("/").text
kt('id="tro-ly"' in tq and 'data-ten="Bé Mây - Trợ Lý"' in tq and 'class="o-hoi"' not in tq, "Tổng quan: có bong bóng Trợ lý số, bỏ ô hỏi cũ")
kt('id="tro-ly"' in a.get("/ho-so-cua-toi").text, "Giáo viên thấy bong bóng ở trang khác")
kt('id="tro-ly"' not in bgh.get("/hoi-kho").text, "Trang Hỏi kho không hiện thêm bong bóng")
j = bgh.get("/tro-ly/hoi", params={"q": f"Thống kê LMS {MA} tháng 10"}).json()
kt(j["ket_luan"] == "co" and j["chinh"] and f"5{S}/BC-ĐĐ" in j["chinh"][0]["ten"] and j["nk_id"], "Bong bóng: hỏi tên hồ sơ trả về thẻ hồ sơ đúng")
j = bgh.get("/tro-ly/hoi", params={"q": f"Thống kê LMS {MA} tháng 11"}).json()
kt(j["ket_luan"] == "gan_giong", "Bong bóng: hỏi tháng 11 trả lời chưa khớp hẳn")
kt(bgh.get("/tro-ly/hoi", params={"q": f"Biên bản họp phụ huynh {MA}"}).json()["ket_luan"] == "khong", "Bong bóng: không có thì báo không có")
j = b.get("/tro-ly/hoi", params={"q": f"Bồi dưỡng riêng {MA}"}).json()
kt(j["ket_luan"] == "khong" and "Riêng" not in str(j), "Bong bóng: giáo viên khác không thấy hồ sơ Riêng")
kt(httpx.get(GOC + "/tro-ly/hoi", params={"q": "abc"}, follow_redirects=False).status_code in (302, 303, 307, 401), "Bong bóng: chưa đăng nhập thì không hỏi được")

print("TẤT CẢ ĐẠT" if not loi else f"{loi} BƯỚC TRƯỢT")
sys.exit(1 if loi else 0)
