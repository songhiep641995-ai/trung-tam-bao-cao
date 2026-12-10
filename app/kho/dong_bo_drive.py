"""GĐ9 – Đồng bộ một thư mục Google Drive vào kho (đọc bằng chương trình, không qua Hermes).

Cài đặt (một lần, trên VPS):
  1. Google Cloud Console → tạo "tài khoản dịch vụ" (service account) → tải khóa JSON.
     Bật "Google Drive API" cho dự án đó.
  2. Chép tệp JSON vào VPS: /docker/hermes-agent-4ycr/web-data/kho-drive.json (web thấy là /data/kho-drive.json).
  3. Cô Linh chia sẻ thư mục hồ sơ trên Drive cho địa chỉ email của tài khoản dịch vụ (quyền Người xem).
  4. .env: DRIVE_TAI_KHOAN_DV=/data/kho-drive.json, DRIVE_THU_MUC_ID=<mã thư mục trong link Drive>.
Bấm "Cập nhật từ Drive" ở Quản lý kho: chương trình liệt kê cả thư mục con, tải tệp mới/đã sửa,
đưa vào hàng chờ nạp như tệp nộp tay (trùng nội dung thì bỏ qua). Google Docs/Sheets/Slides xuất ra docx/xlsx/pptx.
Chỉ đọc: chương trình không sửa, không xóa gì trên Drive.
"""
import base64
import json
import os
import threading
import time
import urllib.parse
import urllib.request

from . import csdl, nhan_tep

