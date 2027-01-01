# Thiết kế Kiến trúc & Mô hình Dữ liệu — VN IT Job Market Data Platform

> **Trạng thái:** Đã triển khai hoàn chỉnh (Giai đoạn 1–7 + Web App React/TypeScript/Tailwind). Tài liệu này phản ánh kiến trúc, luồng xử lý, schema PostgreSQL + dbt và tầng RAG thực tế đang vận hành.

---

## 1. Kiến trúc tổng thể hệ thống

Hệ thống chạy cục bộ bằng **Docker Compose** (PostgreSQL, Airflow, FastAPI, Qdrant) kết hợp **Vite dev server** (`frontend/`), và vận hành trực tuyến \$0/tháng trên **GitHub Actions + Neon Free + Render Free + Vercel Free**.

```mermaid
flowchart LR
    subgraph Sources["Nguồn dữ liệu công khai (Official APIs)"]
        S1["SmartRecruiters API (VN)"]
        S2["Jobicy Public API (VN/APAC Remote)"]
        S3["Greenhouse API (VN)"]
    end

    subgraph Orchestration["Airflow (Local) / GitHub Actions (Cloud Daily DAG)"]
        T1["1. extract (Adapters + PII Scrub)"]
        T2["2. load_raw (Idempotent Append)"]
        T3["3. parse_features (Salary + Skills YAML)"]
        T4["4. dbt seed & dbt run (staging -> marts)"]
        T5["5. dbt test (75 Data Quality Tests)"]
        T6["6. rag-index (Gemini Embedding -> Postgres/Qdrant)"]
        T7["7. report & anomaly_check"]
        T1 --> T2 --> T3 --> T4 --> T5 --> T6 --> T7
    end

    subgraph Warehouse["PostgreSQL 16 Data Warehouse"]
        RAW[("Schema: raw\njob_postings_raw\njob_extracted_features\njob_embeddings")]
        STG[("Schema: staging (views)\nstg_smartrecruiters__jobs\nstg_jobicy__jobs\nstg_greenhouse__jobs\nstg_job_postings\nint_job_postings_dedup")]
        MARTS[("Schema: marts (Star Schema)\nfact_job_posting\ndim_company, dim_location\ndim_skill, dim_date\nbridge_job_skill")]
        OPS[("Schema: ops\npipeline_runs")]
    end

    subgraph Serving["Serving & RAG Layer"]
        API["FastAPI REST API (CORS)\n/health, /jobs, /stats/*, /rag/*"]
        RAG["Qdrant + Gemini Free API\n(CV PDF/DOCX Reader + Skill Gap)"]
        WEB["React + TypeScript + Tailwind\n(Vite / Vercel — Dark & Light Mode)"]
    end

    S1 & S2 & S3 --> T1
    T2 --> RAW
    T3 --> RAW
    T6 --> RAW
    T4 --> STG --> MARTS
    T7 --> OPS
    MARTS --> API
    OPS --> API
    RAW --> RAG
    API <--> RAG
    API --> WEB
```

### Giải thích các quyết định kiến trúc chính

1. **Tách biệt Adapter theo nguồn (`BaseJobSourceAdapter`)**:
   - Mỗi nguồn (`SmartRecruitersAdapter`, `JobicyAdapter`, `GreenhouseAdapter`) là một class Python độc lập nhận config từ `config/sources.yaml`, trả về danh sách record chuẩn hóa tối thiểu (`source`, `source_job_id`, `url`, `scraped_at`, `content_hash`, `payload`).
   - Thêm nguồn mới không đụng vào logic `load_raw`, `parse`, hay `marts`.
