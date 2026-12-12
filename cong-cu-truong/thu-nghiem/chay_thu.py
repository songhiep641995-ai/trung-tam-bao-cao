"""Chạy thử công cụ che tên với dữ liệu GIẢ (tên học sinh bịa), không cần tệp thật.

    cd cong-cu-truong
    python thu-nghiem/chay_thu.py            # in từng bước Đạt/Lỗi
    python thu-nghiem/chay_thu.py --giu      # giữ thư mục tệp mẫu + bản đã che để mở xem
"""
import io
import os
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from che_ten_truong.bang_ma import BangMa, SaiMatKhau          # noqa: E402
from che_ten_truong.che_tep import che_mot_tep                  # noqa: E402
from che_ten_truong.chu import chuan                            # noqa: E402
from che_ten_truong.tim_ten import BoTimTen                     # noqa: E402
from che_ten_truong import che_anh                              # noqa: E402

DAT, LOI = [], []


def kiem(ten, dk, them=""):
    (DAT if dk else LOI).append(ten)
    print(("  Đạt  " if dk else "  LỖI  ") + ten + (f"  ({them})" if them and not dk else ""))


DS = [  # Họ và tên, Ngày sinh, Lớp  (tên giả)
    ("Nguyễn Văn An", "12/03/2018", "3A"),
    ("Nguyễn Văn An", "05/11/2018", "3B"),          # trùng tên, khác ngày sinh
    ("Trần Thị Bích Ngọc", "01/01/2017", "4A"),
    ("Lê Hoàng Minh Khôi", "23/07/2016", "5C"),
    ("Phạm Gia Hân", "14/02/2019", "2A"),
    ("Đỗ Quang Huy", "30/09/2017", "4B"),
]


def tao_danh_sach_xlsx(p):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["DANH SÁCH HỌC SINH NĂM HỌC 2026-2027"])
    ws.append(["STT", "Họ và tên", "Ngày sinh", "Lớp"])
    for i, (t, n, l) in enumerate(DS, 1):
        ws.append([i, t, datetime.strptime(n, "%d/%m/%Y"), l])
    ws.append(["", "Tổng cộng: 6 em", "", ""])
    wb.save(p)