API = os.environ.get("DRIVE_API_URL", "https://www.googleapis.com/drive/v3")   # đổi được để chạy thử
XUAT = {"application/vnd.google-apps.document": (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
        "application/vnd.google-apps.spreadsheet": (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
        "application/vnd.google-apps.presentation": (
            "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx")}
THU_MUC = "application/vnd.google-apps.folder"

TRANG_THAI = {"dang_chay": False, "bat_dau": None, "xong_luc": None, "da_xem": 0, "moi": 0, "trung": 0,
              "bo_qua": 0, "loi": [], "thong_bao": ""}
_KHOA = threading.Lock()


def da_cai() -> bool:
    p = os.environ.get("DRIVE_TAI_KHOAN_DV", "")
    return bool(p and os.path.isfile(p) and os.environ.get("DRIVE_THU_MUC_ID"))


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _the_truy_cap() -> str:
    """Đổi khóa tài khoản dịch vụ lấy mã truy cập 1 giờ (JWT ký RS256)."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    with open(os.environ["DRIVE_TAI_KHOAN_DV"]) as f:
        tk = json.load(f)
    bay_gio = int(time.time())
    dau = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    than = _b64(json.dumps({"iss": tk["client_email"], "scope": "https://www.googleapis.com/auth/drive.readonly",
                            "aud": tk.get("token_uri", "https://oauth2.googleapis.com/token"),
                            "iat": bay_gio, "exp": bay_gio + 3600}).encode())
    khoa = serialization.load_pem_private_key(tk["private_key"].encode(), password=None)
    chu_ky = _b64(khoa.sign(f"{dau}.{than}".encode(), padding.PKCS1v15(), hashes.SHA256()))
    du_lieu = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                      "assertion": f"{dau}.{than}.{chu_ky}"}).encode()
    with urllib.request.urlopen(tk.get("token_uri", "https://oauth2.googleapis.com/token"), du_lieu, timeout=30) as r:
        return json.load(r)["access_token"]


def _get(url: str, the: str, giay: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {the}"})
    with urllib.request.urlopen(req, timeout=giay) as r:
        return r.read()


def _liet_ke(the: str, thu_muc: str, duong: str = "", sau: int = 0):
    """Mọi tệp trong thư mục và thư mục con (tối đa 6 tầng)."""
    trang = None
    while True:
        q = {"q": f"'{thu_muc}' in parents and trashed=false", "pageSize": "1000",
             "fields": "nextPageToken,files(id,name,mimeType,md5Checksum,modifiedTime,size)",
             "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
        if trang:
            q["pageToken"] = trang
        kq = json.loads(_get(f"{API}/files?{urllib.parse.urlencode(q)}", the))
        for f in kq.get("files", []):
            if f["mimeType"] == THU_MUC:
                if sau < 6:
                    yield from _liet_ke(the, f["id"], f"{duong}{f['name']}/", sau + 1)
            else:
                f["duong"] = duong
                yield f
        trang = kq.get("nextPageToken")
        if not trang:
            break


def _da_dong_bo(c, f) -> bool:
    r = c.execute("SELECT phien_ban FROM drive_tep WHERE id=?", (f["id"],)).fetchone()
    return bool(r and r[0] == (f.get("md5Checksum") or f.get("modifiedTime")))


def _chay(toi):
    tt = TRANG_THAI
    try:
        the = _the_truy_cap()
        pham_vi = os.environ.get("DRIVE_PHAM_VI", "rieng")
        for f in _liet_ke(the, os.environ["DRIVE_THU_MUC_ID"]):
            tt["da_xem"] += 1
            with csdl.ket_noi() as c:
                if _da_dong_bo(c, f):
                    continue
            ten = f["name"]
            try:
                if f["mimeType"] in XUAT:
                    kieu, duoi = XUAT[f["mimeType"]]
                    du_lieu = _get(f"{API}/files/{f['id']}/export?mimeType={urllib.parse.quote(kieu)}", the)
                    ten += duoi
                elif f["mimeType"].startswith("application/vnd.google-apps."):
                    tt["bo_qua"] += 1          # biểu mẫu, bản vẽ, lối tắt... không tải được
                    continue
                else:
                    if int(f.get("size") or 0) > nhan_tep.CO_TOI_DA:
                        tt["bo_qua"] += 1
                        continue
                    du_lieu = _get(f"{API}/files/{f['id']}?alt=media&supportsAllDrives=true", the, 300)
                ho_so_id, moi = nhan_tep.luu(ten, du_lieu, toi, pham_vi=pham_vi, nguon="drive",
                                             link=f"https://drive.google.com/file/d/{f['id']}/view")
                tt["moi" if moi else "trung"] += 1
                with csdl.ket_noi() as c:
                    c.execute("INSERT OR REPLACE INTO drive_tep (id, ten, duong, phien_ban, ho_so_id, luc) VALUES (?,?,?,?,?,?)",
                              (f["id"], f["name"], f["duong"], f.get("md5Checksum") or f.get("modifiedTime"), ho_so_id,
                               time.time()))
            except nhan_tep.TuChoi:
                tt["bo_qua"] += 1
            except Exception as e:  # một tệp lỗi không làm dừng cả lượt
                tt["loi"].append(f"{f['duong']}{ten}: {e}"[:200])
        tt["thong_bao"] = (f"Xong: xem {tt['da_xem']} tệp, thêm {tt['moi']} hồ sơ mới, {tt['trung']} trùng,"
                           f" bỏ qua {tt['bo_qua']}, lỗi {len(tt['loi'])}.")
    except Exception as e:
        tt["thong_bao"] = f"Không đồng bộ được: {e}"
    finally:
        tt["dang_chay"] = False
        tt["xong_luc"] = time.time()
        csdl.ghi_thao_tac(toi, "drive", None, tt["thong_bao"])


def bat_dau(toi) -> str:
    if not da_cai():
        return "Chưa cài Drive trên máy chủ (thiếu DRIVE_TAI_KHOAN_DV hoặc DRIVE_THU_MUC_ID)."
    with _KHOA:
        if TRANG_THAI["dang_chay"]:
            return "Đang cập nhật từ Drive, chờ lượt này xong."
        TRANG_THAI.update(dang_chay=True, bat_dau=time.time(), xong_luc=None, da_xem=0, moi=0, trung=0, bo_qua=0,
                          loi=[], thong_bao="Đang cập nhật…")
    threading.Thread(target=_chay, args=(dict(toi),), daemon=True).start()
    return "Đã bắt đầu cập nhật từ Drive. Tệp mới sẽ hiện trong kho sau ít phút."
