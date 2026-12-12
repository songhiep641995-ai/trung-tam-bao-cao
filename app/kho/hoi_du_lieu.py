"""Bé Mây trả lời câu hỏi về dữ liệu trường (học sinh, giáo viên, lớp).

Cách làm (đúng con số, không để AI tự đếm):
  1. Chương trình đọc câu hỏi, so với các giá trị THẬT đang có trong bảng (tên lớp, khối, dân tộc...)
     để dựng điều kiện lọc {bang, loc, nhom}. Đa số câu hỏi xong ở bước này, dưới 1 giây, không gọi AI.
  2. Câu khó (chương trình không chắc) mới gửi AI: AI chỉ nhận TÊN CỘT + các GIÁ TRỊ có thể chọn
     (vd "Kinh, Tày, Nùng"), không nhận dòng dữ liệu nào, rồi trả về điều kiện lọc dạng JSON.
  3. Chương trình đếm trong CSDL (du_lieu_truong.dem) và viết câu trả lời kèm nguồn.
Luôn trả đúng con số (anh dặn 12/12: báo cáo phải có số); danh sách mã HS chỉ BGH/quản trị xem.
"""
import json
import re
import time
import unicodedata
from datetime import date

from . import ai, du_lieu_truong as dlt
from .chu import bo_dau

TU_HS = re.compile(r"\b(hoc sinh|hs|em|tre|be)\b")
TU_GV = re.compile(r"\b(giao vien|gv|thay|co giao|can bo|nhan vien)\b")
TU_HOI = re.compile(r"\b(so (hoc sinh|hs|em|giao vien|gv|lop)|bao nhieu|so luong|tong so|may|dem|thong ke|ti le|ty le|danh sach|liet ke|la ai|ai la|gom nhung|theo)\b")
TU_NHOM = {"khoi": r"(theo|tung|moi|cac) khoi", "lop": r"(theo|tung|moi|cac) lop",
           "gioi_tinh": r"(theo|tung) gioi", "dan_toc": r"(theo|tung|cac) dan toc",
           "mon_day": r"(theo|tung) mon", "trinh_do": r"(theo|tung) trinh do", "hop_dong": r"(theo|tung) (loai )?hop dong",
           "vi_tri": r"(theo|tung) vi tri", "nam_sinh": r"(theo|tung) nam sinh", "diem_truong": r"(theo|tung) diem truong",
           "ma_dia_phuong": r"(theo|tung) (ma )?dia phuong", "phuong_xa": r"(theo|tung) (phuong|xa)"}


def nam_hoc_hien_tai() -> str:
    h = date.today()
    n = h.year if h.month >= 8 else h.year - 1
    return f"{n}-{n + 1}"


def _nam_hoc(cau_kd: str) -> str:
    m = re.search(r"(20\d\d)\s*[-–]\s*(20\d\d)", cau_kd)
    if m:
        return f"{m[1]}-{m[2]}"
    co = dlt.cac_nam_hoc()
    hien = nam_hoc_hien_tai()
    return hien if hien in co or not co else co[0]


def co_du_lieu() -> bool:
    return bool(dlt.cac_nam_hoc())


def la_cau_du_lieu(cau: str) -> bool:
    k = bo_dau(cau)
    return bool(TU_HOI.search(k) and (TU_HS.search(k) or TU_GV.search(k) or re.search(r"\b(lop|khoi|chu nhiem|gvcn)\b", k)))


def _co_dau(s: str) -> bool:
    return bo_dau(s) != s.lower().replace("đ", "d")


def _khop_gia_tri(cau: str, gia_tri: list[str], toi_thieu: int = 2) -> list[str]:
    """Giá trị nào của cột xuất hiện nguyên chữ trong câu hỏi, không phân biệt hoa thường.
    Câu gõ có dấu thì so CÓ DẤU ("Tân Hòa" không được khớp dân tộc "Hoa"); câu gõ không dấu mới so không dấu."""
    co_dau = _co_dau(cau)
    cau = unicodedata.normalize("NFC", cau.lower()) if co_dau else bo_dau(cau)
    ra = []
    for g in gia_tri:
        k = unicodedata.normalize("NFC", g.lower().strip()) if co_dau else bo_dau(g).strip()
        if len(k) >= toi_thieu and re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", cau):
            ra.append(g)
    return ra