def tao_mau(thu_muc):
    from docx import Document
    import openpyxl
    from pptx import Presentation
    from pptx.util import Inches
    import pymupdf
    from PIL import Image, ImageDraw, ImageFont

    d = Document()
    d.add_heading("Biên bản khen thưởng học kì I", 1)
    p = d.add_paragraph("Em ")
    p.add_run("Trần Thị ").bold = True                  # tên bị chia 2 run khác kiểu chữ
    p.add_run("Bích Ngọc").italic = True
    p.add_run(" lớp 4A đạt giải Nhất. Giáo viên chủ nhiệm: Lê Thị Linh.")
    d.add_paragraph("Phụ huynh em Vũ Thanh Tùng đề nghị gặp nhà trường.")       # tên chưa có trong danh sách
    t = d.add_table(rows=3, cols=3)
    for i, (a, b, c) in enumerate([("Họ và tên", "Ngày sinh", "Lớp"), ("Nguyễn Văn An", "05/11/2018", "3B"),
                                   ("Nguyễn Văn An", "12/03/2018", "3A")]):
        for j, v in enumerate((a, b, c)):
            t.cell(i, j).text = v
    d.sections[0].header.paragraphs[0].text = "Hồ sơ em Đỗ Quang Huy"
    d.save(os.path.join(thu_muc, "Bien ban khen thuong Pham Gia Han.docx"))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lớp 3"
    ws.append(["STT", "Họ và tên", "Ngày sinh", "Điểm Toán", "Ghi chú"])
    ws.append([1, "Nguyễn Văn An", datetime(2018, 3, 12), 9.25, "Tiến bộ"])
    ws.append([2, "Nguyễn Văn An", datetime(2018, 11, 5), 8.5, ""])
    ws.append([3, "NGUYỄN VĂN AN", "", 7, "Không rõ em nào"])
    ws.append([4, "Đỗ Quang Huy", "30/09/2017", 10, "Bạn của Phạm Gia Hân"])
    ws.append(["", "Trung bình", "", "=AVERAGE(D2:D5)", ""])
    wb.save(os.path.join(thu_muc, "diem-lop-3.xlsx"))

    pr = Presentation()
    s = pr.slides.add_slide(pr.slide_layouts[5])
    s.shapes.title.text = "Gương mặt tiêu biểu: Lê Hoàng Minh Khôi"
    tb = s.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(6), Inches(1)).table
    tb.cell(0, 0).text, tb.cell(0, 1).text = "Học sinh", "Ngày sinh"
    tb.cell(1, 0).text, tb.cell(1, 1).text = "Phạm Gia Hân", "14/02/2019"
    pr.save(os.path.join(thu_muc, "tuyen-duong.pptx"))

    pdf = pymupdf.open()
    tr = pdf.new_page()
    f = next(x for x in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", r"C:\Windows\Fonts\arial.ttf")
             if os.path.exists(x))
    tr.insert_font(fontname="dv", fontfile=f)
    y = 72
    for dong in ["DANH SÁCH HỌC SINH ĐẠT GIẢI", "1. Trần Thị Bích Ngọc - 4A - sinh 01/01/2017",
                 "2. Lê Hoàng Minh Khôi - 5C", "Người lập: Lê Thị Linh"]:
        tr.insert_text((72, y), dong, fontname="dv", fontsize=12)
        y += 24
    pdf.save(os.path.join(thu_muc, "dat-giai.pdf"))

    font = ImageFont.truetype(f, 34)
    anh = Image.new("RGB", (1400, 520), "white")
    v = ImageDraw.Draw(anh)
    for i, dong in enumerate(["PHIẾU THEO DÕI SỨC KHỎE", "Họ và tên: Phạm Gia Hân   Lớp: 2A",
                              "Ngày sinh: 14/02/2019", "Bạn cùng bàn: Đỗ Quang Huy", "Y tế trường: Lê Thị Linh"]):
        v.text((60, 50 + i * 85), dong, fill="black", font=font)
    anh.save(os.path.join(thu_muc, "phieu-suc-khoe.jpg"), quality=92)

    scan = pymupdf.open()
    tr = scan.new_page()
    b = io.BytesIO()
    anh.save(b, "PNG")
    tr.insert_image(pymupdf.Rect(36, 36, 576, 236), stream=b.getvalue())
    scan.save(os.path.join(thu_muc, "phieu-scan.pdf"))

    open(os.path.join(thu_muc, "cu.doc"), "wb").write(b"\xd0\xcf\x11\xe0")


def chu_cua(p):
    duoi = os.path.splitext(p)[1].lower()
    if duoi == ".docx":
        from docx import Document
        d = Document(p)
        x = [q.text for q in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]
        x += [q.text for q in d.sections[0].header.paragraphs]
        return "\n".join(x)
    if duoi == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(p)
        return "\n".join(" | ".join(str(c.value) for c in r) for ws in wb for r in ws.iter_rows()) + "\n" + " ".join(wb.sheetnames)
    if duoi == ".pptx":
        from pptx import Presentation
        pr = Presentation(p)
        x = []
        for s in pr.slides:
            for h in s.shapes:
                if h.has_text_frame:
                    x.append(h.text_frame.text)
                if h.has_table:
                    x += [c.text for r in h.table.rows for c in r.cells]
        return "\n".join(x)
    if duoi == ".pdf":
        import pymupdf
        return "\n".join(t.get_text() for t in pymupdf.open(p))
    if duoi == ".jpg":
        import pytesseract
        from PIL import Image
        return pytesseract.image_to_string(Image.open(p), lang="vie")
    return ""


