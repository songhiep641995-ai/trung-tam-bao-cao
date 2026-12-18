"""GĐ13 – tạo mẫu báo cáo giả (Word + Excel) và dữ liệu giả để chạy thử trang Mẫu báo cáo.

  python thu-nghiem/tao_mau_bao_cao.py <thư mục ra>              → mau-so-ket.docx, mau-thong-ke.xlsx, mau-lon.docx
  THU_MUC_DU_LIEU=/tmp/web python thu-nghiem/tao_mau_bao_cao.py --nap   → nạp dữ liệu trường + hồ sơ LMS + Sổ sự kiện giả

Không có dữ liệu thật: mã HS ngẫu nhiên, tên giáo viên giả.
"""
import os
import random
import sys
import time

NAM_HOC = "2026-2027"


def tao_mau(thu_muc: str, so_dong_lon: int = 0):
    import docx
    import openpyxl
    from openpyxl.styles import Border, Side
    os.makedirs(thu_muc, exist_ok=True)
    d = docx.Document()
    for t in ("UBND PHƯỜNG TÂN HÒA", "TRƯỜNG TIỂU HỌC ĐỐNG ĐA", "BÁO CÁO SƠ KẾT HỌC KÌ I NĂM HỌC 2026-2027"):
        d.add_paragraph(t)
    d.add_paragraph("I. Quy mô trường lớp")
    d.add_paragraph("1. Tổng số lớp: .......... lớp.")
    d.add_paragraph("2. Tổng số học sinh: .......... em, trong đó học sinh nữ: .......... em, học sinh dân tộc: .......... em.")
    d.add_paragraph("3. Tổng số cán bộ, giáo viên, nhân viên: .......... người.")
    d.add_paragraph("II. Kết quả thực hiện nhiệm vụ")
    b = d.add_table(rows=1, cols=3)
    b.style = "Table Grid"
    for i, t in enumerate(("Nội dung", "Số lượng", "Ghi chú")):
        b.rows[0].cells[i].text = t
    for t in ("Số hoạt động trải nghiệm đã tổ chức", "Tỉ lệ hoàn thành bài giảng trên LMS",
              "Số học sinh được khen thưởng cấp phường", "Số sách trong thư viện"):
        r = b.add_row().cells
        r[0].text = t
    for k in range(so_dong_lon):
        r = b.add_row().cells
        r[0].text = f"Chỉ tiêu phụ {k + 1}"
    d.add_paragraph("III. Đánh giá chung")
    d.add_paragraph("…………………………………………………………………………………………………")
    d.add_paragraph("Mục lục .......... 5")
    d.add_paragraph("Nơi nhận: ……………")
    d.save(os.path.join(thu_muc, "mau-lon.docx" if so_dong_lon else "mau-so-ket.docx"))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Thống kê"
    ws["A1"] = "THỐNG KÊ HỌC SINH THEO KHỐI"
    vien = Border(*(Side(style="thin"),) * 4)
    for j, t in enumerate(("Khối", "Số lớp", "Số học sinh", "Học sinh nữ"), 1):
        ws.cell(3, j, t).border = vien
    for i in range(1, 6):
        ws.cell(3 + i, 1, f"Khối {i}").border = vien
        for j in range(2, 5):
            ws.cell(3 + i, j).border = vien
    ws.cell(9, 1, "Toàn trường").border = vien
    for j in range(2, 5):
        ws.cell(9, j).border = vien
    wb.save(os.path.join(thu_muc, "mau-thong-ke.xlsx"))


