---
name: lap-bao-cao-tu-mau
description: Lập báo cáo từ một tệp mẫu (Excel hoặc Word) bất kỳ và tệp số liệu đã ẩn danh; điền hai lượt, so lệch, ghi bản nháp chờ duyệt.
---
# Lập báo cáo từ mẫu

Dùng cho MỌI mẫu báo cáo (thống kê LMS, TT57, báo cáo tháng...). Không đoán số. Không làm tròn.

## BƯỚC ĐẦU TIÊN, BẮT BUỘC: chạy quy trình cố định (một lệnh)
```
/opt/hermes/.venv/bin/python /opt/data/skills/lap-bao-cao-tu-mau/scripts/lap_bao_cao.py <thư mục việc>
```
Chương trình tự đọc mẫu, dùng lại công thức đã duyệt hoặc tự gọi AI (Gemma 4) vài lần để lập công thức, tự điền,
tự kiểm tra, ghi `ban-nhap.xlsx`, `ket-qua.json`, `tien-do.txt`, `cong-thuc-de-xuat.json`. Lệnh có thể chạy vài phút: chờ nó xong.
Đọc dòng cuối `KET_LUAN {...}`:
- `"trang_thai": "cho_duyet"` → XONG. Không mở, không sửa tệp nào nữa. Trả lời ngắn và khối JSON kết luận với
  `"trang_thai": "cho_duyet"`, `tom_tat` lấy từ KET_LUAN (số ô, công thức, số lần gọi AI).
- `"can_hoi"` → trả khối JSON `"trang_thai": "can_hoi"` với `cau_hoi` lấy từ KET_LUAN.
- `"khong_ap_dung"` (mẫu Word, nhiều tệp...) → mới làm thủ công theo các mục dưới đây.
Khi người duyệt trả lại để sửa: chỉ sửa đúng chỗ được nêu trong `lam-viec/doi-chieu.json`, rồi chạy
`dien_bang_cheo.py <mẫu> <csv> lam-viec/doi-chieu.json ban-nhap.xlsx` và báo lại.

## Công cụ có sẵn (chạy bằng terminal)
Thư mục kỹ năng: `/opt/data/skills/lap-bao-cao-tu-mau/scripts/`. Python: `/opt/hermes/.venv/bin/python`.

- `doc_mau.py <tệp mẫu>`: in cấu trúc mẫu. Excel: các ô có chữ (VD `C5=Toán`), vùng gộp. Word: đoạn văn và bảng (chỉ số bảng/hàng/cột).
- `dien_mau.py <tệp mẫu> <tệp ra> <tệp JSON>`: điền mẫu theo JSON, tự thêm dòng "BẢN NHÁP – CHƯA DUYỆT".
  - Excel: `{"o": {"C7": 0.5172, "D7": "–"}, "dinh_dang": {"C7": "0.00%"}, "trang_tinh": "Tên sheet (tùy chọn)"}`
  - Word: `{"bang": [{"t": 0, "r": 2, "c": 1, "v": "12"}], "thay": {"[[TEN_TRUONG]]": "..."}}`
- `so_sanh.py <lượt1.json> <lượt2.json>`: in danh sách ô khác nhau dạng JSON (dùng cho `o_lech`).
- `dien_bang_cheo.py <mẫu.xlsx> <số-liệu.csv> <đối-chiếu.json> <ra.xlsx> [--thu]`: **dùng cho mẫu Excel dạng bảng chéo**
  (hàng = lớp/khối/đơn vị, cột = môn/chỉ tiêu) với số liệu dạng danh sách. Bạn CHỈ viết tệp đối chiếu
  (khóa hàng, khóa cột → cột Excel, công thức tử/mẫu); script tự tính, tự điền, báo khóa không khớp,
  ô bị ghi 2 lần, hàng không có số liệu. Xem đầu tệp script để biết cấu trúc JSON. Không tự viết script điền.

## Công thức đã duyệt (dùng lại)
Thư mục `cong-thuc/` cạnh SKILL.md chứa các tệp đối chiếu đã được người duyệt chấp nhận, tên theo mẫu
(VD `lms-thang.json`). Trước khi tự viết đối chiếu, xem có công thức trùng mẫu không; có thì dùng lại,
chạy `--thu`, chỉ sửa khi báo cáo `--thu` có khóa không khớp.