def khong_con_ten(chu):
    c = chuan(chu)
    return [t for t, _, _ in DS if chuan(t) in c]


def main():
    giu = "--giu" in sys.argv
    goc = tempfile.mkdtemp(prefix="che-ten-")
    vao, ra = os.path.join(goc, "vao"), os.path.join(goc, "da-che")
    os.makedirs(vao)
    print("Thư mục thử:", goc)

    print("\n1. Bảng mã + mật khẩu")
    p_ds = os.path.join(goc, "danh-sach.xlsx")
    tao_danh_sach_xlsx(p_ds)
    bm = BangMa(os.path.join(goc, "du-lieu", "bang-ma.enc"))
    bm.tao_moi("matkhau-thu-123")
    kq = bm.nap_danh_sach(open(p_ds, "rb").read(), "danh-sach.xlsx")
    kiem("nạp 6 em, bỏ dòng tổng", kq["moi"] == 6 and kq["bo_qua_dong"] == 1, kq)
    kiem("mã dạng HS-XXXX, có chữ cái, không trùng",
         len({h["ma"] for h in bm.hs}) == 6 and all(len(h["ma"]) == 7 and not h["ma"][3:].isdigit() for h in bm.hs))
    kiem("ngày sinh đọc từ ô ngày Excel", bm.hs[0]["ngay_sinh"] == "12/03/2018", bm.hs[0])
    ma_cu = {(h["ten"], h["ngay_sinh"]): h["ma"] for h in bm.hs}
    kq = bm.nap_danh_sach(open(p_ds, "rb").read(), "danh-sach.xlsx")
    kiem("nạp lại: giữ nguyên mã cũ, không cấp thêm", kq["moi"] == 0 and kq["giu_ma"] == 6
         and all(ma_cu[(h["ten"], h["ngay_sinh"])] == h["ma"] for h in bm.hs), kq)
    kiem("tệp bảng mã không chứa tên rõ", "Nguy" not in open(bm.duong_dan, encoding="utf-8").read())
    bm2 = BangMa(bm.duong_dan)
    try:
        bm2.mo("sai-mat-khau")
        kiem("sai mật khẩu bị chặn", False)
    except SaiMatKhau:
        kiem("sai mật khẩu bị chặn", True)
    bm2.mo("matkhau-thu-123")
    kiem("mở đúng mật khẩu đọc lại 6 em", len(bm2.hs) == 6)
    kiem("tra mã -> tên", bm2.tra(bm2.hs[2]["ma"])[0]["ten"] == "Trần Thị Bích Ngọc")
    kiem("báo 1 nhóm trùng tên", len(bm2.trung_ten()) == 1)
    bm.bo_qua = ["Lê Thị Linh"]
    ma = {(h["ten"], h["ngay_sinh"]): h["ma"] for h in bm.hs}

    bo = BoTimTen(bm.hs, bm.bo_qua)
    print("\n2. Che từng loại tệp")
    tao_mau(vao)
    kq_tep = {}
    for ten in sorted(os.listdir(vao)):
        k = che_mot_tep(bo, os.path.join(vao, ten), ra)
        kq_tep[ten] = k
        print(f"     {ten} -> {k.ten_ra or k.loi}  (tên {k.bao_cao.so_ten}, ngày {k.bao_cao.so_ngay}, "
              f"trùng {k.bao_cao.trung_ten}, nghi {k.bao_cao.nghi})")

    w = kq_tep["Bien ban khen thuong Pham Gia Han.docx"]
    c = chu_cua(os.path.join(ra, w.ten_ra))
    kiem("Word: không còn tên HS nào", not khong_con_ten(c), khong_con_ten(c))
    kiem("Word: tên chia 2 run vẫn che", ma[("Trần Thị Bích Ngọc", "01/01/2017")] in c)
    kiem("Word: trùng tên phân biệt bằng ngày sinh cùng hàng bảng",
         ma[("Nguyễn Văn An", "05/11/2018")] in c and ma[("Nguyễn Văn An", "12/03/2018")] in c)
    kiem("Word: ngày sinh cùng hàng bị che", "05/11/2018" not in c and "**/**/****" in c)
    kiem("Word: che cả đầu trang", ma[("Đỗ Quang Huy", "30/09/2017")] in c)
    kiem("Word: tên tệp đã che", "Pham Gia Han" not in w.ten_ra and ma[("Phạm Gia Hân", "14/02/2019")] in w.ten_ra, w.ten_ra)
    kiem("Word: giữ tên giáo viên (danh sách bỏ qua), báo tên lạ 'Vũ Thanh Tùng'",
         "Lê Thị Linh" in c and w.bao_cao.nghi == ["Vũ Thanh Tùng"], w.bao_cao.nghi)

    x = kq_tep["diem-lop-3.xlsx"]
    c = chu_cua(os.path.join(ra, x.ten_ra))
    kiem("Excel: không còn tên HS", not khong_con_ten(c), khong_con_ten(c))
    kiem("Excel: ô ngày sinh (kiểu ngày) bị che", "2018-03-12" not in c and "2018-11-05" not in c)
    kiem("Excel: tên VIẾT HOA không rõ em nào -> HS-???? + báo", "HS-????" in c and x.bao_cao.trung_ten == 1)
    kiem("Excel: giữ công thức + điểm số", "=AVERAGE(D2:D5)" in c and "9.25" in c)

    s = kq_tep["tuyen-duong.pptx"]
    c = chu_cua(os.path.join(ra, s.ten_ra))
    kiem("PowerPoint: không còn tên, ngày sinh trong bảng bị che", not khong_con_ten(c) and "14/02/2019" not in c, c)

    d = kq_tep["dat-giai.pdf"]
    c = chu_cua(os.path.join(ra, d.ten_ra))
    kiem("PDF chữ: tên bị XÓA khỏi lớp chữ (copy không ra)", not khong_con_ten(c), c)
    kiem("PDF chữ: có mã + ngày sinh che + giữ người lập",
         ma[("Lê Hoàng Minh Khôi", "23/07/2016")] in c and "01/01/2017" not in c and "le thi linh" in chuan(c), c)

    co = che_anh.co_ocr()
    kiem("máy có Tesseract tiếng Việt", co)
    if co:
        a = kq_tep["phieu-suc-khoe.jpg"]
        c = chu_cua(os.path.join(ra, a.ten_ra))
        kiem("Ảnh: đọc lại bản đã che không còn tên HS", not khong_con_ten(c), c)
        kiem("Ảnh: che 2 tên + ngày sinh", a.bao_cao.so_ten == 2 and a.bao_cao.so_ngay == 1, vars(a.bao_cao))
        from PIL import Image
        kiem("Ảnh: không còn EXIF", not Image.open(os.path.join(ra, a.ten_ra)).getexif())
        p = kq_tep["phieu-scan.pdf"]
        kiem("PDF scan: che 2 tên + ngày sinh", p.bao_cao.so_ten == 2 and p.bao_cao.so_ngay == 1, vars(p.bao_cao))
    kiem("Word .doc đời cũ: báo lưu lại thành .docx, không xuất tệp", "Lưu thành" in kq_tep["cu.doc"].loi
         and not kq_tep["cu.doc"].ten_ra)
    kiem("không ghi đè / không để lại tệp dở", not [f for f in os.listdir(ra) if "dang-che" in f])

    print(f"\nKết quả: {len(DAT)} đạt, {len(LOI)} lỗi")
    if giu:
        print("Giữ thư mục:", goc)
    else:
        import shutil
        shutil.rmtree(goc)
    return 1 if LOI else 0


if __name__ == "__main__":
    sys.exit(main())
