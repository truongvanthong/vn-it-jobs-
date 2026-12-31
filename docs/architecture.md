# Thiết kế Kiến trúc & Mô hình Dữ liệu — VN IT Job Market Data Platform

> **Phạm vi:** Giai đoạn 1 — Tài liệu thiết kế kiến trúc, luồng xử lý và schema kho dữ liệu PostgreSQL + dbt. Chưa viết code ứng dụng.

---

## 1. Kiến trúc tổng thể hệ thống

Tất cả dịch vụ chạy cục bộ bằng **Docker Compose** (đúng phạm vi mục 3 của `CLAUDE.md`, không dùng Kafka, Spark, Kubernetes; Qdrant/LLM chỉ thêm ở Giai đoạn 7 nếu triển khai).

```mermaid
flowchart LR
    subgraph Sources["Nguồn dữ liệu công khai (Official APIs)"]
        S1["SmartRecruiters API (VN)"]
        S2["Greenhouse API (VN - Nguồn 2)"]
        S3["Jobicy / Remotive API (Remote VN - Nguồn 2)"]
    end

    subgraph Orchestration["Apache Airflow (Daily DAG)"]
        T1["1. extract (Adapters + PII Scrub)"]
        T2["2. load_raw (Idempotent Append)"]
        T3["3. enrich_parse (Salary + Skills YAML)"]
        T4["4. dbt run (staging -> marts)"]
        T5["5. dbt test (Data Quality)"]
        T6["6. report & anomaly_check"]
        T1 --> T2 --> T3 --> T4 --> T5 --> T6
    end

    subgraph Warehouse["PostgreSQL Data Warehouse"]
        RAW[("Schema: raw\njob_postings_raw\njob_extracted_features")]
        STG[("Schema: staging\nstg_job_postings\nint_job_dedup")]
        MARTS[("Schema: marts (Star Schema)\nfact_job_posting\ndim_company, dim_location\ndim_skill, dim_date\nbridge_job_skill")]
        OPS[("Schema: ops\npipeline_runs")]
    end

    subgraph Serving["Phục vụ dữ liệu (Giai đoạn 5)"]
        API["FastAPI REST API\n/health, /jobs, /stats/*"]
        UI["Streamlit Dashboard\nSkills, Trends, Salary, Locations"]
    end

    S1 & S2 & S3 --> T1
    T2 --> RAW
    T3 --> RAW
    T4 --> STG --> MARTS
    T6 --> OPS
    MARTS --> API --> UI
    OPS --> API
```

### Giải thích các quyết định kiến trúc chính

1. **Tách biệt Adapter theo nguồn (`BaseJobSourceAdapter`)**:
   - Mỗi nguồn là một class Python độc lập nhận config từ YAML, trả về danh sách record chuẩn hoá tối thiểu (`source`, `source_job_id`, `url`, `scraped_at`, `content_hash`, `payload`).
   - Thêm nguồn mới không đụng vào logic `load_raw`, `enrich`, hay `marts`.
2. **Tách riêng bước `enrich_parse` (Python) trước `dbt run` (SQL)**:
   - Vì `dbt-postgres` chỉ chạy SQL models (không hỗ trợ dbt Python models), việc trích xuất kỹ năng bằng từ điển `config/skills.yaml` (với các ca regex khó như `Java` vs `JavaScript`, `C` vs `C++`/`C#`, `R`, `Go`) và tách chuỗi lương đặt ở module Python thuần sẽ:
     - Dễ viết **unit test cực nhanh bằng `pytest`** (không cần bật Postgres hay gọi mạng trong CI).
     - Vẫn giữ bảng `raw.job_postings_raw` **100% nguyên bản, chỉ ghi thêm**.
     - Ghi kết quả trích xuất vào bảng trung gian `raw.job_extracted_features` (gắn với `raw_id` + `parser_version`), để dbt đọc và thực hiện toàn bộ phần chuẩn hóa địa điểm, quy đổi tỷ giá (`seeds/fx_rates.csv`), gộp snapshot, đánh dấu trùng chéo nguồn và xây Star Schema bằng SQL minh bạch.
