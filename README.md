# VN IT Job Market Data Platform

[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)

Nền tảng **Data Engineering end-to-end** tự động thu thập tin tuyển dụng IT tại Việt Nam hằng ngày từ **3 Official Public APIs hợp lệ** (`SmartRecruiters`, `Jobicy`, `Greenhouse`), xây dựng pipeline **idempotent** chuẩn hóa kỹ năng & địa điểm theo **Star Schema (`PostgreSQL + dbt-core`, 75 data quality tests)**, giám sát vận hành (`Apache Airflow` / `GitHub Actions` đọc thật từ `run_results.json`), và phục vụ **phân tích nhu cầu kỹ năng + AI CV Skill-Gap Advisor (RAG: Qdrant + Gemini)** qua `FastAPI` + `React/TypeScript/Tailwind`.

![VN IT Jobs — Dark Analytics Dashboard](docs/images/dashboard-dark.png)

<details>
<summary>Xem thêm giao diện Clean Light SaaS (hỗ trợ chuyển đổi Dark / Light trực tiếp)</summary>

![VN IT Jobs — Clean Light SaaS Dashboard](docs/images/dashboard-light.png)

</details>

## Demo trực tuyến (\$0/tháng — Free Tier Stack)

- **Web App (React + TypeScript + Tailwind + Dark/Light Mode — Vercel):** https://vn-it-jobs.vercel.app/
- **FastAPI Swagger UI (Render Free):** https://vn-it-jobs-api.onrender.com/docs
- **FastAPI Health Check:** https://vn-it-jobs-api.onrender.com/health
- **RAG Vector Status (Qdrant + Gemini):** https://vn-it-jobs-api.onrender.com/rag/status
- **GitHub Actions CI & Daily Pipeline:** https://github.com/truongvanthong/vn-it-jobs/actions

*(Lưu ý: FastAPI chạy trên Render Free sẽ ngủ sau 15 phút không có truy cập; lần mở đầu tiên có thể mất ~30–45 giây để khởi động lại.)*

---

## 1. Bài toán & Mục tiêu

- **Pipeline dữ liệu tự động, tuân thủ 100% `robots.txt` và ToS:** thu thập hằng ngày từ 3 Official Public APIs (không vượt CAPTCHA, không đăng nhập, ẩn toàn bộ PII trước khi lưu `raw`).
- **Chuẩn hóa dữ liệu kỹ thuật & địa điểm ngoài thực tế:** chuẩn hóa 21 biến thể tên tỉnh/thành về bộ địa điểm chuẩn; trích xuất **70 kỹ năng IT** qua từ điển YAML tránh nhầm lẫn `Java`/`JavaScript`, `C`/`C++`/`C#`, `R`, `Go`; xây dựng Star Schema kiểm thử bằng 75 rule `dbt test`.
- **Vận hành tin cậy (Idempotent & Observable):** chạy lại trong cùng ngày không sinh bản ghi trùng (`ON CONFLICT DO NOTHING`), tự đọc số model/test pass/fail thật từ dbt `run_results.json` để ghi `ops.pipeline_runs` (`status='failed'` nếu `dbt test` lỗi), phát hiện bất thường và bảo vệ API `/rag/*` bằng rate limit chống giả mạo IP + hạn mức tổng theo ngày cho Gemini.
- **Phục vụ phân tích nhu cầu kỹ năng & định hướng CV:** biểu đồ Top kỹ năng, xu hướng kỹ năng theo tuần, phân bố địa điểm, tra cứu tin tuyển dụng và đối chiếu kỹ năng còn thiếu từ file CV (`PDF`, `DOCX`, `TXT`, `MD`) có trích dẫn tin thật. *(Ghi chú: do đa số ATS công khai tại VN không công bố lương — hiện chỉ `1/170` tin có mức lương rõ ràng — dự án tập trung vào chất lượng pipeline và phân tích kỹ năng, còn phần lương chỉ mang tính tham khảo và luôn hiển thị cỡ mẫu minh bạch.)*

---

## 2. Kiến trúc hệ thống

