"""Khâu 1 – nhận tệp: tải lên hoặc đường link.

- Chỉ nhận các loại tệp hồ sơ thường gặp, kiểm cả NỘI DUNG chứ không chỉ đuôi (tệp .exe đổi đuôi .pdf bị chặn).
- Tối đa 50 MB mỗi tệp.
- Tính dấu vân tay SHA-256: tệp đã có trong kho (dù tên khác) thì không lưu lần hai.
- Tệp được đặt vào /data/kho/moi/<số hồ sơ><đuôi> và chờ thợ nạp xử lý.
"""
import hashlib
import ipaddress
import os
import socket
from urllib.parse import urljoin, urlparse, unquote

import httpx

from . import csdl

CO_TOI_DA = 50 * 1024 * 1024
CO_TOI_DA_LINK = 20 * 1024 * 1024

# đuôi -> các "chữ ký" đầu tệp hợp lệ (None = tệp chữ, không có chữ ký)
LOAI_TEP = {
    ".docx": [b"PK\x03\x04"], ".xlsx": [b"PK\x03\x04"], ".pptx": [b"PK\x03\x04"],
    ".pdf": [b"%PDF"],
    ".doc": [b"\xd0\xcf\x11\xe0"], ".xls": [b"\xd0\xcf\x11\xe0"], ".ppt": [b"\xd0\xcf\x11\xe0"],
    ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"], ".png": [b"\x89PNG"],
    ".tif": [b"II*\x00", b"MM\x00*"], ".tiff": [b"II*\x00", b"MM\x00*"],
    ".txt": None, ".md": None, ".csv": None, ".html": None, ".htm": None,
}
NHAN_CHO_NGUOI_DUNG = "Word, Excel, PowerPoint, PDF, ảnh (JPG, PNG, TIFF), tệp chữ"


class TuChoi(ValueError):
    """Tệp không nhận được; thông điệp viết cho người dùng đọc."""


def kiem_tra(ten: str, du_lieu: bytes) -> str:
    duoi = os.path.splitext(ten)[1].lower()
    if duoi not in LOAI_TEP:
        raise TuChoi(f"Không nhận loại tệp {duoi or '(không có đuôi)'}. Kho nhận: {NHAN_CHO_NGUOI_DUNG}.")
    if not du_lieu:
        raise TuChoi("Tệp rỗng.")
    if len(du_lieu) > CO_TOI_DA:
        raise TuChoi("Tệp quá lớn (tối đa 50 MB).")
    chu_ky = LOAI_TEP[duoi]
    if chu_ky and not any(du_lieu.startswith(k) for k in chu_ky):
        raise TuChoi(f"Nội dung không phải tệp {duoi} (tệp hỏng hoặc bị đổi đuôi).")
    if chu_ky is None and b"\x00" in du_lieu[:4096]:
        raise TuChoi(f"Nội dung không phải tệp chữ {duoi}.")
    return duoi


def ten_sach(ten: str) -> str:
    ten = os.path.basename((ten or "").replace("\\", "/")).strip()
    return "".join(ch for ch in ten if ch.isprintable())[:200] or "tep"


def luu(ten_goc: str, du_lieu: bytes, toi, pham_vi: str = "rieng", nguon: str = "tai_len",
        link: str | None = None) -> tuple[int, bool]:
    """Lưu một tệp vào hàng chờ nạp. Trả về (số hồ sơ, True nếu mới / False nếu trùng hồ sơ đã có)."""
    ten_goc = ten_sach(ten_goc)
    duoi = kiem_tra(ten_goc, du_lieu)
    sha = hashlib.sha256(du_lieu).hexdigest()
    cu = csdl.tim_theo_sha(sha)
    if cu:
        return cu["id"], False
    ho_so_id = csdl.them_ho_so(
        ten_goc=ten_goc, duoi=duoi, sha256=sha, co_byte=len(du_lieu), nguon=nguon, link=link,
        nguoi_nop=toi["id"], ten_nguoi_nop=toi["ho_ten"], to_chuyen_mon=toi["to_chuyen_mon"] or "",
        pham_vi=pham_vi if pham_vi in csdl.PHAM_VI else "rieng", duong_dan="moi/tam")
    tuong_doi = f"moi/{ho_so_id}{duoi}"
    with open(csdl.duong_dan_that(tuong_doi), "wb") as f:
        f.write(du_lieu)
    csdl.cap_nhat(ho_so_id, duong_dan=tuong_doi)
    return ho_so_id, True


# ---------- đường link ----------

LOAI_THEO_KIEU = {"text/html": ".html", "application/pdf": ".pdf", "text/plain": ".txt", "text/csv": ".csv",
                  "image/jpeg": ".jpg", "image/png": ".png",
                  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
                  "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx"}


def _dia_chi_an_toan(url: str):
    """Chỉ cho tải trang công khai trên Internet: chặn địa chỉ nội bộ (VPS, Hermes, mạng LAN)."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise TuChoi("Đường link phải bắt đầu bằng http:// hoặc https://")
    if os.environ.get("KHO_LINK_NOI_BO") == "1":   # chỉ dùng khi chạy thử trên máy
        return
    try:
        cac_ip = {ai[4][0] for ai in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))}
    except socket.gaierror:
        raise TuChoi(f"Không tìm thấy trang {u.hostname}.")
    for ip in cac_ip:
        d = ipaddress.ip_address(ip.split("%")[0])
        if not d.is_global:
            raise TuChoi("Không tải từ địa chỉ nội bộ.")


def tai_link(url: str) -> tuple[str, bytes]:
    """Tải nội dung một đường link. Trả về (tên tệp, nội dung)."""
    url = url.strip()
    with httpx.Client(timeout=20, follow_redirects=False, headers={"User-Agent": "KhoHoSo/1.0"}) as c:
        for _ in range(4):
            _dia_chi_an_toan(url)
            with c.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                if r.status_code != 200:
                    raise TuChoi(f"Trang trả lỗi {r.status_code}.")
                du_lieu = b""
                for khuc in r.iter_bytes():
                    du_lieu += khuc
                    if len(du_lieu) > CO_TOI_DA_LINK:
                        raise TuChoi("Trang quá lớn (tối đa 20 MB).")
                kieu = r.headers.get("content-type", "").split(";")[0].strip().lower()
                break
        else:
            raise TuChoi("Đường link chuyển hướng quá nhiều lần.")
    u = urlparse(url)
    ten = unquote(os.path.basename(u.path.rstrip("/"))) or u.hostname
    duoi = os.path.splitext(ten)[1].lower()
    if duoi not in LOAI_TEP or (duoi in (".html", ".htm") and kieu != "text/html"):
        duoi = LOAI_THEO_KIEU.get(kieu)
        if not duoi:
            raise TuChoi(f"Link không phải trang web hay tệp hồ sơ (kiểu {kieu or 'không rõ'}).")
        ten = os.path.splitext(ten)[0] + duoi
    return ten, du_lieu
