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

## Biến môi trường
| Biến | Ý nghĩa |
|---|---|
| `HERMES_URL` | Địa chỉ cổng API của Hermes, ví dụ `http://hermes-agent:8642` |
| `HERMES_API_KEY` | Trùng với `API_SERVER_KEY` đặt bên Hermes (anh tự dán) |
| `HERMES_THU_MUC_VIEC` | Thư mục việc khi nhìn từ phía Hermes, mặc định `/opt/data/viec` |
| `KHOA_PHIEN` | Chuỗi bí mật dài để ký phiên đăng nhập (anh tự đặt) |
| `CHI_HTTPS` | `1` khi chạy sau HTTPS (mặc định) |

Ổ đĩa `/data` của website phải là cùng một ổ với `/opt/data/viec` bên Hermes.

## Tạo tài khoản
```
docker exec -it <container-web> python -m app.tao_tai_khoan
```
Mật khẩu gõ ẩn, chỉ lưu dạng đã băm.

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