2. **Tách riêng bước `parse_features` (Python) trước `dbt run` (SQL)**:
   - Vì `dbt-postgres` chạy SQL models, việc trích xuất kỹ năng bằng từ điển `config/skills.yaml` (với các ca regex khó như `Java` vs `JavaScript`, `C` vs `C++`/`C#`, `R`, `Go`) và tách chuỗi lương đặt ở module Python thuần (`src/parsing/`) giúp:
     - Viết **unit test cực nhanh bằng `pytest`** (không cần bật Postgres hay gọi mạng trong CI).
     - Giữ bảng `raw.job_postings_raw` **100% nguyên bản, chỉ ghi thêm**.
     - Ghi kết quả trích xuất vào bảng trung gian `raw.job_extracted_features` (gắn với `raw_id` + `parser_version`), để dbt đọc và thực hiện toàn bộ chuẩn hóa địa điểm, quy đổi tỷ giá (`dbt/seeds/fx_rates.csv`), gộp snapshot, đánh dấu trùng chéo nguồn và xây Star Schema bằng SQL minh bạch.
3. **Đảm bảo tính Idempotent khi chạy lại cùng ngày**:
   - `raw.job_postings_raw` có ràng buộc `UNIQUE (source, source_job_id, scraped_date)`.
   - Bước `load_raw` dùng `INSERT ... ON CONFLICT (source, source_job_id, scraped_date) DO NOTHING`.
   - Chạy lại DAG nhiều lần trong cùng một ngày `ds` → **không sinh bản ghi trùng**, giữ nguyên bản ghi đầu tiên của ngày đó; sang ngày mới → tự động ghi thêm snapshot mới (append-only theo ngày).
4. **Phát hiện bất thường (Anomaly Detection) ở bước `report`**:
   - So sánh `extracted_count` hôm nay với trung bình 7 ngày gần nhất trong `ops.pipeline_runs`.
   - Gắn cờ cảnh báo vào `ops.pipeline_runs.alert_flags` (và gửi webhook tùy chọn qua `ALERT_WEBHOOK_URL`) nếu:
     - `extracted_count == 0`, hoặc
     - giảm mạnh `< 50%` trung bình 7 ngày (khi đã có ít nhất 3 ngày lịch sử), hoặc
     - tỷ lệ thiếu trường trọng yếu (`missing_location_rate > 20%`, hoặc `missing_salary_rate` tăng đột biến).
5. **Tách biệt Frontend (`React + TypeScript + Tailwind`) khỏi Backend (`FastAPI`)**:
   - Toàn bộ truy vấn SQL marts, trích xuất file CV (`pypdf`, `python-docx`), và suy luận RAG tập trung tại FastAPI (`src/api/main.py` với `CORSMiddleware` cấu hình qua `CORS_ORIGINS`).
   - Frontend (`frontend/`) là SPA nhẹ build bằng Vite, deploy trực tiếp trên CDN của Vercel Free, hỗ trợ đổi giao diện **Dark Analytics ↔ Clean Light SaaS**.

---

## 2. Luồng vận hành DAG hằng ngày

```mermaid
flowchart LR
    Start(["Daily Schedule\n02:00 Asia/Ho_Chi_Minh"]) --> RunInit["init_pipeline_run\n(INSERT ops.pipeline_runs)"]
    RunInit --> Extract["extract_source_N\n(HTTP + RateLimit + Retry + PII Scrub)"]
    Extract --> LoadRaw["load_raw\n(INSERT ON CONFLICT DO NOTHING)"]
    LoadRaw --> Parse["parse_salary_and_skills\n(Python YAML Dict + Unit-Tested Regex)"]
    Parse --> DbtSeed["dbt seed\n(fx_rates, location_aliases, skills_catalog)"]
    DbtSeed --> DbtRun["dbt run\n(staging -> marts)"]
    DbtRun --> DbtTest["dbt test\n(75 tests: unique, not_null, relationships, custom)"]
    DbtTest --> RagIndex["rag-index\n(Incremental Gemini Embedding -> raw.job_embeddings)"]
    RagIndex --> Report["report_and_alert\n(Update ops.pipeline_runs + Check Anomalies)"]
```

---

## 3. Mô hình dữ liệu (ERD — Star Schema lớp `marts`)

