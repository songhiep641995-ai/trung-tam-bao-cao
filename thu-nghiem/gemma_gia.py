"""Gemma giả để chạy thử GĐ5 (không tốn khóa thật). Cùng kiểu trả lời với Google AI Studio.

  python thu-nghiem/gemma_gia.py 8766
Rồi chạy website với KHO_AI_GOOGLE_URL=http://127.0.0.1:8766/v1beta GOOGLE_API_KEY=gia
Luật giả: hồ sơ nào có ĐỦ các chữ (bỏ dấu, dài > 2 hoặc là số) của câu hỏi thì "đúng", còn lại "gần giống".
Câu hỏi có chữ "quatai" thì trả lỗi 503 (Google bận); có chữ "gemmaban" thì chỉ Gemma báo 503 (mô hình phụ vẫn trả lời). GET /dem cho biết đã bị gọi bao nhiêu lần.
"""
import json
import os
import time
import re
import sys
import unicodedata
from http.server import BaseHTTPRequestHandler, HTTPServer

DEM = 0
CUOI = ""          # lời nhắc gần nhất (GĐ7: kiểm tra tên học sinh đã bị che)
THUA_SO = {"luong", "nhieu", "tong", "lieu", "lay"}
THUA = {"cho", "toi", "tim", "nam", "hoc", "cua", "co", "khong", "bao", "cao", "hoach"}


def bo_dau(s):
    s = unicodedata.normalize("NFD", s.lower()).replace("đ", "d")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# GĐ15: cách tách thử cho tiêu chí 2.2 trong thu-nghiem/tao_tu_danh_gia.py (tiêu chí khác tách theo dấu câu)
Y_GIA = [("số lượng", "Số lượng", ["Danh sách giáo viên", "Danh sách lớp"]),
         ("cơ cấu môn học và hoạt động giáo dục", "Cơ cấu môn học", ["Danh sách giáo viên theo môn", "Số tiết từng môn"]),
         ("trình độ đào tạo", "Trình độ đào tạo", ["Danh sách giáo viên có trình độ"]),
         ("phẩm chất, đạo đức nghề nghiệp", "Phẩm chất, đạo đức", ["Kết quả xếp loại viên chức", "Biên bản xét kỷ luật (nếu có)"]),
         ("chuẩn nghề nghiệp hoặc tiêu chuẩn chức danh", "Chuẩn nghề nghiệp", ["Kết quả đánh giá chuẩn nghề nghiệp"]),
         ("phân công nhiệm vụ phù hợp", "Phân công phù hợp", ["Quyết định phân công nhiệm vụ", "Bảng phân công chuyên môn có số tiết"]),
         ("kế hoạch giáo dục, kế hoạch bài dạy", "Kế hoạch giáo dục, bài dạy", ["Kế hoạch giáo dục nhà trường", "Biên bản duyệt kế hoạch bài dạy"]),
         ("đánh giá học sinh", "Đánh giá học sinh", ["Biên bản kiểm tra hồ sơ đánh giá học sinh"]),
         ("sinh hoạt chuyên môn", "Sinh hoạt chuyên môn", ["Biên bản sinh hoạt tổ chuyên môn"]),
         ("bồi dưỡng", "Bồi dưỡng", ["Kế hoạch bồi dưỡng thường xuyên", "Kết quả bồi dưỡng thường xuyên"]),
         ("theo dõi, rà soát tình hình đội ngũ giáo viên", "Theo dõi, rà soát đội ngũ", ["Biên bản rà soát đội ngũ"]),
         ("điều chỉnh phân công, bồi dưỡng, hỗ trợ chuyên môn", "Điều chỉnh, hỗ trợ", ["Bằng chứng trước và sau điều chỉnh"]),
         ("duy trì hoặc nâng cao mức độ đáp ứng", "Duy trì, nâng cao", ["Số liệu đội ngũ 3 năm học"]),
         ("vận dụng kết quả bồi dưỡng, sinh hoạt chuyên môn, kết quả đánh giá học sinh, sản phẩm học tập và phản hồi phù hợp để điều chỉnh phương pháp dạy học, giáo dục",
          "Vận dụng để đổi mới dạy học", ["Biên bản chuyên đề, dự giờ góp ý"]),
         ("nâng cao hiệu quả thực hiện Chương trình", "Nâng cao hiệu quả", ["Kết quả học sinh qua các năm"])]
