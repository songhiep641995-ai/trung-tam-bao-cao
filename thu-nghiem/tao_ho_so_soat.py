"""GĐ16 – bộ hồ sơ giả để chạy thử trang Soát trước khi nộp. Trường, số hiệu, con số, tên người đều bịa.

  python thu-nghiem/tao_ho_so_soat.py <thư mục ra> [số ảnh]
Ra: nop/ (báo cáo, phiếu, tờ trình), nop-da-sua/ (báo cáo, tờ trình bản sửa), minh-chung/ (MC-01…MC-14: Word, PDF quét, ảnh).
Dùng cùng dữ liệu trường của tao_tu_danh_gia.nap(): 849 học sinh, 28 lớp, 48 giáo viên, 4 thạc sĩ.
"""
import os
import random
import sys

QUOC_HIEU = ["TRƯỜNG TIỂU HỌC MẪU", "Số: {so}", "Phường Mẫu, ngày {d} tháng {t} năm {n}"]
BAO_CAO = [
    "Quy mô năm học 2026-2027: toàn trường có 28 lớp, 849 học sinh, 48 giáo viên; trên chuẩn 05/48 giáo viên.",
    "Tiêu chí 4. Nhà trường giữ vệ sinh trường lớp hằng ngày. Ngày 13/11/2026 trường đón Đoàn kiểm tra an toàn thực phẩm của phường.",
    "Tiêu chí 9. Có 820 học sinh tham gia bán trú và 120 học sinh tham gia câu lạc bộ.",
    "Tiêu chí 10. Cán bộ quản lý, giáo viên hoàn thành lớp bồi dưỡng về trường học xanh do Sở tổ chức.",
    "Tiêu chí 13. Kết quả được công khai qua [kênh: website trường, Zalo nhóm lớp, họp cha mẹ học sinh...] để phụ huynh theo dõi.",
]
DA_SUA = {1: "Tiêu chí 4. Nhà trường giữ vệ sinh trường lớp hằng ngày. Ngày 05/11/2026 trường đón Đoàn kiểm tra an toàn thực phẩm của phường. "
             "Nhà vệ sinh học sinh đôi lúc còn mùi, trường đã phân công trực vệ sinh hai lần mỗi buổi.",
          3: "Tiêu chí 10. Hiệu trưởng tham dự lớp bồi dưỡng về trường học xanh do Sở tổ chức.",
          4: "Tiêu chí 13. Kết quả được công khai qua website trường và họp cha mẹ học sinh để phụ huynh theo dõi."}


def word(duong: str, so: str, ngay: tuple, loai: str, trich_yeu: str, than: list[str]):
    import docx
    d = docx.Document()
    for x in QUOC_HIEU:
        d.add_paragraph(x.format(so=so, d=ngay[0], t=ngay[1], n=ngay[2]))
    d.add_paragraph(loai)
    d.add_paragraph(trich_yeu)
    for x in than:
        d.add_paragraph(x)
    os.makedirs(os.path.dirname(duong), exist_ok=True)
    d.save(duong)


def _phong(co):
    from PIL import ImageFont
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, co)
    return ImageFont.load_default(co)


def quet(duong: str, cac_trang: list[list[str]]):
    """PDF quét: mỗi trang là một ảnh, không có lớp chữ."""
    from PIL import Image, ImageDraw
    ra = []
    for dong in cac_trang:
        a = Image.new("RGB", (1654, 2339), "white")
        v = ImageDraw.Draw(a)
        for i, x in enumerate(dong):
            v.text((130, 140 + i * 62), x, fill="black", font=_phong(32))
        ra.append(a)
    os.makedirs(os.path.dirname(duong), exist_ok=True)
    ra[0].save(duong, save_all=True, append_images=ra[1:], resolution=200)


def anh(duong: str, hat: int, co=(1600, 1200), chat=88):
    """Ảnh "hoạt động" giả: nhiều mảng màu; cùng số hạt thì cùng nội dung dù khác cỡ, khác độ nén."""
    from PIL import Image, ImageDraw
    r = random.Random(hat)
    a = Image.new("RGB", (800, 600), tuple(r.randrange(40, 200) for _ in range(3)))
    v = ImageDraw.Draw(a)
    for _ in range(40):
        x, y = r.randrange(800), r.randrange(600)
        v.ellipse((x - 90, y - 90, x + 90, y + 90), fill=tuple(r.randrange(256) for _ in range(3)))
    os.makedirs(os.path.dirname(duong), exist_ok=True)
    a.resize(co).save(duong, quality=chat)


