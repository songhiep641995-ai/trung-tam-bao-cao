"""GĐ8 – "Lấy số liệu": trả lời đúng con số được hỏi, kèm nguồn.

Ví dụ BGH hỏi "Số lượng sách giáo khoa" → 2024-2025: 1.205 · 2025-2026: 1.318 (nguồn: hồ sơ, trang tính, ô).

Cách làm (AI KHÔNG BAO GIỜ tự viết ra con số):
  1. Chương trình tìm các "chỗ có số" khớp từ khóa:
       - ô số trong Excel (bảng o_bang: tiêu đề hàng, tiêu đề cột, giá trị gốc),
       - câu có số trong nội dung Word/PDF/ảnh đã OCR (bảng doan).
  2. Gemma nhận danh sách chỗ có số (ĐÃ che tên học sinh, ô Excel chỉ gửi tiêu đề, không gửi giá trị)
     và chỉ trả lời "chỗ số 3, 7 đúng ý câu hỏi".
  3. Chương trình đọc giá trị GỐC tại các chỗ đó, gom theo năm học, ghi nguồn.
AI bận hoặc chưa bật: hiện các chỗ khớp nhất, ghi rõ "chưa được xác nhận".
"""
import hashlib
import json
import re
import time

from . import ai, che_ten, csdl, tim
from .chu import bo_dau

RE_HOI_SO = re.compile(r"(?<![a-z])(so luong|bao nhieu|ti le|ty le|tong so|so lieu|lay so|may cuon|may lop|may hoc sinh|so hs)(?![a-z])")
TU_HOI_SO = set("so luong bao nhieu ti ty le tong lieu lay may".split())
TOI_DA_CHO = 25          # số chỗ có số gửi cho AI xét
RE_CAU_CO_SO = re.compile(r"[^.;\n]*\d[\d.,]*\s*%?[^.;\n]*")


def la_cau_so_lieu(cau: str) -> bool:
    return RE_HOI_SO.search(bo_dau(cau or "")) is not None


def _tu_khoa(cau: str) -> list[str]:
    pt = tim.phan_tich(cau)
    return [t for t in pt["tu"] if t not in TU_HOI_SO and not t.isdigit()], pt


def _duoc_xem_sql(xem_toan_kho: bool, toi) -> tuple[str, list]:
    if xem_toan_kho:
        return "h.trang_thai='xong'", []
    return "h.trang_thai='xong' AND (h.nguoi_nop=? OR (h.an=0 AND h.pham_vi='chung'))", [toi["id"]]