def phan_tich(cau: str, nam_hoc: str) -> dict | None:
    """Dựng {bang, loc, nhom, hoi_gvcn} bằng quy tắc. Không chắc thì trả None (để AI giúp)."""
    k = bo_dau(cau)
    thuong = cau.lower()
    gvcn = bool(re.search(r"\b(gvcn|chu nhiem)\b", k))
    if TU_GV.search(k) and not re.search(r"\b(hoc sinh|hs|em)\b", k) and not gvcn:
        bang = "giao_vien"
    elif re.search(r"\b(bao nhieu|may|so) lop\b", k):
        bang = "lop"
    else:
        bang = "hoc_sinh"
    gt = dlt.gia_tri(bang, nam_hoc)
    loc, da_hieu, nhan = {}, False, {}
    # lớp: "3A", "lớp 3a" (chỉ nhận tên lớp có thật trong bảng)
    if bang == "lop":
        lop_co = [r["ten_lop"] for r in dlt.danh_sach("lop", nam_hoc, 1, 500)["hang"]]
    else:
        lop_co = gt.get("lop") or []
    lop_hoi = _khop_gia_tri(k, lop_co, 2)   # tên lớp: so không dấu
    if lop_hoi and bang != "lop":
        loc["lop"], da_hieu = lop_hoi, True
    # khối: "khối 3"
    m = re.findall(r"khoi\s*(\d)", k)
    if m and "khoi" in gt:
        ds = [g for g in gt["khoi"] if re.sub(r"\D", "", g) in m]
        if ds:
            loc["khoi"], da_hieu = ds, True
    # giới tính: "nam" phải gõ không dấu đúng chữ (khác "năm")
    if "gioi_tinh" in gt:
        muon = set()
        if re.search(r"(?<!\w)nữ(?!\w)", thuong) or re.search(r"\b(nu|gai)\b", k):
            muon.add("nu")
        if re.search(r"(?<!\w)nam(?!\w)", thuong) or re.search(r"\btrai\b", k):
            muon.add("nam")
        ds = [g for g in gt["gioi_tinh"] if bo_dau(g).strip() in muon]
        if ds and len(muon) == 1:
            loc["gioi_tinh"], da_hieu = ds, True
    # dân tộc
    if "dan_toc" in gt:
        if re.search(r"dan toc thieu so|thieu so", k):
            ds = [g for g in gt["dan_toc"] if bo_dau(g) != "kinh"]
            loc["dan_toc"], da_hieu = ds or ["(không có)"], True
            nhan["dan_toc"] = "dân tộc thiểu số"
        else:
            ds = _khop_gia_tri(cau, gt["dan_toc"], 3)
            if ds:
                loc["dan_toc"], da_hieu = ds, True
    # các cột còn lại: giá trị nào có trong câu (trạng thái, mã địa phương, phường/xã, môn dạy, điểm trường...)
    for cot, ds_gt in gt.items():
        if cot in ("lop", "khoi", "gioi_tinh", "dan_toc") or cot in loc:
            continue
        ds = _khop_gia_tri(cau, ds_gt, 4)
        if ds:
            loc[cot], da_hieu = ds, True
    nhom = [c for c, mau in TU_NHOM.items() if c in dlt.COT_DEM[bang] and re.search(mau, k)][:2]
    # câu chỉ hỏi chung "trường có bao nhiêu học sinh/giáo viên/lớp" cũng là đã hiểu
    if not da_hieu and not nhom and not gvcn:
        chung = re.search(r"\b(tong so|toan truong|ca truong|truong (co|minh))\b", k) or re.fullmatch(
            r"\s*(co )?(bao nhieu|so luong|tong so) (hoc sinh|hs|giao vien|gv|lop)\s*\??\s*", k)
        if not chung:
            return None
    return {"bang": bang, "loc": loc, "nhom": nhom, "hoi_gvcn": lop_hoi if gvcn else [], "nhan": nhan}


LOI_NHAC_AI = """Bạn chuyển câu hỏi về dữ liệu trường tiểu học thành điều kiện lọc. KHÔNG tự đếm, KHÔNG bịa giá trị.
Bảng và cột (chỉ chọn trong danh sách giá trị đã cho):
{luoc_do}
Câu hỏi: "{cau}"
Trả về đúng một JSON: {{"bang": "hoc_sinh|giao_vien|lop", "loc": {{"<cột>": ["<giá trị>"]}}, "nhom": ["<cột>"], "hoi_gvcn": ["<tên lớp>"], "khong_hieu": false}}
Nếu câu hỏi không hỏi về các bảng này hoặc cần cột không có, trả {{"khong_hieu": true, "ly_do": "<ngắn gọn>"}}."""


def phan_tich_ai(cau: str, nam_hoc: str) -> tuple[dict | None, dict]:
    luoc = []
    for b in dlt.BANG:
        gt = dlt.gia_tri(b, nam_hoc)
        cot = "; ".join(f"{c} ({dlt.BANG[b][c]}): {', '.join(v[:30]) or '…'}" for c, v in gt.items())
        luoc.append(f"- {b}: {cot}")
    van_ban, tt = ai.goi(LOI_NHAC_AI.format(luoc_do="\n".join(luoc), cau=cau.replace('"', "'")))
    j = ai.lay_json(van_ban)
    if j.get("khong_hieu") or j.get("bang") not in dlt.BANG:
        return None, {**tt, "ly_do": j.get("ly_do", "")}
    gt = dlt.gia_tri(j["bang"], nam_hoc)
    loc = {}
    for c, v in (j.get("loc") or {}).items():
        v = v if isinstance(v, list) else [v]
        hop = [x for x in v if c in gt and bo_dau(str(x)) in {bo_dau(y) for y in gt[c]}]
        if hop:                    # giá trị AI bịa ra (không có trong bảng) thì bỏ
            loc[c] = hop
    nhom = [c for c in (j.get("nhom") or []) if c in dlt.COT_DEM[j["bang"]]][:2]
    return {"bang": j["bang"], "loc": loc, "nhom": nhom, "hoi_gvcn": [str(x) for x in (j.get("hoi_gvcn") or [])][:5]}, tt


