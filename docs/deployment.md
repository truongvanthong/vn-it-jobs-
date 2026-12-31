# Triển khai Online — Phương án 1 (Free Tier Stack: \$0/tháng)

## Kiến trúc triển khai online (\$0/tháng)

```mermaid
flowchart LR
    GHA["GitHub Actions Cron\n02:00 GMT+7 hằng ngày\ningest -> parse -> dbt -> report"] --> NEON[("Neon / Supabase\nPostgreSQL Free (TLS)")]
    NEON --> RENDER["Render Free Web Service\nFastAPI (Dockerfile.api)"]
    RENDER --> ST["Streamlit Community Cloud\nDashboard (src/dashboard/app.py)"]
```

| Thành phần | Dịch vụ | Chi phí | File cấu hình trong repo |
| :--- | :--- | :--- | :--- |
| PostgreSQL Warehouse | **Neon Free** (hoặc Supabase Free) | **\$0/tháng** | `sql/init/*.sql` (tự khởi tạo qua `python -m src.cli init-db`) |
| Pipeline chạy hằng ngày | **GitHub Actions** (`schedule` + `workflow_dispatch`) | **\$0/tháng** (repo public) | [`.github/workflows/daily_pipeline.yml`](../.github/workflows/daily_pipeline.yml) |
| FastAPI REST API | **Render Free Web Service** (region Singapore) | **\$0/tháng** | [`render.yaml`](../render.yaml), [`Dockerfile.api`](../Dockerfile.api), [`requirements-api.txt`](../requirements-api.txt) |
| Streamlit Dashboard | **Streamlit Community Cloud** | **\$0/tháng** | [`src/dashboard/app.py`](../src/dashboard/app.py), [`src/dashboard/requirements.txt`](../src/dashboard/requirements.txt) |

---

## Hướng dẫn triển khai từng bước (5 bước, ~10 phút)

### Bước 1: Tạo repo GitHub (Public) và push code
```powershell
git remote add origin https://github.com/<USERNAME>/vn-it-jobs.git
git push -u origin main
```
*(Đảm bảo file `.env` không nằm trong repo — `.gitignore` đã chặn sẵn.)*

### Bước 2: Tạo PostgreSQL miễn phí trên Neon (https://neon.tech)
1. Đăng nhập Neon → **Create Project** (chọn region **Singapore** cho gần VN, PostgreSQL 16).
2. Copy chuỗi kết nối **Connection String** (`postgresql://user:pass@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`) và ghi lại 5 thông số: `host`, `port` (`5432`), `dbname` (`neondb`), `user`, `password`.

### Bước 3: Thêm GitHub Secrets & chạy pipeline lần đầu
Vào repo GitHub → **Settings → Secrets and variables → Actions → New repository secret**, thêm:
- `POSTGRES_HOST` = host của Neon (vd `ep-xxxx.ap-southeast-1.aws.neon.tech`)
- `POSTGRES_PORT` = `5432`
- `POSTGRES_DB` = `neondb`
- `POSTGRES_USER` = user của Neon
- `POSTGRES_PASSWORD` = password của Neon
- `POSTGRES_SSLMODE` = `require`
- `APP_USER_AGENT` = `VN-IT-Job-Market-Platform/0.1 (+https://github.com/<USERNAME>/vn-it-jobs)`
- *(Tùy chọn)* `ALERT_WEBHOOK_URL` = Discord/Slack webhook nếu muốn nhận cảnh báo bất thường.

Sau đó vào tab **Actions → Daily Data Pipeline → Run workflow** để chạy nạp dữ liệu thật + `dbt seed` + `dbt run` + `dbt test` lên Neon. Đợi workflow xanh 100%.

### Bước 4: Deploy FastAPI lên Render Free (https://render.com)
1. Đăng nhập Render bằng GitHub → **New + → Blueprint** (hoặc **Web Service**) → chọn repo `vn-it-jobs`.
2. Render tự đọc [`render.yaml`](../render.yaml) (`Dockerfile.api`, region `singapore`, plan `free`, health check `/health`).
3. Điền biến môi trường `DATABASE_URL` = Connection String của Neon ở Bước 2 → bấm **Apply / Deploy**.
4. Sau khi deploy xong, kiểm tra:
   - `https://<ten-app>.onrender.com/health` → trả `"status": "ok"` và `"total_jobs": ...`
   - `https://<ten-app>.onrender.com/docs` → Swagger UI.

### Bước 5: Deploy Dashboard lên Streamlit Community Cloud (https://share.streamlit.io)
1. Đăng nhập Streamlit Cloud bằng GitHub → **Create app → Deploy a public app from GitHub**.
2. Chọn:
   - **Repository:** `<USERNAME>/vn-it-jobs`
   - **Branch:** `main`
   - **Main file path:** `src/dashboard/app.py`
3. Bấm **Advanced settings → Secrets**, dán:
   ```toml
   API_BASE_URL = "https://<ten-app>.onrender.com"
   ```
4. Bấm **Deploy** → nhận link demo công khai dạng `https://<ten-app>.streamlit.app` và cập nhật link vào `README.md`.

> **Lưu ý về Render Free:** Dịch vụ web miễn phí của Render tự ngủ sau 15 phút không có truy cập; lần mở đầu tiên có thể mất ~30–45 giây để khởi động lại (`src/dashboard/app.py` đã đặt timeout `45s` để tự chờ ổn định).