def nap_du_lieu():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from app.kho import csdl, du_lieu_truong as dlt, doc_hieu, ghep_anh, web_truong, bao_cao_mau
    csdl.khoi_tao(); dlt.khoi_tao(); web_truong.khoi_tao(); ghep_anh.khoi_tao(); doc_hieu.khoi_tao(); bao_cao_mau.khoi_tao()
    rd = random.Random(7)
    chu = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
    lop = [f"{k}/{i}" for k in range(1, 6) for i in range(1, 7)][:28]
    hs, da = [], set()
    while len(hs) < 858:
        ma = "HS-" + "".join(rd.choice(chu) for _ in range(5))
        if ma in da:
            continue
        da.add(ma)
        l = lop[len(hs) % 28]
        hs.append({"ma": ma, "khoi": l[0], "lop": l, "gioi_tinh": "Nữ" if rd.random() < .48 else "Nam",
                   "dan_toc": "Kinh" if rd.random() > .04 else rd.choice(["Hoa", "Khmer", "Chăm"]),
                   "trang_thai": "Đang học" if len(hs) >= 9 else "Chuyển đi", "nam_sinh": str(2021 - int(l[0]) + 1)})
    dlt.nap("hoc_sinh", NAM_HOC, hs)
    dlt.nap("lop", NAM_HOC, [{"ten_lop": l, "khoi": l[0], "gvcn": f"Giáo viên {i + 1}", "nn1": "Tiếng Anh"} for i, l in enumerate(lop)])
    dlt.nap("giao_vien", NAM_HOC, [{"ho_ten": f"Giáo viên {i + 1}", "gioi_tinh": "Nam" if i % 9 == 0 else "Nữ",
                                    "trang_thai": "Đang làm việc" if i < 51 else "Nghỉ hưu",
                                    "vi_tri": "Giáo viên" if i > 2 else "Cán bộ quản lý"} for i in range(53)])
    with csdl.ket_noi() as c:
        def ho_so(ten, ngay, loai="BC"):
            cur = c.execute("INSERT INTO ho_so (ten_goc, duoi, sha256, co_byte, nguon, nguoi_nop, ten_nguoi_nop, pham_vi, "
                            "trang_thai, loai, ngay, nam_hoc, tieu_de, ten_hien_thi, duong_dan, nap_luc, cap_nhat_luc) "
                            "VALUES (?, '.xlsx', ?, 1000, 'tai_len', 1, 'Cô Linh', 'chung', 'xong', ?, ?, ?, ?, ?, 'goc/x', ?, ?)",
                            (ten + ".xlsx", f"sha-{ten}-{time.time()}", loai, ngay, NAM_HOC, ten, ten, time.time(), time.time()))
            return cur.lastrowid
        for th, tl in (("10", "81,20%"), ("11", "84,90%"), ("12", "87,45%")):
            h = ho_so(f"Thống kê hoạt động bài dạy trên LMS tháng {th}", f"2026-{th}-28")
            c.execute("INSERT INTO o_bang VALUES (?, 'LMS', 30, 'D', 'Toàn trường', 'Tỉ lệ hoàn thành bài giảng', ?)", (h, tl))
            c.execute("INSERT INTO o_bang VALUES (?, 'LMS', 30, 'E', 'Toàn trường', 'Tỉ lệ hoàn thành bài tập', '79,10%')", (h,))
        h = ho_so("Báo cáo thư viện tháng 11", "2026-11-30")
        c.execute("INSERT INTO su_kien (ho_so_id, chu_de, ten, gia_tri, don_vi, nam_hoc, cau_goc, nguon, khoa, luc) "
                  "VALUES (?, 'Thư viện', 'Số sách trong thư viện', '12.318', 'cuốn', ?, 'Thư viện hiện có 12.318 cuốn sách.', "
                  "'van_ban', ?, ?)", (h, NAM_HOC, doc_hieu._khoa("Thư viện", "Số sách trong thư viện", NAM_HOC), time.time()))
        for k, (ten, ngay, co_anh) in enumerate((("Kế hoạch tập huấn PCCC", "2026-11-05", 1), ("Kế hoạch 20/11", "2026-11-02", 1),
                                                  ("Kế hoạch AIROC", "2026-11-10", 1), ("Kế hoạch trường học hạnh phúc", "2026-11-16", 0))):
            h = ho_so(ten, ngay, "KH")
            if co_anh:
                c.execute("INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, so_anh, doc_luc) "
                          "VALUES (?, 'tin', 'http://web', ?, ?, 8, ?)", (900 + k, ten, ngay + " 08:00", time.time()))
                c.execute("INSERT INTO ghep_anh (tin_id, ho_so_id, diem, trang_thai) VALUES (?, ?, 1, 'tu_dong')", (900 + k, h))
    print("đã nạp 858 HS, 28 lớp, 53 nhân sự, 3 bảng LMS, 1 sự kiện thư viện, 4 kế hoạch (3 có ảnh)")


if __name__ == "__main__":
    if sys.argv[1:] == ["--nap"]:
        nap_du_lieu()
    else:
        tao_mau(sys.argv[1] if len(sys.argv) > 1 else "mau-bao-cao-thu")
        tao_mau(sys.argv[1] if len(sys.argv) > 1 else "mau-bao-cao-thu", so_dong_lon=250)