def tim_cho_co_so(cau: str, toi, xem_toan_kho: bool) -> tuple[list[dict], dict]:
    """Bước 1: mọi chỗ có số khớp từ khóa, xếp theo số từ khóa khớp (nhiều trước)."""
    tu, pt = _tu_khoa(cau)
    if not tu:
        return [], pt
    dk, ts = _duoc_xem_sql(xem_toan_kho, toi)
    if pt["nam_hoc"]:
        dk += " AND h.nam_hoc=?"
        ts.append(pt["nam_hoc"])
    ra = []
    with csdl.ket_noi() as c:
        c.create_function("bd", 1, lambda s: bo_dau(s or ""), deterministic=True)
        # 1a. ô Excel: tiêu đề hàng/cột chứa từ khóa
        thich = " OR ".join(["bd(o.tieu_de_hang || ' ' || o.tieu_de_cot) LIKE ?"] * len(tu))
        for r in c.execute(
                f"SELECT o.*, h.id hid, h.ten_hien_thi, h.ten_goc, h.nam_hoc, h.ngay FROM o_bang o JOIN ho_so h ON h.id=o.ho_so_id"
                f" WHERE {dk} AND ({thich}) LIMIT 3000", ts + [f"%{t}%" for t in tu]):
            nhan = bo_dau(f"{r['tieu_de_hang']} {r['tieu_de_cot']} {r['trang_tinh']}")
            diem = sum(1 for t in tu if tim._co_tu(nhan, t))
            if diem:
                ra.append({"kieu": "o", "diem": diem, "ho_so_id": r["hid"], "ten": r["ten_hien_thi"] or r["ten_goc"],
                           "nam_hoc": r["nam_hoc"] or "", "gia_tri": r["gia_tri"],
                           "noi": f"{r['trang_tinh']} · ô {r['cot']}{r['hang']}",
                           "nhan": " · ".join(x for x in (r["tieu_de_hang"], r["tieu_de_cot"]) if x)})
        # 1b. câu có số trong nội dung (Word, PDF, ảnh OCR)
        fts = tim._fts(tu)
        for r in c.execute(
                f"SELECT d.noi_dung, d.trang, h.id hid, h.ten_hien_thi, h.ten_goc, h.nam_hoc, h.duoi FROM doan_tim t"
                f" JOIN doan d ON d.id=t.rowid JOIN ho_so h ON h.id=d.ho_so_id"
                f" WHERE doan_tim MATCH ? AND {dk} ORDER BY bm25(doan_tim) LIMIT 200", [fts] + ts):
            if r["duoi"] in (".xlsx", ".xls", ".csv"):
                continue        # bảng tính đã có ở 1a (từng ô), không gửi cả dòng có số cho AI
            for cau_con in RE_CAU_CO_SO.findall(r["noi_dung"]):
                cau_con = cau_con.strip()
                if len(cau_con) < 8 or not re.search(r"\d", cau_con):
                    continue
                kd = bo_dau(cau_con)
                diem = sum(1 for t in tu if tim._co_tu(kd, t))
                if diem:
                    so = re.findall(r"\d[\d.,]*\s*%?", cau_con)
                    ra.append({"kieu": "cau", "diem": diem, "ho_so_id": r["hid"], "ten": r["ten_hien_thi"] or r["ten_goc"],
                               "nam_hoc": r["nam_hoc"] or "", "gia_tri": max(so, key=len).strip() if so else "",
                               "noi": f"trang {r['trang']}" if r["trang"] else "nội dung",
                               "nhan": cau_con[:220]})
    # khớp nhiều từ khóa trước; cùng điểm thì ô Excel trước câu chữ
    ra.sort(key=lambda x: (-x["diem"], x["kieu"] != "o"))
    da, gon = set(), []
    for x in ra:
        k = (x["ho_so_id"], x["noi"], x["nhan"])
        if k not in da:
            da.add(k)
            gon.append(x)
    return gon[:TOI_DA_CHO], pt


LOI_NHAC = """Bạn giúp ban giám hiệu một trường tiểu học lấy số liệu trong kho hồ sơ.
Câu hỏi: «{cau}»

Chương trình đã tìm được các chỗ có số sau (ô bảng tính chỉ ghi tiêu đề hàng/cột, không ghi giá trị):
{ds}

Chọn những chỗ có ĐÚNG con số người hỏi cần (đúng đại lượng: vd "số lượng sách giáo khoa" khác "số lượt mượn",
khác "sách tham khảo"). Mỗi năm học thường chỉ cần một chỗ, chọn chỗ là TỔNG nếu có.
Không bịa số. Chỉ trả về MỘT khối JSON:
{{"chon": [số thứ tự các chỗ đúng], "nhan_xet": "một câu ngắn tiếng Việt"}}"""


def _dong(i, x):
    if x["kieu"] == "o":
        mo_ta = f"ô bảng tính, {x['noi']}, hàng/cột: {x['nhan']}"
    else:
        mo_ta = f"câu trong văn bản: «{x['nhan']}»"
    return che_ten.che(f"{i}. [{x['ten'][:100]} | năm học {x['nam_hoc'] or 'chưa rõ'}] {mo_ta}")


