"""Mục "Làm báo cáo" (28/12): một cửa cho mọi mẫu báo cáo.

Thầy cô thả một tệp vào; chương trình nhìn cấu trúc tệp để chọn cách làm, người dùng không phải biết trước loại mẫu:
  - Word có bảng tiêu chí (Tiêu chí x.y | Mức n | nội dung), vd Thông tư 57: mẫu dài, chia theo từng tiêu chí
    → luồng tự đánh giá (tu_danh_gia): tách ý, tìm minh chứng, viết, chỗ thiếu/lệch để trống.
  - Word/Excel còn lại: mẫu điền → luồng mẫu (bao_cao_mau + dien_mau): AI đọc từng chỗ cần điền, lấy số, viết nhận xét.
  - PDF, Google Form: chưa nhận (sẽ thêm).
Không gọi AI ở bước nhận tệp. Danh sách chung gộp cả hai luồng, mỗi dòng có một câu nói mẫu đòi gì.
"""
import io
import json
import os
import re
import time

from . import bao_cao_mau as bcm, csdl, dien_mau, tu_danh_gia as tdg

RE_THONG_TU = re.compile(r"Thông\s*tư\s*(?:số\s*)?:?\s*(\d{1,3}/\d{4}/TT-[A-ZĐ]+)", re.I)


def ten_van_ban(du_lieu: bytes, ten_tep: str, ten: str = "") -> str:
    """Tên văn bản để nhóm tiêu chí: thầy cô ghi > số thông tư đọc trong tệp > tên tệp."""
    if ten.strip():
        return ten.strip()[:120]
    try:
        from docx import Document
        doc = Document(io.BytesIO(du_lieu))
        for p in doc.paragraphs[:80]:
            m = RE_THONG_TU.search(p.text)
            if m:
                return f"Thông tư {m.group(1).upper()}"
    except Exception:
        pass
    return os.path.splitext(os.path.basename(ten_tep))[0][:120] or "Văn bản"


def nhan(ten: str, ten_tep: str, du_lieu: bytes, nguoi: str, nam_hoc: str = "", ky_tu: str = "", ky_den: str = "",
         ten_hd: str = "", chu_hd: str = "", ghi_chu: str = "", co_ai: bool = True) -> tuple[str, str]:
    """Nhận một mẫu. Trả (đường dẫn trang tiếp theo, lời báo). Mẫu điền thì bắt đầu cho AI đọc ngay (chạy nền)."""
    duoi = os.path.splitext((ten_tep or "").lower())[1]
    if duoi == ".pdf":
        raise ValueError("Web chưa nhận PDF (sẽ thêm). Tạm thời: mở PDF bằng Word, Lưu thành .docx rồi thả lại.")
    if duoi not in (".docx", ".xlsx"):
        raise ValueError("Mẫu cần là tệp Word (.docx) hoặc Excel (.xlsx). Tệp .doc/.xls cũ: mở bằng Word/Excel, Lưu thành .docx/.xlsx.")
    if duoi == ".docx":
        try:
            cac = tdg.doc_thong_tu(du_lieu)
        except ValueError:
            cac = {}
        if cac:                                   # mẫu dài theo tiêu chí: chia phần
            vb = ten_van_ban(du_lieu, ten_tep, ten)
            bao = tdg.them_thong_tu(vb, du_lieu, nguoi)
            return f"/bao-cao/thong-tu?vb={_ma_url(vb)}", bao
    if not co_ai:
        raise ValueError("Chưa bật AI: quản trị dán khóa ở trang Cài đặt AI.")
    if ghi_chu.strip():
        chu_hd = (f"Ghi chú của Ban giám hiệu: {ghi_chu.strip()[:500]}\n\n" + (chu_hd or "")).strip()
    mau_id = bcm.tao(ten.strip(), ten_tep, du_lieu, nguoi, nam_hoc, ky_tu, ky_den, "", "", ten_hd, chu_hd)
    bcm.bat_dau_doc(mau_id)
    return f"/mau-bao-cao/{mau_id}", "Đã nhận mẫu. AI đang đọc xem mẫu đòi gì."


def _ma_url(s: str) -> str:
    from urllib.parse import quote
    return quote(s)


# ---------- danh sách chung ----------