```mermaid
flowchart LR
    subgraph Sources["Official Public APIs (Hợp lệ)"]
        SR["SmartRecruiters API (VN)"]
        JB["Jobicy Public API (VN/APAC Remote)"]
        GH["Greenhouse API (VN: Axon, WorldQuant, Agoda, Binance, NAVER)"]
    end

    subgraph Orchestration["Airflow (Local) / GitHub Actions (Daily 02:00 GMT+7)"]
        EX["extract (RateLimit + Retry + PII Scrub)"]
        LD["load_raw (ON CONFLICT DO NOTHING)"]
        PR["parse_features (Salary + Skills YAML)"]
        DS["dbt seed"]
        DR["dbt run (staging -> marts)"]
        DT["dbt test (75 tests)"]
        IX["rag-index (Gemini Embedding -> Postgres/Qdrant)"]
        RP["report (Anomaly Check + ops)"]
        EX --> LD --> PR --> DS --> DR --> DT --> IX --> RP
    end

    subgraph Warehouse["PostgreSQL 16 Warehouse (Local / Neon Free)"]
        RAW[("raw\njob_postings_raw\njob_extracted_features\njob_embeddings")]
        STG[("staging (views)\nstg_smartrecruiters__jobs\nstg_jobicy__jobs\nstg_greenhouse__jobs\nstg_job_postings\nint_job_postings_dedup")]
        MARTS[("marts (Star Schema)\nfact_job_posting\ndim_company, dim_location\ndim_skill, dim_date\nbridge_job_skill")]
        OPS[("ops\npipeline_runs")]
    end

    subgraph Serving["Serving & RAG Layer"]
        API["FastAPI (:8000 / Render)\n/health, /jobs, /stats/*, /rag/*"]
        RAG["Qdrant + Gemini Free\n(CV PDF/DOCX + Skill Gap)"]
        WEB["React + TypeScript + Tailwind\n(Vite :5173 / Vercel)"]
    end

    SR & JB & GH --> EX
    LD --> RAW
    PR --> RAW
    IX --> RAW
    DR --> STG --> MARTS
    RP --> OPS
    MARTS --> API
    OPS --> API
    RAW --> RAG
    API <--> RAG
    API --> WEB
```

Tài liệu chi tiết hơn:
- Khảo sát nguồn dữ liệu, `robots.txt` và ToS: [`docs/sources.md`](docs/sources.md)
- Thiết kế kiến trúc, mô hình dữ liệu & RAG: [`docs/architecture.md`](docs/architecture.md)
- Hướng dẫn triển khai online \$0/tháng (Neon + GitHub Actions + Render + Vercel): [`docs/deployment.md`](docs/deployment.md)

---

## 3. Mô hình dữ liệu (Star Schema lớp `marts`)

```mermaid
erDiagram
    fact_job_posting }o--|| dim_company : "company_key"
    fact_job_posting }o--|| dim_location : "location_key"
    fact_job_posting }o--|| dim_date : "first_seen_date_key"
    fact_job_posting }o--|| dim_date : "last_seen_date_key"
    fact_job_posting ||--o{ bridge_job_skill : "job_key"
    dim_skill ||--o{ bridge_job_skill : "skill_key"
```

- **Lớp `raw` (append-only):** `raw.job_postings_raw` có khóa `UNIQUE (source, source_job_id, scraped_date)` + `INSERT ... ON CONFLICT DO NOTHING`; `raw.job_extracted_features` lưu kết quả parse lương/kỹ năng gắn `parser_version`; `raw.job_embeddings` lưu bền vững vector 768 chiều (`gemini-embedding-001`) kèm `content_hash` để index gia tăng và hydrate Qdrant không cần re-embed.
- **Lớp `staging` (dbt views):** chuẩn hóa địa điểm qua `dbt/seeds/location_aliases.csv`, quy đổi lương về `VND/tháng` qua `dbt/seeds/fx_rates.csv` (`effective_date=2026-12-31`), giữ `"Thỏa thuận"` là `NULL` (không phải `0`), gắn cờ trùng giữa các nguồn `is_cross_source_duplicate` bằng `FIRST_VALUE(source)` mà **không xóa bản ghi**.
- **Lớp `marts` (dbt tables + Postgres indexes):** `fact_job_posting`, `dim_company`, `dim_location`, `dim_skill`, `dim_date`, `bridge_job_skill`.