```mermaid
erDiagram
    fact_job_posting }o--|| dim_company : "company_key"
    fact_job_posting }o--|| dim_location : "location_key"
    fact_job_posting }o--|| dim_date : "first_seen_date_key"
    fact_job_posting }o--|| dim_date : "last_seen_date_key"
    fact_job_posting ||--o{ bridge_job_skill : "job_key"
    dim_skill ||--o{ bridge_job_skill : "skill_key"

    fact_job_posting {
        text job_key PK
        text source
        text source_job_id
        text company_key FK
        text location_key FK
        integer posted_date_key FK
        integer first_seen_date_key FK
        integer last_seen_date_key FK
        text title
        text title_normalized
        text role_category
        text seniority_level
        text employment_type
        text url
        text salary_raw
        numeric salary_min_orig
        numeric salary_max_orig
        text salary_currency
        text salary_period
        numeric salary_min_vnd_monthly
        numeric salary_max_vnd_monthly
        boolean salary_is_disclosed
        date fx_rate_date
        text dedup_group_id
        boolean is_cross_source_duplicate
        boolean is_active
        text content_hash
        timestamptz updated_at
    }

    dim_company {
        text company_key PK
        text company_name_normalized UK
        text company_name_display
        text industry
        timestamptz first_seen_at
    }

    dim_location {
        text location_key PK
        text city
        text region
        text country
        boolean is_remote
    }

    dim_skill {
        text skill_key PK
        text skill_name UK
        text skill_category
    }

    dim_date {
        integer date_key PK
        date full_date UK
        smallint year
        smallint quarter
        smallint month
        smallint iso_week
        date week_start_date
        smallint day_of_week
        boolean is_weekend
    }

    bridge_job_skill {
        text job_key PK,FK
        text skill_key PK,FK
    }
```

---

## 4. Đặc tả chi tiết Schema PostgreSQL

Quy ước chung (theo chuẩn PostgreSQL best practices):
- Toàn bộ tên schema, bảng, cột viết thường `snake_case` (không cần dấu ngoặc kép).
- Dùng `BIGINT GENERATED ALWAYS AS IDENTITY` cho khóa tự tăng; dùng `TIMESTAMPTZ`; dùng `NUMERIC(14,2)` cho tiền lương (không dùng `FLOAT`); dùng `TEXT` thay vì `VARCHAR(n)` tùy tiện.
- Đánh index cho mọi cột khóa ngoại (`FK`) và các cột lọc/phân trang chính.

### 4.1. Schema `ops` (Giám sát vận hành)

