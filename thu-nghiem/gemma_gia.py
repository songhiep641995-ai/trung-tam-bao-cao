"""Gemma giả để chạy thử GĐ5 (không tốn khóa thật). Cùng kiểu trả lời với Google AI Studio.

  python thu-nghiem/gemma_gia.py 8766
Rồi chạy website với KHO_AI_GOOGLE_URL=http://127.0.0.1:8766/v1beta GOOGLE_API_KEY=gia
Luật giả: hồ sơ nào có ĐỦ các chữ (bỏ dấu, dài > 2 hoặc là số) của câu hỏi thì "đúng", còn lại "gần giống".
Câu hỏi có chữ "quatai" thì trả lỗi 503 (Google bận); có chữ "gemmaban" thì chỉ Gemma báo 503 (mô hình phụ vẫn trả lời). GET /dem cho biết đã bị gọi bao nhiêu lần.
"""
import json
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

    def _gui(self, ma, obj):
        b = json.dumps(obj).encode()
        self.send_response(ma)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8766), May).serve_forever()