---

## 4. Cách chạy hệ thống cục bộ

### Yêu cầu
- **Docker & Docker Compose** (đã kiểm chứng trên Docker `29.10.2`, Docker Compose `v5.8.1`).
- **Node.js 20+** & `npm` (để chạy giao diện web `frontend/` cục bộ).

### Bước 1: Tạo file `.env`
```powershell
Copy-Item .env.example .env
# (Tùy chọn) cập nhật mật khẩu, AIRFLOW_FERNET_KEY và GEMINI_API_KEY (cho tab RAG CV Advisor)
```

### Bước 2: Dựng Backend, Warehouse và chạy pipeline đầu tiên
```powershell
# 1. Khởi chạy PostgreSQL và nạp dữ liệu từ 3 nguồn
docker compose up -d --build --wait postgres
docker compose build app api
docker compose run --rm app python -m src.cli ingest --source smartrecruiters
docker compose run --rm app python -m src.cli ingest --source jobicy
docker compose run --rm app python -m src.cli ingest --source greenhouse

# 2. Parse lương & kỹ năng, chạy dbt staging/marts và kiểm thử dữ liệu
docker compose run --rm app python -m src.cli parse
docker compose run --rm app dbt seed --project-dir /app/dbt --profiles-dir /app/dbt
docker compose run --rm app dbt run --project-dir /app/dbt --profiles-dir /app/dbt
docker compose run --rm app dbt test --project-dir /app/dbt --profiles-dir /app/dbt

# 3. Khởi chạy FastAPI (và Airflow / Qdrant nếu cần)
docker compose up -d --wait api
docker compose up -d airflow-init airflow-webserver airflow-scheduler
```

### Bước 3: Chạy giao diện Web React (`frontend/`)
```powershell
cd frontend
Copy-Item .env.example .env.local
# Đảm bảo VITE_API_BASE_URL=http://localhost:8000 (hoặc https://vn-it-jobs-api.onrender.com)
npm install
npm run dev
```

### Truy cập dịch vụ cục bộ
- **React Web App (Analytics + Job Explorer + RAG CV Advisor):** `http://localhost:5173`
- **FastAPI Swagger UI:** `http://localhost:8000/docs`
- **FastAPI Health:** `http://localhost:8000/health`
- **Airflow Web UI:** `http://localhost:8080`

### Chạy kiểm thử offline & đối chiếu SQL
```powershell
# Backend lint + 70 unit tests (offline, không gọi mạng)
docker compose run --rm --no-deps app ruff check src tests airflow/dags scripts/reconcile_phase5.py
docker compose run --rm --no-deps app pytest -v

# Đối chiếu số liệu FastAPI với truy vấn SQL trực tiếp trên PostgreSQL marts
docker compose run --rm app python scripts/reconcile_phase5.py

# Frontend unit tests (Vitest) + TypeScript check + production build
cd frontend
npm run test
npm run typecheck
npm run build
```

---

## 5. Lý do chọn công nghệ