3. **Đảm bảo tính Idempotent khi chạy lại cùng ngày**:
   - `raw.job_postings_raw` có ràng buộc `UNIQUE (source, source_job_id, scraped_date)`.
   - Bước `load_raw` dùng `INSERT ... ON CONFLICT (source, source_job_id, scraped_date) DO NOTHING`.
   - Chạy lại DAG nhiều lần trong cùng một ngày `ds` → **không sinh bản ghi trùng**, giữ nguyên bản ghi đầu tiên của ngày đó; sang ngày mới → tự động ghi thêm snapshot mới (append-only theo ngày).
4. **Phát hiện bất thường (Anomaly Detection) ở bước `report`**:
   - So sánh `extracted_count` hôm nay với trung bình 7 ngày gần nhất trong `ops.pipeline_runs`.
   - Gắn cờ cảnh báo vào `ops.pipeline_runs.alert_flags` (và log/gửi cảnh báo) nếu:
     - `extracted_count == 0`, hoặc
     - giảm mạnh hơn ngưỡng (đề xuất: `< 50%` trung bình 7 ngày khi đã có ít nhất 3 ngày lịch sử), hoặc
     - tỷ lệ thiếu trường trọng yếu (`title`, `location`, `description`) tăng vượt ngưỡng (đề xuất: `> 20%`).

---

## 2. Luồng vận hành DAG hằng ngày

```mermaid
flowchart LR
    Start(["Daily Schedule\n02:00 Asia/Ho_Chi_Minh"]) --> RunInit["init_pipeline_run\n(INSERT ops.pipeline_runs)"]
    RunInit --> Extract["extract_source_N\n(HTTP + RateLimit + Retry + PII Scrub)"]
    Extract --> LoadRaw["load_raw\n(INSERT ON CONFLICT DO NOTHING)"]
    LoadRaw --> Parse["parse_salary_and_skills\n(Python YAML Dict + Unit-Tested Regex)"]
    Parse --> DbtSeed["dbt seed\n(fx_rates, location_aliases)"]
    DbtSeed --> DbtRun["dbt run\n(staging -> marts)"]
    DbtRun --> DbtTest["dbt test\n(unique, not_null, relationships, custom)"]
    DbtTest --> Report["report_and_alert\n(Update ops.pipeline_runs + Check Anomalies)"]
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
- Dùng `BIGINT GENERATED ALWAYS AS IDENTITY` cho khóa tự tăng; dùng `TIMESTAMPTZ` (không dùng `TIMESTAMP` thiếu múi giờ); dùng `NUMERIC(14,2)` cho tiền lương (không dùng `FLOAT`); dùng `TEXT` thay vì `VARCHAR(n)` tùy tiện.
- Đánh index cho mọi cột khóa ngoại (`FK`) và các cột lọc/phân trang chính.

### 4.1. Schema `ops` (Giám sát vận hành)

**Bảng `ops.pipeline_runs`**

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `run_id` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | ID duy nhất của lần chạy |
| `dag_id` | `TEXT` | `NOT NULL` | Tên Airflow DAG |
| `dag_run_id` | `TEXT` | `NOT NULL` | ID lần chạy của Airflow |
| `run_date` | `DATE` | `NOT NULL` | Ngày logic của pipeline (`ds`, múi giờ VN) |
| `source` | `TEXT` | `NOT NULL` | Tên nguồn (`smartrecruiters`, `all`, ...) |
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

### 4.2. Schema `raw` (Dữ liệu thô — Chỉ ghi thêm)

**Bảng `raw.job_postings_raw`**

| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `raw_id` | `BIGINT` | `GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | Khóa chính nội bộ |
| `source` | `TEXT` | `NOT NULL` | Tên nguồn (ví dụ `smartrecruiters`) |
| `source_job_id` | `TEXT` | `NOT NULL` | ID tin gốc (vd `Grab:744000169494829`) |
| `url` | `TEXT` | `NOT NULL` | URL gốc của tin tuyển dụng |
| `scraped_at` | `TIMESTAMPTZ` | `NOT NULL` | Thời điểm thu thập (UTC/có múi giờ) |
| `scraped_date` | `DATE` | `NOT NULL` | Ngày thu thập theo `Asia/Ho_Chi_Minh` |
| `content_hash` | `TEXT` | `NOT NULL` | SHA-256 của payload đã chuẩn hóa & loại PII |
| `payload` | `JSONB` | `NOT NULL` | JSON nguyên bản từ nguồn (đã scrub PII) |
| `pipeline_run_id` | `BIGINT` | `REFERENCES ops.pipeline_runs(run_id)` | Truy vết lần chạy |