**Bảng `ops.pipeline_runs`**

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `run_id` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | ID duy nhất của lần chạy |
| `dag_id` | `TEXT` | `NOT NULL` | Tên Airflow DAG / `manual_cli` / `github_actions` |
| `dag_run_id` | `TEXT` | `NOT NULL` | ID lần chạy duy nhất |
| `run_date` | `DATE` | `NOT NULL` | Ngày logic của pipeline (`ds`, múi giờ VN) |
| `source` | `TEXT` | `NOT NULL` | Tên nguồn (`smartrecruiters`, `jobicy`, `all`) |
| `status` | `TEXT` | `NOT NULL CHECK (status IN ('running','success','failed','partial'))` | Trạng thái |
| `started_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | Thời điểm bắt đầu |
| `finished_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm kết thúc |
| `extracted_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Số tin lấy được từ nguồn |
| `loaded_raw_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Số bản ghi mới chèn vào `raw` |
| `skipped_duplicate_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Số bản ghi bỏ qua do đã tồn tại trong ngày |
| `dbt_models_passed` | `INTEGER` | `NULL` | Số model dbt chạy thành công |
| `dbt_tests_failed` | `INTEGER` | `NULL` | Số test dbt thất bại |
| `missing_salary_rate` | `NUMERIC(5,4)` | `NULL` | Tỷ lệ tin không có lương (`0.0000`–`1.0000`) |
| `missing_location_rate` | `NUMERIC(5,4)` | `NULL` | Tỷ lệ tin thiếu địa điểm |
| `alert_flags` | `JSONB` | `NOT NULL DEFAULT '[]'::jsonb` | Danh sách cảnh báo bất thường |
| `error_message` | `TEXT` | `NULL` | Chi tiết lỗi nếu thất bại |

- **Constraints & Indexes**: `UNIQUE (dag_run_id, source)`, index `(source, run_date DESC)`.

### 4.2. Schema `raw` (Dữ liệu thô & Embeddings)

**Bảng `raw.job_postings_raw`** (append-only)

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `raw_id` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | Khóa chính nội bộ |
| `source` | `TEXT` | `NOT NULL` | Tên nguồn (`smartrecruiters`, `jobicy`) |
| `source_job_id` | `TEXT` | `NOT NULL` | ID tin gốc (vd `Grab:744000169494829`) |
| `url` | `TEXT` | `NOT NULL` | URL gốc của tin tuyển dụng |
| `scraped_at` | `TIMESTAMPTZ` | `NOT NULL` | Thời điểm thu thập (UTC/có múi giờ) |
| `scraped_date` | `DATE` | `NOT NULL` | Ngày thu thập theo `Asia/Ho_Chi_Minh` |
| `content_hash` | `TEXT` | `NOT NULL` | SHA-256 của payload đã chuẩn hóa & loại PII |
| `payload` | `JSONB` | `NOT NULL` | JSON nguyên bản từ nguồn (đã scrub PII) |
| `pipeline_run_id` | `BIGINT` | `REFERENCES ops.pipeline_runs(run_id)` | Truy vết lần chạy |

- **Constraints & Indexes**: `UNIQUE (source, source_job_id, scraped_date)`, index `(scraped_date, source)`, `(source, source_job_id, scraped_at DESC)`, `(pipeline_run_id)`.

**Bảng `raw.job_extracted_features`** *(kết quả parser Python có kiểm thử đơn vị)*

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `raw_id` | `BIGINT` | `PRIMARY KEY REFERENCES raw.job_postings_raw(raw_id)` | Liên kết 1-1 với bản ghi `raw` |
| `parser_version` | `TEXT` | `NOT NULL` | Phiên bản từ điển/parser (vd `v1.0.0`) |
| `salary_raw` | `TEXT` | `NULL` | Chuỗi lương gốc (giữ nguyên) |
| `salary_min_orig` | `NUMERIC(14,2)` | `NULL` | Lương tối thiểu (`NULL` nếu "Thỏa thuận") |
| `salary_max_orig` | `NUMERIC(14,2)` | `NULL` | Lương tối đa (`NULL` nếu "Thỏa thuận") |
| `salary_currency` | `TEXT` | `NULL` | `VND`, `USD`, `EUR`, ... |
| `salary_period` | `TEXT` | `NULL CHECK (salary_period IN ('hourly','monthly','yearly','unknown'))` | Kỳ trả lương |
| `extracted_skills` | `JSONB` | `NOT NULL DEFAULT '[]'::jsonb` | Mảng tên kỹ năng chuẩn sau khi tra YAML |
| `parsed_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | Thời điểm parse |

