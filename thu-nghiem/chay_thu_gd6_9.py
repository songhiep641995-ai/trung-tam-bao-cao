"""GĐ6–9 – kiểm tra OCR, che tên học sinh, lấy số liệu, Drive + cổng Hermes. In ĐẠT/TRƯỢT từng bước.

Chuẩn bị (xem cuối tệp README phần "Chạy thử GĐ6–9"):
  python thu-nghiem/gemma_gia.py 8766 &
  THU_MUC_DU_LIEU=/tmp/d CHI_HTTPS=0 KHO_AI_GOOGLE_URL=http://127.0.0.1:8766/v1beta GOOGLE_API_KEY=gia \
    KHO_API_KHOA=khoa-thu DRIVE_TAI_KHOAN_DV=/tmp/d/drive.json DRIVE_THU_MUC_ID=goc \
    DRIVE_API_URL=http://127.0.0.1:8767/drive/v3 uvicorn app.main:app --port 8000
  python thu-nghiem/chay_thu_gd6_9.py http://127.0.0.1:8000 <mk quản trị> http://127.0.0.1:8766 /tmp/d
Script tự dựng "Drive giả" ở cổng 8767 và tự ghi khóa tài khoản dịch vụ giả vào /tmp/d/drive.json.
Cần sẵn tài khoản quản trị "hiep". Cần Tesseract + gói tiếng Việt trên máy chạy website.
"""
import base64
import io
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import openpyxl
from docx import Document
from PIL import Image, ImageDraw, ImageFont

GOC = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
MK_QT = sys.argv[2] if len(sys.argv) > 2 else "thu-nghiem-123"
GIA = sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:8766"
DU_LIEU = sys.argv[4] if len(sys.argv) > 4 else "/tmp/d"
THU_MUC = os.path.dirname(os.path.abspath(__file__))
DUOI = str(int(time.time()))[-5:]
MK = "mat-khau-thu-1"
loi = 0


def kt(dk, ten):
    global loi
    print(("ĐẠT   " if dk else "TRƯỢT ") + ten)
    loi += 0 if dk else 1


def phien(ten, mk):
    c = httpx.Client(base_url=GOC, follow_redirects=True, timeout=90)
    c.post("/dang-nhap", data={"ten": ten, "mk": mk})
    return c


def cho_nap(c, giay=60):
    het = time.time() + giay
    while time.time() < het:
        t = c.get("/ho-so-cua-toi").text
        if "Chờ nạp" not in t and "Đang nạp" not in t:
            return t
        time.sleep(1)
    return c.get("/ho-so-cua-toi").text


def anh_chu(dong: list[str]) -> bytes:
    phong = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    im = Image.new("RGB", (1400, 120 + 60 * len(dong)), "white")
    v = ImageDraw.Draw(im)
    for i, d in enumerate(dong):
        v.text((60, 60 + 60 * i), d, fill="black", font=phong)
    f = io.BytesIO(); im.save(f, "PNG"); return f.getvalue()


def bang_tv(nam_hoc, sgk, stk) -> bytes:
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Thống kê"
    ws.append([f"THỐNG KÊ THƯ VIỆN NĂM HỌC {nam_hoc}"])
    ws.append(["Loại sách", "Số lượng"])
    ws.append(["Sách giáo khoa", sgk])
    ws.append(["Sách tham khảo", stk])
    f = io.BytesIO(); wb.save(f); return f.getvalue()


def van_ban(dong) -> bytes:
    d = Document()
    for x in dong:
        d.add_paragraph(x)
    f = io.BytesIO(); d.save(f); return f.getvalue()


qt = phien("hiep", MK_QT)
GV, BGH = f"g6gv{DUOI}", f"g6bgh{DUOI}"
for ten, vt in [(GV, "giao_vien"), (BGH, "bgh")]:
    qt.post("/tai-khoan", data={"ten": ten, "ho_ten": f"Người {ten}", "vai_tro": vt, "to_chuyen_mon": "Tổ 2", "mk": MK, "mk2": MK})
gv, bgh = phien(GV, MK), phien(BGH, MK)

# ---------------- GĐ6: OCR ----------------
print("— GĐ6: đọc chữ trong ảnh scan")
anh = anh_chu(["Số: 52/BB-ĐĐ", "BIÊN BẢN KIỂM KÊ THƯ VIỆN", "Năm học 2025-2026",
               f"Mã kiểm tra {DUOI}: phòng đọc có 46 chỗ ngồi."])
