"""Hermes GIẢ để chạy thử website mà không tốn lượt gọi AI.

Cư xử giống Hermes thật ở cổng API: nhận /v1/chat/completions, ghi tien-do.txt,
lần đầu thì HỎI một câu, sau khi được trả lời thì tạo ban-nhap.docx + ket-qua.json.

Chạy:  HERMES_API_KEY=thu uvicorn thu-nghiem.hermes_gia:app --port 8642
"""
import json
import os
import re
import time

from docx import Document
from fastapi import FastAPI, Header, HTTPException

app = FastAPI()
CHAM = float(os.environ.get("GIA_CHAM", "1"))  # giây nghỉ giữa các bước


def buoc(thu_muc, so, ten, mo_ta):
    with open(os.path.join(thu_muc, "tien-do.txt"), "w", encoding="utf-8") as f:
        f.write(f"{so}|{ten}|{mo_ta}\n")
    time.sleep(CHAM)


@app.post("/v1/chat/completions")
def chat(body: dict, authorization: str = Header("")):
    if authorization != f"Bearer {os.environ.get('HERMES_API_KEY', 'thu')}":
        raise HTTPException(401)
    tin = body["messages"]
    thu_muc = re.search(r"Thư mục của việc này: (\S+)", tin[0]["content"]).group(1)
    nguoi_noi = [m["content"] for m in tin if m["role"] == "user"]
    buoc(thu_muc, 1, "Đọc", "Đang đọc tệp đầu vào")
    buoc(thu_muc, 2, "Hiểu", "Đang lập đặc tả mẫu")
    if len(nguoi_noi) == 1:
        kl = {"trang_thai": "can_hoi", "cau_hoi": "Mẫu cần số lớp của khối 5 nhưng tệp không có. Khối 5 có mấy lớp?",
              "tom_tat": "Thiếu số lớp khối 5"}
        return tra(f"Tôi cần thêm thông tin.\n{json.dumps(kl, ensure_ascii=False)}")
    buoc(thu_muc, 3, "Kế hoạch", "Lập kế hoạch điền 12 ô")
    buoc(thu_muc, 4, "Thực thi", "Điền lượt 1 và lượt 2")
    buoc(thu_muc, 5, "Tự kiểm tra", "So hai lượt, kiểm tra tổng")
    d = Document()
    d.add_paragraph("BẢN NHÁP – CHƯA DUYỆT")
    d.add_heading("THỐNG KÊ HOẠT ĐỘNG BÀI DẠY TRÊN LMS – THÁNG 12/2026", level=1)
    bang = d.add_table(rows=1, cols=4)
    for o, chu in zip(bang.rows[0].cells, ["Lớp", "Số bài giảng", "TL hoàn thành bài giảng", "TL hoàn thành bài tập"]):
        o.text = chu
    for lop, a, b, c in [("5A", "36", "92%", "88%"), ("5B", "34", "90%", "85%"), ("5C", "35", "87%", "81%")]:
        hang = bang.add_row().cells
        for o, chu in zip(hang, [lop, a, b, c]):
            o.text = chu
    d.add_paragraph("Ghi chú: số liệu lấy từ truong.qlms.vn, đã ẩn danh.")
    d.save(os.path.join(thu_muc, "ban-nhap.docx"))
    with open(os.path.join(thu_muc, "ket-qua.json"), "w", encoding="utf-8") as f:
        json.dump({"o_lech": [{"vi_tri": "Lớp 5C, TL hoàn thành bài tập", "luot_1": "81%", "luot_2": "18%"}],
                   "nguon": [{"muc": "Số bài giảng", "nguon": "LMS > Thống kê > Bài giảng (12/2026)"},
                             {"muc": "Số lớp khối 5", "nguon": "Cán bộ trả lời trên website"}],
                   "ghi_chu": "Một ô hai lượt đọc khác nhau, cần xem ảnh gốc."}, f, ensure_ascii=False)
    buoc(thu_muc, 6, "Chờ duyệt", "Đã nộp bản nháp")
    kl = {"trang_thai": "cho_duyet", "cau_hoi": "", "tom_tat": "Đã điền 12 ô, 1 ô cần xem lại."}
    return tra(f"Xong.\n{json.dumps(kl, ensure_ascii=False)}")


def tra(noi_dung):
    return {"choices": [{"message": {"role": "assistant", "content": noi_dung}}]}