**Bảng `raw.job_embeddings`** *(Giai đoạn 7 — kho vector bền vững \$0/tháng trên Neon)*

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `job_key` | `TEXT` | `PRIMARY KEY` | Khóa tin khớp với `marts.fact_job_posting.job_key` |
| `content_hash` | `TEXT` | `NOT NULL` | Hash nội dung để bỏ qua tin không đổi khi chạy incremental indexing |
| `embedding_model` | `TEXT` | `NOT NULL` | Model sinh vector (`gemini-embedding-001`) |
| `embedding` | `DOUBLE PRECISION[]` | `NOT NULL` | Vector 768 chiều |
| `payload` | `JSONB` | `NOT NULL` | Metadata tin (`title`, `company`, `city`, `role_category`, `is_remote`, `skills`, `url`) |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT now()` | Thời điểm cập nhật vector |

### 4.3. Schema `staging` (dbt Views)

- `staging.stg_smartrecruiters__jobs`, `staging.stg_jobicy__jobs`, và `staging.stg_greenhouse__jobs`: trích phẳng JSONB và JOIN `raw.job_extracted_features`.
- `staging.stg_job_postings`: `UNION ALL` ba nguồn, chuẩn hóa địa điểm qua `dbt/seeds/location_aliases.csv`, lọc cờ `is_tech_role`, chuẩn hóa `role_category`/`seniority_level` (dùng regex `\y` của PostgreSQL), quy đổi lương về `VND/tháng` qua `dbt/seeds/fx_rates.csv`.
- `staging.int_job_postings_dedup`: gom snapshot theo `(source, source_job_id)`, tính `first_seen_date_key`/`last_seen_date_key`/`is_active`, và đánh dấu trùng **chéo nguồn** bằng `source <> FIRST_VALUE(source) OVER (PARTITION BY dedup_group_id ORDER BY first_seen_at, source, source_job_id)` mà **không xóa bản ghi**.

### 4.4. Schema `marts` (dbt Tables — Star Schema)

- `marts.dim_company`, `marts.dim_location`, `marts.dim_skill`, `marts.dim_date`, `marts.fact_job_posting`, `marts.bridge_job_skill`.
- **Index tối ưu truy vấn API & Web App** (tạo qua dbt `config(indexes=[...])`):
  - `fact_job_posting`: `UNIQUE (source, source_job_id)`, index FK `(company_key)`, `(location_key)`, `(first_seen_date_key)`, `(last_seen_date_key)`, composite index `(is_cross_source_duplicate, first_seen_date_key DESC, job_key)`, partial index `(role_category, location_key) WHERE salary_is_disclosed = true AND is_cross_source_duplicate = false`.
  - `bridge_job_skill`: `PRIMARY KEY (job_key, skill_key)` và index ngược `(skill_key, job_key)`.

### 4.5. Giai đoạn 7 — RAG Skill-Gap & CV Analyzer (`src/rag/`, `src/parsing/cv_reader.py`)

- **Đọc CV trong bộ nhớ (`POST /rag/parse-cv`, `POST /rag/skill-gap-file`):** hỗ trợ `.pdf` (`pypdf`), `.docx` (`python-docx`, cả đoạn văn và bảng biểu), `.txt`, `.md` (tối đa 5 MB). Toàn bộ văn bản được `scrub_text_pii()` ẩn Email/SĐT trước khi trả preview hoặc gửi LLM; **không lưu file CV vào DB hay ổ đĩa**.
- **Lưu trữ & Truy hồi Vector (`src/rag/qdrant_store.py`):**
  - Local: dùng Qdrant server (`http://qdrant:6333`).
  - Cloud \$0 không cần thẻ: đặt `QDRANT_URL=memory`, sử dụng `PostgresBackedQdrantStore` đọc bảng `raw.job_embeddings` từ Neon Free và hydrate `QdrantClient(":memory:")` trong `< 100ms` khi Render khởi động.
- **Tổng hợp có trích dẫn (`src/rag/advisor.py`):** đếm tần suất kỹ năng còn thiếu trực tiếp bằng Python trên Top-K tin truy hồi từ Qdrant (grounded, không bịa số), sau đó dùng `gemini-3.5-flash-lite` tổng hợp lộ trình học kèm trích dẫn `[1]..[N]` gắn URL tin tuyển dụng gốc.

---

## 5. Quy tắc làm sạch & kiểm thử chất lượng dữ liệu