- **Constraints & Indexes**:
  - `UNIQUE (source, source_job_id, scraped_date)` → bảo đảm chạy lại cùng ngày **idempotent** (`ON CONFLICT DO NOTHING`), sang ngày mới ghi thêm bản ghi mới (append-only).
  - Index `(scraped_date, source)` và `(source, source_job_id, scraped_at DESC)`.
  - Index `(pipeline_run_id)`.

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

### 4.3. Schema `staging` (dbt Views / Ephemeral Models)

- `staging.stg_smartrecruiters__jobs` (và sau này `stg_greenhouse__jobs`, `stg_jobicy__jobs`):
  - Trích các trường phẳng từ `payload` JSONB theo đúng cấu trúc từng nguồn.
  - JOIN với `raw.job_extracted_features` theo `raw_id`.
- `staging.stg_job_postings`:
  - `UNION ALL` các nguồn thành 1 cấu trúc thống nhất.
  - Chuẩn hóa địa điểm qua `seeds/location_aliases.csv` (`TP.HCM`, `Ho Chi Minh`, `Sai Gon` → `Ho Chi Minh City`; `Ha Noi`, `Từ Liêm` → `Hanoi`; ...).
  - Chuẩn hóa `role_category` và `seniority_level` theo tập luật SQL rõ ràng.
  - Quy đổi lương về **VND/tháng** bằng `seeds/fx_rates.csv` (có cột `effective_date`):
    - `yearly` → chia 12; `hourly` → nhân `160` giờ/tháng; `monthly` → giữ nguyên.
    - Nếu `salary_min_orig IS NULL AND salary_max_orig IS NULL` → `salary_is_disclosed = FALSE`.
- `staging.int_job_postings_dedup`:
  - Gom lịch sử snapshot nhiều ngày theo `(source, source_job_id)` → lấy bản ghi mới nhất, tính `first_seen_date_key`, `last_seen_date_key`, `is_active` (`last_seen_date >= current_date - 3 days`).
  - Tính `dedup_group_id = md5(company_name_normalized || '|' || title_normalized || '|' || city)` để đánh dấu trùng giữa các nguồn (`ROW_NUMBER() OVER (PARTITION BY dedup_group_id ORDER BY first_seen_at, source, source_job_id) > 1` → `is_cross_source_duplicate = TRUE`, **không xóa bản ghi**).

### 4.4. Schema `marts` (dbt Tables — Star Schema)

- `marts.dim_company`, `marts.dim_location`, `marts.dim_skill`, `marts.dim_date`, `marts.fact_job_posting`, `marts.bridge_job_skill` (như ERD ở mục 3).
- **Index tối ưu truy vấn API & Dashboard** (tạo qua dbt `config(indexes=[...])`):
  - `fact_job_posting`:
    - `UNIQUE (source, source_job_id)`
    - Index FK: `(company_key)`, `(location_key)`, `(first_seen_date_key)`, `(last_seen_date_key)`
    - Composite index phục vụ `/jobs` (cursor pagination + lọc trùng): `(is_cross_source_duplicate, first_seen_date_key DESC, job_key)`
    - Partial index phục vụ `/stats/salary`: `(role_category, location_key) WHERE salary_is_disclosed = true AND is_cross_source_duplicate = false`
  - `bridge_job_skill`:
    - `PRIMARY KEY (job_key, skill_key)`
    - Index ngược `(skill_key, job_key)` phục vụ `/stats/skills` và biểu đồ xu hướng theo tuần.