def _doi_gi_mau(m: dict) -> str:
    loai = "Word" if m["duoi"] == ".docx" else "Excel"
    if m["trang_thai"] == "dang_doc":
        return f"Mẫu {loai}, AI đang đọc"
    if m["trang_thai"] == "loi":
        return f"Mẫu {loai}"
    phan = [f"{m['can_dien'] - m['nhan_xet']} chỗ số liệu"]
    if m["nhan_xet"]:
        phan.append(f"{m['nhan_xet']} đoạn nhận xét")
    return f"Mẫu {loai}, AI thấy cần " + ", ".join(phan)


def danh_sach() -> list[dict]:
    """Mỗi dòng: ten, doi_gi, tinh_trang (chữ), mau (xanh/cam/tim/xam/do), phu (dòng nhỏ), nut (chữ), nut_chinh, link, luc (để xếp)."""
    ra = []
    for m in bcm.danh_sach():
        cac = dien_mau.cac_ky(m["id"])
        nhap = next((b for b in cac if b["trang_thai"] != "da_luu"), None)
        luu = [b for b in cac if b["trang_thai"] == "da_luu"]
        link, phu, chinh = f"/mau-bao-cao/{m['id']}", "", True
        if m["trang_thai"] == "dang_doc":
            tt, mau, phu, nut = "AI đang đọc mẫu", "tim", m["buoc"] or "", ""
        elif m["trang_thai"] == "loi":
            tt, mau, phu, nut = "Lỗi khi đọc", "do", (m["loi"] or "")[:90], "Xem"
        elif m["trang_thai"] == "cho_duyet":
            tt, mau, nut = "Chờ duyệt cách lấy số", "cam", "Xem"
            phu = f"{m['can_xem']} chỗ AI chưa chắc" if m["can_xem"] else ""
        elif nhap:
            link, phu = f"/bao-cao-ky/{nhap['id']}", bcm.ten_ky(dien_mau.ky_cua(nhap, m))
            kt = dien_mau.kiem_tra(dien_mau.cac_o(nhap["id"]))
            trong = len(kt["trong"]) + kt["nx"] - kt["nx_co"]
            if nhap["trang_thai"] == "dang_viet":
                tt, mau, nut, chinh = "AI đang viết nhận xét", "tim", "Xem", False
            elif trong:
                tt, mau, nut = f"Còn {trong} chỗ trống", "cam", "Điền tiếp"
            else:
                tt, mau, nut = "Đã điền đủ, chờ lưu", "cam", "Xem"
        elif luu:
            ngay = time.strftime("%d/%m/%Y", time.gmtime((luu[0]["duyet_luc"] or luu[0]["tao_luc"]) + 7 * 3600))   # giờ VN
            tt, mau, nut, chinh, link = f"Đã lưu {ngay}", "xanh", "Làm kỳ sau", False, link + "#lam"
        else:
            tt, mau, nut, link = "Sẵn sàng điền", "xanh", "Điền mẫu", link + "#lam"
        ra.append({"ten": m["ten"], "doi_gi": _doi_gi_mau(m), "tinh_trang": tt, "mau": mau, "phu": phu, "nut": nut,
                   "nut_chinh": chinh, "link": link, "luc": m["duyet_luc"] or m["tao_luc"] or 0})
    nhom = {}
    for t in tdg.danh_sach():
        nhom.setdefault(t["van_ban"], []).append(t)
    for vb, cac in nhom.items():
        lam = [l for t in cac for l in t["lam"]]
        xong = sum(1 for t in cac if t["lam"])
        luu = sum(1 for l in lam if l.get("ho_so_id"))
        nut, chinh = "Làm tiếp", True
        if any(l["trang_thai"] == "ban" for l in lam):
            tt, mau = "AI đang làm", "tim"
        elif not xong:
            tt, mau, nut = "Chưa làm phần nào", "xam", "Bắt đầu"
        elif luu == len(cac):
            tt, mau, nut, chinh = "Đã lưu cả báo cáo", "xanh", "Xem", False
        else:
            tt, mau = f"Đã làm {xong} trong {len(cac)} tiêu chí", "cam"
        ra.append({"ten": vb, "doi_gi": f"Thông tư, chia thành {len(cac)} tiêu chí", "tinh_trang": tt, "mau": mau,
                   "phu": f"{luu} tiêu chí đã lưu kho" if luu and luu < len(cac) else "", "nut": nut, "nut_chinh": chinh,
                   "link": f"/bao-cao/thong-tu?vb={_ma_url(vb)}",
                   "luc": max([l.get("tao_luc") or 0 for l in lam] + [t.get("tao_luc") or 0 for t in cac])})
    ra.sort(key=lambda r: -(r["luc"] or 0))
    return ra


