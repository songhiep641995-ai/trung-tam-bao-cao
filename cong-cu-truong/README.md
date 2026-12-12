# Che tên tại trường

Công cụ nhỏ chạy trên **máy Windows của trường**: thay tên học sinh bằng mã ngẫu nhiên (vd `HS-7K3Q`)
trong Word, Excel, PowerPoint, PDF và ảnh scan **trước khi** tệp lên Google Drive / máy chủ kho hồ sơ.
Máy chủ chỉ nhận bản đã che; bảng tên ↔ mã và mật khẩu chỉ nằm ở trường.

## Cây mã
```
chay.py                 mở máy chủ nhỏ 127.0.0.1 + trình duyệt (CheTen.exe chạy tệp này)
che_ten_truong/
  bang_ma.py            danh sách HS, cấp mã ngẫu nhiên cố định, khóa bằng mật khẩu (scrypt + Fernet)
  tim_ten.py            tìm tên (hoa/thường, có/không dấu, OCR sai nhẹ), trùng tên -> ngày sinh/lớp, tên nghi
  chung.py              thay chữ giữ định dạng (run), báo cáo
  che_word.py  che_excel.py  che_pptx.py  che_pdf.py  che_anh.py
  che_tep.py            chọn cách che theo đuôi tệp, che cả tên tệp
  giao_dien.py          3 trang: Che tệp · Học sinh & mã · Cài đặt
thu-nghiem/chay_thu.py  30 bước kiểm với dữ liệu giả
```

## Quy tắc che
- Chỉ thay khi thấy **đủ họ tên** có trong danh sách. Trùng họ tên: tìm ngày sinh/lớp cùng dòng; không rõ thì ghi `HS-????` và báo.
- Ngày sinh của em có tên trong tệp bị che thành `**/**/****`.
- PDF có chữ: xóa hẳn chữ gốc (redaction), không chỉ phủ đen. Ảnh/PDF scan: OCR Tesseract tại máy, tô đen + ghi mã; bỏ EXIF.
- Cụm giống tên người (bắt đầu bằng họ phổ biến) mà không có trong danh sách: tệp **giữ lại trên máy** chờ xem, không tự lên Drive.
- Tệp ra có dấu `da-che-ten-tai-truong` trong thuộc tính để web nhận biết.

## Chạy từ mã nguồn
```
pip install -r requirements.txt      # cần thêm Tesseract + vie.traineddata để che ảnh
python thu-nghiem/chay_thu.py
python chay.py
```
Bản Windows đóng gói sẵn: GitHub Actions "Dong goi CheTen (Windows)" -> Artifacts -> CheTen.
