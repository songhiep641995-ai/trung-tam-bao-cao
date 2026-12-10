"""Tạo bộ hồ sơ mẫu để chạy thử kho (văn bản theo thể thức Nghị định 30/2020, Excel có tỉ lệ %, PowerPoint, PDF...).

  python thu-nghiem/tao_ho_so_mau.py <thư mục ra>
Nội dung là giả lập, không có tên học sinh.
"""
import os
import sys

from docx import Document
from openpyxl import Workbook
from pptx import Presentation


def van_ban(p, so, noi_ngay, loai, trich_yeu, than):
    d = Document()
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text = "UBND QUẬN ĐỐNG ĐA\nTRƯỜNG TIỂU HỌC ĐỐNG ĐA"
    t.cell(0, 1).text = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc"
    t.cell(1, 0).text = so
    t.cell(1, 1).text = noi_ngay
    if loai:
        d.add_paragraph(loai)
    for dong in trich_yeu:
        d.add_paragraph(dong)
    for dong in than:
        d.add_paragraph(dong)
    d.save(p)


def pdf_chu(p, dong):
    """PDF tối giản một trang, chữ ASCII (đủ để kiểm tra đọc PDF có chữ)."""
    noi = "BT /F1 12 Tf 50 780 Td 16 TL " + " ".join(f"({d}) Tj T*" for d in dong) + " ET"
    vat = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
           "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
           f"<< /Length {len(noi)} >>\nstream\n{noi}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    ra, vi_tri = b"%PDF-1.4\n", []
    for i, v in enumerate(vat, 1):
        vi_tri.append(len(ra))
        ra += f"{i} 0 obj\n{v}\nendobj\n".encode()
    xref = len(ra)
    ra += f"xref\n0 {len(vat) + 1}\n0000000000 65535 f \n".encode()
    ra += "".join(f"{v:010d} 00000 n \n" for v in vi_tri).encode()
    ra += f"trailer\n<< /Size {len(vat) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    open(p, "wb").write(ra)


def main(ra):
    os.makedirs(ra, exist_ok=True)
    j = lambda t: os.path.join(ra, t)
    van_ban(j("ke-hoach-ngay-sach.docx"), "Số: 460/KH-ĐĐ", "Đống Đa, ngày 15 tháng 10 năm 2026", "KẾ HOẠCH",
            ["Tổ chức Ngày hội đọc sách năm học 2026-2027"],
            ["Căn cứ Kế hoạch năm học 2026-2027 của nhà trường;", "I. MỤC ĐÍCH, YÊU CẦU",
             "Khơi dậy niềm yêu thích đọc sách cho học sinh toàn trường. " * 30, "II. THỜI GIAN: tháng 4 năm 2027."])
    van_ban(j("BC thu vien HK1.docx"), "Số: 45/BC-THĐĐ", "Đống Đa, ngày 12 tháng 01 năm 2026", "BÁO CÁO",
            ["Sơ kết học kỳ I công tác thư viện", "năm học 2025-2026"],
            ["I. KẾT QUẢ", "Tổng số lượt mượn sách học kỳ I: 1.254 lượt.", "Số đầu sách mới bổ sung: 312 cuốn."])
    van_ban(j("cong van trien khai.docx"), "Số: 102/THĐĐ-VP", "Đống Đa, ngày 03 tháng 9 năm 2026", None,
            ["V/v triển khai sổ điểm điện tử"], ["Kính gửi: Các tổ chuyên môn", "Nhà trường đề nghị các tổ..."])
    wb = Workbook(); ws = wb.active; ws.title = "Thống kê LMS"
    ws.append(["Thống kê hoàn thành bài giảng LMS tháng 10/2026"])
    ws.append(["Lớp", "Sĩ số", "Tỉ lệ hoàn thành", "Tỉ lệ đạt"])
    for lop, ss, tl, dat in [("3A", 35, 0.8735, 0.123456), ("3B", 34, 0.9, 1), ("4A", 36, 0.5, 0.25)]:
        ws.append([lop, ss, tl, dat])
    for r in range(3, 6):
        for c in ("C", "D"):
            ws[f"{c}{r}"].number_format = "0.00%"
    wb.save(j("thong-ke-LMS-thang-10.xlsx"))
    pr = Presentation(); s = pr.slides.add_slide(pr.slide_layouts[0])
    s.shapes.title.text = "Chuyên đề: Đọc sách cùng con"; s.placeholders[1].text = "Tổ 3 · năm học 2026-2027"
    pr.save(j("chuyen-de-doc-sach.pptx"))
    pdf_chu(j("Thong bao lich hop thang 11.pdf"), ["THONG BAO", "Lich hop hoi dong su pham thang 11 nam 2026",
                                                   "Thoi gian: 14h00 thu Sau, ngay 20/11/2026. " * 3])
    open(j("461-KH-ĐĐ Ke-hoach-trai-nghiem-nam-hoc-2026-2027.txt"), "w", encoding="utf-8").write(
        "Nội dung kế hoạch trải nghiệm cho khối 4, 5.\nĐịa điểm: Bảo tàng Dân tộc học.\n")
    open(j("anh-scan-bien-ban.jpg"), "wb").write(b"\xff\xd8\xff\xe0" + b"\x00" * 200)
    open(j("bao-cao-cu.doc"), "wb").write(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 500)
    open(j("virus.exe"), "wb").write(b"MZ" + b"\x00" * 100)
    open(j("gia-mao.pdf"), "wb").write(b"MZ" + b"\x00" * 100)
    open(j("trang.html"), "w", encoding="utf-8").write(
        "<html><head><title>Hướng dẫn kiểm định chất lượng</title><script>x=1</script></head>"
        "<body><nav>menu</nav><h1>Hướng dẫn kiểm định chất lượng giáo dục năm học 2026-2027</h1><p>Nội dung chính.</p></body></html>")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "ho-so-mau")