| Công nghệ | Vai trò | Lý do chọn (ưu tiên đơn giản, đúng chuẩn, dễ giải thích) |
| :--- | :--- | :--- |
| **Python 3.12** | Ingestion, parsing, API, RAG | Hệ sinh thái thư viện Data Engineering ổn định trong container `python:3.12-slim`. |
| **PostgreSQL 16** | Data Warehouse + Airflow metadata + Embedding persistence | Đủ mạnh cho hàng trăm nghìn đến hàng triệu tin tuyển dụng, hỗ trợ `JSONB`, `GIN`, `PERCENTILE_CONT`, lưu bền vững `raw.job_embeddings` mà không cần cụm Spark/BigQuery cồng kềnh. |
| **dbt-core (`dbt-postgres`)** | Transformation (`staging` → `marts`) & Data Quality | Tách rõ lớp dữ liệu bằng SQL khai báo, quản lý phụ thuộc `ref()`, tự động kiểm thử 75 rule (`unique`, `not_null`, `relationships`, custom SQL). |
| **Apache Airflow 2.10 (`LocalExecutor`)** | Orchestration cục bộ hằng ngày | Quản lý luồng `extract → load_raw → parse → dbt → report`, có retry exponential backoff, timeout và UI theo dõi mà không cần Redis/Celery. |
| **FastAPI** | Serving REST API + RAG Endpoints | Tách rõ tầng truy vấn SQL & RAG khỏi tầng giao diện, có OpenAPI/Swagger tự động, cấu hình `CORSMiddleware` và dễ test hợp đồng bằng `TestClient`. |
| **React 18 + TypeScript + Tailwind CSS + Vite + Recharts** | Web App Frontend (Vercel) | Giao diện chuẩn SaaS, hỗ trợ đổi tông màu **Dark Analytics ↔ Clean Light SaaS**, tải nhanh qua CDN Vercel, tách bạch hoàn toàn khỏi backend Python và có CI kiểm tra typecheck + build. |
| **Docker Compose + GitHub Actions** | Môi trường & CI/CD | Dựng toàn bộ stack đồng nhất; CI chạy cả `lint-and-test` (Python `ruff`, `pytest`, `dbt parse`) lẫn `frontend-build` (`npm ci`, `tsc --noEmit`, `vite build`). |
| **Qdrant + Google Gemini API (RAG)** | Phân tích kỹ năng còn thiếu từ CV (`PDF/DOCX/TXT/MD`) | Đọc file CV trong bộ nhớ (`pypdf`, `python-docx`), tự ẩn Email/SĐT, trích kỹ năng bằng từ điển YAML, truy hồi Top-K tin thật bằng `gemini-embedding-001` + Qdrant (`PostgresBackedQdrantStore` với `QDRANT_URL=memory` trên cloud \$0 không cần thẻ) và tổng hợp lộ trình có trích dẫn `[1]..[N]` bằng `gemini-3.5-flash-lite`. |

---

## 6. Số liệu vận hành thật (lấy từ `ops.pipeline_runs`)

Dữ liệu kiểm chứng thực tế ngày **`2027-01-01`** trên đầy đủ **3 nguồn** (`smartrecruiters`, `jobicy`, `greenhouse`), trong đó `dbt_models_passed` và `dbt_tests_failed` được đọc trực tiếp từ `run_results.json`:

| `run_id` | `dag_id` | `run_date` | `source` | `status` | `extracted` | `loaded_raw` | `skipped_dup` | `missing_salary_rate` | `missing_location_rate` | `dbt_models_passed` | `dbt_tests_failed` | Load/Report (s) |
| ---: | :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9 | `manual_cli` | `2027-01-01` | `greenhouse` | `success` | 27 | 27 | 0 | `1.0000` | `0.0000` | — | — | 0.05 |
| 10 | `manual_cli` | `2027-01-01` | `greenhouse` | `success` | 27 | 0 | 27 | `1.0000` | `0.0000` | — | — | 0.02 |
| 11 | `manual_full_run` | `2027-01-01` | `smartrecruiters` | `success` | 126 | 126 | 0 | `1.0000` | `0.0000` | — | — | 0.11 |
| 12 | `manual_full_run` | `2027-01-01` | `jobicy` | `success` | 14 | 14 | 0 | `0.9286` | `0.0000` | — | — | 0.02 |
| 13 | `manual_full_run` | `2027-01-01` | `greenhouse` | `success` | 27 | 0 | 27 | `1.0000` | `0.0000` | — | — | 0.02 |
| 14 | `manual_full_run` | `2027-01-01` | `all` | `success` | 167 | 140 | 27 | — | — | 11 | 0 | 0.03 |

*(Ghi chú: cột `Load/Report (s)` đo thời gian ghi DB/báo cáo trong `ops.pipeline_runs`; chạy lại `greenhouse` trong cùng ngày ở `run_id=10` và `run_id=13` bỏ qua `27/27` bản ghi trùng nhờ `ON CONFLICT DO NOTHING`.)*

- **Phân bổ kho `marts` theo nguồn (`2027-01-01`, không trùng chéo nguồn):**
  - `smartrecruiters`: **`126`** tin (`0` tin công bố lương)
  - `greenhouse`: **`27`** tin (`0` tin công bố lương; gồm Axon, WorldQuant, NAVER Vietnam)
  - `jobicy`: **`17`** tin (`1` tin công bố lương; gộp `14` tin snapshot `2027-01-01` và `3` tin còn active từ snapshot `2026-12-31`)
