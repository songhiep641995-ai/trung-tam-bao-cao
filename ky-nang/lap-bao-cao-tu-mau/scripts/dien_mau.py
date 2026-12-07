"""Điền mẫu theo JSON. Dùng: dien_mau.py <mẫu> <tệp ra> <json>"""
import json
import sys

NHAN = "BẢN NHÁP – CHƯA DUYỆT"
mau, ra, tep_json = sys.argv[1:4]
du = json.load(open(tep_json, encoding="utf-8"))
dem = 0
if mau.lower().endswith(".xlsx"):
    import openpyxl
    from openpyxl.styles import Alignment, Font
    wb = openpyxl.load_workbook(mau)
    ws = wb[du["trang_tinh"]] if du.get("trang_tinh") else wb.active
    dinh_dang = du.get("dinh_dang", {})
    for o, v in du.get("o", {}).items():
        ws[o].value = v
        if o in dinh_dang:
            ws[o].number_format = dinh_dang[o]
        ws[o].alignment = Alignment(horizontal="center", vertical="center")
        dem += 1
    dong = ws.max_row + 2
    ws.cell(dong, 1).value = NHAN + (". " + du["ghi_chu"] if du.get("ghi_chu") else "")
    ws.cell(dong, 1).font = Font(bold=True, color="C00000")
    wb.save(ra)
elif mau.lower().endswith(".docx"):
    import docx
    d = docx.Document(mau)
    for x in du.get("bang", []):
        d.tables[x["t"]].cell(x["r"], x["c"]).text = str(x["v"])
        dem += 1
    for cu, moi in du.get("thay", {}).items():
        for para in d.paragraphs:
            if cu in para.text:
                para.text = para.text.replace(cu, str(moi))
                dem += 1
    if d.paragraphs:
        d.paragraphs[0].insert_paragraph_before(NHAN)
    else:
        d.add_paragraph(NHAN)
    d.save(ra)
else:
    sys.exit("Chỉ điền được .xlsx hoặc .docx")
print(f"DA_DIEN {dem} -> {ra}")
