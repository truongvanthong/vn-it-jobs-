# Khảo sát Nguồn dữ liệu — VN IT Job Market Data Platform

> **Ngày kiểm chứng thực tế:** `2026-12-31`  
> **Nguyên tắc tuân thủ (`CLAUDE.md` mục 4):**
> - Ưu tiên Official Public API hoặc feed công khai.
> - Nguồn nào cấm thu thập tự động trong `robots.txt` hoặc Điều khoản sử dụng (ToS) thì **không dùng**.
> - Không vượt CAPTCHA, không đăng nhập, không giả mạo trình duyệt/bypass chống bot.
> - Không lưu thông tin cá nhân (PII: tên, email, số điện thoại người tuyển dụng).
> - Giới hạn tốc độ, có timeout, retry + exponential backoff, User-Agent trung thực.

---

## 1. Tóm tắt kết quả khảo sát

Qua kiểm tra trực tiếp `robots.txt`, Điều khoản sử dụng (ToS) và gọi thử các Public API vào ngày **2026-12-31**:

1. **Không có sàn tuyển dụng nội địa Việt Nam lớn nào** (ITviec, TopDev/Saramin, VietnamWorks, TopCV, CareerViet, Glints, JobsGO, ITJobs) cung cấp Public API/RSS miễn phí cho phép tự động thu thập và lưu kho phân tích mà không vi phạm ToS hoặc không cần hợp đồng B2B/Employer Key.
2. **Các aggregator API toàn cầu lớn** (Careerjet gói miễn phí, Jooble, Adzuna) hoặc **cấm lưu trữ vào database/làm analytics**, hoặc **không hỗ trợ tên miền/API Việt Nam**.
3. **Nhóm nguồn HỢP LỆ (Official Public JSON API, miễn phí, không đăng nhập, không CAPTCHA)** gồm:
   - **Nhóm ATS công khai của các công ty công nghệ có văn phòng tại Việt Nam**: **SmartRecruiters Public Posting API** và **Greenhouse Public Job Board API** → cho dữ liệu tuyển dụng IT **thật tại TP.HCM, Hà Nội, Đà Nẵng**, JD đầy đủ kỹ năng kỹ thuật, nhưng **tỷ lệ công bố lương rất thấp** (hầu hết `null`).
   - **Nhóm Public Remote Job APIs hỗ trợ Việt Nam/APAC/Worldwide**: **Jobicy Unified Jobs API**, **Remotive Public API**, **Himalayas Public API** → có trường **lương công bố (USD)** nhưng là tin **remote quốc tế**, không đại diện cho thị trường on-site nội địa.

---

## 2. Bảng đánh giá chi tiết từng nguồn ứng viên

### 2.1. Các sàn tuyển dụng nội địa Việt Nam (Loại — Không dùng)

| Nguồn | Kiểm tra `robots.txt` (2026-12-31) | Điều khoản sử dụng (ToS) & Kỹ thuật | Public API / RSS | Kết luận |
| :--- | :--- | :--- | :--- | :--- |
| **TopDev** (`topdev.vn`) → **Saramin VN** (`saramin.vn`) | `topdev.vn/robots.txt` trả **HTTP 503** (đang tái định vị sang Saramin). `saramin.vn/robots.txt` trả **HTTP 200** (`User-Agent: * Allow: /`, chặn AI bots). | ToS cấm trích xuất/sao chép hàng loạt cơ sở dữ liệu khi chưa có văn bản chấp thuận. | Không có Public API | ❌ **Không dùng** |
| **ITviec** (`itviec.com`) | **HTTP 200** (`Allow: /`, chỉ `Disallow: /subscriptions/new`). | ToS nghiêm cấm retrieve/copy/download/mine tự động không có văn bản đồng ý. **Lương bị ẩn sau đăng nhập** ("Sign in to view salary") và có lớp chống bot. | Không có Public API (chỉ B2B/ATS) | ❌ **Không dùng** |
| **VietnamWorks** (`vietnamworks.com`) | **HTTP 200** (chặn `/my-profile`, `/apply`, `/ajax.php`, v.v.). | ToS cấm bot/scraping trái phép. API chính thức dùng OAuth2 và yêu cầu đăng ký `clientId`/`clientSecret` cho đối tác/nhà tuyển dụng. | Chỉ Partner API (cần duyệt) | ❌ **Không dùng** (trừ khi xin được Partner Key) |
| **TopCV** (`topcv.vn`) | **HTTP 200** (chặn đường dẫn CV cá nhân). | ToS cấm thu thập tự động; API chỉ dành cho Employer/ATS đối tác. | Chỉ Employer API | ❌ **Không dùng** |
| **CareerViet** (`careerviet.vn`) | **HTTP 200** (gzip), **chặn trực tiếp** `Disallow: /vi/jobs/*`, `Disallow: /en/jobs/*`, `Disallow: /api/*`. | Chặn ngay tại `robots.txt` và cấm scraping trong ToS. | Chỉ B2B/ATS | ❌ **Không dùng** |
| **Glints** (`glints.com`) | **HTTP 200**, **chặn trực tiếp** `Disallow: */opportunities/jobs/explore?*`. | ToS cấm tường minh *screen scraping, data mining, robots or similar data gathering and extraction tools*. | Không có Public API | ❌ **Không dùng** |
| **JobsGO** (`jobsgo.vn`) | **HTTP 200** (`Allow: /`, chặn `/candidate*`). | ToS giới hạn sử dụng cá nhân, cấm thu thập/trích xuất tự động hàng loạt không phép. | Không có Public API | ❌ **Không dùng** |
| **ITJobs.com.vn** (`itjobs.com.vn`) | **HTTP 200** (chỉ chặn một số SEO bots: AhrefsBot, SemrushBot, Bytespider...). | ToS giới hạn mục đích cá nhân, cấm lưu trữ/phân phối lại dữ liệu khi chưa được phép. | Không có Public API | ❌ **Không dùng** |

