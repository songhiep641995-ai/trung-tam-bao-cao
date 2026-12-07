---
name: lap-bao-cao-tu-mau
description: Lập báo cáo từ một tệp mẫu (Excel hoặc Word) bất kỳ và tệp số liệu đã ẩn danh; điền hai lượt, so lệch, ghi bản nháp chờ duyệt.
---
# Lập báo cáo từ mẫu

Dùng cho MỌI mẫu báo cáo (thống kê LMS, TT57, báo cáo tháng...). Không đoán số. Không làm tròn.

## Công cụ có sẵn (chạy bằng terminal)
Thư mục kỹ năng: `/opt/data/skills/lap-bao-cao-tu-mau/scripts/`. Python: `/opt/hermes/.venv/bin/python`.

- `doc_mau.py <tệp mẫu>`: in cấu trúc mẫu. Excel: các ô có chữ (VD `C5=Toán`), vùng gộp. Word: đoạn văn và bảng (chỉ số bảng/hàng/cột).
- `dien_mau.py <tệp mẫu> <tệp ra> <tệp JSON>`: điền mẫu theo JSON, tự thêm dòng "BẢN NHÁP – CHƯA DUYỆT".
  - Excel: `{"o": {"C7": 0.5172, "D7": "–"}, "dinh_dang": {"C7": "0.00%"}, "trang_tinh": "Tên sheet (tùy chọn)"}`
  - Word: `{"bang": [{"t": 0, "r": 2, "c": 1, "v": "12"}], "thay": {"[[TEN_TRUONG]]": "..."}}`
- `so_sanh.py <lượt1.json> <lượt2.json>`: in danh sách ô khác nhau dạng JSON (dùng cho `o_lech`).

## Các bước
1. **Đọc**: liệt kê `dau-vao/`. Chạy `doc_mau.py` trên tệp mẫu. Đọc vài dòng đầu tệp số liệu (`head`), KHÔNG in cả tệp lớn.
2. **Hiểu**: xác định hàng nào là đối tượng (lớp, khối, giáo viên...), cột nào là chỉ tiêu, tên trong số liệu khớp với tên cột mẫu thế nào. Ghi lại bảng đối chiếu tên ngắn gọn. Tên không khớp chắc chắn thì HỎI.
3. **Kế hoạch**: mỗi ô cần điền lấy từ cột nào, công thức gì (VD tỉ lệ = hoàn thành / tổng; tổng = 0 thì ghi "–").
4. **Thực thi – lượt 1**: viết một script Python nhỏ đọc số liệu và sinh `luot1.json`, rồi chạy `dien_mau.py` tạo bản nháp. KHÔNG gõ tay từng số.
5. **Tự kiểm tra – lượt 2**: viết script THỨ HAI độc lập (đọc lại tiêu đề mẫu, không dùng lại code lượt 1) sinh `luot2.json`; chạy `so_sanh.py`. Mở bản nháp bằng `doc_mau.py` xem vài ô ngẫu nhiên khớp số liệu gốc.
6. **Chờ duyệt**: ghi `ket-qua.json` (o_lech, nguon, ghi_chu: số ô đã điền, ô bỏ trống và lý do, dữ liệu không có cột trong mẫu).
7. **Ghi nhớ**: ghi một dòng kinh nghiệm vào `ghi-nho.md` cạnh SKILL.md nếu học được điều mới về mẫu này.

## Quy tắc
- Giữ nguyên bố cục mẫu; chỉ điền vào ô trống thuộc bảng.
- Chỉ tạo MỘT bản nháp: `ban-nhap.xlsx` cho mẫu Excel, `ban-nhap.docx` cho mẫu Word. Bản lượt 2 để trong `lam-viec/`.
- Phân biệt "không có số liệu" và "có nhưng bằng 0": đối tượng/môn KHÔNG có dòng nào trong số liệu thì để TRỐNG ô (môn đó không dạy ở lớp đó); chỉ ghi "–" khi có dòng nhưng tổng = 0. Ghi rõ trong ghi_chu.
- Tỉ lệ: lưu số thập phân chính xác (VD 31/60 = 0.516666...), định dạng `0.00%`. Không làm tròn giá trị.
- Không ghi tên học sinh, tên giáo viên. Không bịa số.
- Script tạm đặt trong thư mục việc (`lam-viec/`), không đặt trong thư mục kỹ năng.