- **Tổng kho dữ liệu `marts` sau kiểm chứng:** **`170`** tin hợp lệ (`fact_job_posting`), **`16`** công ty (`dim_company`), **`7`** địa điểm chuẩn (`dim_location`), **`70`** kỹ năng (`dim_skill`), **`815`** liên kết tin–kỹ năng (`bridge_job_skill`).
- **Kiểm thử tự động:** `70/70 pytest` pass (3 adapters, parser lương/kỹ năng, PII scrubbing, CV PDF/DOCX reader, RAG + rate limit chống giả mạo IP + hạn mức Gemini tổng theo ngày + safe error handling, dbt `run_results.json` report), `2/2 vitest` pass (cảnh báo quyền riêng tư trước khi upload CV), `75/75 dbt test` pass (`11/11` models), `ruff check` sạch lỗi, `tsc --noEmit` + `vite build` sạch lỗi, `scripts/reconcile_phase5.py` khớp 100% (`total_jobs=170`, `disclosed_salary=1`, `top_skills_matched=10`, `locations_matched=7`).

---

## 7. Sự cố thực tế đã gặp & cách xử lý

1. **TopDev tái định vị sang Saramin & các sàn nội địa VN cấm scrape:** Khi kiểm tra thực tế `topdev.vn/robots.txt` trả HTTP `503` (tái định vị sang `saramin.vn`), CareerViet/Glints chặn trong `robots.txt`, ITviec/TopCV/VietnamWorks cấm scrape trong ToS và Careerjet miễn phí cấm lưu DB phân tích. → **Xử lý:** Chuyển sang 100% Official Public APIs (`SmartRecruiters` + `Jobicy`) theo chuẩn adapter.
2. **Regex SĐT Việt Nam bỏ sót định dạng nhóm `4-3-3` (`0901 234 567`):** Unit test `test_pii.py` phát hiện ngay regex đầu tiên chỉ khớp nhóm `3-3-4`. → **Xử lý:** Viết lại regex tách rõ tiền tố di động (`0[35789]` / `+84`) và số bàn (`02x`) theo đúng số lượng chữ số, thêm test phủ cả số bàn.
3. **2 tin non-IT của Grab (`GIP Demand Planning`, `Campaign Planning`) lọt bộ lọc ban đầu:** Do Grab gắn nhãn `function` gần nhóm công nghệ. → **Xử lý:** Bổ sung vào `config/it_filter.yaml` cho lần chạy sau và thêm cờ `is_tech_role` ở `stg_job_postings` để lọc sạch mà không xóa bảng `raw`.
4. **Word-boundary trong regex PostgreSQL khác Python (`\y` thay vì `\b`):** Trong PostgreSQL POSIX regex, `\b` là ký tự backspace chứ không phải ranh giới từ. → **Xử lý:** Đổi toàn bộ sang `\y` trong `stg_job_postings.sql`.
5. **Gắn nhầm cờ trùng chéo nguồn cho tin cùng nguồn:** Khi đối chiếu số liệu (`136` vs `142`), phát hiện `ROW_NUMBER() OVER (PARTITION BY dedup_group_id)` đánh dấu nhầm 6 tin cùng chức danh của Bosch trên cùng nguồn `smartrecruiters`. → **Xử lý:** Đổi sang `source <> FIRST_VALUE(source) OVER (...)` để chỉ đánh dấu khi trùng **giữa các nguồn khác nhau**.
6. **Lỗi quyền ghi `dbt/logs/dbt.log` trong container Airflow (`Errno 13 Permission denied`):** Container `app` chạy bằng UID `0` tạo thư mục `dbt/logs`, khiến user `airflow` (UID `50000`) không ghi được. → **Xử lý:** Mount `./dbt` dạng read-only (`:ro`) cho Airflow và truyền `--log-path /tmp/dbt_logs --target-path /tmp/dbt_target`.
7. **Lỗi cleanup `Post Set up Python 3.12` trên GitHub Actions CI:** Kết hợp `actions/setup-python@v5` (`cache: "pip"`) với cờ `pip install --no-cache-dir` khiến thư mục `/home/runner/.cache/pip` không tồn tại ở bước post-job. → **Xử lý:** Bỏ `--no-cache-dir` trong 2 workflow GitHub Actions để cache hoạt động đúng chuẩn (commit `6af9d64`, CI xanh trong 53s).
8. **Qdrant Cloud yêu cầu thẻ tín dụng & Gemini Free Tier 429 (`100 embed req/min`):** Qdrant Cloud yêu cầu thêm thẻ cho Free Cluster; khi chạy index 142 tin qua Gemini Embedding Free Tier gặp lỗi `429 RESOURCE_EXHAUSTED` sau 100 request đầu tiên. → **Xử lý:** Dùng `PostgresBackedQdrantStore` (lưu bền vững `raw.job_embeddings` trên Neon Free và tìm kiếm bằng `QdrantClient(":memory:")`, **\$0 không cần thẻ**), thêm checkpoint lưu từng cụm 45 tin và tự đọc thời gian chờ `retry in Xs` từ thông báo 429 của Gemini (embed thành công `142/142` vector trong 2 phút).
9. **`gemini-2.5-flash` trả `404 NOT_FOUND` cho tài khoản mới:** Khi test trực tiếp tab RAG trên production, API báo model `gemini-2.5-flash` không còn khả dụng cho user mới và khuyến nghị `gemini-3.5-flash-lite`. → **Xử lý:** Cập nhật mặc định sang `gemini-3.5-flash-lite` trên Render và trong repo.
10. **Nâng cấp giao diện từ Streamlit lên React + Tailwind trên Vercel:** Giao diện Streamlit ban đầu thiếu linh hoạt về thẩm mỹ và trải nghiệm SaaS. → **Xử lý:** Bổ sung `CORSMiddleware` cho FastAPI, xây dựng `frontend/` bằng Vite + React + TypeScript + Tailwind + Recharts có chế độ chuyển đổi **Dark Analytics ↔ Clean Light SaaS**, deploy miễn phí trên Vercel và gỡ bỏ hoàn toàn Streamlit khỏi codebase.
11. **Chống vượt rate limit bằng `X-Forwarded-For` giả trên Render:** Đọc phần tử đầu tiên của `X-Forwarded-For` cho phép client tự chèn IP giả để né giới hạn. → **Xử lý:** Kiểm chứng trực tiếp header thật trong Render Logs (`True-Client-IP` và `CF-Connecting-IP` được Cloudflare/Render ghi đè bằng IP thật của client; chuỗi `X-Forwarded-For` có 3 phần tử proxy phía phải `<real_ip>, <cf_edge>, <render_internal>`), chuyển sang đọc header tin cậy do proxy ghi đè (`True-Client-IP`, cấu hình `CLIENT_IP_STRATEGY=header`) kết hợp hạn mức tổng theo ngày độc lập IP lưu bền vững tại `ops.rag_daily_usage` trên PostgreSQL.

---

## 8. Hạn chế hiện tại

- **Tỷ lệ công bố lương rất thấp (`1/170` tin — `0.59%`):** Do đa số tập đoàn/FDI trên SmartRecruiters và Greenhouse ẩn trường lương trên ATS công khai. Mọi biểu đồ lương trên Web App đều ghi rõ cỡ mẫu `disclosed_count / total_jobs`.
- **Độ phủ nguồn:** Đại diện nhóm doanh nghiệp có Official Public ATS API (`SmartRecruiters`, `Greenhouse`) và tin remote VN/APAC (`Jobicy`), chưa phủ nhóm SMEs nội địa trên các sàn đóng ToS.
- **Lịch sử chuỗi thời gian:** Biểu đồ xu hướng theo tuần dựa trên `posted_date` từ nguồn; cần vận hành pipeline hằng ngày nhiều tuần để tích lũy lịch sử `first_seen_date`/`last_seen_date` và phát hiện biến động theo trung bình 7 ngày.

---

## 9. Giấy phép (License)

Dự án phát hành theo giấy phép **MIT License** — xem chi tiết tại [`LICENSE`](LICENSE).
