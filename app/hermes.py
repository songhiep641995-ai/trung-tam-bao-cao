"""Nói chuyện với Hermes Agent qua cổng API (giống chuẩn OpenAI).

Website không tự làm báo cáo. Nó chỉ:
  1. đặt tệp của việc vào thư mục chung /data/viec/<số việc>/
  2. nhắn Hermes "hãy làm việc này, tệp ở đây"
  3. đọc lại kết quả Hermes ghi vào thư mục đó.
"""
import json
import os
import re

import httpx

HERMES_URL = os.environ.get("HERMES_URL", "http://hermes-agent:8642")
HERMES_API_KEY = os.environ.get("HERMES_API_KEY", "")
# Đường dẫn của thư mục việc khi nhìn từ phía Hermes (container Hermes gắn cùng ổ đĩa)
HERMES_THU_MUC_VIEC = os.environ.get("HERMES_THU_MUC_VIEC", "/opt/data/viec")
THOI_GIAN_CHO = float(os.environ.get("HERMES_THOI_GIAN_CHO", "3600"))  # giây

BAY_BUOC = ["Đọc", "Hiểu", "Kế hoạch", "Thực thi", "Tự kiểm tra", "Chờ duyệt", "Ghi nhớ"]

HUONG_DAN = """Bạn là trợ lý lập báo cáo của Trường TH Đống Đa.
Thư mục của việc này: {thu_muc}
VIỆC ĐẦU TIÊN, KHÔNG tìm kiếm tệp: dùng công cụ terminal (timeout 600 giây, chạy tiền cảnh) chạy đúng một lệnh
  /opt/hermes/.venv/bin/python /opt/data/skills/lap-bao-cao-tu-mau/scripts/lap_bao_cao.py {thu_muc}
(thêm --bo-qua-cong-thuc nếu lời dặn yêu cầu). Chương trình tự đọc mẫu, tự lập công thức bằng AI, tự điền, tự kiểm tra,
tự ghi tien-do.txt, ban-nhap.xlsx, ket-qua.json. Đọc dòng cuối "KET_LUAN {{...}}":
- trang_thai "cho_duyet": XONG, không mở hay sửa tệp nào nữa; trả khối JSON kết luận cho_duyet, tom_tat lấy từ KET_LUAN.
- "can_hoi": trả khối JSON can_hoi, cau_hoi lấy từ KET_LUAN.
- Khi cán bộ trả lời câu hỏi: câu trả lời đã được ghi thêm vào yeu-cau.txt, chỉ cần chạy lại đúng lệnh trên.
- "khong_ap_dung" (VD mẫu Word): đọc /opt/data/skills/lap-bao-cao-tu-mau/SKILL.md bằng read_file rồi làm thủ công theo đó và các quy định dưới đây.
- Tệp đầu vào (thông tư, mẫu, số liệu đã ẩn danh) nằm trong {thu_muc}/dau-vao/
- Mỗi khi chuyển bước, GHI ĐÈ tệp {thu_muc}/tien-do.txt một dòng dạng: "<số bước>|<tên bước>|<mô tả ngắn>".
  Bảy bước: 1 Đọc, 2 Hiểu, 3 Kế hoạch, 4 Thực thi, 5 Tự kiểm tra, 6 Chờ duyệt, 7 Ghi nhớ.
- Bản nháp ghi ra {thu_muc}/ban-nhap.docx nếu mẫu là Word, hoặc {thu_muc}/ban-nhap.xlsx nếu mẫu là Excel. Chỉ ghi MỘT bản nháp, đúng đuôi
  (chép từ tệp mẫu rồi điền vào đúng ô, giữ nguyên bố cục; KHÔNG làm tròn số, giữ đúng như nguồn).
- Ghi {thu_muc}/ket-qua.json gồm:
  {{"o_lech": [{{"vi_tri": "...", "luot_1": "...", "luot_2": "..."}}],
    "nguon": [{{"muc": "...", "nguon": "..."}}],
    "ghi_chu": "..."}}
  (o_lech = các ô mà hai lượt điền cho kết quả khác nhau; nguon = mỗi số liệu lấy từ đâu.)
Quy tắc: không bịa số; thiếu số liệu thì HỎI. Không ghi tên học sinh, tên giáo viên.
Bản nháp phải có dòng "BẢN NHÁP – CHƯA DUYỆT" ở đầu.
Cuối câu trả lời, viết đúng một khối JSON trên một dòng:
{{"trang_thai": "cho_duyet" hoặc "can_hoi", "cau_hoi": "<câu hỏi nếu cần hỏi>", "tom_tat": "<1-2 câu>"}}"""


class LoiHermes(Exception):
    pass


def tin_nhan_dau(viec, thu_muc_hermes: str) -> list[dict]:
    tep = json.loads(viec["tep_dau_vao"])
    noi_dung = (
        f"Việc số {viec['id']}: {viec['tieu_de']}\n"
        f"Kỳ số liệu: {viec['ky_so_lieu'] or '(không ghi)'}\n"
        f"Tệp đầu vào: {', '.join(tep) or '(không có)'}\n"
        f"Lời dặn của cán bộ: {viec['loi_dan'] or '(không có)'}"
    )
    return [
        {"role": "system", "content": HUONG_DAN.format(thu_muc=thu_muc_hermes)},
        {"role": "user", "content": noi_dung},
    ]


def gui(tin_nhan: list[dict]) -> str:
    """Gửi cả cuộc trò chuyện cho Hermes, chờ đến khi Hermes làm xong lượt này."""
    if not HERMES_API_KEY:
        raise LoiHermes("Chưa đặt HERMES_API_KEY")
    try:
        r = httpx.post(
            f"{HERMES_URL}/v1/chat/completions",
            headers={"Authorization": f"Bearer {HERMES_API_KEY}"},
            json={"model": "hermes-agent", "messages": tin_nhan, "stream": False},
            timeout=THOI_GIAN_CHO,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""
    except (httpx.HTTPError, KeyError, ValueError) as e:
        raise LoiHermes(f"Không gọi được Hermes: {e}") from e


def doc_ket_luan(tra_loi: str) -> dict:
    """Lấy khối JSON cuối cùng trong câu trả lời của Hermes."""
    for khoi in reversed(re.findall(r"\{[^{}]*\"trang_thai\"[^{}]*\}", tra_loi)):
        try:
            kq = json.loads(khoi)
            if kq.get("trang_thai") in ("cho_duyet", "can_hoi"):
                return kq
        except ValueError:
            continue
    # Hermes quên khối JSON: coi như cần người xem lại
    return {"trang_thai": "can_hoi",
            "cau_hoi": "Hermes chưa báo rõ kết quả. Lời nhắn cuối của Hermes:\n\n" + (tra_loi.strip()[-1500:] or "(trống)"),
            "tom_tat": tra_loi[-500:]}
