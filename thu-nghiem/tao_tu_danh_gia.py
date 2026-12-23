"""GĐ15 – thông tư mẫu rút gọn + kho hồ sơ giả để chạy thử trang Báo cáo tự đánh giá.

  python thu-nghiem/tao_tu_danh_gia.py <thư mục ra>                       → thong-tu-mau.docx (3 tiêu chí, 2 nhóm đối tượng)
  THU_MUC_DU_LIEU=/tmp/web python thu-nghiem/tao_tu_danh_gia.py --nap [n]  → dữ liệu trường + hồ sơ giả (thêm n hồ sơ nhiễu)
  THU_MUC_DU_LIEU=/tmp/web python thu-nghiem/tao_tu_danh_gia.py --moi      → thêm hồ sơ "kết quả bồi dưỡng" vừa nộp

Nội dung tiêu chí 2.2 là lời Thông tư 57/2026 (văn bản công khai). Hồ sơ, con số, tên giáo viên đều bịa.
"""
import os
import sys
import time

from tao_mau_bao_cao import NAM_HOC, nap_du_lieu

MUC_1 = ("Nhà trường có đội ngũ giáo viên đáp ứng yêu cầu thực hiện Chương trình giáo dục phổ thông về số lượng, cơ cấu môn học và hoạt động "
         "giáo dục, trình độ đào tạo, phẩm chất, đạo đức nghề nghiệp và chuẩn nghề nghiệp hoặc tiêu chuẩn chức danh theo quy định. Giáo viên "
         "được phân công nhiệm vụ phù hợp với chuyên môn, năng lực và điều kiện thực tế; thực hiện kế hoạch giáo dục, kế hoạch bài dạy, "
         "đánh giá học sinh, sinh hoạt chuyên môn và bồi dưỡng theo quy định hoặc kế hoạch của nhà trường.")
MUC_2 = ("Nhà trường theo dõi, rà soát tình hình đội ngũ giáo viên để điều chỉnh phân công, bồi dưỡng, hỗ trợ chuyên môn; duy trì hoặc nâng "
         "cao mức độ đáp ứng về số lượng, cơ cấu, trình độ đào tạo và chuẩn nghề nghiệp của giáo viên. Giáo viên vận dụng kết quả bồi dưỡng, "
         "sinh hoạt chuyên môn, kết quả đánh giá học sinh, sản phẩm học tập và phản hồi phù hợp để điều chỉnh phương pháp dạy học, giáo dục, "
         "hỗ trợ học sinh và nâng cao hiệu quả thực hiện Chương trình giáo dục phổ thông.")
KE_HOACH = [
    "Đội ngũ: Nhà trường bố trí đủ giáo viên đứng lớp. Giáo viên đạt chuẩn 48/48 (100%) và trên chuẩn 05/48 theo thống kê đầu năm.",
    "Tổ chuyên môn tổ chức sinh hoạt chuyên môn định kỳ 2 tuần/lần theo hướng nghiên cứu bài học. Giáo viên soạn kế hoạch bài dạy trước 01 tuần.",
    "Mục tiêu năm học: 100% giáo viên hoàn thành bồi dưỡng thường xuyên theo quy định.",
]


def tao_thong_tu(duong: str):
    import docx
    d = docx.Document()
    for nhom, cac in (("CƠ SỞ GIÁO DỤC MẦM NON", [("2.2", "Giáo viên mầm non", "Nội dung dành cho mầm non, không dùng cho tiểu học.", "Nội dung mức 2 của mầm non.")]),
                      ("CƠ SỞ GIÁO DỤC PHỔ THÔNG", [("2.1", "Cán bộ quản lý", "Hiệu trưởng đáp ứng tiêu chuẩn theo quy định, thực hiện đúng nhiệm vụ, quyền hạn.",
                                                       "Hiệu trưởng được đánh giá đạt chuẩn ở mức khá trở lên."), ("2.2", "Giáo viên", MUC_1, MUC_2)])):
        d.add_paragraph(f"TIÊU CHUẨN ĐỐI VỚI {nhom}")
        b = d.add_table(rows=1, cols=3)
        for i, t in enumerate(("Tiêu chí", "Mức", "Nội dung")):
            b.rows[0].cells[i].text = t
        for ma, ten, m1, m2 in cac:
            for i, m in enumerate((m1, m2), 1):
                o = b.add_row().cells
                o[0].text, o[1].text, o[2].text = f"Tiêu chí {ma}. {ten}", f"Mức {i}", m
    d.save(duong)


