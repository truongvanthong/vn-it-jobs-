# Đề xuất Phương án Triển khai Online & Chi phí (Giai đoạn 6)

> **Nguyên tắc (`CLAUDE.md` mục 2 & 8):** Đề xuất phương án và chi phí rõ ràng trước khi triển khai online hoặc dùng dịch vụ trả phí.

---

## So sánh 3 phương án triển khai

| Tiêu chí | Phương án 1: **Free Tier Stack** *(Khuyến nghị cho portfolio)* | Phương án 2: **1 VPS Linux (Docker Compose full)** | Phương án 3: **Managed PaaS (Render / Railway)** |
| :--- | :--- | :--- | :--- |
| **Thành phần** | - **PostgreSQL:** Neon Free (0.5 GB) hoặc Supabase Free (500 MB)<br>- **Lịch chạy hằng ngày:** GitHub Actions `schedule` (cron 02:00 GMT+7 chạy `ingest` → `parse` → `dbt` → `report`)<br>- **FastAPI:** Render Free Web Service (Docker)<br>- **Dashboard:** Streamlit Community Cloud (miễn phí) | - 1 VPS **2 vCPU / 4 GB RAM** (Hetzner Cloud CX22 / DigitalOcean / Vultr) chạy nguyên `docker-compose.yml` (Postgres + Airflow + FastAPI + Streamlit) sau reverse proxy Caddy/Nginx + HTTPS | - Managed Postgres + FastAPI service + Streamlit service + Cron Job trên Render Starter hoặc Railway Hobby |
| **Chi phí ước tính** | **\$0 / tháng** | **~\$5 – \$12 / tháng** *(Hetzner ~€4.5/tháng; DigitalOcean/Vultr 4 GB ~\$24/tháng; 2 GB ~\$12/tháng nếu bỏ Airflow)* | **~\$15 – \$25 / tháng** |
| **Airflow 24/7 online?** | Không chạy Airflow 24/7 (dùng GitHub Actions cron thay lịch chạy online; Airflow chạy local/demo qua Docker Compose) | **Có** (chạy full Airflow Web UI + Scheduler 24/7) | Tốn thêm RAM (~2 GB chỉ riêng Airflow), đẩy chi phí lên \$30+/tháng |
| **Độ trễ / Hạn chế** | Render Free ngủ sau 15 phút không có request (cold start ~30–50 giây ở lần mở đầu); Neon Free có hạn mức compute giờ/tháng nhưng dư cho portfolio | Cần bạn tự mở tài khoản VPS + cấu hình tên miền/firewall cơ bản | Không ngủ đông, dễ deploy, nhưng tốn phí cố định hằng tháng |
| **Phù hợp khi nào** | **Tốt nhất cho portfolio cá nhân**: có link demo thật cho nhà tuyển dụng bấm vào xem, chi phí \$0 | Muốn demo cả Airflow UI online 24/7 bằng link thật | Muốn trải nghiệm PaaS không phải quản trị Linux |

---

## Khuyến nghị cho dự án portfolio này

**Chọn Phương án 1 (\$0/tháng):**
1. Đẩy repo lên **GitHub public**.
2. Tạo 1 database miễn phí trên **Neon** (hoặc **Supabase**) → lấy `DATABASE_URL`.
3. Thêm workflow `.github/workflows/daily_pipeline.yml` chạy tự động lúc `02:00 GMT+7` hằng ngày (`ingest` → `parse` → `dbt seed/run/test` → `report`).
4. Deploy **FastAPI** lên **Render Free** (trỏ thẳng vào `Dockerfile` hiện có).
5. Deploy **Streamlit Dashboard** (`src/dashboard/app.py`) lên **Streamlit Community Cloud**, cấu hình `API_BASE_URL` trỏ sang link Render.
6. Cập nhật link demo vào `README.md`.

*(Tôi chưa tạo tài khoản hay deploy online — sẽ chờ bạn chọn Phương án 1, 2 hay 3 và xác nhận trước khi thực hiện.)*