# ---------- "Mẫu này đòi gì": chương trình gom theo mục từ cách AI đã đọc từng chỗ, không gọi AI thêm ----------

def doi_gi(mau_id: int) -> list[dict]:
    """Mỗi nhóm (mục trong mẫu): ten, vi_du (vài chỗ cần điền), tinh_trang (co/lech/trong/ai_viet), ghi (lấy từ đâu / vì sao)."""
    ra, theo_muc = [], {}
    for o in bcm.cac_o(mau_id):
        if o["nguon"] == "bo_qua":
            continue
        theo_muc.setdefault(o["muc"] or "Các chỗ khác", []).append(o)
    for muc, ds in theo_muc.items():
        nguon = sorted({bcm.NGUON[o["nguon"]] for o in ds if o["nguon"] in ("du_lieu", "su_kien", "chi_so", "kho")})
        lech = [o for o in ds if o["loi_thu"] and "khác nhau" in o["loi_thu"]]
        loi = [o for o in ds if o["loi_thu"] and o not in lech and o["nguon"] not in ("tay", "nhan_xet")]
        tay = [o for o in ds if o["nguon"] == "tay"]
        nx = [o for o in ds if o["nguon"] == "nhan_xet"]
        so = [o for o in ds if o["nguon"] not in ("tay", "nhan_xet")]
        if lech:
            tt, ghi = "lech", "Hai nguồn ghi khác nhau ở " + ", ".join(_ngan(o["nhan"]) for o in lech[:2])
        elif so and not (loi or tay):
            tt, ghi = "co", "Có đủ"
        elif so:
            tt, ghi = "mot_phan", f"Có {len(so) - len(loi)}/{len(so) + len(tay)} chỗ · còn trống: " + \
                ", ".join(_ngan(o["nhan"]) for o in (loi + tay)[:2])
        elif nx and not tay:
            tt, ghi = "ai_viet", "AI viết từ chính số liệu đã điền, không thêm số"
        else:
            tt, ghi = "trong", "Không thấy trong Tủ Mây: để trống cho BGH điền"
        vi_du = [_ngan(o["nhan"]) for o in ds if o["nguon"] != "nhan_xet"]
        vi_du = [v for v in dict.fromkeys(vi_du) if len(v) > 3 and not v.startswith("(")]
        if nx:
            vi_du.append(f"{len(nx)} đoạn nhận xét")
        ra.append({"ten": muc, "vi_du": ", ".join(vi_du)[:160],
                   "so_cho": len(ds), "tinh_trang": tt, "ghi": ghi, "nguon": " · ".join(nguon)})
    return ra


def _ngan(nhan: str) -> str:
    return re.sub(r"\s+", " ", (nhan or "").split("|")[0]).strip(" :.–-")[:50]


def lua_chon_lech(loi: str) -> list[str]:
    """Từ lời lỗi "hai hồ sơ ghi hai số khác nhau (a; b): ..." lấy các giá trị để BGH chọn."""
    m = re.search(r"khác nhau \(([^)]+)\)", loi or "")
    return [x.strip() for x in m.group(1).split(";") if x.strip()] if m else []


def can_bgh(o: dict) -> tuple[str, str] | None:
    """Chỗ BGH cần xem trong bản nháp và vì sao. None: không cần xem."""
    if o["sua_tay"]:
        return None
    if o["nguon"] == "nhan_xet":
        if not o["gia_tri"]:
            return "do", "Đoạn nhận xét còn trống"
        return ("cam", "Số trong đoạn này không khớp bảng: " + o["canh_bao"][:120]) if o["canh_bao"] else None
    if lua_chon_lech(o["loi"]):
        return "cam", "Hai nguồn ghi khác nhau: " + " hay ".join(lua_chon_lech(o["loi"])) + ". Để trống tới khi BGH chọn"
    if o["loi"]:
        return "do", "Để trống: " + o["loi"][:140]
    if not o["gia_tri"]:
        return "do", "Để trống: không thấy trong Tủ Mây" if o["nguon"] == "tay" else "Để trống: chưa lấy được số"
    if o["canh_bao"]:
        return "cam", o["canh_bao"][:140]
    return None
