"""Gemma xác nhận kết quả Hỏi kho (GĐ5).

Trang Hỏi kho hiện ngay kết quả của chương trình (tim.py, dưới 1 giây), rồi mới hỏi Gemma ở phía sau:
  - Không có ứng viên, hoặc số hiệu khớp đúng: KHÔNG gọi AI (chương trình đã chắc).
  - Câu hỏi + danh sách ứng viên đã hỏi rồi: dùng lại câu trả lời cũ trong bảng hoi_ai, không gọi AI.
  - Còn lại: MỘT lần gọi Gemma (~1.000 token). Gemma chỉ thấy TÊN hồ sơ (số hiệu, loại, năm học),
    chưa thấy nội dung, vì đến GĐ7 mới che tên học sinh trước khi gửi nội dung ra ngoài.
Gemma trả lời hồ sơ nào đúng ý người hỏi, hồ sơ nào chỉ gần giống, và một câu nhận xét.
"""
import hashlib
import json
import re
import time

from . import ai, csdl, the_thuc, tim
from .chu import bo_dau

LOI_NHAC = the_thuc.CHO_AI + """

Bạn là cán bộ văn thư của một trường tiểu học, giúp tìm hồ sơ trong kho.
Người dùng hỏi: «{cau}»

Chương trình tìm được các hồ sơ sau (chỉ có tên, chưa có nội dung):
{ds}

Hãy xét từng hồ sơ có ĐÚNG là thứ người dùng cần không.
- Chữ gõ không dấu vẫn là cùng chữ ("thu vien" = "thư viện"); viết tắt cũng vậy (BC = báo cáo, KH = kế hoạch).
- Khác tháng, khác lớp, khác đợt, khác năm học, hoặc khác loại văn bản (kế hoạch khác báo cáo) thì KHÔNG đúng, chỉ là gần giống.
- Người dùng không nói năm học thì năm học nào cũng được.
- Không bịa thêm hồ sơ ngoài danh sách.

Chỉ trả về MỘT khối JSON, không giải thích thêm:
{{"dung": [số thứ tự các hồ sơ đúng, đúng nhất trước; [] nếu không có],
 "gan": [số thứ tự các hồ sơ gần giống đáng xem],
 "nhan_xet": "một câu ngắn tiếng Việt, nói rõ vì sao (vd: có báo cáo tháng 10, chưa có tháng 11)"}}"""


def _dong(i, h):
    ngan = lambda t: t if len(t) <= 120 else t[:120].rsplit(" ", 1)[0] + "…"   # tên dài làm AI chậm
    phan = [f"{i}. {ngan(h['ten_hien_thi'] or h['ten_goc'])}"]
    if h["ten_hien_thi"] and h["ten_goc"] != h["ten_hien_thi"]:
        phan.append(f"tệp gốc: {ngan(h['ten_goc'])}")
    phan.append(f"loại: {tim.TEN_LOAI.get(h['loai'], 'chưa rõ')}")
    phan.append(f"năm học: {h['nam_hoc'] or 'chưa rõ'}")
    if h["ngay"]:
        phan.append(f"ngày: {h['ngay']}")
    return " | ".join(phan)   # tên học sinh đã được che thành mã ngay trong trình duyệt lúc nộp


def _khoa(cau, ids):
    chuan = re.sub(r"\s+", " ", bo_dau(cau.lower())).strip()
    return hashlib.sha256(json.dumps([chuan, ids]).encode()).hexdigest()


def _goi_y(kq: dict) -> dict:
    """Biến câu trả lời thô thành kết quả cho trang: kết luận + danh sách hồ sơ (id, tên)."""
    ds = kq["ung_vien"]

    def lay(chi_so):
        ra, da = [], set()
        for x in chi_so if isinstance(chi_so, list) else []:
            try:
                x = int(x)
            except (TypeError, ValueError):
                continue
            if 1 <= x <= len(ds) and x not in da:
                da.add(x)
                h = ds[x - 1]["h"]
                ra.append({"id": h["id"], "ten": h["ten_hien_thi"] or h["ten_goc"], "thu_tu": x})
        return ra
    return lay