def _ket_qua(chon: list[dict], xac_nhan: bool, nhan_xet: str = "", mo_hinh: str | None = None, ms: int = 0) -> dict:
    theo_nam: dict[str, list] = {}
    for x in chon:
        theo_nam.setdefault(x["nam_hoc"] or "Chưa rõ năm học", []).append(x)
    hang = []
    for nam in sorted(theo_nam, reverse=True):
        for x in theo_nam[nam][:3]:
            hang.append({"nam_hoc": nam, "gia_tri": x["gia_tri"], "nhan": x["nhan"][:140], "ho_so_id": x["ho_so_id"],
                         "nguon": f"{x['ten'][:80]} · {x['noi']}"})
    return {"trang_thai": "xong", "xac_nhan": xac_nhan, "hang": hang, "nhan_xet": che_ten.mo(nhan_xet),
            "mo_hinh": mo_hinh, "ms": ms}


def du_kien(cho: list[dict]) -> list[dict]:
    """Khi chưa có AI: mỗi năm học lấy chỗ khớp nhiều từ khóa nhất."""
    tot = {}
    for x in cho:
        k = x["nam_hoc"] or "?"
        if k not in tot or x["diem"] > tot[k]["diem"]:
            tot[k] = x
    return list(tot.values())


def lay(cau: str, toi, xem_toan_kho: bool, dung_ai: bool = True) -> dict:
    t0 = time.perf_counter()
    cho, pt = tim_cho_co_so(cau, toi, xem_toan_kho)
    if not cho:
        return {"trang_thai": "khong", "hang": [], "ms": round((time.perf_counter() - t0) * 1000)}
    if not dung_ai or not ai.co_ai():
        kq = _ket_qua(du_kien(cho), False)
        kq["trang_thai"] = "du_kien"
        return kq
    khoa = "so:" + hashlib.sha256(json.dumps(
        [re.sub(r"\s+", " ", bo_dau(cau.lower())).strip(), [(x["ho_so_id"], x["noi"]) for x in cho]]).encode()).hexdigest()
    with csdl.ket_noi() as c:
        cu = c.execute("SELECT * FROM hoi_ai WHERE khoa=?", (khoa,)).fetchone()
    if cu:
        tho, mo_hinh = json.loads(cu["ket_qua"]), cu["mo_hinh"]
    else:
        loi_nhac = LOI_NHAC.format(cau=che_ten.che(cau[:300]), ds="\n".join(_dong(i, x) for i, x in enumerate(cho, 1)))
        try:
            van_ban, tt = ai.goi(loi_nhac)
            tho = ai.lay_json(van_ban)
        except ai.LoiAI as e:
            kq = _ket_qua(du_kien(cho), False)
            kq.update(trang_thai="ai_ban", ly_do=str(e))
            return kq
        tho = {"chon": tho.get("chon", []), "nhan_xet": str(tho.get("nhan_xet", ""))[:300]}
        mo_hinh = tt["mo_hinh"]
        with csdl.ket_noi() as c:
            c.execute("INSERT OR REPLACE INTO hoi_ai (khoa, luc, cau, ket_qua, mo_hinh, token_vao, token_ra, ms)"
                      " VALUES (?,?,?,?,?,?,?,?)", (khoa, time.time(), cau[:300], json.dumps(tho, ensure_ascii=False),
                                                   mo_hinh, tt.get("token_vao"), tt.get("token_ra"), tt["ms"]))
    chon = []
    for i in tho["chon"] if isinstance(tho["chon"], list) else []:
        try:
            i = int(i)
        except (TypeError, ValueError):
            continue
        if 1 <= i <= len(cho) and cho[i - 1] not in chon:
            chon.append(cho[i - 1])
    ms = round((time.perf_counter() - t0) * 1000)
    if not chon:
        kq = _ket_qua([], True, tho["nhan_xet"] or "Không thấy chỗ nào có đúng số liệu này.", mo_hinh, ms)
        kq["trang_thai"] = "khong"
        return kq
    return _ket_qua(chon, True, tho["nhan_xet"], mo_hinh, ms)
