# Website kho hồ sơ – Trường TH Đống Đa

Kho hồ sơ hỏi được bằng lời, dữ liệu trường (học sinh, giáo viên, lớp) truy vấn được, trợ lý **Bé Mây**.
Tên học sinh được che thành mã ngay trong trình duyệt, máy chủ không bao giờ nhận tên thật.

## Các chức năng
| Nhóm menu | Trang | Ai dùng |
|---|---|---|
| Tổng quan | `/` số hồ sơ, hoạt động gần đây (giáo viên có trang riêng) | mọi người |
| Hồ sơ | Một trang `/ho-so`: ô tìm (tra cứu kho), nút Nộp hồ sơ, thẻ Của tôi / Hồ sơ chung | mọi người |
| Hồ sơ | Thẻ Toàn kho `/ho-so?tab=toan-kho` (lọc, ẩn, xóa, Chung/Riêng hàng loạt; nút Drive). Đường cũ `/hoi-kho`, `/nop-ho-so`, `/ho-so-cua-toi`, `/quan-ly-kho` vẫn mở trang này | BGH, quản trị |
| Dữ liệu | Dữ liệu trường `/du-lieu-truong` (nạp Excel HS/GV/lớp theo năm học + bảng mã HS) | BGH, quản trị |
| Dữ liệu | Sổ sự kiện `/so-su-kien`: thẻ Kế hoạch & ảnh minh chứng (đọc Tin tức sự kiện của website trường, lưu ảnh vào kho; tự đọc mỗi sáng 6:00, nút Đọc lại ngay) | BGH, quản trị |
| Dữ liệu | Mẫu báo cáo `/mau-bao-cao` (GĐ13): tải mẫu Word/Excel bất kỳ + văn bản hướng dẫn; chương trình tìm ô cần điền, AI lập công thức từng ô (Dữ liệu trường / Sổ sự kiện / Kho hồ sơ / nhập tay), chương trình chạy thử số, người duyệt và lưu công thức. GĐ14: “Làm báo cáo kỳ này” `/bao-cao-ky/<số>`: chương trình điền số theo công thức, AI viết nhận xét (soát số lạ), bản nháp bấm số xem nguồn/sửa, duyệt và lưu tệp Word/Excel đã điền vào kho | BGH, quản trị |
| Dữ liệu | Báo cáo tự đánh giá `/tu-danh-gia` (GĐ15): đọc bảng tiêu chí trong thông tư Word (vd TT57), AI tách tiêu chí thành từng ý, chương trình tìm minh chứng trong Dữ liệu trường + Kho hồ sơ, AI viết kèm mã minh chứng, thiếu thì ghi thiếu, hai nguồn lệch số thì báo, từng câu phải chỉ ra được căn cứ trong minh chứng (không có thì bỏ), viết xong AI đọc lại cả báo cáo (chỉ hạ mức hoặc sửa cho sát minh chứng, trả lại được bản trước), hồ sơ mới chỉ đề nghị sửa ý liên quan; xuất Word theo Mẫu số 1 | BGH, quản trị |
| Dữ liệu | Soát trước khi nộp `/soat-truoc-khi-nop` (GĐ16): chọn văn bản sẽ nộp và thư mục minh chứng (che tên học sinh ngay trên máy trường), chương trình soát chỗ chưa điền, số lệch Dữ liệu trường, ảnh trùng, minh chứng năm cũ, tên học sinh; AI đọc chéo số/ngày lệch, câu rộng hơn minh chứng, tồn tại bỏ sót; thay tệp rồi soát lại; tải danh sách Word. Không kết luận Đạt | BGH, quản trị |
| Hệ thống | Tài khoản `/tai-khoan`, Cài đặt AI `/cai-dat-ai` | quản trị |
| Hệ thống | Nhật ký `/nhat-ky` (thao tác, câu hỏi kho) | BGH, quản trị |
| (mọi trang) | Bé Mây: tìm hồ sơ, lấy số liệu trong hồ sơ, hỏi Dữ liệu trường | mọi người (số liệu: BGH) |
| (máy) | `/api/hoi` cho Hermes hỏi kho (khóa `KHO_API_KHOA`) | Hermes |

