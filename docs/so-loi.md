# Sổ lỗi đã sửa

Đọc sổ này trước khi sửa lỗi hoặc giao tính năng mới. Mục mới ghi lên đầu.
Không ghi tên học sinh, số định danh hay dữ liệu thật; chỉ mô tả kiểu dữ liệu và số dòng.

## 1. Nạp Excel HS báo "Maximum call stack size exceeded" (13/12/2026)
- Triệu chứng: ở trang Dữ liệu trường, nạp tệp học sinh thật 858 dòng (11 cột, tiêu đề ở hàng 6) thì trình duyệt báo lỗi trên, không nạp được.
- Nguyên nhân gốc: hàm `b64` trong `app/static/che-ten/bang-ma.js` gọi `String.fromCharCode(...mảng)` trên cả bảng mã đã mã hóa.
  Khi bảng mã vượt khoảng 120 KB (~900 em), số đối số vượt giới hạn ngăn xếp của Chromium.
- Cách sửa: đổi chuỗi theo từng khúc 32 KB (`String.fromCharCode.apply(null, a.subarray(i, i + 0x8000))`).
- Phép thử chặn tái phát: `kiem-thu/test_che_ten_trinh_duyet.py::test_bang_ma_1500_em` (tạo, lưu, khóa, mở lại bảng mã 1.500 em giả ~240 KB trong Chromium thật; đã thử: code cũ báo đúng lỗi này, code mới đạt). Lưu ý: 900 em không có số định danh (~160 KB) chưa đủ làm lỗi hiện ra.
- Bài học chung: không trải (`...`) mảng lớn vào lời gọi hàm và không đệ quy theo số dòng; mọi tính năng nạp tệp phải thử với dữ liệu giả cỡ thật, đủ cột, và lớn hơn thật (≥ 1.500 dòng) trước khi giao.
- PR: #23