def them_ho_so(ten: str, doan: list[str], loai="KH", nam_hoc=NAM_HOC) -> int:
    from app.kho import csdl
    luc = time.time()
    with csdl.ket_noi() as c:
        i = c.execute("INSERT INTO ho_so (ten_goc, duoi, sha256, co_byte, nguon, nguoi_nop, ten_nguoi_nop, pham_vi, trang_thai, loai, nam_hoc, "
                      "tieu_de, ten_hien_thi, duong_dan, nap_luc, cap_nhat_luc) VALUES (?, '.docx', ?, 1000, 'tai_len', 1, 'Người thử', 'chung', "
                      "'xong', ?, ?, ?, ?, 'goc/x', ?, ?)", (ten + ".docx", f"sha-{ten}-{luc}", loai, nam_hoc, ten, ten, luc, luc)).lastrowid
    csdl.ghi_chi_muc(i, [(k, x) for k, x in enumerate(doan, 1)], [])
    return i


def nap(so_nhieu: int = 0):
    from app.kho import du_lieu_truong as dlt, tu_danh_gia
    nap_du_lieu()
    tu_danh_gia.khoi_tao()
    mon = ["Tiểu học"] * 35 + ["Tiếng Anh"] * 6 + ["Giáo dục thể chất"] * 3 + ["Mĩ thuật"] * 2 + ["Âm nhạc"] + ["Tin học"]
    dlt.nap("giao_vien", NAM_HOC, [
        {"ho_ten": f"Giáo viên {i + 1}", "gioi_tinh": "Nam" if i % 9 == 0 else "Nữ", "trang_thai": "Đang làm việc", "vi_tri": "Giáo viên",
         "trinh_do": "Thạc sĩ" if i % 12 == 5 else "Đại học sư phạm", "mon_day": m} for i, m in enumerate(mon)]
        + [{"ho_ten": f"Quản lý {i}", "gioi_tinh": "Nữ", "trang_thai": "Đang làm việc", "vi_tri": "Hiệu trưởng" if i == 1 else "Phó hiệu trưởng",
            "trinh_do": "Thạc sĩ"} for i in (1, 2, 3)])
    them_ho_so("Kế hoạch 901 Kế hoạch giáo dục nhà trường năm học 2026-2027", KE_HOACH)
    them_ho_so("Kế hoạch 902 Tổ chức chuyên đề đổi mới phương pháp dạy học khối 5",
               ["Tổ khối 5 thực hiện 03 chuyên đề về dạy học theo trạm. Sau mỗi chuyên đề, tổ họp rút kinh nghiệm."])
    them_ho_so("Báo cáo 903 Tình hình đội ngũ tháng 02 năm 2025", ["Biên chế giáo viên: 48 người, dạy 28 lớp."], "BC", "2024-2025")
    them_ho_so("Thông tư 904 Quy định sinh hoạt chuyên môn", ["Tổ chuyên môn sinh hoạt chuyên môn ít nhất 2 tuần một lần."], "TT")
    them_ho_so("Kế hoạch 905 Giáo dục năm học 2015-2016", ["Bồi dưỡng thường xuyên năm 2015 cho giáo viên."], "KH", "2015-2016")
    for k in range(so_nhieu):
        them_ho_so(f"Kế hoạch {1000 + k} Hoạt động thử số {k}", [f"Đoạn {j} của hoạt động {k}: lớp tham gia, thời gian, địa điểm, kinh phí. " * 6
                                                              + ("Có nhắc sinh hoạt chuyên môn nhưng không liên quan." if (j + k) % 40 == 0 else "") for j in range(8)])
    print(f"đã nạp 48 giáo viên, 3 quản lý, 5 hồ sơ chính, {so_nhieu} hồ sơ nhiễu")


def nap_moi() -> int:
    return them_ho_so("Báo cáo 950 Kết quả bồi dưỡng thường xuyên năm học 2025-2026",
                      ["Có 47/48 giáo viên đã hoàn thành bồi dưỡng thường xuyên năm học 2025-2026; 01 giáo viên nghỉ thai sản được hoãn."], "BC", "2025-2026")


if __name__ == "__main__":
    if sys.argv[1:2] in (["--nap"], ["--moi"]):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        nap(int(sys.argv[2]) if len(sys.argv) > 2 else 0) if sys.argv[1] == "--nap" else nap_moi()
    else:
        ra = sys.argv[1] if len(sys.argv) > 1 else "."
        os.makedirs(ra, exist_ok=True)
        tao_thong_tu(os.path.join(ra, "thong-tu-mau.docx"))