## Cấu trúc
- `app/main.py` – các trang web; `app/phan_quyen.py` – vai trò nào được làm gì; `app/db.py` – tài khoản, phiên đăng nhập (`web.sqlite3`)
- `app/kho/` – kho hồ sơ: `nhan_tep` (nhận tệp/link), `lay_chu` (đọc Word, Excel, PowerPoint, PDF, web), `ocr` (ảnh scan, Tesseract `vie`),
  `dat_ten` (số hiệu, ngày, năm học → tên `460-KH-ĐĐ Ke-hoach-...`), `chia_doan`, `csdl` (`kho.db` + FTS5), `nap`, `tim` (hỏi kho không AI),
  `hoi` (AI xác nhận), `so_lieu` (lấy số trong hồ sơ), `du_lieu_truong` + `hoi_du_lieu` + `hoi_sql` (Bé Mây hỏi dữ liệu trường: AI viết SQL chỉ đọc,
  chương trình kiểm rồi chạy), `ai` (Claude Haiku / Gemma / OpenRouter), `dong_bo_drive`,
  `web_truong` (đọc tin + tải ảnh từ website trường; web giả để thử: `thu-nghiem/web_truong_gia.py`),
  `ghep_anh` (ghép tin ảnh ↔ kế hoạch: số hiệu trong tin hoặc khớp ≥ 90% thì tự gắn, còn lại quản trị xác nhận ở /so-su-kien/xac-nhan),
  `bao_cao_mau` (GĐ13 mẫu báo cáo: tìm ô cần điền, AI lập công thức, chương trình chạy thử; mẫu giả để thử: `thu-nghiem/tao_mau_bao_cao.py`), `dien_mau` (GĐ14: điền số cho một kỳ, AI viết nhận xét, xem trước, điền tệp gốc, lưu kho),
  `tu_danh_gia` (GĐ15: báo cáo tự đánh giá theo từng ý; thông tư + kho giả để thử: `thu-nghiem/tao_tu_danh_gia.py`),
  `soat` (GĐ16: soát trước khi nộp; bộ hồ sơ giả để thử: `thu-nghiem/tao_ho_so_soat.py`),
  `doc_hieu` (AI đọc hiểu con số: chương trình cắt câu có số, AI chỉ gọi tên, số phải có nguyên văn trong câu; chỉ chạy sau khi quản trị xem báo giá và bấm "Bắt đầu đọc")
- `app/tho_nap.py` – thợ nạp chạy ngầm, lần lượt nạp từng hồ sơ
- `app/static/che-ten/` – che tên học sinh trong trình duyệt (bảng mã AES-GCM khóa mật khẩu, che Word/Excel/PPT/PDF)
- `app/static/tro_ly.js` – bong bóng Bé Mây; `app/templates/` – giao diện (menu trái gọn: rê chuột vào nhóm mới hiện mục con)
- `kiem-thu/` – bộ kiểm thử tự động (GitHub tự chạy mỗi PR); `thu-nghiem/` – kịch bản cũ GĐ1–9 mà bộ kiểm thử gọi lại, AI giả `gemma_gia.py`
- `ky-nang/` – kỹ năng cho Hermes: `kho-ho-so` (hỏi kho qua `/api/hoi`), `lap-bao-cao-tu-mau` (đọc mẫu, điền, so lệch; dùng lại ở GĐ13–14)
- `docs/so-loi.md` – sổ lỗi đã sửa (đọc trước khi sửa lỗi hoặc giao tính năng mới)

Dữ liệu ở `/data/`: `web.sqlite3`, `kho/kho.db`, `kho/goc/<năm học>/<loại>/` bản gốc, `kho/thung-rac/` tệp đã xóa, `kho/anh-web/<mã bài>/` ảnh lưu từ website trường.

## Biến môi trường
| Biến | Ý nghĩa |
|---|---|
| `KHOA_PHIEN` | Chuỗi bí mật dài để ký phiên đăng nhập |
| `CHI_HTTPS` | `1` khi chạy sau HTTPS (mặc định) |
| `GOOGLE_API_KEY`, `KHO_MO_HINH` | Gemma (Google AI Studio), mặc định `gemma-4-31b-it` |
| `OPENROUTER_API_KEY`, `KHO_MO_HINH_DU_PHONG` | Dự phòng khi Google bận (không bắt buộc) |
| `TEN_TRO_LY`, `DONG_PHU_TRO_LY` | Tên trợ lý trên giao diện |
| `KHO_API_KHOA` | Khóa cho Hermes gọi `/api/hoi` |
| `WEB_TRUONG_URL`, `WEB_TRUONG_CHUYEN_MUC`, `WEB_TRUONG_GIO` | Website trường (mặc định thdongdatanbinh.hcm.edu.vn), chuyên mục `tin-tuc-su-kien:23304`, giờ tự đọc 6 |
| `DRIVE_TAI_KHOAN_DV`, `DRIVE_THU_MUC_ID` | Google Drive (xem đầu `app/kho/dong_bo_drive.py`) |

Khóa Claude cho Bé Mây dán ở trang **Cài đặt AI** (lưu trên máy chủ, không nằm trong code).

## Tài khoản
Ba vai trò: **Giáo viên**, **Ban giám hiệu**, **Quản trị** (bảng quyền ở `app/phan_quyen.py`).
Tài khoản quản trị đầu tiên (hoặc khi quên mật khẩu): `docker compose exec -w /srv/trung-tam-bao-cao-main web python -m app.tao_tai_khoan`

## Chạy thử trên máy
```
pip install -r requirements.txt -r kiem-thu/yeu-cau.txt && python -m playwright install chromium
pytest kiem-thu                     # toàn bộ kiểm thử, kết quả ở kiem-thu/ket-qua/
THU_MUC_DU_LIEU=/tmp/web CHI_HTTPS=0 uvicorn app.main:app --port 8000
```

## Triển khai trên VPS Hostinger
- Thư mục: `/docker/hermes-agent-4ycr/` (chung với Hermes). Mẫu cấu hình: `trien-khai/docker-compose.yml`.
- Dịch vụ `web` dùng ảnh `python:3.13-slim`, mỗi lần khởi động tự tải code mới nhất từ GitHub và tự cài Tesseract tiếng Việt.
- Cập nhật sau khi gộp PR: `docker compose restart web`.
- Kỹ năng Hermes: chép `ky-nang/kho-ho-so/` vào `data/skills/`.
