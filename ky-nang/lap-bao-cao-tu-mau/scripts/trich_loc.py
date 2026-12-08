"""Báo cáo dạng LỌC/TRÍCH từ số liệu có sẵn, xuất Word. VD: "lập danh sách các lớp có tỉ lệ trên 50%".

  trich_loc.py <thư mục việc> [tệp yêu cầu]

AI chỉ DỊCH lời yêu cầu thành điều kiện (1 lần gọi, vài nghìn token). Chương trình lọc, tính trên số liệu gốc
(không làm tròn khi so sánh; hiển thị 2 chữ số thập phân như nguồn) và xuất ban-nhap.docx kèm điều kiện AI đã hiểu.
Yêu cầu mơ hồ thì AI HỎI lại, không đoán. Gọi từ lap_bao_cao.py khi dau-vao chỉ có số liệu .csv và có yeu-cau.txt.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lap_bao_cao as L  # noqa: E402

LOI_NHAC = """Bạn là chuyên viên của một trường tiểu học. Cán bộ yêu cầu một báo cáo LỌC/TRÍCH từ bảng số liệu dưới đây.
Nhiệm vụ của bạn: DỊCH yêu cầu thành điều kiện để chương trình tự tính. Bạn KHÔNG tính số.
Chỉ trả về MỘT khối JSON:
{{
  "can_hoi": null,                     hoặc một câu hỏi nếu yêu cầu có thể hiểu nhiều cách mà dữ liệu không đủ để chọn
  "tieu_de": "<tiêu đề báo cáo>",
  "dien_giai": "<1-2 câu: bạn hiểu yêu cầu thế nào>",
  "loc_truoc": [{{"cot": "<cột CSV>", "phep": "=|!=|in", "gia_tri": "<giá trị hoặc danh sách>"}}],
  "nhom_theo": ["<cột CSV chữ>"],      để trống [] nếu giữ từng dòng; có thì các cột số được CỘNG theo nhóm
  "tinh": [{{"ten": "<tên cột mới>", "tu": "<cột số tử>", "mau": "<cột số mẫu>"}}],   tỉ lệ = tu/mau
  "loc": [{{"cot": "<cột CSV hoặc tên cột mới>", "phep": ">|>=|<|<=|=|!=", "gia_tri": <số; tỉ lệ ghi dạng 0.5 cho 50%>}}],
  "sap_xep": [{{"cot": "<cột>", "giam": false}}],
  "hien_thi": ["<các cột sẽ in, theo thứ tự>"],
  "ten_hien_thi": {{"<cột>": "<tên tiếng Việt dễ đọc cho tiêu đề bảng>"}}
}}
Quy tắc: chỉ dùng tên cột và giá trị y hệt trong số liệu. Tỉ lệ có mẫu số 0 sẽ bị loại khỏi phép so sánh.
Nếu yêu cầu nói "tỉ lệ" mà số liệu có nhiều loại tỉ lệ, hoặc không rõ tính theo từng môn hay cả lớp, thì đặt "can_hoi".

=== SỐ LIỆU ===
{so_lieu}

