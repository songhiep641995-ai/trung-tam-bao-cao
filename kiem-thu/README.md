# Kiểm thử tự động

GitHub tự chạy bộ này mỗi khi có PR. Anh chỉ cần nhìn:
- **Dấu tích xanh** trên PR: mọi bài thử đạt (lỗi đã biết vẫn được ghi lại, không chặn).
- **Dấu X đỏ**: có bài thử trượt, chưa được gộp.
- Bấm vào dấu → **Details** → **Summary**: bảng kết quả theo mã tiêu chí (BM1, CL3, GD1...) của tệp `tu-danh-gia-du-an.xlsx`.
- Cuối trang Summary, mục **Artifacts → bang-chung-kiem-thu**: tải về báo cáo + ảnh chụp giao diện (cỡ thường và phóng to 200%).

Ý nghĩa kết quả:
| Kết quả | Nghĩa |
| --- | --- |
| ĐẠT | Máy đã thử và đúng |
| TRƯỢT | Máy thử và sai: không được gộp PR |
| LỖI ĐÃ BIẾT | Điểm yếu thật đã tìm ra, chưa sửa. Khi sửa xong, bài thử tự báo để chuyển thành ĐẠT |
| BỎ QUA | Máy chạy thiếu công cụ (chỉ xảy ra khi chạy trên máy riêng) |

Các tệp:
- `conftest.py` – dựng website thật với dữ liệu tạm, AI giả, 3 tài khoản thử; viết báo cáo.
- `test_bao_mat.py` – nhóm A (OWASP Top 10:2025): phân quyền, mật khẩu, khóa bí mật, ô tìm kiếm, phiên đăng nhập, lỗ hổng thư viện.
- `test_chat_luong.py` – nhóm B, C (ISO/IEC 25010, 12-Factor): đúng chức năng, tốc độ, tệp hỏng.
- `test_giao_dien.py` – nhóm D (WCAG 2.2): tương phản, phóng 200%, bàn phím, nhãn; chụp ảnh.
- `test_hoi_quy.py` – chạy lại 7 kịch bản cũ trong `thu-nghiem/` để sửa chỗ này không hỏng chỗ khác.

Chạy trên máy: `pip install -r requirements.txt -r kiem-thu/yeu-cau.txt && python -m playwright install chromium && pytest kiem-thu`
