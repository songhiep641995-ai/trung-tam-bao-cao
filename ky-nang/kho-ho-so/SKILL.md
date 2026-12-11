---
name: kho-ho-so
description: Hỏi kho hồ sơ Trường TH Đống Đa (có hồ sơ nào không, lấy số liệu); gọi chung bộ tìm của website, không tự lục tệp.
---
# Hỏi kho hồ sơ

Dùng khi người dùng hỏi: "có báo cáo/kế hoạch ... không", "tìm hồ sơ ...", "số lượng ... bao nhiêu", "tỉ lệ ...".
KHÔNG tự tìm trong thư mục, KHÔNG đoán số. Gọi đúng MỘT lệnh:

```
curl -s -G "http://web:8000/api/hoi" --data-urlencode "q=<câu hỏi của người dùng>" \
  -H "Authorization: Bearer $KHO_API_KHOA"
```
(Biến KHO_API_KHOA có trong môi trường của Hermes, xem .env. Thêm `--data-urlencode "ai=0"` nếu chỉ cần kết quả nhanh.)

Đọc JSON trả về:
- `"loai": "ho_so"`:
  - `ket_luan` = `co` → "Có trong kho", liệt kê `ho_so[].ten` (tối đa 3) kèm link `xem`. Có `nhan_xet` thì nói thêm một câu.
  - `gan_giong` → "Chưa có hồ sơ khớp hẳn, gần giống nhất là ...".
  - `khong` → "Kho chưa có hồ sơ này." Không bịa.
- `"loai": "so_lieu"`: đọc `hang[]`, mỗi dòng: `nam_hoc: gia_tri (nguồn: nguon)`. Giữ NGUYÊN con số (không làm tròn).
  `xac_nhan` = false → nói rõ "số do chương trình tự tìm, chưa được xác nhận".

Trả lời ngắn, tiếng Việt, không giải thích cách làm.
