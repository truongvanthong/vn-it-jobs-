# Triển khai Online — Phương án 1 (Free Tier Stack: \$0/tháng, không cần thẻ tín dụng)

## Kiến trúc triển khai online (\$0/tháng)

```mermaid
flowchart LR
    GHA["GitHub Actions Cron\n02:00 GMT+7 hằng ngày\ningest -> parse -> dbt -> rag-index -> report"] --> NEON[("Neon Free\nPostgreSQL 16 (Singapore TLS)\nmarts + raw.job_embeddings")]
    NEON --> RENDER["Render Free Web Service\nFastAPI + CORS + Qdrant (:memory:)\n+ Gemini Free (gemini-3.5-flash-lite)"]
    RENDER --> VERCEL["Vercel Free (Hobby CDN)\nReact + TypeScript + Tailwind\n(frontend/)"]
```

| Thành phần | Dịch vụ | Chi phí | Link / File cấu hình trong repo |
| :--- | :--- | :--- | :--- |
| PostgreSQL Warehouse & Embedding Store | **Neon Free** (AWS Singapore `ap-southeast-1`) | **\$0/tháng** | `sql/init/*.sql` (tự khởi tạo qua `python -m src.cli init-db`) |
| Pipeline hằng ngày & RAG Indexing | **GitHub Actions** (`schedule` + `workflow_dispatch`) | **\$0/tháng** (repo public) | [`.github/workflows/daily_pipeline.yml`](../.github/workflows/daily_pipeline.yml), [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
| FastAPI REST API & RAG Engine | **Render Free Web Service** (region Singapore) | **\$0/tháng** | [`render.yaml`](../render.yaml), [`Dockerfile.api`](../Dockerfile.api), [`requirements-api.txt`](../requirements-api.txt) |
| Web App Frontend (Dark/Light SaaS) | **Vercel Free (Hobby)** | **\$0/tháng** | [`frontend/package.json`](../frontend/package.json), [`frontend/vercel.json`](../frontend/vercel.json) |
| LLM & Embedding cho RAG CV Advisor | **Google AI Studio (Gemini API Free Tier)** | **\$0/tháng** | `gemini-embedding-001` (768-dim) + `gemini-3.5-flash-lite` |

### Hệ thống đang chạy trực tuyến
- **Web App (Vercel):** https://vn-it-jobs.vercel.app/
- **FastAPI Docs (Render):** https://vn-it-jobs-api.onrender.com/docs
- **Health Check:** https://vn-it-jobs-api.onrender.com/health
- **RAG Status:** https://vn-it-jobs-api.onrender.com/rag/status

---

## Hướng dẫn triển khai từng bước (5 bước)

### Bước 1: Tạo repo GitHub (Public) và push code
```powershell
git remote add origin https://github.com/<USERNAME>/vn-it-jobs-.git
git push -u origin main
```
*(Đảm bảo file `.env` không nằm trong repo — `.gitignore` đã chặn sẵn.)*

### Bước 2: Tạo PostgreSQL miễn phí trên Neon (https://neon.tech)
1. Đăng nhập Neon → **Create Project** (chọn region **AWS Singapore `ap-southeast-1`** cho gần VN, PostgreSQL 16).
2. Copy chuỗi kết nối **Connection String** (`postgresql://user:pass@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`) và ghi lại 5 thông số: `host`, `port` (`5432`), `dbname` (`neondb`), `user`, `password`.

### Bước 3: Thêm GitHub Secrets & chạy pipeline lần đầu
Vào repo GitHub → **Settings → Secrets and variables → Actions → New repository secret**, thêm:
- `POSTGRES_HOST` = host trực tiếp của Neon (vd `ep-xxxx.ap-southeast-1.aws.neon.tech`)
- `POSTGRES_PORT` = `5432`
- `POSTGRES_DB` = `neondb`
- `POSTGRES_USER` = user của Neon
- `POSTGRES_PASSWORD` = password của Neon
- `POSTGRES_SSLMODE` = `require`
- `APP_USER_AGENT` = `VN-IT-Job-Market-Platform/0.1 (+https://github.com/<USERNAME>/vn-it-jobs-)`
- `GEMINI_API_KEY` = API key miễn phí từ Google AI Studio (để chạy bước `rag-index` tự động sinh vector lưu vào `raw.job_embeddings`)
- `QDRANT_URL` = `memory` (dùng `PostgresBackedQdrantStore` trên Neon, **\$0 không cần thẻ**)
- *(Tùy chọn)* `ALERT_WEBHOOK_URL` = Discord/Slack webhook nếu muốn nhận cảnh báo bất thường.

Sau đó vào tab **Actions → Daily Data Pipeline → Run workflow** để chạy nạp dữ liệu thật + `dbt seed` + `dbt run` + `dbt test` + `rag-index` lên Neon. Đợi workflow xanh 100%.

### Bước 4: Deploy FastAPI lên Render Free (https://render.com)
1. Đăng nhập Render bằng GitHub → **New + → Blueprint** (hoặc **Web Service**) → chọn repo `vn-it-jobs-`.
2. Render tự đọc [`render.yaml`](../render.yaml) (`Dockerfile.api`, region `singapore`, plan `free`, health check `/health`).
3. Điền các biến môi trường trên Render:
   - `DATABASE_URL` = Connection String của Neon ở Bước 2
   - `CORS_ORIGINS` = `*` (hoặc giới hạn cụ thể `https://vn-it-jobs.vercel.app`)
   - `QDRANT_URL` = `memory`
   - `GEMINI_API_KEY` = API key từ Google AI Studio
   - `GEMINI_MODEL` = `gemini-3.5-flash-lite`
   - `GEMINI_EMBEDDING_MODEL` = `gemini-embedding-001`
4. Bấm **Apply / Deploy** và kiểm tra:
   - `https://<ten-app>.onrender.com/health` → trả `"status": "ok"` và `"total_jobs": 142`
   - `https://<ten-app>.onrender.com/rag/status` → trả `"ready": true` và `"indexed_vectors": 142`
   - `https://<ten-app>.onrender.com/docs` → Swagger UI.

### Bước 5: Deploy React Web App lên Vercel Free (https://vercel.com/new)
1. Đăng nhập Vercel bằng GitHub → **Add New… → Project** → chọn **Import** repo `vn-it-jobs-`.
2. Cấu hình:
   - **Project Name:** `vn-it-jobs`
   - **Root Directory:** bấm **Edit** và chọn **`frontend`** *(quan trọng)*
   - **Framework Preset:** `Vite` (`Build Command: npm run build`, `Output Directory: dist`)
3. Mở mục **Environment Variables**, thêm:
   - Key: `VITE_API_BASE_URL`
   - Value: `https://<ten-app>.onrender.com` *(không có dấu `/` ở cuối)*
4. Bấm **Deploy** (~15 giây) → nhận link demo công khai dạng `https://vn-it-jobs.vercel.app/`. Từ sau đó, mỗi lần `git push origin main`, Vercel tự build và cập nhật production.

> **Lưu ý về Render Free:** Dịch vụ web miễn phí của Render tự ngủ sau 15 phút không có truy cập; lần mở đầu tiên có thể mất ~30–45 giây để khởi động lại (client `frontend/src/lib/api.ts` đã đặt timeout `45s`–`90s` và tự hiển thị trạng thái chờ rõ ràng).