t0 = time.time()
gv.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", (f"scan-{DUOI}.png", anh, "image/png"))])
t = cho_nap(gv)
kt("Chờ đọc ảnh" not in t, f"Ảnh scan được đọc ngay khi nộp ({time.time() - t0:.1f} giây)")
m = re.search(r'href="/ho-so/(\d+)" title="(52/BB[^"]*)"', t)
kt(m is not None, "Đặt tên từ chữ đọc được trong ảnh: " + (m.group(2).strip() if m else "(không thấy)"))
if m:
    ct = gv.get(f"/ho-so/{m.group(1)}").text
    kt("OCR" in ct, "Trang hồ sơ ghi rõ chữ đọc bằng OCR")
r = bgh.get("/tro-ly/hoi", params={"q": f"kiểm kê thư viện {DUOI}"}).json()
kt(r["ket_luan"] in ("co", "gan_giong") and r["chinh"] and "52/BB" in r["chinh"][0]["ten"],
   "Hỏi kho tìm được ảnh scan theo chữ nằm trong ảnh")

# ---------------- GĐ7: che tên học sinh ----------------
print("— GĐ7: che tên học sinh trước khi gửi AI")
kt(gv.get("/danh-sach-hs").status_code == 403, "Giáo viên không vào được trang Danh sách HS")
kt(bgh.get("/danh-sach-hs").status_code == 403, "BGH cũng không (chỉ quản trị)")
import csv, unicodedata
with open(os.path.join(THU_MUC, "mau", "danh-sach-hs-mau.csv"), "rb") as f:
    CSV = f.read()
r = qt.post("/danh-sach-hs", files=[("tep", ("danh-sach-hs-mau.csv", CSV, "text/csv"))])
DONG = list(csv.DictReader(io.StringIO(CSV.decode("utf-8-sig"))))
TEN1, TEN2 = DONG[0]["Họ và tên"], DONG[1]["Họ và tên"]
KHONG_DAU = lambda x: "".join(c for c in unicodedata.normalize("NFD", x.replace("đ", "d").replace("Đ", "D"))
                              if unicodedata.category(c) != "Mn")
TEN2_HOA = KHONG_DAU(TEN2).upper()
HO1 = TEN1.split()[0]
kt('id="so-hs">40<' in r.text, "Nạp danh sách mẫu: 40 học sinh")
tep_enc = os.path.join(DU_LIEU, "kho", "hoc-sinh.enc")
noi = open(tep_enc, "rb").read() if os.path.exists(tep_enc) else b""
kt(noi.startswith(b"gAAAA") and TEN1.encode() not in noi and KHONG_DAU(TEN1).encode() not in noi, "Tệp danh sách trên máy chủ đã mã hóa (không đọc được tên)")
CHE1 = TEN1.split()[0] + " " + " ".join(x[0] + "." for x in TEN1.split()[1:])
kt(TEN1 not in r.text and CHE1 in r.text, f"Trang chỉ hiện tên che bớt ({CHE1})")
r = qt.post("/danh-sach-hs/thu", data={"chu": f"Khen thưởng em {TEN1} lớp 1A và em {TEN2_HOA}."})
kq = re.search(r'id="ket-qua-thu"[^>]*>(.*?)</pre>', r.text, re.S).group(1)
kt("HS-0001" in kq and TEN1 not in kq, "Che tên có dấu: " + kq.strip())
kt(TEN2_HOA not in kq and kq.count("HS-") == 2, "Che cả tên viết hoa không dấu")

gv.post("/nop-ho-so", data={"pham_vi": "chung"}, files=[("tep", ("khen.docx", van_ban([
    f"Số: 9{DUOI[-2:]}/QĐ-ĐĐ", "QUYẾT ĐỊNH", f"Khen thưởng học sinh {TEN1} đạt giải vẽ tranh {DUOI} năm học 2025-2026",
    f"Em {TEN1} lớp 1A đạt giải Nhất."])))])
cho_nap(gv)
d0 = httpx.get(GIA + "/").json()["dem"]
r = bgh.get("/tro-ly/hoi", params={"q": f"khen thưởng {TEN1} vẽ tranh {DUOI}"}).json()
ai = bgh.get("/hoi-kho/ai", params={"q": f"khen thưởng {TEN1} vẽ tranh {DUOI}", "n": r["nk_id"]}).json()
gia = httpx.get(GIA + "/").json()
kt(gia["dem"] == d0 + 1, "Hỏi về hồ sơ có tên học sinh: AI được gọi 1 lần")
kt(TEN1 not in gia["cuoi"] and KHONG_DAU(TEN1) not in gia["cuoi"] and "HS-0001" in gia["cuoi"],
   "Chữ gửi cho AI KHÔNG có tên học sinh, chỉ có mã HS-0001")
