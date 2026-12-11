# Website trung tâm báo cáo – Trường TH Đống Đa

Năm màn hình: Đăng nhập, Tổng quan / Giao việc, Tiến độ, Chờ duyệt, Kho hồ sơ.
Website không tự viết báo cáo: nó đưa việc cho **Hermes Agent** (qua cổng API) và hiển thị kết quả để người duyệt.

## Cấu trúc
- `app/main.py` – các trang web
- `app/db.py` – kho dữ liệu SQLite (tài khoản, việc, nhật ký)
- `app/hermes.py` – nói chuyện với Hermes, lời dặn chuẩn cho Hermes
- `app/tho_lam.py` – luồng chạy ngầm, lần lượt đưa từng việc cho Hermes
- `app/kho_tep.py` – thư mục tệp của từng việc (`/data/viec/<số>/`)
- `app/templates/`, `app/static/` – giao diện (phương án B · Bảng điều khiển)
- `thu-nghiem/hermes_gia.py` – Hermes giả để chạy thử không tốn lượt AI
- `thu-nghiem/chay_thu.py` – kịch bản kiểm tra đủ 5 màn hình (20 bước)
- `thu-nghiem/chay_thu_gd1.py` – kiểm tra tài khoản và phân quyền (30 bước)
- `app/phan_quyen.py` – vai trò nào được làm việc gì
- `app/kho/` – kho hồ sơ: `nhan_tep` (nhận tệp/link, chặn tệp lạ, bỏ trùng), `lay_chu` (đọc Word, Excel, PowerPoint, PDF, web),
  `dat_ten` (đọc số hiệu, ngày, năm học, trích yếu; đặt tên `460-KH-ĐĐ Ke-hoach-...`), `chia_doan`, `csdl` (kho.db + chỉ mục FTS5), `nap`
- `app/tho_nap.py` – thợ nạp chạy ngầm, lần lượt nạp từng hồ sơ
- `thu-nghiem/tao_ho_so_mau.py`, `thu-nghiem/chay_thu_gd2.py` – bộ hồ sơ mẫu và kiểm tra nộp hồ sơ (31 bước)
- `thu-nghiem/chay_thu_gd3.py` – kiểm tra Quản lý kho, Nhật ký
- `app/kho/tim.py`, `thu-nghiem/chay_thu_gd4.py` – Hỏi kho bằng lời (chưa dùng AI) và bộ kiểm tra (21 bước)
- `app/kho/ai.py`, `app/kho/hoi.py`, `app/static/hoi_kho.js`, `thu-nghiem/chay_thu_gd5.py`, `thu-nghiem/gemma_gia.py` – Gemma xác nhận kết quả (GĐ5) và bộ kiểm tra (22 bước, dùng Gemma giả)

Kho hồ sơ lưu ở `/data/kho/` (`kho.db`, `moi/` tệp chờ nạp, `goc/<năm học>/<loại>/` bản gốc đã đặt tên, `thung-rac/` tệp đã xóa).

Trang cho BGH: **Quản lý kho** (tìm không dấu, lọc theo người nộp, tổ, năm học, loại, trạng thái; ẩn/hiện, đổi Chung/Riêng, xóa hàng loạt) và
**Nhật ký** (ai làm gì với hồ sơ nào). Xóa thì tệp chuyển vào `thung-rac/`, không mất hẳn.

**Hỏi kho** (mọi người): gõ tên, số hiệu hoặc vài chữ, có dấu hay không dấu. Chương trình tách số hiệu, năm học, loại văn bản,
tìm bằng chỉ mục FTS5 trong các hồ sơ người hỏi được xem, xếp hạng (từ hiếm nặng ký hơn, sai năm học/loại bị trừ điểm) rồi trả lời
Có / Chưa chắc / Không có kèm đoạn mở đầu và nút tải bản gốc. Mỗi câu hỏi ghi vào bảng `nhat_ky_hoi` (xem ở Nhật ký → Câu hỏi kho).

**Trợ lý số** (GĐ5): bong bóng chat ở góc phải mọi trang (`app/static/tro_ly.js`, hỏi qua `/tro-ly/hoi`), cuộc trò chuyện giữ khi chuyển trang. Tên hiện trên giao diện đặt bằng `TEN_TRO_LY` / `DONG_PHU_TRO_LY`, bộ não bên trong (mặc định Gemma) đổi được mà không sửa giao diện.

**AI xác nhận** (GĐ5): trang hiện kết quả của chương trình ngay, rồi hỏi Gemma ở phía sau (`/hoi-kho/ai`). Không có ứng viên
hoặc số hiệu khớp đúng thì không gọi AI; câu đã hỏi (cùng danh sách ứng viên) dùng lại câu trả lời trong bảng `hoi_ai`.
Còn lại 1 lần gọi Gemma (~1.000 token), Gemma chỉ thấy TÊN hồ sơ, chưa thấy nội dung (đến GĐ7 che tên học sinh mới gửi nội dung).
Gemma bận/quá giờ thì sang mô hình phụ của Google nếu có đặt `KHO_MO_HINH_PHU` (mặc định trống: chỉ dùng Gemma) và 5 phút sau mới thử lại Gemma, rồi OpenRouter nếu có khóa; vẫn không được thì báo "Gemma đang bận", kết quả chương trình vẫn còn.