def xac_nhan(cau: str, toi, xem_toan_kho: bool, nk_id: int | None = None) -> dict:
    t0 = time.perf_counter()
    kq = tim.hoi(cau, toi, xem_toan_kho, ghi_nhat_ky=False)
    ds = kq["ung_vien"]
    if not ds:
        return {"trang_thai": "khong_can", "ly_do": "Kho không có hồ sơ nào giống, khỏi hỏi AI."}
    sh, h0 = kq["phan_tich"]["so_hieu"], ds[0]["h"]
    if sh and h0["so_hieu"] and bo_dau(h0["so_hieu"].replace(" ", "")) == sh:
        return {"trang_thai": "khong_can", "ly_do": "Số hiệu khớp đúng, khỏi hỏi AI."}

    ids = [u["h"]["id"] for u in ds]
    khoa = _khoa(cau, ids)
    lay = _goi_y(kq)
    with csdl.ket_noi() as c:
        cu = c.execute("SELECT * FROM hoi_ai WHERE khoa=?", (khoa,)).fetchone()
    if cu:
        tho = json.loads(cu["ket_qua"])
        tu_bo_nho, mo_hinh, ms_ai = True, cu["mo_hinh"], 0
    else:
        if not ai.co_ai():
            return {"trang_thai": "tat", "ly_do": "Chưa bật AI trên máy chủ."}
        loi_nhac = LOI_NHAC.format(cau=(cau[:300]), ds="\n".join(_dong(i, u["h"]) for i, u in enumerate(ds, 1)))
        try:
            van_ban, tt = ai.goi(loi_nhac)
            tho = ai.lay_json(van_ban)
        except ai.LoiAI as e:
            _ghi_nhat_ky(nk_id, toi, "loi", None, None)
            return {"trang_thai": "loi", "ly_do": str(e)}
        tho = {"dung": tho.get("dung", []), "gan": tho.get("gan", []), "nhan_xet": str(tho.get("nhan_xet", ""))[:300]}
        tu_bo_nho, mo_hinh, ms_ai = False, tt["mo_hinh"], tt["ms"]
        with csdl.ket_noi() as c:
            c.execute("INSERT OR REPLACE INTO hoi_ai (khoa, luc, cau, ket_qua, mo_hinh, token_vao, token_ra, ms) "
                      "VALUES (?,?,?,?,?,?,?,?)",
                      (khoa, time.time(), cau[:300], json.dumps(tho, ensure_ascii=False), mo_hinh,
                       tt.get("token_vao"), tt.get("token_ra"), ms_ai))
    dung, gan = lay(tho["dung"]), lay(tho["gan"])
    gan = [g for g in gan if g["id"] not in {d["id"] for d in dung}]
    ket_luan = "co" if dung else ("gan_giong" if gan else "khong")
    ms = round((time.perf_counter() - t0) * 1000)
    _ghi_nhat_ky(nk_id, toi, ket_luan, ms, None if tu_bo_nho else mo_hinh)
    return {"trang_thai": "xong", "ket_luan": ket_luan, "dung": dung, "gan": gan,
            "nhan_xet": (tho["nhan_xet"]), "tu_bo_nho": tu_bo_nho, "mo_hinh": mo_hinh,
            "ms": ms, "khac_chuong_trinh": bool(dung) and dung[0]["thu_tu"] != 1}


def _ghi_nhat_ky(nk_id, toi, ket_luan, ms, mo_hinh):
    if not nk_id:
        return
    with csdl.ket_noi() as c:
        c.execute("UPDATE nhat_ky_hoi SET ai=?, ai_ms=?, ai_mo_hinh=? WHERE id=? AND tk_id=?",
                  (ket_luan, ms, mo_hinh, nk_id, toi["id"]))
