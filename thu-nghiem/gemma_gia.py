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

    def _gui(self, ma, obj):
        b = json.dumps(obj).encode()
        self.send_response(ma)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8766), May).serve_forever()