## Biến môi trường
| Biến | Ý nghĩa |
|---|---|
| `HERMES_URL` | Địa chỉ cổng API của Hermes, ví dụ `http://hermes-agent:8642` |
| `GOOGLE_API_KEY` | Khóa Google AI Studio cho Gemma xác nhận ở Hỏi kho; không có thì trang báo "Chưa bật AI" |
| `KHO_MO_HINH` | Mô hình Google, mặc định `gemma-4-31b-it` |
| `TEN_TRO_LY`, `DONG_PHU_TRO_LY` | Tên trợ lý trên giao diện, mặc định "Trợ lý số" / "Truy vấn dữ liệu tức thời" |
| `OPENROUTER_API_KEY`, `KHO_MO_HINH_DU_PHONG` | Dự phòng khi Google bận (không bắt buộc) |
| `HERMES_API_KEY` | Trùng với `API_SERVER_KEY` đặt bên Hermes (anh tự dán) |
| `HERMES_THU_MUC_VIEC` | Thư mục việc khi nhìn từ phía Hermes, mặc định `/opt/data/viec` |
| `KHOA_PHIEN` | Chuỗi bí mật dài để ký phiên đăng nhập (anh tự đặt) |
| `CHI_HTTPS` | `1` khi chạy sau HTTPS (mặc định) |

Ổ đĩa `/data` của website phải là cùng một ổ với `/opt/data/viec` bên Hermes.

## Tài khoản và phân quyền
Ba vai trò (bảng quyền ở `app/phan_quyen.py`):
- **Giáo viên**: nộp hồ sơ, xem hồ sơ mình nộp và hồ sơ chung, hỏi kho.
- **Ban giám hiệu**: quản lý toàn kho, lập báo cáo (Giao việc, Tiến độ, Chờ duyệt, Báo cáo đã duyệt).
- **Quản trị**: như BGH, cộng trang **Tài khoản** (thêm, đổi vai trò, khóa, đặt lại mật khẩu).

Tài khoản "cán bộ" cũ tự chuyển thành Ban giám hiệu khi website khởi động.
Tài khoản quản trị đầu tiên (hoặc khi quản trị quên mật khẩu) tạo bằng lệnh, mật khẩu gõ ẩn:
```
docker exec -it <container-web> python -m app.tao_tai_khoan
```

## Chạy thử trên máy
```
pip install -r requirements.txt python-docx
HERMES_API_KEY=thu uvicorn --app-dir thu-nghiem hermes_gia:app --port 8642 &
THU_MUC_DU_LIEU=/tmp/web HERMES_THU_MUC_VIEC=/tmp/web/viec HERMES_URL=http://127.0.0.1:8642 \
  HERMES_API_KEY=thu CHI_HTTPS=0 uvicorn app.main:app --port 8000
```

## Triển khai trên VPS Hostinger (đang dùng)
- Thư mục dự án trên VPS: `/docker/hermes-agent-4ycr/` (chung với Hermes). Tệp cấu hình: `trien-khai/docker-compose.yml`.
- Hostinger Docker Manager **không dựng** (`build:`) được, nên dịch vụ `web` dùng ảnh `python:3.13-slim` và mỗi lần khởi động tự tải code mới nhất từ GitHub.
- Cập nhật website sau khi sửa code: `cd /docker/hermes-agent-4ycr && docker compose restart web`.
- Hermes đọc khóa API từ `/opt/data/.env` (tức `data/.env`); khóa này phải trùng `API_SERVER_KEY` trong `.env` của dự án.
- Tạo tài khoản: `docker compose exec -w /srv/trung-tam-bao-cao-main web python -m app.tao_tai_khoan`

## Kỹ năng cho Hermes
`ky-nang/lap-bao-cao-tu-mau/` là kỹ năng chung: đọc mẫu Excel/Word bất kỳ, điền hai lượt, so lệch. Cài lên VPS:
```
cd /docker/hermes-agent-4ycr && curl -sL https://codeload.github.com/songhiep641995-ai/trung-tam-bao-cao/tar.gz/main \
  | tar xz -C /tmp && cp -r /tmp/trung-tam-bao-cao-main/ky-nang/lap-bao-cao-tu-mau data/skills/ && chmod -R a+rX data/skills/lap-bao-cao-tu-mau
```

## GĐ6–9: cài thêm trên VPS (làm khi gộp)

- **GĐ6 OCR**: web cần Tesseract tiếng Việt. Lệnh khởi động trong `trien-khai/docker-compose.yml` tự `apt-get install tesseract-ocr tesseract-ocr-vie` nếu chưa có (lần đầu thêm ~1 phút). Chép dòng `command` mới vào compose trên VPS rồi `docker compose up -d web`.
- **GĐ7 che tên HS**: nên đặt `KHOA_HS` riêng trong `.env` (tạo bằng `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`, BGH giữ bản sao). Đổi khóa thì phải nạp lại danh sách ở trang *Danh sách HS*.
- **GĐ8 lấy số liệu**: không cần cài thêm (quyền: BGH, quản trị).
- **GĐ9 Drive**: xem đầu tệp `app/kho/dong_bo_drive.py` (tài khoản dịch vụ, chia sẻ thư mục, `DRIVE_TAI_KHOAN_DV`, `DRIVE_THU_MUC_ID`). Hermes: đặt `KHO_API_KHOA` trong `.env`, chép `ky-nang/kho-ho-so/` vào `data/skills/`.
- Chạy thử: `thu-nghiem/chay_thu_gd6_9.py` (cách chạy ghi ở đầu tệp).
