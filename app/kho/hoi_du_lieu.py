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
TU_GV = re.compile(r"\b(giao vien|gv|thay|co giao|can bo|nhan vien|hieu truong|pho hieu truong|to truong|to pho|"
                   r"ke toan|van thu|thu vien|tong phu trach|bao ve|y te|cbql)\b")
TU_HOI = re.compile(r"\b(so (hoc sinh|hs|em|giao vien|gv|lop)|bao nhieu|so luong|tong so|may|dem|thong ke|ti le|ty le|danh sach|liet ke|la ai|ai la|gom nhung|theo|ten gi|ten la gi|nhung ai)\b")
TU_NOI_TIEP = re.compile(r"\b(do|ay|ho|vay|nay|nguoi do|nhung nguoi|con)\b")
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
    if not TU_HOI.search(k):
        return False
    if TU_HS.search(k) or TU_GV.search(k) or re.search(r"\b(lop|khoi|chu nhiem|gvcn)\b", k):
        return True
    # chức vụ / vị trí có thật trong danh sách giáo viên ("phó hiệu trưởng", "kế toán"...)
    for nam in dlt.cac_nam_hoc()[:1]:
        gt = dlt.gia_tri("giao_vien", nam)
        if _khop_gia_tri(cau, gt.get("chuc_vu", []) + gt.get("vi_tri", []), 4):
            return True
    return False


def _co_dau(s: str) -> bool:
    return bo_dau(s) != s.lower().replace("đ", "d")


def _khop_gia_tri(cau: str, gia_tri: list[str], toi_thieu: int = 2) -> list[str]:
    """Giá trị nào của cột xuất hiện nguyên chữ trong câu hỏi, không phân biệt hoa thường.
    Câu gõ có dấu thì so CÓ DẤU ("Tân Hòa" không được khớp dân tộc "Hoa"); câu gõ không dấu mới so không dấu."""
    co_dau = _co_dau(cau)
    cau = dlt.chuan_i(cau.lower()) if co_dau else bo_dau(dlt.chuan_i(cau))
    ra = []
    for g in gia_tri:
        k = dlt.chuan_i(g.lower().strip()) if co_dau else bo_dau(dlt.chuan_i(g)).strip()
        if len(k) >= toi_thieu and re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", cau):
            ra.append(g)
    return ra


def phan_tich(cau: str, nam_hoc: str) -> dict | None:
    """Dựng {bang, loc, nhom, hoi_gvcn} bằng quy tắc. Không chắc thì trả None (để AI giúp)."""
    k = re.sub(r"\s+", " ", re.sub(r"[^\w/ ]", " ", bo_dau(cau))).strip()
    thuong = unicodedata.normalize("NFC", cau.lower())
    # "Cô Thúy Lan dạy lớp mấy?" -> tra ngược từ tên giáo viên ra lớp chủ nhiệm
    ten = _manh_ten_gv(thuong)
    if ten and re.search(r"\b(day lop|chu nhiem lop|lop may|lop nao|day lop nao)\b", k):
        return {"loai": "lop_cua_gv", "bang": "lop", "ten": ten, "loc": {}, "nhom": [], "hoi_gvcn": []}
    gvcn = bool(re.search(r"\b(gvcn|chu nhiem)\b", k))
    if TU_GV.search(k) and not re.search(r"\b(hoc sinh|hs|em)\b", k) and not gvcn:
        bang = "giao_vien"
    elif re.search(r"\b(bao nhieu|may|so luong|so) lop\b", k):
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
    da_khop = set()
    for cot, ds_gt in gt.items():
        if cot in ("lop", "khoi", "gioi_tinh", "dan_toc", "nam_sinh") or cot in loc:
            continue
        ds = [g for g in _khop_gia_tri(cau, ds_gt, 4) if dlt._so_khop(g) not in da_khop and not _la_chu_the(g, k)]
        if ds:
            loc[cot], da_hieu = ds, True
            da_khop |= {dlt._so_khop(g) for g in ds}   # cùng chữ ở 2 cột (vị trí, chức vụ): chỉ lọc 1 cột
    # "giáo viên" (theo đáp án của anh: GV nam = 3) = người có vị trí việc làm là giáo viên, không tính CBQL, nhân viên
    if bang == "giao_vien" and "vi_tri" not in loc and re.search(r"\b(giao vien|gv)\b", k) \
            and not re.search(r"\b(can bo|nhan vien|tat ca|toan bo|ca truong|toan truong|nguoi)\b", k) \
            and any("giao vien" in bo_dau(v).lower() for v in gt.get("vi_tri", [])):
        loc["vi_tri"], nhan["vi_tri"], da_hieu = {"chua": "giao vien"}, "", True
    m = re.search(r"sinh nam ((?:19|20)\d\d)", k)
    if m and "nam_sinh" in gt:
        loc["nam_sinh"], da_hieu = [m[1]], True
    # "lớp học ngoại ngữ 1", "lớp bán trú": cột có ghi (khác trống/"Không")
    for cot in COT_CO_GHI.get(bang, ()):
        if cot not in loc and re.search(r"\b" + re.escape(bo_dau(dlt.BANG[bang][cot]).lower()) + r"\b", k):
            loc[cot], da_hieu = {"co": True}, True
            nhan[cot] = ("học " if cot in ("nn1", "nn2") else "") + dlt.BANG[bang][cot].lower()
    # "sinh trước tháng 5 năm 1980", "sinh sau năm 1990" (giáo viên)
    m = re.search(r"sinh (truoc|sau) (?:thang (\d{1,2}) )?(?:nam )?((?:19|20)\d\d)", k)
    if m and bang == "giao_vien":
        moc = f"{m[3]}-{int(m[2]):02d}" if m[2] else (m[3] if m[1] == "truoc" else f"{m[3]}-99")
        loc["ngay_sinh"], da_hieu = {m[1]: moc}, True
        nhan["ngay_sinh"] = f"sinh {'trước' if m[1] == 'truoc' else 'sau'} " + (f"tháng {int(m[2])}/{m[3]}" if m[2] else f"năm {m[3]}")
    nhom = [c for c, mau in TU_NHOM.items() if c in dlt.COT_DEM[bang] and re.search(mau, k)][:2]
    # câu chỉ hỏi chung "trường có bao nhiêu học sinh/giáo viên/lớp" cũng là đã hiểu
    if not da_hieu and not nhom and not gvcn:
        chung = re.search(r"\b(tong so|toan truong|ca truong|truong (co|minh))\b", k) or re.fullmatch(
            r"\s*(co )?(bao nhieu|so luong|tong so) (hoc sinh|hs|giao vien|gv|lop)\s*\??\s*", k)
        if not chung:
            return None
    ke_ten = bang == "giao_vien" and bool(re.search(r"\b(ten gi|ten la gi|la ai|nhung ai|ai la|gom nhung ai|gom ai|liet ke|danh sach)\b", k))
    return {"bang": bang, "loc": loc, "nhom": nhom, "hoi_gvcn": lop_hoi if gvcn else [], "nhan": nhan, "ke_ten": ke_ten}