MUC_GIA = {y[0]: "2" for y in Y_GIA[10:]}
THIEU_GIA = {"so": "định mức Tổng phụ trách Đội", "co": "số tiết từng môn", "phan": "quyết định phân công nhiệm vụ", "ke": "kết quả thực hiện",
             "sinh": "biên bản sinh hoạt tổ chuyên môn", "boi": "kết quả bồi dưỡng", "duy": "số liệu năm học trước", "van": "biên bản góp ý sau chuyên đề"}


KHOA_TRA = {"_doi_chieu": "cau", "_so_so": "lech"}


class May(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self._gui(200, {"dem": DEM, "cuoi": CUOI})

    def do_POST(self):
        global DEM, CUOI
        DEM += 1
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        loi_nhac = body["contents"][0]["parts"][0]["text"]
        CUOI = loi_nhac
        if "lập CÔNG THỨC điền mẫu" in loi_nhac:   # GĐ13 mẫu báo cáo
            return self._cong_thuc(loi_nhac)
        if "viết các đoạn NHẬN XÉT" in loi_nhac:   # GĐ14 nhận xét
            return self._nhan_xet(loi_nhac)
        if "SOÁT HỒ SƠ TRƯỚC KHI NỘP" in loi_nhac or "KIỂM LẠI CHỖ BỎ SÓT" in loi_nhac:   # GĐ16 soát trước khi nộp
            time.sleep(float(os.environ.get("GEMMA_GIA_CHAM", "0")))
            return self._tra(self._soat(loi_nhac), loi_nhac)
        for dau, ham in (("TÁCH TIÊU CHÍ", self._tach_y), ("KẾ HOẠCH TÌM MINH CHỨNG", self._tim_mc),   # GĐ15 tự đánh giá
                         ("XÉT MINH CHỨNG", self._xet_mc), ("DÒ LẠI KHO HỒ SƠ", self._do_lai), ("VIẾT HIỆN TRẠNG", self._viet_ht),
                         ("ĐỌC LẠI BÁO CÁO", self._doc_lai), ("ĐỐI CHIẾU TỪNG CÂU", self._doi_chieu), ("SO SỐ GIỮA CÁC Ý", self._so_so)):
            if dau in loi_nhac:
                time.sleep(float(os.environ.get("GEMMA_GIA_CHAM", "0")))
                return self._tra({KHOA_TRA.get(ham.__name__, "y"): ham(loi_nhac)}, loi_nhac)
        if '"su_kien"' in loi_nhac:   # GĐ11 đọc hiểu: lấy con số đầu tiên (không phải năm) của mỗi câu
            time.sleep(float(os.environ.get("GEMMA_GIA_CHAM", "0")))   # chụp ảnh lúc "ĐANG ĐỌC"
            return self._doc_hieu(loi_nhac)
        cau = re.search(r"«(.*?)»", loi_nhac).group(1)
        if "quatai" in bo_dau(cau) or ("gemmaban" in bo_dau(cau) and "/models/gemma" in self.path):
            return self._gui(503, {"error": {"code": 503, "message": "overloaded"}})
        tu = [t for t in re.findall(r"\w+", bo_dau(cau)) if (len(t) > 2 or t.isdigit()) and t not in THUA]
        if '"chon"' in loi_nhac:   # GĐ8 lấy số liệu: chọn chỗ có đủ từ khóa, bỏ chỗ "tham khảo"
            tu = [t for t in tu if t not in THUA_SO]
            chon = [int(so) for so, dong in re.findall(r"^(\d+)\. (.*)$", loi_nhac, re.M)
                    if all(t in set(re.findall(r"\w+", bo_dau(dong))) for t in tu) and "tham khao" not in bo_dau(dong)]
            tra = json.dumps({"chon": chon, "nhan_xet": "Lấy số tổng của từng năm học."}, ensure_ascii=False)
            return self._gui(200, {"candidates": [{"content": {"parts": [{"text": tra}]}}],
                                   "usageMetadata": {"promptTokenCount": len(loi_nhac) // 3, "candidatesTokenCount": 20}})
        dung, gan = [], []
        for so, dong in re.findall(r"^(\d+)\. (.*)$", loi_nhac, re.M):
            chu = set(re.findall(r"\w+", bo_dau(dong)))
            (dung if all(t in chu for t in tu) else gan).append(int(so))
        nx = "Có hồ sơ đúng tên và năm học." if dung else "Chưa có hồ sơ đúng hẳn, chỉ có hồ sơ gần giống."
        tra = json.dumps({"dung": dung, "gan": gan, "nhan_xet": nx}, ensure_ascii=False)
        self._gui(200, {"candidates": [{"content": {"parts": [{"text": "```json\n" + tra + "\n```"}]}}],
                        "usageMetadata": {"promptTokenCount": len(loi_nhac) // 3, "candidatesTokenCount": 40}})

    def _soat(self, loi_nhac):
        """GĐ16: nêu các lỗi cài sẵn trong thu-nghiem/tao_ho_so_soat.py nếu cả hai câu đều có trong lời nhắc, kèm một chỗ bịa."""
        if "KIỂM LẠI CHỖ BỎ SÓT" in loi_nhac:
            cau = "Nhà vệ sinh học sinh đôi lúc còn mùi, trường đã phân công trực"
            return {"da_nhac": [{"so": 1, "trich": cau}] if cau in loi_nhac else []}
        tep = re.split(r"^\[T(\d+)\] ", loi_nhac.split("ĐÃ BÁO RỒI")[0], flags=re.M)
        khoi = [(f"T{a}", re.sub(r"\s+", " ", b)) for a, b in zip(tep[1::2], tep[2::2])]
        tim = lambda c: next((t for t, b in khoi if c in b), None)
        ra = [{"loai": "lech", "ten": "Chỗ AI tự bịa ra", "chi_tiet": "Không có trong tệp nào.", "trich": [
            {"tep": khoi[0][0], "trich": "câu này không có trong tệp", "gia_tri": "1"}, {"tep": khoi[0][0], "trich": "câu kia cũng không có 2", "gia_tri": "2"}]}]
        a, b = "Ngày 13/11/2026 trường đón Đoàn kiểm tra an toàn thực phẩm", "ngày 05/11/2026, Đoàn kiểm tra an toàn thực phẩm"
        if tim(a) and tim(b):
            ra.append({"loai": "lech", "ten": "Ngày đoàn kiểm tra lệch: 13/11 và 05/11/2026", "chi_tiet": "Báo cáo ghi khác biên bản của đoàn.",
                       "trich": [{"tep": tim(a), "trich": a, "gia_tri": "13/11/2026"}, {"tep": tim(b), "trich": b, "gia_tri": "05/11/2026"}],
                       "de_nghi": {"tep": tim(a), "cu": a, "moi": a.replace("13/11", "05/11")}})
        a, b = "Cán bộ quản lý, giáo viên hoàn thành lớp bồi dưỡng", "mỗi trường cử 01 hiệu trưởng hoặc cấp phó"
        if tim(a) and tim(b):
            ra.append({"loai": "rong", "ten": "Câu viết rộng hơn minh chứng", "chi_tiet": "Báo cáo ghi cả giáo viên, kế hoạch của Sở chỉ mời hiệu trưởng hoặc cấp phó.",
                       "trich": [{"tep": tim(a), "trich": a}, {"tep": tim(b), "trich": b}]})
        b = "nhà vệ sinh học sinh đôi lúc còn mùi, khu tập kết rác chưa được vệ sinh thường xuyên"
        if tim(b):
            ra.append({"loai": "sot", "ten": "Bỏ sót tồn tại đã ghi nhận", "chi_tiet": "Báo cáo không nhắc tồn tại về nhà vệ sinh và khu tập kết rác.",
                       "trich": [{"tep": tim(b), "trich": b}]})
        return {"cho": ra}

    def _doc_hieu(self, loi_nhac):
        """Câu có chữ "saiso" thì cố tình trả số không có trong câu (để kiểm chương trình bỏ số sai)."""
        ra = []
        for so, dong in re.findall(r"^(\d+)\. (.*)$", loi_nhac, re.M):
            kd = bo_dau(dong)
            for m in re.finditer(r"(?<![\d/.,])\d+(?:[.,]\d+)*%?", dong):
                gt = m.group(0).rstrip(".,")
                if re.fullmatch(r"(19|20)\d\d", gt) or dong[m.end():m.end() + 1] == "/":
                    continue
                truoc = re.findall(r"\w+", dong[:m.start()])[-4:]
                ten = " ".join(truoc) or "Con số"
                chu_de = "Thư viện" if "sach" in kd else "Học sinh" if "hoc sinh" in kd else "Chung"
                ra.append({"c": int(so), "so": "9999" if "saiso" in kd else gt, "chu_de": chu_de,
                           "ten": ten[:1].upper() + ten[1:], "don_vi": "%" if gt.endswith("%") else ""})
                break
        tra = json.dumps({"su_kien": ra}, ensure_ascii=False)
        self._gui(200, {"candidates": [{"content": {"parts": [{"text": tra}]}}],
                        "usageMetadata": {"promptTokenCount": len(loi_nhac) // 3, "candidatesTokenCount": 30 * len(ra)}})

    def _cong_thuc(self, loi_nhac):
        """GĐ13: mỗi ô chọn nguồn theo vài từ khóa (giống cách Haiku hiểu tên ô). Ô "dân tộc" cố tình hỏi lại."""
        sk = re.findall(r"^   - ([^|\n]+) \| (.+)$", loi_nhac.split("C) ")[0].split("B) ")[-1], re.M)
        ra = []
        for so, dong in re.findall(r"^(\d+)\. (.*)$", loi_nhac.split("Các ô cần điền")[-1], re.M):
            kd = bo_dau(re.sub(r"^\[.*?\] ", "", dong).split("‖")[0])
            goi_y = re.search(r"Người duyệt nói về ô này: «(.*?)»", loi_nhac)
            o = {"id": int(so), "chac": True}
            if goi_y and "nu" in bo_dau(goi_y.group(1)):
                o.update(nguon="du_lieu", sql="SELECT COUNT(*) FROM dl_hoc_sinh WHERE gioi_tinh='Nữ' AND trang_thai='Đang học'",
                         mo_ta="Đếm học sinh nữ đang học (theo ý người duyệt)")
            elif "ghi chu" in kd or "chu ky" in kd or "noi nhan" in kd:
                o.update(nguon="bo_qua", mo_ta="Không phải ô số liệu")
            elif "danh gia" in kd or "nhan xet" in kd or "ca dong trong" in kd or "phuong huong" in kd:
                o.update(nguon="nhan_xet", y="Đánh giá chung kết quả trong kỳ", mo_ta="Đoạn đánh giá chung")
            elif "ten truong" in kd or "don vi" in kd:
                o.update(nguon="co_dinh", gia_tri="Trường Tiểu học Đống Đa", mo_ta="Tên trường")
            elif "lop" in kd and "so" in kd:
                o.update(nguon="du_lieu", sql="SELECT COUNT(*) FROM dl_lop WHERE COALESCE(giai_the,'') = ''",
                         mo_ta="Đếm lớp trong bảng Lớp, bỏ lớp đã giải thể")
            elif "dan toc" in kd:
                o.update(nguon="du_lieu", chac=False, mo_ta="Học sinh đang học, dân tộc khác “Kinh”",
                         hoi="Mẫu chỉ ghi “học sinh dân tộc”. Em hiểu là học sinh dân tộc thiểu số (không phải Kinh). Đúng không ạ?",
                         sql="SELECT COUNT(*) FROM dl_hoc_sinh WHERE dan_toc != 'Kinh' AND trang_thai='Đang học'")
            elif "khen thuong" in kd:
                o.update(nguon="tay", ly_do="Kho chưa có danh sách khen thưởng", mo_ta="Kho chưa có danh sách khen thưởng")
            elif " nu" in f" {kd}" and "hoc sinh" in kd:
                o.update(nguon="du_lieu", sql="SELECT COUNT(*) FROM dl_hoc_sinh WHERE gioi_tinh='Nữ' AND trang_thai='Đang học'",
                         mo_ta="Học sinh đang học, giới tính Nữ")
            elif "hoc sinh" in kd:
                o.update(nguon="du_lieu", sql="SELECT COUNT(*) FROM dl_hoc_sinh WHERE trang_thai='Đang học'",
                         mo_ta="Đếm học sinh có trạng thái “Đang học”")
            elif "giao vien" in kd or "can bo" in kd or "nhan su" in kd:
                o.update(nguon="du_lieu", sql="SELECT COUNT(*) FROM dl_giao_vien WHERE trang_thai='Đang làm việc'",
                         mo_ta="Nhân sự đang làm việc, không tính nghỉ hưu, chuyển đi")
            elif "hoat dong" in kd or "trai nghiem" in kd:
                o.update(nguon="chi_so", ma="so_ke_hoach_co_anh", chac=False,
                         mo_ta="Kế hoạch có ngày ký trong kỳ và đã có ảnh minh chứng trên web trường",
                         hoi="Em đếm kế hoạch đã có ảnh minh chứng. Thầy cô muốn đếm cả kế hoạch chưa có ảnh không?")
            elif "lms" in kd or "bai giang" in kd:
                o.update(nguon="kho", ho_so="LMS", hang="Toàn trường", cot="Tỉ lệ hoàn thành bài giảng",
                         mo_ta="Bảng thống kê LMS mới nhất trong kỳ, hàng Toàn trường")
            elif "sach" in kd and sk:
                o.update(nguon="su_kien", chu_de=sk[0][0].strip(), ten=sk[0][1].strip(), mo_ta="Con số trong Sổ sự kiện")
            else:
                o.update(nguon="tay", ly_do="Kho chưa có số liệu này", mo_ta="Kho chưa có số liệu này")
            ra.append(o)
        tra = json.dumps({"o": ra}, ensure_ascii=False)
        self._gui(200, {"candidates": [{"content": {"parts": [{"text": "```json\n" + tra + "\n```"}]}}],
                        "usageMetadata": {"promptTokenCount": len(loi_nhac) // 3, "candidatesTokenCount": 60 * len(ra)}})

    def _nhan_xet(self, loi_nhac):
        """GĐ14: viết đoạn nhận xét dùng đúng các số đã điền (lấy 2 số đầu) và tên kế hoạch đầu tiên."""
        so = re.findall(r"^- \[.*?\] (.*?): (.+)$", loi_nhac.split("Kế hoạch, hoạt động")[0], re.M)
        kh = re.findall(r"^- (.+)$", loi_nhac.split("Kế hoạch, hoạt động")[1].split("Các đoạn cần viết")[0], re.M)
        ra = []
        for so_tt, _ in re.findall(r"^(\d+)\. (.*)$", loi_nhac.split("Các đoạn cần viết")[-1], re.M):
            cau = "Trong kỳ, nhà trường duy trì ổn định nền nếp dạy và học"
            if len(so) >= 2:
                cau += f", với {so[0][1]} lớp và {so[1][1]} học sinh"
            cau += "."
            if kh:
                cau += f" Tiêu biểu là hoạt động theo {kh[0]}."
            ra.append({"id": int(so_tt), "van": cau + " Các hoạt động được tổ chức đúng kế hoạch, có minh chứng hình ảnh."})
        tra = json.dumps({"doan": ra}, ensure_ascii=False)
        self._gui(200, {"candidates": [{"content": {"parts": [{"text": tra}]}}],
                        "usageMetadata": {"promptTokenCount": len(loi_nhac) // 3, "candidatesTokenCount": 80 * len(ra)}})

    # ---------- GĐ15 tự đánh giá ----------
    def _tra(self, obj, loi_nhac):
        tra = json.dumps(obj, ensure_ascii=False)
        self._gui(200, {"candidates": [{"content": {"parts": [{"text": tra}]}}],
                        "usageMetadata": {"promptTokenCount": len(loi_nhac) // 3, "candidatesTokenCount": len(tra) // 3}})

    def _tach_y(self, loi_nhac):
        """Tách theo dấu phẩy, chấm phẩy, chấm; bỏ mẩu quá ngắn. Tên ý lấy ở bảng TEN_Y nếu có."""
        ra = []
        for muc, chu in re.findall(r"^Mức (\d): (.+)$", loi_nhac, re.M):
            for trich, ten, can in Y_GIA:
                if trich in chu and MUC_GIA.get(trich, "1") == muc:
                    ra.append({"muc": muc, "trich": trich, "ten": ten, "can": can})
            if not any(x["muc"] == muc for x in ra):
                for m in re.split(r"[,;.]\s+|\.$", chu):
                    if len(m.strip()) > 8:
                        ra.append({"muc": muc, "trich": m.strip(), "ten": " ".join(m.split()[:6]), "can": ["Hồ sơ liên quan"]})
        return ra

    def _tim_mc(self, loi_nhac):
        ra = []
        gv = "FROM dl_giao_vien WHERE vi_tri='Giáo viên' AND trang_thai='Đang làm việc'"
        for so, ten in re.findall(r"^(\d+)\. \(Mức \d\) (.*?): \"", loi_nhac, re.M):
            kd, sql, tu = bo_dau(ten), [], [ten]
            if "so luong" in kd:
                sql = [("Số giáo viên đang làm việc", f"SELECT COUNT(*) {gv}"), ("Số lớp học", "SELECT COUNT(*) FROM dl_lop"),
                       ("Tên giáo viên", "SELECT ho_ten FROM dl_giao_vien LIMIT 5")]          # cố tình: chương trình phải bỏ câu này
                tu = ["định mức giáo viên"]
            elif "co cau" in kd:
                sql, tu = [("Giáo viên theo môn dạy", f"SELECT mon_day, COUNT(*) AS \"số giáo viên\" {gv} GROUP BY mon_day ORDER BY 2 DESC")], ["số tiết từng môn"]
            elif "trinh do" in kd:
                sql, tu = [("Giáo viên theo trình độ", f"SELECT trinh_do, COUNT(*) AS \"số giáo viên\" {gv} GROUP BY trinh_do ORDER BY 2 DESC")], ["trên chuẩn"]
            elif "phan cong" in kd:
                sql, tu = [("Lớp có giáo viên chủ nhiệm", "SELECT COUNT(gvcn) AS \"lớp có chủ nhiệm\", COUNT(*) AS \"tổng số lớp\" FROM dl_lop")], ["phân công chuyên môn"]
            elif "sinh hoat" in kd:
                tu = ["sinh hoạt chuyên môn"]
            elif "boi duong" in kd:
                tu = ["bồi dưỡng thường xuyên"]
            elif "ke hoach" in kd:
                tu = ["kế hoạch bài dạy", "kế hoạch giáo dục"]
            elif "doi moi" in kd:
                tu = ["chuyên đề", "phương pháp dạy học"]
            elif "duy tri" in kd:
                tu = ["biên chế giáo viên"]
            ra.append({"id": int(so), "sql": [{"nhan": a, "sql": b} for a, b in sql], "tu_khoa": tu})
        return ra

    def _xet_mc(self, loi_nhac):
        nguon = dict(re.findall(r"^\[([SDT]\d+)\] (.*)$", loi_nhac, re.M))
        ra = []
        for so, ten, cac in re.findall(r"^(\d+)\. \(Mức \d\) (.*?): \".*Nguồn: (.*)$", loi_nhac, re.M):
            kd, cc, chu = bo_dau(ten), [], ""
            for n in cac.split(", "):
                if n[0] == "S":
                    cc.append({"nguon": n})
                else:
                    nd = nguon[n].split(": ", 1)[1]
                    khoa = {"trinh": "tren chuan", "sinh": "sinh hoat chuyen mon", "boi": "boi duong", "ke h": "ke hoach bai day",
                            "van": "chuyen de", "doi": "chuyen de", "duy": "bien che", "pham": "quy tac ung xu"}
                    k = next((v for d, v in khoa.items() if kd.startswith(d)), "")
                    cau = [c for c in re.split(r"(?<=\.)\s", nd) if k and (k in bo_dau(c) or n[0] == "T" and kd.startswith("sinh") and "thao giang" in bo_dau(c)) and "không liên quan" not in c]
                    if cau:
                        cc.append({"nguon": n, "trich": cau[0]})
                        chu += cau[0]
            o = {"id": int(so), "can_cu": cc, "muc_do": "mot_phan" if cc else "chua", "thieu": THIEU_GIA.get(kd.split()[0], ""), "lech": None}
            if kd.startswith("trinh do"):
                o.update(muc_do="co", thieu="")
                s = next((n for n in cac.split(", ") if n[0] == "S"), None)
                d = next((x["nguon"] for x in cc if x["nguon"][0] == "D"), None)
                a = s and re.search(r"Thạc sĩ: (\d+)", nguon[s])
                b = d and re.search(r"trên chuẩn (\d+)/", nguon[d])
                if a and b and a.group(1) != b.group(1):
                    o["lech"] = {"mo_ta": "Số giáo viên thạc sĩ", "nen": a.group(1),
                                 "chon": [{"gia_tri": a.group(1), "nguon": s}, {"gia_tri": b.group(1), "nguon": d}]}
            if kd.startswith("boi duong") and "đã hoàn thành" in chu:
                o.update(muc_do="co", thieu="")
            ra.append(o)
        return ra

    def _do_lai(self, loi_nhac):
        """Ý "Phẩm chất, đạo đức": lượt đầu tìm sai chữ, lượt này nhìn tên hồ sơ rồi đổi từ khóa. Ý "Sinh hoạt chuyên môn": nhìn ra tin thao giảng."""
        hs, tin = re.findall(r"^\[(\d+)\] (.*)$", loi_nhac, re.M), re.findall(r"^\[(T\d+)\] (.*)$", loi_nhac, re.M)
        ra = []
        for so, ten in re.findall(r"^(\d+)\. (.*?): \"", loi_nhac, re.M):
            hop = "pham chat" in bo_dau(ten)
            ra.append({"id": int(so), "ho_so": [int(i) for i, t in hs if hop and "906" in t], "tu_khoa": ["quy tắc ứng xử"] if hop else [],
                       "tin": [i for i, t in tin if "sinh hoat" in bo_dau(ten) and "thao giang" in bo_dau(t)][:5] + ["T9999"]})
        return ra

    def _viet_ht(self, loi_nhac):
        ra = []
        for khoi in re.split(r"\n\n(?=Ý \d+\.)", loi_nhac.split("\nQuy tắc:")[0])[0:]:
            m = re.search(r"Ý (\d+)\. ", khoi)
            if not m:
                continue
            cau = []
            for ma, nd in re.findall(r"^- \((MC[^)]*)\) (.*)$", khoi, re.M):
                t = re.match(r"«(.*?)».*?: \"(.*)\"$", nd)
                if t and "DÙNG SỐ" in khoi:
                    continue                    # chỗ lệch: theo số đã chọn (nguồn Dữ liệu trường)
                cau.append(f"Theo {t.group(1)}: {t.group(2).rstrip('.')} ({ma})." if t else f"{nd.rstrip('.')} ({ma}).")
            if os.environ.get("GEMMA_GIA_BIA") and "Sinh hoạt" in khoi:      # để chụp màn hình câu bịa bị bỏ
                cau.append("Kế hoạch năm học đặt mục tiêu 100% tổ chuyên môn đạt loại tốt, phần này do AI tự thêm (MC.2.2.03).")
            ra.append({"id": int(m.group(1)), "van": " ".join(cau)})
        return ra

    def _doc_lai(self, loi_nhac):
        """Trả lời đủ mọi ý; bắt lỗi giống người thẩm định ở ba ý, các ý khác để yên."""
        ra = []
        for so, ten, muc, thieu in re.findall(r"^Ý (\d+) \(Mức \d\)\. (.*?)\. Lời thông tư.*?Mức độ: (.*?)\. Thiếu: (.*)$", loi_nhac, re.M):
            kd = bo_dau(ten)
            o = {"id": int(so), "doi_hoi": ten, "minh_chung": [], "muc_do": {"Có": "co", "Một phần": "mot_phan", "Mới có kế hoạch": "ke_hoach"}[muc], "thieu_sai": False,
                 "thieu": "chữ AI viết khác đi nhưng không báo sai", "loi_cau": "", "ly_do": ""}
            if kd.startswith("so luong"):
                o.update(ly_do="Chỉ có số giáo viên và số lớp, chưa có định mức để so nên chưa thể ghi là đủ.", muc_do="mot_phan", thieu_sai=True,
                         thieu="định mức giáo viên trên lớp để so")
            elif kd.startswith("duy tri"):
                o.update(ly_do="Báo cáo năm trước không nói gì về việc duy trì đội ngũ năm nay.", minh_chung=[{"so": 1, "tra_loi": "khong"}],
                         thieu="bảng so sánh đội ngũ hai năm")
            elif kd.startswith("sinh hoat"):
                o.update(ly_do="Câu viết coi kế hoạch như việc đã làm xong.", loi_cau="cắt phần coi như đã làm xong")
            ra.append(o)
        return ra

    def _doi_chieu(self, loi_nhac):
        """Câu có chữ "AI tự thêm" thì bỏ; "(phần thừa)" thì cắt; còn lại đúng, trích dòng minh chứng đầu tiên của ý."""
        ra = []
        for khoi in re.split(r"\n\n(?=Ý \d+\.)", loi_nhac):
            nd = re.search(r"^- \(MC[^)]*\) (?:«.*?».*?: \"(.*)\"|(.*))$", khoi, re.M)
            for so, cau in re.findall(r"^\[(\d+\.\d+)\] (.*)$", khoi, re.M):
                o = {"id": so, "kq": "dung", "trich": (nd.group(1) or nd.group(2)) if nd else "", "sua": "", "ly_do": ""}
                if "AI tự thêm" in cau:
                    o.update(kq="bo", trich="", ly_do="Minh chứng không nói tới mục tiêu này.")
                elif "phần thừa" in cau:
                    o.update(kq="cat", sua=cau.replace(" phần thừa", ""), ly_do="Minh chứng không có phần thừa.")
                ra.append(o)
        return ra

    def _so_so(self, loi_nhac):
        return []

    def _gui(self, ma, obj):
        b = json.dumps(obj).encode()
        self.send_response(ma)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8766), May).serve_forever()