### 2.2. Các Aggregator API toàn cầu (Loại — Không dùng)

| Nguồn | Kiểm tra thực tế (2026-12-31) | Điều khoản sử dụng & Giới hạn | Kết luận |
| :--- | :--- | :--- | :--- |
| **Careerjet API v4** (`search.api.careerjet.net/v4/query`, `locale_code=vi_VN`) | Hỗ trợ Việt Nam (`vi_VN`), yêu cầu Publisher API key + `user_ip`/`user_agent` người dùng cuối + `Referer`. | Gói miễn phí **cấm tường minh** việc lưu trữ tin vào database riêng, caching dài hạn hoặc làm analytics/market intelligence. Gói lưu trữ (`Job Data API`) là **trả phí**. | ❌ **Không dùng** |
| **Jooble REST API** (`jooble.org/api`) | `vn.jooble.org/api/about` lỗi DNS (`getaddrinfo failed`). Jooble yêu cầu API key riêng theo từng quốc gia nhưng không có cổng riêng cho VN; API chỉ thiết kế để hiển thị live search widget (100 req/ngày). | Không hỗ trợ cổng VN riêng + giới hạn lưu trữ độc lập. | ❌ **Không dùng** |
| **Adzuna API** | Không hỗ trợ quốc gia Việt Nam (`vn`). | Không có dữ liệu VN. | ❌ **Không dùng** |

### 2.3. Các nguồn API Công khai Hợp lệ (Ứng viên Khả thi)

| Nguồn | Endpoint chính thức | Xác thực & Rate Limit | Kết quả gọi thử thật (2026-12-31) | Điểm mạnh | Hạn chế / Đánh đổi | Trạng thái đề xuất |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **SmartRecruiters Public Posting API** | `GET https://api.smartrecruiters.com/v1/companies/{company_id}/postings?country=vn` và `/postings/{id}` | **Không cần key**. Chuẩn 10 req/s, 8 concurrent, có header `X-RateLimit-*`. | **HTTP 200 JSON**: `Grab` = **51** tin VN; `BoschGroup` = **181** tin VN; `SmartOSC` = **7** tin VN; `inspectorio` = **3** tin; `AveryDennison` = **43** tin VN. (Chi tiết có `jobAd`, `location`, `function`, `experienceLevel`, `releasedDate`). | Dữ liệu **thật tại VN** (TP.HCM, Hà Nội, Đà Nẵng), có đầy đủ mô tả JD để trích xuất kỹ năng, ổn định, API chính thức 100%. | Trường `compensation` hầu như luôn `null` (ít công bố lương). Cần lọc phòng ban/chức danh IT (vì Bosch/Grab có cả tin Sales/Logistics) và duy trì danh sách công ty trong YAML. | ✅ **Đề xuất làm Nguồn 1** |
| **Greenhouse Public Job Board API** | `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true` | **Không cần key** cho `GET`. Tôn trọng rate limit, không spam (chạy 1 lần/ngày). | **HTTP 200 JSON**: `axon` = **18** tin VN (TP.HCM); `navervietnam` = **1** tin VN; `binance` = **3** tin VN. | API chính thức, 1 request lấy toàn bộ JD (`content=true`), rất sạch. | Số công ty VN dùng Greenhouse ít hơn SmartRecruiters; lương công khai hiếm (chỉ đôi khi nằm trong text mô tả). | ✅ **Đề xuất làm Nguồn 2a (bổ sung VN on-site)** |
| **Jobicy Public Jobs API** | `GET https://jobicy.com/api/jobs?geo=vietnam` (unified endpoint mới; v2 là legacy) | **Không cần key**. Miễn phí cho dashboard/ứng dụng; giữ attribution link về Jobicy. | **HTTP 200 JSON**: `geo=vietnam` = **34** tin (**3** tin có lương); `geo=apac` = **50** tin (**12** tin có lương). | Có trường **lương công bố**, có phân loại ngành/cấp bậc, cực dễ tích hợp. | Chỉ là tin **remote quốc tế** chấp nhận ứng viên VN/APAC, không phản ánh thị trường on-site tại các tỉnh/thành VN. | ✅ **Đề xuất làm Nguồn 2b (bổ sung dữ liệu lương + remote VN)** |
| **Remotive Public API** | `GET https://remotive.com/api/remote-jobs?category=software-dev` | **Không cần key**. Tối đa 4 lần/ngày, trễ 24h; **bắt buộc ghi nguồn & link gốc**, cấm đẩy sang sàn việc làm khác. | **HTTP 200 JSON**: `software-dev` trả 9 tin, trong đó **5** tin `Worldwide` (**4** tin có chuỗi lương USD như `$35,3k - $52k`, `$50-$75 /hour`). | Chuỗi lương đa dạng (năm/giờ) rất tốt cho parser; điều khoản rõ ràng. | Số lượng tin nhỏ, thuần remote toàn cầu (`Worldwide`), không đặc thù Việt Nam. | ⚠️ **Nguồn phụ tùy chọn** |
| **Himalayas Public API** | `GET https://himalayas.app/jobs/api?cursor=...` | **Không cần key** (có thể xin key miễn phí). **Bắt buộc giữ nguyên `applicationLink` & ghi nguồn**, cấm đẩy sang aggregator khác, phải gỡ tin hết hạn. | **HTTP 200 JSON**: tổng 122.276 tin toàn cầu, có `minSalary`, `maxSalary`, `salaryPeriod`, `currency`, `locationRestrictions`. | Schema lương có cấu trúc rõ ràng. | Phải phân trang cursor qua nhiều trang mới lọc ra tin chấp nhận VN/APAC/Worldwide; dễ tốn request nếu không giới hạn. | ⚠️ **Để sau / chưa ưu tiên** |