kt(ai.get("trang_thai") == "xong", "AI vẫn trả lời được sau khi che tên")

# ---------------- GĐ8: lấy số liệu ----------------
print("— GĐ8: lấy số liệu")
for nam, sgk, stk in [("2024-2025", 1205, 860), ("2025-2026", 1318, 905)]:
    gv.post("/nop-ho-so", data={"pham_vi": "chung"},
            files=[("tep", (f"thu-vien-{nam}.xlsx", bang_tv(nam, sgk, stk)))])
cho_nap(gv)
q = "Số lượng sách giáo khoa"
r = bgh.get("/tro-ly/hoi", params={"q": q}).json()
kt(r["ket_luan"] == "so_lieu" and r["so"]["hang"], "BGH hỏi số liệu: chương trình trả bảng số ngay")
d0 = httpx.get(GIA + "/").json()["dem"]
t0 = time.time()
sl = bgh.get("/tro-ly/so-lieu", params={"q": q}).json()
hang = {h["nam_hoc"]: h["gia_tri"] for h in sl.get("hang", [])}
print("      ", hang, "|", sl.get("nhan_xet"))
kt(sl.get("xac_nhan") and hang.get("2024-2025") == "1205" and hang.get("2025-2026") in ("1318", "1.318"),
   f"Có số theo từng năm học: 2024-2025 = 1205, 2025-2026 = 1318 ({time.time() - t0:.1f} giây)")
kt(all(h["gia_tri"] not in ("860", "905") for h in sl.get("hang", [])), "Không lẫn số sách tham khảo")
kt(all("Thống kê" in h["nguon"] or "trang" in h["nguon"] for h in sl.get("hang", [])), "Mỗi số có nguồn (hồ sơ · trang tính · ô)")
gia = httpx.get(GIA + "/").json()
kt("1205" not in gia["cuoi"] and "1318" not in gia["cuoi"], "AI chỉ thấy tiêu đề hàng/cột, không thấy giá trị ô Excel")
sl2 = bgh.get("/tro-ly/so-lieu", params={"q": q.lower()}).json()
kt(httpx.get(GIA + "/").json()["dem"] == gia["dem"] and sl2.get("hang"), "Hỏi lặp: dùng lại, không gọi AI")
r = gv.get("/tro-ly/hoi", params={"q": q}).json()
kt(r["ket_luan"] != "so_lieu" and gv.get("/tro-ly/so-lieu", params={"q": q}).status_code == 403,
   "Giáo viên không có quyền Lấy số liệu (chỉ BGH, quản trị)")
r = bgh.get("/tro-ly/hoi", params={"q": "bao nhiêu xe đạp quatai"}).json()
kt(r["ket_luan"] != "so_lieu", "Hỏi số liệu không có trong kho: không bịa bảng số")

# ---------------- GĐ9: Hermes + Drive ----------------
print("— GĐ9: cổng Hermes + Drive")
kt(httpx.get(GOC + "/api/hoi", params={"q": q}).status_code == 401, "Cổng Hermes: thiếu khóa thì từ chối")
api = httpx.get(GOC + "/api/hoi", params={"q": q}, headers={"Authorization": "Bearer khoa-thu"}, timeout=90).json()
kt(api.get("loai") == "so_lieu" and len(api.get("hang", [])) >= 2, "Hermes hỏi số liệu: nhận bảng số + nguồn")
api = httpx.get(GOC + "/api/hoi", params={"q": f"kiểm kê thư viện {DUOI}"}, headers={"Authorization": "Bearer khoa-thu"},
                timeout=90).json()
kt(api.get("loai") == "ho_so" and api.get("ho_so") and "/ho-so/" in api["ho_so"][0]["xem"], "Hermes hỏi hồ sơ: nhận tên + link")

# Drive giả: thư mục gốc có 1 tệp Word, 1 thư mục con chứa 1 Google Docs (xuất ra docx) và 1 biểu mẫu (bỏ qua)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