def _la_chu_the(gia_tri: str, k: str) -> bool:
    """'Có bao nhiêu giáo viên là nam': chữ "giáo viên" là chủ ngữ, không phải giá trị "Giáo viên" của cột chức vụ.
    Chỉ coi là giá trị khi đứng sau "là"/"vị trí"/"chức vụ"."""
    g = bo_dau(gia_tri).lower().strip()
    if g == "giao vien":
        return True          # xử lý riêng (lọc vị trí việc làm chứa "giáo viên")
    if g not in ("can bo", "nhan vien"):
        return False
    return not re.search(r"\b(la|vi tri|chuc vu|nhom)\s+" + g, k)


COT_CO_GHI = {"lop": ("nn1", "nn2", "lop_ghep", "ban_tru", "giai_the")}


def _manh_ten_gv(thuong: str) -> str:
    """'cô thúy lan dạy lớp mấy' -> 'thúy lan'."""
    m = re.search(r"(?<!\w)(cô|thầy|co|thay)\s+(.+?)\s+(dạy|day|là|la|chủ nhiệm|chu nhiem|sinh|ở|o|thuộc|thuoc)(?!\w)", thuong)
    if not m:
        return ""
    ten = m.group(2).strip()
    return ten if 1 <= len(ten.split()) <= 4 and not re.search(r"\d", ten) else ""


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
        gt = ", ".join(str(x) for x in (v.values() if isinstance(v, dict) else v))
        if nhan and c in nhan:
            if nhan[c]:
                phan.append(nhan[c])
        elif c == "gioi_tinh":
            phan.append(gt.lower())
        else:
            ten = "lớp" if c == "lop" else dlt.BANG[bang].get(c, c).lower()
            phan.append(gt if bo_dau(gt).startswith(bo_dau(ten)) else f"{ten} {gt}")
    return ", ".join(phan)


