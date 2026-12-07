"""In cấu trúc tệp mẫu (Excel/Word) để AI hiểu bố cục. Dùng: doc_mau.py <tệp> [số ô tối đa]"""
import sys

p = sys.argv[1]
toi_da = int(sys.argv[2]) if len(sys.argv) > 2 else 600
if p.lower().endswith((".xlsx", ".xlsm")):
    import openpyxl
    wb = openpyxl.load_workbook(p)
    for ws in wb.worksheets:
        print(f"## Trang tính '{ws.title}' ({ws.max_row} hàng x {ws.max_column} cột)")
        gop = [str(m) for m in ws.merged_cells.ranges]
        if gop:
            print("Vùng gộp:", ", ".join(gop[:80]))
        n = 0
        for hang in ws.iter_rows():
            o = [f"{c.coordinate}={' '.join(str(c.value).split())}" + (f" [{c.number_format}]" if c.number_format not in ("General",) and isinstance(c.value, (int, float)) else "")
                 for c in hang if c.value not in (None, "")]
            if o:
                print(" | ".join(o))
                n += len(o)
            if n >= toi_da:
                print("... (cắt bớt)")
                break
elif p.lower().endswith(".docx"):
    import docx
    d = docx.Document(p)
    for i, para in enumerate(d.paragraphs):
        if para.text.strip():
            print(f"P{i}: {para.text}")
    for t, bang in enumerate(d.tables):
        print(f"## Bảng {t} ({len(bang.rows)} hàng x {len(bang.columns)} cột)")
        for r, hang in enumerate(bang.rows):
            print(f"  r{r}: " + " | ".join(f"c{c}={o.text.strip()}" for c, o in enumerate(hang.cells)))
else:
    sys.exit("Chỉ đọc được .xlsx hoặc .docx")