def tao(ra: str, so_anh: int = 120):
    bc = dict(so="477/BC-THM", ngay=("20", "11", "2026"), loai="BÁO CÁO", trich_yeu="Kết quả xây dựng Trường học xanh năm học 2026-2027")
    tt = dict(so="481/TTr-THM", ngay=("23", "11", "2026"), loai="TỜ TRÌNH", trich_yeu="Về việc đề nghị công nhận Trường học xanh năm học 2026-2027")
    word(f"{ra}/nop/477-BC Truong hoc xanh.docx", than=BAO_CAO, **bc)
    word(f"{ra}/nop/481-TTr De nghi cong nhan.docx", than=["Trường có 28 lớp, 848 học sinh. Kính đề nghị xem xét, công nhận."], **tt)
    word(f"{ra}/nop/Phieu tu danh gia.docx", "", ("20", "11", "2026"), "PHIẾU TỰ ĐÁNH GIÁ", "Trường học xanh năm học 2026-2027",
         ["Người lập phiếu: ................................", "Quy mô: 28 lớp, 849 học sinh."])
    word(f"{ra}/nop-da-sua/477-BC Truong hoc xanh.docx", than=[DA_SUA.get(i, x) for i, x in enumerate(BAO_CAO)], **bc)
    word(f"{ra}/nop-da-sua/481-TTr De nghi cong nhan.docx", than=["Trường có 28 lớp, 849 học sinh. Kính đề nghị xem xét, công nhận."], **tt)
    mc = f"{ra}/minh-chung"
    for k in range(1, 15):
        word(f"{mc}/MC-{k:02d} Muc {k}/{400 + k}-KH Hoat dong muc {k}.docx", f"{400 + k}/KH-THM", ("05", "10", "2026"), "KẾ HOẠCH",
             f"Tổ chức hoạt động thứ {k} năm học 2026-2027", [f"Nội dung {j}: lớp tham gia, thời gian, địa điểm, kinh phí của hoạt động {k}. " * 8 for j in range(12)])
    for k in (1, 2):
        word(f"{mc}/MC-03 Muc 3/Bien ban {k}.docx", "", ("12", str(k + 2), "2026"), "BIÊN BẢN", f"Kiểm tra vệ sinh lần {k} năm học 2025-2026", ["Các lớp thực hiện tốt."])
    quet(f"{mc}/MC-04 Muc 4/MC-04.2 Bien ban doan phuong.pdf", [["ỦY BAN NHÂN DÂN PHƯỜNG MẪU", "BIÊN BẢN", "Kiểm tra an toàn thực phẩm", "",
         "Hôm nay, ngày 05/11/2026, Đoàn kiểm tra an toàn thực phẩm của phường", "đã làm việc tại Trường Tiểu học Mẫu."], ["Kết luận: bếp ăn sạch, có lưu mẫu thức ăn."]])
    word(f"{mc}/MC-04 Muc 4/449-TB Ket qua kiem tra.docx", "449/TB-THM", ("27", "10", "2026"), "THÔNG BÁO", "Kết quả kiểm tra vệ sinh môi trường",
         ["Tồn tại: nhà vệ sinh học sinh đôi lúc còn mùi, khu tập kết rác chưa được vệ sinh thường xuyên."])
    quet(f"{mc}/MC-09 Muc 9/16-KH Cau lac bo.pdf", [["LIÊN ĐỘI TRƯỜNG TIỂU HỌC MẪU", "KẾ HOẠCH", "Câu lạc bộ Phát thanh năm học 2026-2027", "", "DANH SÁCH THÀNH VIÊN",
         "1  Nguyễn Văn Thử   4/2", "2  Trần Thị Mẫu   5/1", "3  Lê Hoàng Giả   5/3"]])
    word(f"{mc}/MC-10 Muc 10/Ke hoach cua So.docx", "900/KH-SGDĐT", ("01", "10", "2026"), "KẾ HOẠCH", "Bồi dưỡng về trường học xanh năm học 2026-2027",
         ["Thành phần tham dự: mỗi trường cử 01 hiệu trưởng hoặc cấp phó."])
    for i in range(so_anh):                     # cứ 5 ảnh có 1 ảnh lặp lại (khác cỡ, khác độ nén)
        k = i % 14 + 1
        goc = i - 14 if i >= 14 and i % 5 == 0 else i
        anh(f"{mc}/MC-{k:02d} Muc {k}/Anh {i + 1}.jpg", goc, (1600, 1200) if goc == i else (1280, 960), 88 if goc == i else 70)
    open(f"{mc}/MC-01 Muc 1/anh cu.rar", "wb").write(b"Rar!thu")


if __name__ == "__main__":
    tao(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 120)