## Các bước
1. **Đọc**: liệt kê `dau-vao/`. Chạy `doc_mau.py` trên tệp mẫu. Đọc vài dòng đầu tệp số liệu (`head`), KHÔNG in cả tệp lớn.
2. **Hiểu**: xác định hàng nào là đối tượng (lớp, khối, giáo viên...), cột nào là chỉ tiêu, tên trong số liệu khớp với tên cột mẫu thế nào. Ghi lại bảng đối chiếu tên ngắn gọn. Tên không khớp chắc chắn thì HỎI.
3. **Kế hoạch**: mỗi ô cần điền lấy từ cột nào, công thức gì (VD tỉ lệ = hoàn thành / tổng; tổng = 0 thì ghi "–").
4. **Thực thi**:
   - Bảng chéo Excel: liệt kê MỌI giá trị khác nhau của khóa cột trong số liệu (`cut`/`sort -u`), đối chiếu từng giá trị với tiêu đề cột của TỪNG bảng con (mỗi bảng con có thể có bộ môn khác nhau; một môn có thể có nhiều tên, VD "Mĩ thuật" và "Nghệ thuật (Mĩ thuật)" → cùng một cột). Ghi `lam-viec/doi-chieu.json`, chạy `--thu` đến khi CẢ BA mục rỗng: `khoa_cot_khong_co_trong_doi_chieu`, `o_bi_ghi_2_lan`, `cot_khai_bao_nhung_khong_co_so`. Khóa thiếu ở một nhóm: nếu mẫu có cột cho môn đó thì thêm tên vào "cot" của nhóm (tên môn có thể khác theo khối, VD khối 1–4 "Giáo dục thể chất", khối 5 "Thể dục" — xem bằng `grep` theo lớp, đừng đoán); nếu nhóm đó thật sự không có cột thì đưa vào "bo_qua" của nhóm. Rồi chạy thật ra `ban-nhap.xlsx`.
   - Mẫu khác: viết script nhỏ sinh `luot1.json` rồi chạy `dien_mau.py`. KHÔNG gõ tay từng số.
5. **Tự kiểm tra**: chọn ít nhất 5 ô ở các bảng con khác nhau, tự tính lại từ dòng CSV gốc (`grep`), so với bản nháp (`doc_mau.py`). Với mẫu khác: lượt 2 bằng script độc lập + `so_sanh.py`. Khi sửa theo lời trả lại, chỉ sửa đối chiếu/chỗ được nêu, chạy lại toàn bộ và kiểm tra lại rằng các ô đúng trước đó vẫn đúng.
6. **Chờ duyệt**: ghi `ket-qua.json` (o_lech, nguon, ghi_chu: số ô đã điền, ô bỏ trống và lý do, dữ liệu không có cột trong mẫu, tóm tắt đối chiếu tên → cột).
7. **Ghi nhớ**: chép `doi-chieu.json` vào thư mục việc là `cong-thuc-de-xuat.json` (người duyệt xong sẽ được lưu vào `cong-thuc/`).

## Quy tắc
- Giữ nguyên bố cục mẫu; chỉ điền vào ô trống thuộc bảng.
- Chỉ tạo MỘT bản nháp: `ban-nhap.xlsx` cho mẫu Excel, `ban-nhap.docx` cho mẫu Word. Bản lượt 2 để trong `lam-viec/`.
- Phân biệt "không có số liệu" và "có nhưng bằng 0": đối tượng/môn KHÔNG có dòng nào trong số liệu thì để TRỐNG ô (môn đó không dạy ở lớp đó); chỉ ghi "–" khi có dòng nhưng tổng = 0. Ghi rõ trong ghi_chu.
- Tỉ lệ: lưu số thập phân chính xác (VD 31/60 = 0.516666...), định dạng `0.00%`. Không làm tròn giá trị.
- Không ghi tên học sinh, tên giáo viên. Không bịa số.
- Script tạm đặt trong thư mục việc (`lam-viec/`), không đặt trong thư mục kỹ năng.