def _mo_ta_loc(bang: str, loc: dict, nhan: dict | None = None) -> str:
    """{"lop": ["3A"], "gioi_tinh": ["Nữ"]} -> "Lớp 3A, nữ"."""
    phan = []
    for c, v in loc.items():
        gt = ", ".join(v)
        if nhan and c in nhan:
            phan.append(nhan[c])
        elif c == "gioi_tinh":
            phan.append(gt.lower())
        else:
            ten = "lớp" if c == "lop" else dlt.BANG[bang].get(c, c).lower()
            phan.append(gt if bo_dau(gt).startswith(bo_dau(ten)) else f"{ten} {gt}")
    return ", ".join(phan)


def tra_loi(cau: str, la_quan_ly: bool, dung_ai: bool = False) -> dict | None:
    """None = không phải câu về dữ liệu trường (để kho hồ sơ trả lời).
    {"trang_thai": "can_ai"} = có vẻ là câu dữ liệu nhưng chương trình chưa hiểu chắc."""
    if not co_du_lieu() or not la_cau_du_lieu(cau):
        return None
    t0 = time.perf_counter()
    nam_hoc = _nam_hoc(bo_dau(cau))
    pt, tt = phan_tich(cau, nam_hoc), {}
    if pt is None:
        if not dung_ai:
            return {"trang_thai": "can_ai", "nam_hoc": nam_hoc}
        try:
            pt, tt = phan_tich_ai(cau, nam_hoc)
        except ai.LoiAI as e:
            return {"trang_thai": "ai_ban", "nam_hoc": nam_hoc, "loi": str(e)}
        if pt is None:
            return {"trang_thai": "khong_hieu", "nam_hoc": nam_hoc, "ly_do": tt.get("ly_do", "")}
    bang = pt["bang"]
    lan = dlt.tong_quan(nam_hoc).get(bang)
    if not lan:
        return {"trang_thai": "chua_nap", "nam_hoc": nam_hoc, "bang": dlt.TEN_BANG[bang]}
    kq = dlt.dem(bang, nam_hoc, pt["loc"], pt["nhom"])   # anh dặn 12/12: luôn trả số thật
    goc_loc = {c: v for c, v in pt["loc"].items() if c in ("lop", "khoi")}
    if goc_loc == pt["loc"]:
        goc_loc = {}
    tong_goc = dlt.dem(bang, nam_hoc, goc_loc)["tong"]
    noi_goc = _mo_ta_loc(bang, goc_loc) or "toàn trường"
    gvcn = []
    for l in pt["hoi_gvcn"]:
        for r in dlt.danh_sach("lop", nam_hoc, 1, 5, {"ten_lop": l})["hang"]:
            gvcn.append({"lop": r["ten_lop"], "gvcn": r["gvcn"] or "(chưa ghi)"})
    don_vi = {"hoc_sinh": "em", "giao_vien": "giáo viên", "lop": "lớp"}[bang]
    tong = f"{kq['tong']}"
    mo_ta = _mo_ta_loc(bang, pt["loc"], pt.get("nhan"))
    cau_tl = f"{mo_ta[:1].upper() + mo_ta[1:]}: {tong} {don_vi}" if mo_ta else f"Toàn trường: {tong} {don_vi}"
    if mo_ta and kq["tong"] is not None and bang != "lop":
        cau_tl += f" (trên tổng {tong_goc} {don_vi} {noi_goc})"
    cau_tl += "."
    ngay = time.strftime("%d/%m/%Y", time.localtime(lan["luc"]))
    return {
        "trang_thai": "xong", "nam_hoc": nam_hoc, "bang": bang, "loc": pt["loc"], "nhom_theo": pt["nhom"],
        "cau_tra_loi": cau_tl, "tong": kq["tong"], "nhom": kq["nhom"], "an": kq["an"], "gvcn": gvcn,
        "ten_cot": {c: dlt.BANG[bang][c] for c in pt["nhom"]},
        "nguon": f"Danh sách {dlt.TEN_BANG[bang].lower()} năm học {nam_hoc}, nạp ngày {ngay}",
        "cach": "ai" if tt else "chuong_trinh", "mo_hinh": tt.get("mo_hinh"),
        "xem_ma": bool(bang == "hoc_sinh" and la_quan_ly and kq["tong"] and not pt["nhom"] and not tt),
        "ms": round((time.perf_counter() - t0) * 1000),
    }