def _tra_lop_cua_gv(ten: str, nam_hoc: str, t0: float) -> dict:
    lan = dlt.tong_quan(nam_hoc).get("lop")
    if not lan:
        return {"trang_thai": "chua_nap", "nam_hoc": nam_hoc, "bang": dlt.TEN_BANG["lop"]}
    lop = dlt.tim_lop_cua_gv(nam_hoc, ten)
    gv = dlt.ds_giao_vien(nam_hoc, {"ho_ten": {"chua": ten}}, 10) if dlt.tong_quan(nam_hoc).get("giao_vien") else []
    if _co_dau(ten):   # "Hiền" không khớp "Hiển", "Hiến"
        co = lambda x: dlt.chuan_i(ten.lower()) in dlt.chuan_i((x or "").lower())
        lop, gv = [r for r in lop if co(r["gvcn"])], [g for g in gv if co(g["ho_ten"])]
    ten_hien = ten.title()
    if lop:
        theo_gv = {}
        for r in lop:
            theo_gv.setdefault(r["gvcn"], []).append(r["ten_lop"])
        cau_tl = " ".join(f"{g} chủ nhiệm lớp {', '.join(l)}." for g, l in theo_gv.items())
    elif gv:
        cau_tl = " ".join(f"{g['ho_ten']} không chủ nhiệm lớp nào" + (f", dạy môn {g['mon_day']}" if g["mon_day"] else "") + "." for g in gv)
    else:
        cau_tl = f"Không thấy giáo viên tên “{ten_hien}” trong danh sách năm học {nam_hoc}."
    ngay = time.strftime("%d/%m/%Y", time.localtime(lan["luc"]))
    return {"trang_thai": "xong", "nam_hoc": nam_hoc, "bang": "lop", "loc": {}, "nhom_theo": [], "cau_tra_loi": cau_tl,
            "tong": len(lop), "nhom": [], "an": 0, "gvcn": [], "ten_cot": {},
            "nguon": f"Danh sách lớp năm học {nam_hoc}, nạp ngày {ngay}", "cach": "chuong_trinh", "mo_hinh": None,
            "xem_ma": False, "ms": round((time.perf_counter() - t0) * 1000)}


def noi_cau(cau: str, truoc: str) -> str:
    """Câu nối tiếp ("9 giáo viên đó tên gì", "tên gì vậy em"): ghép với câu hỏi dữ liệu ngay trước."""
    if not truoc or not la_cau_du_lieu(truoc):
        return cau
    k = bo_dau(cau)
    if TU_NOI_TIEP.search(k) or (TU_HOI.search(k) and not la_cau_du_lieu(cau)):
        return f"{truoc} {cau}"
    return cau


def tra_loi(cau: str, la_quan_ly: bool, dung_ai: bool = False, truoc: str = "") -> dict | None:
    """None = không phải câu về dữ liệu trường (để kho hồ sơ trả lời).
    {"trang_thai": "can_ai"} = có vẻ là câu dữ liệu nhưng chương trình chưa hiểu chắc.
    truoc: câu hỏi ngay trước trong cùng cuộc trò chuyện (để hiểu "đó", "họ", "vậy")."""
    if not co_du_lieu():
        return None
    cau = noi_cau(cau, (truoc or "")[:300])
    if not la_cau_du_lieu(cau):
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
    if pt.get("loai") == "lop_cua_gv":
        return _tra_lop_cua_gv(pt["ten"], nam_hoc, t0)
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
    don_vi = {"hoc_sinh": "em", "giao_vien": "giáo viên" if "vi_tri" in pt["loc"] and isinstance(pt["loc"]["vi_tri"], dict)
              else "người", "lop": "lớp"}[bang]
    tong = f"{kq['tong']}"
    mo_ta = _mo_ta_loc(bang, pt["loc"], pt.get("nhan"))
    cau_tl = f"{mo_ta[:1].upper() + mo_ta[1:]}: {tong} {don_vi}" if mo_ta else f"Toàn trường: {tong} {don_vi}"
    if mo_ta and kq["tong"] is not None and bang != "lop":
        cau_tl += f" (trên tổng {tong_goc} {don_vi} {noi_goc})"
    cau_tl += "."
    ngay = time.strftime("%d/%m/%Y", time.localtime(lan["luc"]))
    ten_ra = []
    if pt.get("ke_ten") and kq["tong"]:
        for g in dlt.ds_giao_vien(nam_hoc, pt["loc"], 30):
            ns = g["ngay_sinh"] or g["nam_sinh"] or ""
            if re.fullmatch(r"\d{4}-\d\d", ns):
                ns = f"{ns[5:]}/{ns[:4]}"
            ten_ra.append(g["ho_ten"] + (f" (sinh {ns})" if ns else ""))
        cau_tl += " " + ("Đó là " if len(ten_ra) == 1 else "Gồm: ") + "; ".join(ten_ra) + "."
    return {
        "trang_thai": "xong", "nam_hoc": nam_hoc, "bang": bang, "loc": pt["loc"], "nhom_theo": pt["nhom"],
        "cau_tra_loi": cau_tl, "tong": kq["tong"], "nhom": kq["nhom"], "an": kq["an"], "gvcn": gvcn,
        "ten_cot": {c: dlt.BANG[bang][c] for c in pt["nhom"]},
        "nguon": f"Danh sách {dlt.TEN_BANG[bang].lower()} năm học {nam_hoc}, nạp ngày {ngay}",
        "cach": "ai" if tt else "chuong_trinh", "mo_hinh": tt.get("mo_hinh"),
        "xem_ma": bool(bang == "hoc_sinh" and la_quan_ly and kq["tong"] and not pt["nhom"] and not tt),
        "ms": round((time.perf_counter() - t0) * 1000),
    }
