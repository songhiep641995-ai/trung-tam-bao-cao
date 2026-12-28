"""Thể thức văn bản hành chính theo Nghị định 30/2020/NĐ-CP (Phụ lục I và III).

- CHO_AI: phần giải nghĩa thể thức đưa vào lời nhắc, để AI đọc văn bản biết phần nào là gì.
- cac_ten: tìm cụm giống tên người nhưng bỏ qua phần thể thức (vd "Hà Nội, ngày", "Sở Giáo dục và Đào Tạo", "Trường Tiểu học Nguyễn Trãi").
Danh sách cụm dùng chung với phần dò tên trong trình duyệt: app/static/che-ten/the-thuc.js.
"""
import json
import os
import re

CHO_AI = """Thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP), dùng để hiểu đúng từng phần của văn bản:
- Đầu trang, bên phải: Quốc hiệu "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM" và Tiêu ngữ "Độc lập - Tự do - Hạnh phúc"; bên trái: cơ quan chủ quản (vd UBND phường), dưới là cơ quan ban hành (vd tên trường). Đây là phần cố định, không phải tên người, không phải nội dung.
- "Số: 460/KH-ĐĐ" là số thứ tự / viết tắt tên loại - viết tắt cơ quan ban hành. "Tân Hòa, ngày ... tháng ... năm ..." là nơi và ngày ban hành của chính văn bản này. Số hiệu, ngày đứng sau "Căn cứ", "Thực hiện", "Theo" là của văn bản khác được nhắc tới.
- Tên loại viết HOA ở giữa trang, dưới là trích yếu (tóm tắt nội dung). Công văn không có tên loại, trích yếu ghi sau "V/v" dưới số hiệu.
- Cuối văn bản: quyền hạn (TM. thay mặt, KT. ký thay, TL. thừa lệnh, TUQ. thừa ủy quyền, Q. quyền) và chức vụ, dưới là họ tên người ký. "Nơi nhận", "Lưu: VT" là nơi gửi văn bản. Phụ lục ghi "(Kèm theo ... số ...)" là thuộc văn bản đó.
- Viết tắt tên loại: NQ nghị quyết, QĐ quyết định, CT chỉ thị, QC quy chế, QyĐ quy định, TC thông cáo, TB thông báo, HD hướng dẫn, CTr chương trình, KH kế hoạch, PA phương án, ĐA đề án, DA dự án, BC báo cáo, BB biên bản, TTr tờ trình, HĐ hợp đồng, CĐ công điện, GUQ giấy ủy quyền, GM giấy mời, GGT giấy giới thiệu, GNP giấy nghỉ phép, PG phiếu gửi, PC phiếu chuyển, PB phiếu báo."""

_TEP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "che-ten", "the-thuc.js")
with open(_TEP, encoding="utf-8") as _f:
    DU_LIEU = json.loads(re.search(r"/\*JSON\*/(.*?)/\*HET\*/", _f.read(), re.S).group(1))


def _mau(cum: list[str]) -> str:
    return "|".join(r"[ \t]+".join(map(re.escape, c.split())) for c in sorted(cum, key=len, reverse=True))


RE_CUM = re.compile(rf"(?:{_mau(DU_LIEU['cum'])})(?!\w)", re.I)
RE_CO_QUAN = re.compile(rf"(?<!\w)(?:{_mau(DU_LIEU['co_quan'])})[ \t]+$", re.I)


def cac_ten(mau: re.Pattern, chu: str):
    """Như mau.finditer(chu) (nhóm 1 là họ tên) nhưng bỏ qua cụm thể thức; chữ đứng sau cụm đó vẫn được dò tiếp."""
    chu = chu or ""
    vt = 0
    while m := mau.search(chu, vt):
        a = m.start(1)
        c = RE_CUM.match(chu, a)
        if c:
            vt = c.end()
            continue
        if RE_CO_QUAN.search(chu[max(0, a - 40):a]):
            # Tên người làm tên trường, tên đường: bỏ qua 2 chữ, thêm chữ thứ 3 nếu nó không mở đầu một họ tên khác
            tu = list(re.finditer(r"\S+", m.group(1)))
            n = min(2, len(tu))
            if len(tu) > 2 and not mau.match(chu, a + tu[2].start()):
                n = 3
            vt = a + tu[n - 1].end()
            continue
        yield m
        vt = m.end()