khoa = rsa.generate_private_key(public_exponent=65537, key_size=2048)
pem = khoa.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
with open(os.path.join(DU_LIEU, "drive.json"), "w") as f:
    json.dump({"client_email": "kho@thu.iam.gserviceaccount.com", "private_key": pem,
               "token_uri": "http://127.0.0.1:8767/token"}, f)
TEP = {"goc": [{"id": "f1", "name": f"Kế hoạch Drive {DUOI}.docx", "mimeType": "application/vnd.openxmlformats-officedocument"
                                                                          ".wordprocessingml.document", "md5Checksum": "a1", "size": "9000"},
               {"id": "con", "name": "Năm 2025", "mimeType": "application/vnd.google-apps.folder"}],
       "con": [{"id": "g1", "name": f"Biên bản Drive {DUOI}", "mimeType": "application/vnd.google-apps.document",
                "modifiedTime": "2026-12-10T10:00:00Z"},
               {"id": "x1", "name": "Phiếu khảo sát", "mimeType": "application/vnd.google-apps.form"}]}
NOI = {"f1": van_ban([f"Số: 77/KH-ĐĐ", "KẾ HOẠCH", f"Kế hoạch Drive {DUOI} năm học 2026-2027", "Nội dung."]),
       "g1": van_ban([f"Số: 78/BB-ĐĐ", "BIÊN BẢN", f"Biên bản Drive {DUOI} năm học 2026-2027", "Nội dung."])}
DA = {"jwt_dung": False}


class Drive(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _gui(self, b, kieu="application/json"):
        self.send_response(200); self.send_header("Content-Type", kieu); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        than = self.rfile.read(int(self.headers["Content-Length"])).decode()
        from urllib.parse import parse_qs
        jwt = parse_qs(than)["assertion"][0]
        dau, noi_dung, ky = jwt.split(".")
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        try:
            khoa.public_key().verify(base64.urlsafe_b64decode(ky + "=="), f"{dau}.{noi_dung}".encode(),
                                     padding.PKCS1v15(), hashes.SHA256())
            DA["jwt_dung"] = "drive.readonly" in base64.urlsafe_b64decode(noi_dung + "==").decode()
        except Exception:
            DA["jwt_dung"] = False
        self._gui(json.dumps({"access_token": "the-thu"}).encode())

    def do_GET(self):
        assert self.headers["Authorization"] == "Bearer the-thu"
        from urllib.parse import urlparse, parse_qs
        u = urlparse(self.path)
        if u.path == "/drive/v3/files":
            cha = re.search(r"'(\w+)' in parents", parse_qs(u.query)["q"][0]).group(1)
            return self._gui(json.dumps({"files": TEP.get(cha, [])}).encode())
        ma = u.path.split("/")[4]
        self._gui(NOI[ma], "application/octet-stream")


may = HTTPServer(("127.0.0.1", 8767), Drive)
threading.Thread(target=may.serve_forever, daemon=True).start()
t = bgh.get("/quan-ly-kho").text
kt('id="nut-drive"' in t and 'id="nut-drive" disabled' not in t, "Quản lý kho có nút Cập nhật từ Drive")
bgh.post("/quan-ly-kho/drive")
for _ in range(30):
    tt = bgh.get("/quan-ly-kho/drive/trang-thai").json()
    if not tt["dang_chay"]:
        break
    time.sleep(1)
print("      ", tt["thong_bao"], tt["loi"])
kt(DA["jwt_dung"], "Ký JWT tài khoản dịch vụ đúng (RS256, quyền chỉ đọc Drive)")
kt(tt["moi"] == 2 and tt["bo_qua"] == 1, "Lấy 2 tệp (kể cả trong thư mục con, Google Docs xuất ra Word), bỏ qua biểu mẫu")
cho_nap(bgh)
t = bgh.get("/ho-so-cua-toi").text
kt("77/KH-ĐĐ" in t and "78/BB-ĐĐ" in t, "Hai hồ sơ từ Drive đã vào kho và được đặt tên")
bgh.post("/quan-ly-kho/drive")
for _ in range(30):
    tt = bgh.get("/quan-ly-kho/drive/trang-thai").json()
    if not tt["dang_chay"]:
        break
    time.sleep(1)
kt(tt["moi"] == 0, "Bấm lần 2: không tải lại tệp chưa đổi")
may.shutdown()

print(f"\n{'XONG: tất cả đạt' if not loi else f'CÓ {loi} BƯỚC TRƯỢT'}")
sys.exit(1 if loi else 0)