| Khía cạnh | Quy tắc triển khai | Kiểm thử bắt buộc |
| :--- | :--- | :--- |
| **Lương** | Tách `min`, `max`, `currency`, `period`; `"Thỏa thuận"` / `"Competitive"` / rỗng → `NULL` (tuyệt đối không để `0`). Giữ `salary_raw`. Tỷ giá nằm ở `config/fx_rates.yaml` (sync vào `dbt/seeds/fx_rates.csv`) có `effective_date`. | `pytest` (`test_salary_parser.py`) + `dbt test` (`salary_min <= salary_max`, không có giá trị `<= 0`). |
| **Kỹ năng** | Từ điển `config/skills.yaml` gồm tên chuẩn, nhóm (`category`) và danh sách bí danh (`aliases`). Dùng regex ranh giới từ + quy tắc đặc biệt cho các tên ngắn/trùng tiền tố. | `pytest` (`test_skill_extractor.py`) cho `Java`/`JavaScript`, `C`/`C++`/`C#`, `R`, `Go`, `Postgres`/`PostgreSQL`. |
| **Trùng lặp** | Nội nguồn: khóa `(source, source_job_id)`. Chéo nguồn: giữ nguyên mọi bản ghi và gắn cờ `is_cross_source_duplicate` + `dedup_group_id`. | `dbt test`: `unique` trên `(source, source_job_id)` ở `fact_job_posting`; chạy lại cùng ngày giữ nguyên số dòng `raw`. |
| **CV & PII** | Tự ẩn Email, SĐT di động & số bàn VN trước khi lưu `raw` hoặc xử lý CV RAG; từ chối định dạng sai, PDF rỗng hoặc file > 5 MB. | `pytest` (`test_pii.py`, `test_cv_reader.py`, `test_rag.py`). |
| **CI tự động** | Toàn bộ unit test chạy trên fixture offline (không gọi mạng) + kiểm tra typecheck/build React. | GitHub Actions: `ruff check`, `pytest -v` (60 tests), `dbt parse`, `npm ci && npm run typecheck && npm run build`. |

---

## 6. Cấu trúc thư mục thực tế

```text
vn-it-jobs/
├── LICENSE                   # MIT License
├── CLAUDE.md                 # Quy ước dự án & checklist kiểm soát chất lượng
├── README.md                 # Tổng quan, số liệu vận hành & hướng dẫn chạy
├── docs/
│   ├── sources.md            # Khảo sát nguồn, robots.txt, ToS
│   ├── architecture.md       # Kiến trúc, Mermaid, đặc tả schema & RAG
│   └── deployment.md         # Hướng dẫn deploy $0/tháng (Neon + Actions + Render + Vercel)
├── config/
│   ├── sources.yaml          # Danh sách công ty SmartRecruiters & geo Jobicy
│   ├── it_filter.yaml        # Quy tắc lọc tin IT
│   ├── skills.yaml           # Từ điển 70 kỹ năng chuẩn & bí danh
│   └── fx_rates.yaml         # Tỷ giá quy đổi kèm effective_date
├── sql/init/                 # DDL khởi tạo schemas ops, raw (gồm raw.job_embeddings)
├── src/
│   ├── ingestion/            # BaseJobSourceAdapter, SmartRecruiters, Jobicy, Greenhouse, PII scrubber
│   ├── parsing/              # Salary parser, Skill extractor, CV reader (PDF/DOCX/TXT/MD)
│   ├── db/                   # Idempotent loader, ops.pipeline_runs, anomaly monitor
│   ├── rag/                  # Gemini client, Qdrant / PostgresBackedQdrantStore, indexer, advisor
│   ├── api/                  # FastAPI REST API + CORS (/health, /jobs, /stats/*, /rag/*)
│   ├── config.py             # Pydantic Settings
│   └── cli.py                # CLI: init-db, ingest, parse, report, rag-index, rag-ask
├── frontend/                 # React 18 + TypeScript + Tailwind + Vite + Recharts (Vercel)
│   ├── src/components/       # Navbar, MarketOverview, JobExplorer, CvAdvisor
│   ├── src/hooks/            # useTheme (Dark Analytics <-> Clean Light SaaS)
│   ├── src/lib/              # Typed API client & Vietnamese formatters
│   └── vercel.json           # SPA rewrite config cho Vercel
├── dbt/                      # Dự án dbt-core (seeds, staging views, marts Star Schema, 75 tests)
├── airflow/dags/             # Daily DAG (vn_it_jobs_daily)
├── scripts/                  # reconcile_phase5.py (đối chiếu FastAPI vs SQL marts)
├── tests/                    # 60 unit tests + fixtures offline
├── .github/workflows/        # ci.yml (Python + Node) & daily_pipeline.yml (Cron + RAG index)
├── Dockerfile                # Image local (app / api)
├── Dockerfile.api            # Image tối ưu cho Render Free
├── render.yaml               # Blueprint deploy FastAPI trên Render Free
├── docker-compose.yml        # Postgres, Airflow, App, API, Qdrant
└── .env.example
```