---

## 5. Quy tắc làm sạch & kiểm thử chất lượng dữ liệu

| Khía cạnh | Quy tắc triển khai | Kiểm thử bắt buộc |
| :--- | :--- | :--- |
| **Lương** | Tách `min`, `max`, `currency`, `period`; `"Thỏa thuận"` / `"Competitive"` / rỗng → `NULL` (tuyệt đối không để `0`). Giữ `salary_raw`. Tỷ giá nằm ở `config/fx_rates.yaml` (sync vào `seeds/fx_rates.csv`) có `effective_date`. | `pytest` cho các ca: `"Thỏa thuận"`, `"Up to $3,000"`, `"$35,3k - $52k"`, `"$50-$75 /hour"`, `"20 - 35 triệu VND"`. `dbt test`: `salary_min <= salary_max`, không có giá trị `<= 0`. |
| **Kỹ năng** | Từ điển `config/skills.yaml` gồm tên chuẩn, nhóm (`category`) và danh sách bí danh (`aliases`). Dùng regex ranh giới từ + quy tắc đặc biệt cho các tên ngắn/trùng tiền tố. | `pytest` riêng cho các cặp dễ nhầm: `Java` vs `JavaScript`, `C` vs `C++` vs `C#`, `R` (không dính `R&D`, `HR`), `Go` (không dính động từ `"go"`), `Postgres` = `PostgreSQL`. |
| **Trùng lặp** | Nội nguồn: khóa `(source, source_job_id)`. Chéo nguồn: giữ nguyên mọi bản ghi và gắn cờ `is_cross_source_duplicate` + `dedup_group_id`. | `dbt test`: `unique` trên `(source, source_job_id)` ở `fact_job_posting`; kiểm tra chạy lại DAG trong cùng ngày giữ nguyên số dòng `raw`. |
| **Độ tin cậy CI** | Mọi unit test parser chạy trên **fixture JSON mẫu lưu sẵn trong `tests/fixtures/`**, tuyệt đối không gọi mạng trong CI. | GitHub Actions chạy `ruff check`, `pytest`, và kiểm tra cú pháp dbt. |

---

## 6. Cấu trúc thư mục dự kiến (từ Giai đoạn 2 trở đi)

```text
vn-it-jobs/
├── CLAUDE.md
├── docs/
│   ├── sources.md            # (Giai đoạn 1) Khảo sát nguồn, robots.txt, ToS
│   └── architecture.md       # (Giai đoạn 1) Kiến trúc, Mermaid, schema
├── config/
│   ├── sources.yaml          # Danh sách công ty/endpoint từng nguồn
│   ├── it_filter.yaml        # Quy tắc lọc tin IT
│   ├── skills.yaml           # Từ điển kỹ năng & bí danh
│   └── fx_rates.yaml         # Tỷ giá quy đổi kèm effective_date
├── src/
│   ├── ingestion/            # BaseJobSourceAdapter + từng adapter + PII scrubber
│   ├── parsing/              # Salary parser + Skill extractor
│   ├── db/                   # Loader idempotent + ops.pipeline_runs
│   ├── api/                  # FastAPI (Giai đoạn 5)
│   └── dashboard/            # Streamlit (Giai đoạn 5)
├── dbt/                      # Dự án dbt-core (Giai đoạn 3)
├── airflow/dags/             # Daily DAG (Giai đoạn 4)
├── tests/                    # Unit tests + fixtures offline
├── docker-compose.yml        # Postgres, Airflow, API, Dashboard
└── .env.example
```