=== YÊU CẦU CỦA CÁN BỘ ===
{yeu_cau}
"""

LOI_NHAC_SUA = """Điều kiện bạn lập bị lỗi khi chạy: {loi}
Các cột hợp lệ: {cot}. Trả về TOÀN BỘ JSON đã sửa.
JSON cũ: {dk}
"""


def khoa_tu_nhien(v):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(v))]


def so_sanh(a, phep, b):
    if a is None:
        return False
    if phep == "in":
        return a in b
    if isinstance(b, (int, float)) and not isinstance(a, (int, float)):
        try:
            a = float(str(a).replace(",", "."))
        except ValueError:
            return False
    return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b, "=": a == b, "!=": a != b}[phep]


def chay(dong, dk, cot_so):
    """Áp điều kiện lên số liệu. Trả về (danh sách dòng kết quả, các cột tỉ lệ)."""
    cot_hop_le = set(dong[0])
    for d in dk.get("loc_truoc", []):
        if d["cot"] not in cot_hop_le:
            raise KeyError(f"loc_truoc: không có cột '{d['cot']}'")
        dong = [r for r in dong if so_sanh(r[d["cot"]].strip(), d["phep"], d["gia_tri"])]
    so_lieu = [{k: (float(v) if k in cot_so else v.strip()) for k, v in r.items()} for r in dong]
    nhom = dk.get("nhom_theo") or []
    for c in nhom:
        if c not in cot_hop_le:
            raise KeyError(f"nhom_theo: không có cột '{c}'")
    if nhom:
        gop = {}
        for r in so_lieu:
            k = tuple(r[c] for c in nhom)
            g = gop.setdefault(k, {**{c: r[c] for c in nhom}, **{c: 0.0 for c in cot_so}, "so_dong_gop": 0})
            for c in cot_so:
                g[c] += r[c]
            g["so_dong_gop"] += 1
        so_lieu = list(gop.values())
    ti_le = []
    for t in dk.get("tinh", []):
        for c in (t["tu"], t["mau"]):
            if c not in cot_so:
                raise KeyError(f"tinh '{t['ten']}': '{c}' không phải cột số")
        for r in so_lieu:
            r[t["ten"]] = r[t["tu"]] / r[t["mau"]] if r[t["mau"]] else None
        ti_le.append(t["ten"])
    co = set(so_lieu[0]) if so_lieu else set()
    for d in dk.get("loc", []):
        if d["cot"] not in co:
            raise KeyError(f"loc: không có cột '{d['cot']}'")
        so_lieu = [r for r in so_lieu if so_sanh(r[d["cot"]], d["phep"], d["gia_tri"])]
    for s in reversed(dk.get("sap_xep", [])):
        if s["cot"] not in co:
            raise KeyError(f"sap_xep: không có cột '{s['cot']}'")
        so_lieu.sort(key=lambda r: (r[s["cot"]] is None, khoa_tu_nhien(r[s["cot"]]) if isinstance(r[s["cot"]], str) else r[s["cot"]] or 0),
                     reverse=bool(s.get("giam")))
    for c in dk.get("hien_thi", []):
        if c not in co:
            raise KeyError(f"hien_thi: không có cột '{c}'")
    return so_lieu, ti_le


def hien(v, la_ti_le):
    if v is None:
        return "–"
    if la_ti_le:
        return f"{v * 100:.2f}%".replace(".", ",")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def xuat_word(ra, dk, ket_qua, ti_le, nguon, yeu_cau):
    import docx
    from docx.shared import Pt, RGBColor
    d = docx.Document()
    p = d.add_paragraph()
    r = p.add_run("BẢN NHÁP – CHƯA DUYỆT")
    r.bold, r.font.color.rgb = True, RGBColor(0xC0, 0, 0)
    d.add_heading(dk.get("tieu_de") or "Báo cáo", level=1)
    d.add_paragraph(f"Yêu cầu: {yeu_cau.strip()}")
    d.add_paragraph(f"Cách hiểu (AI): {dk.get('dien_giai', '')}")
    dieu_kien = "; ".join(f"{x['cot']} {x['phep']} {hien(x['gia_tri'], x['cot'] in ti_le) if isinstance(x['gia_tri'], (int, float)) else x['gia_tri']}"
                          for x in dk.get("loc_truoc", []) + dk.get("loc", []))
    d.add_paragraph(f"Điều kiện chương trình áp dụng: {dieu_kien or '(không lọc)'}"
                    + (f"; cộng theo {', '.join(dk['nhom_theo'])}" if dk.get("nhom_theo") else ""))
    cot = dk.get("hien_thi") or (list(ket_qua[0].keys()) if ket_qua else [])
    bang = d.add_table(rows=1, cols=len(cot) + 1)
    bang.style = "Table Grid"
    ten = dk.get("ten_hien_thi") or {}
    for i, c in enumerate(["STT"] + cot):
        bang.rows[0].cells[i].text = ten.get(c, c)
        bang.rows[0].cells[i].paragraphs[0].runs[0].bold = True
    for n, rr in enumerate(ket_qua, 1):
        o = bang.add_row().cells
        o[0].text = str(n)
        for i, c in enumerate(cot, 1):
            o[i].text = hien(rr.get(c), c in ti_le)
    d.add_paragraph(f"Tổng: {len(ket_qua)} dòng. Nguồn: {nguon}. Tỉ lệ so sánh bằng giá trị chính xác, hiển thị 2 chữ số thập phân.")
    for para in d.paragraphs:
        for run in para.runs:
            run.font.size = run.font.size or Pt(12)
    d.save(ra)


def main(thu_muc, tep_csv, tep_yeu_cau):
    lam_viec = os.path.join(thu_muc, "lam-viec")
    os.makedirs(lam_viec, exist_ok=True)
    nhat_ky = []
    yeu_cau = open(tep_yeu_cau, encoding="utf-8").read()
    dong = L.doc_csv(tep_csv)
    cot, cot_chu, cot_so, gia_tri = L.tom_tat_so_lieu(dong)
    ghi = lambda b, t, m: L.ghi_tien_do(thu_muc, b, t, m)  # noqa: E731
    ghi(2, "Hiểu", "AI dịch yêu cầu thành điều kiện lọc")
    tom_tat = L.tom_tat_csv(dong, cot, cot_chu, cot_so, {c: v for c, v in gia_tri.items() if len(v) <= 60}, None)
    van_ban = L.goi_ai(LOI_NHAC.format(so_lieu=tom_tat, yeu_cau=yeu_cau), nhat_ky)
    dk, loi = None, ""
    for lan in range(3):
        try:
            dk = L.lay_json(van_ban)
            if dk.get("can_hoi"):
                break
            ket_qua, ti_le = chay(dong, dk, cot_so)
            loi = ""
            break
        except (ValueError, KeyError, TypeError) as e:
            loi = str(e)
            if lan == 2:
                break
            ghi(3, "Kế hoạch", f"AI sửa điều kiện lần {lan + 1}")
            van_ban = L.goi_ai(LOI_NHAC_SUA.format(loi=loi, cot=", ".join(cot), dk=json.dumps(dk, ensure_ascii=False)), nhat_ky)
    json.dump(nhat_ky, open(os.path.join(lam_viec, "nhat-ky-ai.json"), "w"), ensure_ascii=False, indent=1)
    json.dump(dk, open(os.path.join(lam_viec, "dieu-kien.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    so_goi = sum(1 for n in nhat_ky if "token_vao" in n)
    if dk and dk.get("can_hoi"):
        L.ket_luan(trang_thai="can_hoi", cau_hoi=dk["can_hoi"], so_lan_goi_ai=so_goi)
    if loi or dk is None:
        L.ket_luan(trang_thai="can_hoi", cau_hoi=f"AI chưa dịch được yêu cầu thành điều kiện chạy được: {loi}", so_lan_goi_ai=so_goi)
    ghi(4, "Thực thi", f"Chương trình lọc được {len(ket_qua)} dòng, xuất Word")
    ra = os.path.join(thu_muc, "ban-nhap.docx")
    xuat_word(ra, dk, ket_qua, ti_le, os.path.basename(tep_csv), yeu_cau)
    token_vao = sum(n.get("token_vao") or 0 for n in nhat_ky)
    token_ra = sum(n.get("token_ra") or 0 for n in nhat_ky)
    json.dump({"o_lech": [], "nguon": [{"muc": "Tất cả số liệu", "nguon": os.path.basename(tep_csv)},
                                        {"muc": "Điều kiện lọc", "nguon": f"AI dịch từ yêu cầu, {so_goi} lần gọi"}],
               "ghi_chu": f"Cách hiểu: {dk.get('dien_giai', '')} Kết quả {len(ket_qua)} dòng. "
                          f"Lần gọi AI: {so_goi}, token vào {token_vao}, ra {token_ra}."},
              open(os.path.join(thu_muc, "ket-qua.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ghi(6, "Chờ duyệt", f"Bản nháp Word {len(ket_qua)} dòng")
    L.ket_luan(trang_thai="cho_duyet", so_dong=len(ket_qua), cach_hieu=dk.get("dien_giai"), so_lan_goi_ai=so_goi,
               token_vao=token_vao, token_ra=token_ra)


if __name__ == "__main__":
    tm = os.path.abspath(sys.argv[1])
    csvs = sorted(f for f in os.listdir(os.path.join(tm, "dau-vao")) if f.endswith(".csv"))
    try:
        main(tm, os.path.join(tm, "dau-vao", csvs[0]), sys.argv[2] if len(sys.argv) > 2 else os.path.join(tm, "yeu-cau.txt"))
    except RuntimeError as e:
        L.ket_luan(trang_thai="can_hoi", cau_hoi=f"Không gọi được AI: {e}")