---

## 3. Quy tắc thu thập bắt buộc cho mọi Adapter

Mọi nguồn được duyệt phải cài đặt theo cùng một interface `BaseJobSourceAdapter` và tuân thủ:

1. **User-Agent trung thực**:
   `VN-IT-Job-Market-Platform/0.1 (+<repo-url>; contact=<email-or-github>)`
2. **Rate limiting & Retry**:
   - Giới hạn mặc định `<= 1–2 req/s` (thấp hơn nhiều so với giới hạn 10 req/s của SmartRecruiters).
   - Timeout mỗi request: `connect=5s, read=15s`.
   - Retry tối đa 3 lần với **exponential backoff + jitter** cho HTTP `429`, `5xx`, hoặc timeout mạng; tôn trọng header `Retry-After` nếu có.
   - Không chạy song song ồ ạt (tối đa 1–2 worker/adapter).
3. **Loại bỏ PII trước khi lưu `raw`**:
   - Trước khi ghi `payload` vào `raw.job_postings_raw`, chạy hàm `scrub_pii()` để ẩn/xóa các trường hoặc chuỗi dạng email cá nhân, số điện thoại di động VN (`03x/05x/07x/08x/09x`, `+84...`) và không lưu trường `creator` chứa tên nhân sự tuyển dụng (ví dụ xóa key `creator` trong payload SmartRecruiters).
4. **Lọc đúng phạm vi IT tại Việt Nam**:
   - Với các tập đoàn đa ngành (ví dụ Bosch, Grab, Avery Dennison trên SmartRecruiters), lọc tin IT bằng tập quy tắc minh bạch trong `config/it_filter.yaml` (dựa trên `function`/department như `Information Technology`, `Engineering`, `Software`, `Data`, `Product` hoặc từ khóa chức danh IT) để tránh lẫn tin Logistics/Sales/Admin.
5. **Ghi nguồn (Attribution)**:
   - Mọi tin hiển thị trên API/Dashboard đều giữ nguyên `url` gốc dẫn về trang tuyển dụng của nguồn và ghi rõ tên nguồn (`source`).

---

## 4. Nguồn dữ liệu đang vận hành thực tế

Hệ thống đã triển khai hoàn chỉnh **3 nguồn Official Public API hợp lệ** theo cùng interface `BaseJobSourceAdapter` (cấu hình trong `config/sources.yaml`):

- **Nguồn 1 — SmartRecruiters Public Posting API (`country=vn`):** thu thập tin IT thực tế tại Việt Nam (TP.HCM, Hà Nội, Đà Nẵng) từ các công ty công nghệ có văn phòng tại VN (`Grab`, `BoschGroup`, `SmartOSC`, `inspectorio`, `AveryDennison`), có lọc IT qua `config/it_filter.yaml`.
- **Nguồn 2 — Jobicy Public Jobs API (`geo=vietnam` / `geo=apac`):** bổ sung tin tuyển dụng IT remote chấp nhận ứng viên Việt Nam/APAC và dữ liệu lương công bố (`USD`).
- **Nguồn 3 — Greenhouse Public Job Board API (`content=true`):** thu thập tin IT thực tế tại Việt Nam (TP.HCM, Hà Nội, Remote VN) từ các công ty công nghệ dùng Greenhouse (`Axon`, `WorldQuant`, `Agoda`, `Binance`, `NAVER Vietnam`), tự động lọc vị trí VN + lọc IT + giải mã HTML để trích kỹ năng.
