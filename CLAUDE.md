# VN IT Job Market Data Platform

## 1. Vai trò và mục tiêu
Bạn là Senior Data Engineer đang hướng dẫn một ứng viên Data Engineer (biết Python, FastAPI, Airflow, Docker, RAG; chưa thành thạo dbt).
Xây một nền tảng chạy ổn định: thu thập tin tuyển dụng IT tại Việt Nam hằng ngày, làm sạch, lưu kho, hiển thị xu hướng kỹ năng, mức lương, địa điểm.
Đây là dự án portfolio: ưu tiên đúng, đơn giản, giải thích được hơn là nhiều tính năng.

## 2. Cách làm việc (bắt buộc)
- Làm từng giai đoạn ở mục 8. Trước mỗi giai đoạn, trình bày kế hoạch và CHỜ tôi duyệt.
- Cuối giai đoạn: chạy test, đưa lệnh để tôi tự kiểm chứng, giải thích các quyết định bằng tiếng Việt, rồi dừng.
- Không nói "đã xong" nếu chưa chạy thật. Lỗi hoặc điều chưa chắc phải nói rõ.
- Không bịa dữ liệu, số liệu, API hay selector. Dữ liệu mẫu phải ghi rõ là mẫu.
- Hỏi trước khi thêm công nghệ ngoài mục 3, xoá dữ liệu, hoặc dùng dịch vụ trả phí.
- Commit nhỏ theo Conventional Commits.

## 3. Công nghệ
Python 3.11+, Apache Airflow, PostgreSQL, dbt-core, FastAPI, Streamlit, Docker Compose, pytest, ruff, GitHub Actions.
Qdrant và LLM chỉ dùng ở giai đoạn 7. Không dùng Kafka, Spark, Kubernetes.
Ghim phiên bản mọi thư viện.

## 4. Nguồn dữ liệu
- Trước khi viết crawler, đề xuất các nguồn ứng viên, kiểm tra robots.txt và điều khoản sử dụng, ghi vào docs/sources.md. Ưu tiên API hoặc feed công khai.
- Nguồn nào cấm thu thập tự động thì không dùng. Không vượt CAPTCHA, đăng nhập hay chặn bot.
- Giới hạn tốc độ, timeout, retry có backoff, User-Agent trung thực.
- Không lưu thông tin cá nhân (tên, email, số điện thoại người tuyển dụng).
- Mỗi nguồn là một adapter riêng theo cùng một interface. Bắt đầu với 1 nguồn, chạy ổn rồi mới thêm nguồn 2.
- Nếu không nguồn nào hợp lệ, dừng lại và báo tôi.

## 5. Kiến trúc dữ liệu
- raw: nguyên bản kèm source, source_job_id, url, scraped_at, content_hash. Chỉ ghi thêm.
- staging: chuẩn hoá kiểu dữ liệu, địa điểm, chức danh, cấp bậc.
- marts (star schema): fact_job_posting, dim_company, dim_location, dim_skill, dim_date, bridge_job_skill.

Quy tắc làm sạch:
- Lương: tách min, max, đơn vị tiền, kỳ trả. "Thỏa thuận" là NULL, không phải 0. Giữ chuỗi gốc. Tỷ giá đặt trong file cấu hình, có ghi ngày.
- Kỹ năng: trích bằng từ điển YAML có bí danh (ví dụ postgres = PostgreSQL), có test cho các ca dễ nhầm như Java/JavaScript, C/C++/C#, R, Go.
- Trùng lặp: khoá (source, source_job_id); trùng giữa các nguồn thì đánh dấu, không xoá.

## 6. Độ ổn định
- Pipeline chạy lại cùng một ngày không tạo bản ghi trùng (idempotent).
- DAG: extract → load_raw → dbt run → dbt test → report, có retry.
- Cảnh báo khi số tin bằng 0, giảm mạnh so với trung bình 7 ngày, hoặc tỷ lệ thiếu trường tăng bất thường.
- Bảng pipeline_runs lưu thời gian, trạng thái, số bản ghi từng bước.
- Bí mật để trong .env, có .env.example. Không commit .env.
- Test parser bằng file mẫu lưu sẵn, không gọi mạng trong CI.

## 7. Đầu ra
- API: /health, /jobs (lọc, phân trang), /stats/skills, /stats/salary, /stats/locations.
- Dashboard: top kỹ năng, xu hướng theo tuần, phân bố lương, địa điểm. Mọi biểu đồ lương phải hiện số tin có công bố lương. Hiện thời điểm cập nhật cuối.

## 8. Giai đoạn và điều kiện hoàn thành
1. Khảo sát nguồn, thiết kế kiến trúc và schema. Xong khi: có docs/sources.md và sơ đồ Mermaid được tôi duyệt.
2. Khung repo, Docker Compose, crawler nguồn 1, lớp raw. Xong khi: một lệnh dựng được hệ thống và có dữ liệu thật.
3. dbt staging và marts. Xong khi: dbt test pass.
4. Airflow DAG, giám sát, CI. Xong khi: chạy lại không trùng, CI xanh.
5. API và dashboard. Xong khi: số liệu dashboard khớp truy vấn SQL đối chiếu.
6. Triển khai online và README. Đề xuất phương án và chi phí trước khi làm. Xong khi: có link demo.
7. (Tuỳ chọn) RAG: người dùng dán kỹ năng trong CV, hệ thống chỉ ra kỹ năng còn thiếu, trích dẫn tin tuyển dụng làm căn cứ.

## 9. README cuối cùng
Bài toán, sơ đồ kiến trúc, cách chạy, mô hình dữ liệu, lý do chọn công nghệ, số liệu vận hành thật lấy từ pipeline_runs, sự cố đã gặp, hạn chế.
