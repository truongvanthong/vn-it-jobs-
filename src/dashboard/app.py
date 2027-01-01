import contextlib
import hashlib
import os
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import altair as alt
import httpx
import pandas as pd
import streamlit as st


def _resolve_api_base_url() -> str:
    try:
        secret_url = st.secrets.get("API_BASE_URL")
        if secret_url:
            return str(secret_url).rstrip("/")
    except Exception:
        pass
    return os.getenv("API_BASE_URL", "http://api:8000").rstrip("/")


API_BASE_URL = _resolve_api_base_url()
VN_TZ = ZoneInfo(os.getenv("TZ", "Asia/Ho_Chi_Minh"))

ROLE_OPTIONS = [
    "Tất cả",
    "backend",
    "frontend",
    "fullstack",
    "data",
    "ai_ml",
    "devops_cloud",
    "mobile",
    "embedded",
    "qa_testing",
    "security",
    "erp_sap",
    "product_ba",
    "software_general",
    "other",
]

st.set_page_config(
    page_title="VN IT Job Market Data Platform",
    page_icon="📊",
    layout="wide",
)


@st.cache_data(ttl=120)
def fetch_api(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    clean_params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
    resp = httpx.get(f"{API_BASE_URL}{path}", params=clean_params, timeout=45.0)
    resp.raise_for_status()
    return resp.json()


def post_api(path: str, body: dict[str, Any]) -> dict[str, Any]:
    resp = httpx.post(f"{API_BASE_URL}{path}", json=body, timeout=60.0)
    resp.raise_for_status()
    return resp.json()


def post_cv_file(filename: str, content: bytes, content_type: str) -> dict[str, Any]:
    files = {"file": (filename, content, content_type or "application/octet-stream")}
    resp = httpx.post(f"{API_BASE_URL}/rag/parse-cv", files=files, timeout=45.0)
    resp.raise_for_status()
    return resp.json()


def format_vn_timestamp(iso_str: str | None) -> str:
    if not iso_str:
        return "Chưa có dữ liệu"
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    return dt.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M:%S (GMT+7)")


def format_vnd_millions(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val / 1_000_000:,.1f} triệu VND"


def _render_market_tab(
    country_param: str | None,
    is_remote_param: bool | None,
    role_param: str | None,
) -> None:
    skills_data = fetch_api(
        "/stats/skills",
        {
            "limit": 15,
            "country": country_param,
            "is_remote": is_remote_param,
            "role_category": role_param,
        },
    )
    salary_data = fetch_api(
        "/stats/salary",
        {
            "country": country_param,
            "is_remote": is_remote_param,
            "role_category": role_param,
        },
    )
    locations_data = fetch_api(
        "/stats/locations",
        {"country": country_param, "is_remote": is_remote_param},
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tin IT (theo bộ lọc)", f"{salary_data['total_jobs']:,}")
    c2.metric(
        "Tin có công bố lương",
        f"{salary_data['disclosed_count']:,} / {salary_data['total_jobs']:,}",
        f"{salary_data['disclosed_pct']:.1f}%",
    )
    c3.metric("Số địa điểm", f"{len(locations_data['locations']):,}")
    top_skill_label = (
        skills_data["top_skills"][0]["skill_name"] if skills_data["top_skills"] else "N/A"
    )
    c4.metric("Kỹ năng #1", top_skill_label)

    st.divider()

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader("1. Top kỹ năng được yêu cầu nhiều nhất")
        top_skills = skills_data["top_skills"]
        if top_skills:
            df_skills = pd.DataFrame(top_skills)
            chart_skills = (
                alt.Chart(df_skills)
                .mark_bar()
                .encode(
                    x=alt.X("job_count:Q", title="Số tin tuyển dụng"),
                    y=alt.Y("skill_name:N", sort="-x", title="Kỹ năng"),
                    color=alt.Color("skill_category:N", title="Nhóm"),
                    tooltip=["skill_name", "skill_category", "job_count", "share_pct"],
                )
                .properties(height=420)
            )
            st.altair_chart(chart_skills, use_container_width=True)
        else:
            st.warning("Không có dữ liệu kỹ năng cho bộ lọc hiện tại.")

    with col_right:
        st.subheader("2. Xu hướng kỹ năng theo tuần (theo ngày đăng)")
        trends = skills_data["weekly_trends"]
        if trends:
            df_trends = pd.DataFrame(trends)
            chart_trends = (
                alt.Chart(df_trends)
                .mark_line(point=True)
                .encode(
                    x=alt.X("week_start_date:T", title="Tuần (week_start_date)"),
                    y=alt.Y("job_count:Q", title="Số tin tuyển dụng"),
                    color=alt.Color("skill_name:N", title="Kỹ năng"),
                    tooltip=["week_start_date", "skill_name", "job_count"],
                )
                .properties(height=420)
            )
            st.altair_chart(chart_trends, use_container_width=True)
        else:
            st.warning("Chưa có dữ liệu xu hướng tuần cho bộ lọc hiện tại.")

    st.divider()

    st.subheader("3. Phân bố mức lương (quy đổi VND/tháng)")
    disclosed_count = salary_data["disclosed_count"]
    total_jobs = salary_data["total_jobs"]
    fx_date = salary_data.get("fx_rate_date") or "N/A"
    st.markdown(
        f"**Cỡ mẫu công bố lương:** `{disclosed_count} / {total_jobs} tin` "
        f"({salary_data['disclosed_pct']:.1f}%) — *Các tin 'Thỏa thuận' / không công bố là NULL "
        f"(không tính bằng 0). Tỷ giá áp dụng ngày: `{fx_date}`.*"
    )

    if disclosed_count > 0:
        ov = salary_data["overall_summary"]
        s1, s2, s3 = st.columns(3)
        s1.metric("Lương tối thiểu", format_vnd_millions(ov["min_vnd_monthly"]))
        s2.metric("Trung vị (Median)", format_vnd_millions(ov["median_vnd_monthly"]))
        s3.metric("Lương tối đa", format_vnd_millions(ov["max_vnd_monthly"]))

        df_sal = pd.DataFrame(salary_data["disclosed_jobs"])
        df_sal["mid_million_vnd"] = df_sal["salary_mid_vnd_monthly"] / 1_000_000.0
        chart_sal = (
            alt.Chart(df_sal)
            .mark_bar()
            .encode(
                x=alt.X("mid_million_vnd:Q", title="Mức lương trung điểm (triệu VND/tháng)"),
                y=alt.Y("title:N", sort="-x", title="Vị trí công bố lương"),
                color=alt.Color("role_category:N", title="Nhóm vị trí"),
                tooltip=[
                    "title",
                    "company",
                    "source",
                    "salary_raw",
                    "salary_min_vnd_monthly",
                    "salary_max_vnd_monthly",
                ],
            )
            .properties(
                title=(
                    f"Phân bố lương (dựa trên {disclosed_count}/{total_jobs} "
                    "tin có công bố lương)"
                ),
                height=max(200, min(420, 45 * len(df_sal))),
            )
        )
        st.altair_chart(chart_sal, use_container_width=True)
    else:
        st.warning(
            f"Hiện có **0 / {total_jobs} tin** công bố lương trong bộ lọc này "
            "(các doanh nghiệp FDI trên SmartRecruiters thường ẩn mức lương trên ATS công khai)."
        )

    st.divider()

    st.subheader("4. Phân bố theo địa điểm")
    locs = locations_data["locations"]
    if locs:
        df_locs = pd.DataFrame(locs)
        col_loc_chart, col_loc_tbl = st.columns([3, 2])
        with col_loc_chart:
            chart_locs = (
                alt.Chart(df_locs)
                .mark_bar()
                .encode(
                    x=alt.X("job_count:Q", title="Số tin tuyển dụng"),
                    y=alt.Y("city:N", sort="-x", title="Thành phố / Khu vực"),
                    color=alt.Color("is_remote:N", title="Remote"),
                    tooltip=["city", "region", "country", "is_remote", "job_count", "share_pct"],
                )
                .properties(height=340)
            )
            st.altair_chart(chart_locs, use_container_width=True)
        with col_loc_tbl:
            st.dataframe(df_locs, use_container_width=True, hide_index=True)

    st.divider()

    st.subheader("5. Tra cứu danh sách tin tuyển dụng")
    q_search = st.text_input(
        "Tìm theo chức danh hoặc công ty", placeholder="Ví dụ: Python, Grab..."
    )
    skill_options = ["Tất cả"] + [s["skill_name"] for s in skills_data["top_skills"]]
    selected_skill = st.selectbox("Lọc theo kỹ năng", skill_options)
    jobs_resp = fetch_api(
        "/jobs",
        {
            "country": country_param,
            "is_remote": is_remote_param,
            "role_category": role_param,
            "skill": None if selected_skill == "Tất cả" else selected_skill,
            "q": q_search or None,
            "page": 1,
            "page_size": 25,
        },
    )
    st.caption(f"Hiển thị {len(jobs_resp['items'])} / {jobs_resp['total']} tin phù hợp")
    if jobs_resp["items"]:
        df_jobs = pd.DataFrame(
            [
                {
                    "Chức danh": j["title"],
                    "Công ty": j["company"],
                    "Địa điểm": j["city"],
                    "Remote": j["is_remote"],
                    "Cấp bậc": j["seniority_level"],
                    "Lương gốc": j["salary_raw"] or "Thỏa thuận / Không công bố",
                    "Kỹ năng": ", ".join(j["skills"][:6]),
                    "Nguồn": j["source"],
                    "Link gốc": j["url"],
                }
                for j in jobs_resp["items"]
            ]
        )
        st.dataframe(
            df_jobs,
            use_container_width=True,
            hide_index=True,
            column_config={"Link gốc": st.column_config.LinkColumn("Link gốc")},
        )


def _render_rag_tab() -> None:
    st.subheader("🤖 Phân tích kỹ năng còn thiếu từ CV (RAG: Qdrant + Gemini)")
    st.caption(
        "Tải lên file CV (PDF, DOCX, TXT, MD) hoặc dán trực tiếp kỹ năng — hệ thống tự lọc "
        "kỹ năng chuẩn hóa, truy hồi các tin tuyển dụng thật từ Qdrant và dùng Gemini đề xuất "
        "kỹ năng cần bổ sung kèm trích dẫn."
    )
    st.caption(
        "🔒 Bảo mật: File CV chỉ xử lý tạm trong bộ nhớ, tự động ẩn email/SĐT cá nhân "
        "trước khi gửi AI và KHÔNG lưu vào cơ sở dữ liệu."
    )

    try:
        rag_st = fetch_api("/rag/status")
    except Exception as exc:
        st.warning(f"Không kiểm tra được trạng thái RAG: {exc}")
        rag_st = None

    if rag_st:
        if rag_st.get("enabled"):
            st.success(
                f"RAG sẵn sàng — **{rag_st['indexed_vectors']}** vector tin tuyển dụng trong "
                f"Qdrant (`{rag_st['collection_name']}`), model `{rag_st['generation_model']}`."
            )
        else:
            st.warning(
                "RAG chưa sẵn sàng trên server này. "
                f"Gemini configured: `{rag_st.get('gemini_configured')}` | "
                f"Qdrant reachable: `{rag_st.get('qdrant_reachable')}` | "
                f"Indexed vectors: `{rag_st.get('indexed_vectors')}`. "
                f"{rag_st.get('detail') or ''}"
            )

    input_mode = st.radio(
        "Chọn cách nhập CV",
        ["📄 Tải lên file CV (PDF, DOCX, TXT, MD)", "✍️ Dán text / kỹ năng trực tiếp"],
        horizontal=True,
    )

    effective_cv_text = ""
    suggested_role: str | None = None

    if input_mode.startswith("📄"):
        uploaded = st.file_uploader(
            "Tải lên file CV của bạn (tối đa 5 MB)",
            type=["pdf", "docx", "txt", "md"],
            help="Hỗ trợ PDF có text, Word (.docx, kể cả kỹ năng nằm trong bảng), .txt, .md.",
        )
        if uploaded is not None:
            file_bytes = uploaded.getvalue()
            file_sig = hashlib.sha256(file_bytes).hexdigest()
            cached = st.session_state.get("parsed_cv_cache")
            if not cached or cached.get("sig") != file_sig:
                with st.spinner(f"Đang đọc file `{uploaded.name}`, ẩn PII và lọc kỹ năng..."):
                    try:
                        parsed_cv = post_cv_file(
                            filename=uploaded.name,
                            content=file_bytes,
                            content_type=uploaded.type or "application/octet-stream",
                        )
                    except httpx.HTTPStatusError as exc:
                        detail = exc.response.text
                        with contextlib.suppress(Exception):
                            detail = exc.response.json().get("detail", detail)
                        st.error(f"Không đọc được file CV: {detail}")
                        return
                    except Exception as exc:
                        st.error(f"Lỗi kết nối API khi đọc CV: {exc}")
                        return
                st.session_state["parsed_cv_cache"] = {"sig": file_sig, "data": parsed_cv}
            else:
                parsed_cv = cached["data"]

            detected = parsed_cv.get("detected_skills") or []
            suggested_role = parsed_cv.get("inferred_role_category")
            page_info = (
                f" · {parsed_cv['page_count']} trang" if parsed_cv.get("page_count") else ""
            )
            st.info(
                f"Đã đọc **{parsed_cv['filename']}** (`{parsed_cv['file_type'].upper()}`"
                f"{page_info} · {parsed_cv['char_count']:,} ký tự) — "
                f"lọc được **{len(detected)} kỹ năng**."
                + (
                    f" Gợi ý nhóm vị trí: **`{suggested_role}`**."
                    if suggested_role
                    else ""
                )
            )
            if detected:
                st.markdown(
                    "**Kỹ năng lọc tự động từ CV:** "
                    + ", ".join(f"`{s}`" for s in detected)
                )
            else:
                st.warning(
                    "Chưa lọc được kỹ năng chuẩn nào từ file CV này. "
                    "Bạn có thể bổ sung thêm kỹ năng ở ô bên dưới trước khi phân tích."
                )

            extra_skills = st.text_input(
                "Bổ sung thêm kỹ năng hoặc mục tiêu nghề nghiệp (tùy chọn)",
                placeholder="Ví dụ: muốn chuyển sang Data Engineer, có thêm dbt, AWS...",
            )
            with st.expander("Xem trước nội dung CV (đã tự động ẩn email & SĐT cá nhân)"):
                st.text(parsed_cv.get("redacted_text", "")[:3000])

            effective_cv_text = parsed_cv.get("redacted_text", "")
            if extra_skills.strip():
                effective_cv_text = f"{effective_cv_text}\n\nAdditional skills: {extra_skills}"
    else:
        default_cv = (
            "Data Engineer có kinh nghiệm Python, SQL, PostgreSQL, FastAPI, Apache Airflow, "
            "Docker, Git và RAG. Muốn ứng tuyển vị trí Data Engineer / Backend Data tại Việt Nam."
        )
        effective_cv_text = st.text_area(
            "Dán kỹ năng / tóm tắt CV của bạn",
            value=default_cv,
            height=140,
        )

    default_role_idx = (
        ROLE_OPTIONS.index(suggested_role) if suggested_role in ROLE_OPTIONS else 0
    )
    col_r1, col_r2, col_r3 = st.columns(3)
    with col_r1:
        rag_role = st.selectbox(
            "Nhóm vị trí mục tiêu (tùy chọn)",
            ROLE_OPTIONS,
            index=default_role_idx,
            key=f"rag_role_{suggested_role or 'manual'}",
        )
    with col_r2:
        rag_remote = st.selectbox(
            "Hình thức (tùy chọn)", ["Tất cả", "On-site", "Remote"], key="rag_remote"
        )
    with col_r3:
        top_k = st.slider(
            "Số tin tuyển dụng tham chiếu (Top-K)", min_value=3, max_value=15, value=8
        )

    if st.button("Phân tích kỹ năng còn thiếu", type="primary"):
        if len(effective_cv_text.strip()) < 5:
            st.error("Vui lòng tải lên file CV hoặc nhập ít nhất 5 ký tự mô tả kỹ năng.")
            return
        with st.spinner("Đang truy hồi tin tuyển dụng từ Qdrant và phân tích bằng Gemini..."):
            try:
                result = post_api(
                    "/rag/skill-gap",
                    {
                        "cv_text": effective_cv_text.strip(),
                        "target_role": None if rag_role == "Tất cả" else rag_role,
                        "is_remote": None if rag_remote == "Tất cả" else (rag_remote == "Remote"),
                        "top_k": top_k,
                    },
                )
            except httpx.HTTPStatusError as exc:
                st.error(f"Lỗi API RAG ({exc.response.status_code}): {exc.response.text}")
                return
            except Exception as exc:
                st.error(f"Lỗi kết nối API RAG: {exc}")
                return

        # Average skill match score across retrieved jobs
        job_match_pcts = [
            (len(c["matched_skills"]) / len(c["job_skills"]) * 100.0)
            for c in result["citations"]
            if c.get("job_skills")
        ]
        avg_match_pct = sum(job_match_pcts) / len(job_match_pcts) if job_match_pcts else 0.0

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Kỹ năng từ CV", len(result["cv_skills"]))
        m2.metric("Kỹ năng khớp thị trường", len(result["matched_skills"]))
        m3.metric("Kỹ năng còn thiếu", len(result["missing_skills"]))
        m4.metric("Độ khớp TB (Top-K)", f"{avg_match_pct:.1f}%")

        cv_skills_md = ", ".join(f"`{s}`" for s in result["cv_skills"]) or "*(trống)*"
        st.markdown(f"**Kỹ năng trong CV:** {cv_skills_md}")

        st.markdown("### Đề xuất & lộ trình từ Gemini (có trích dẫn tin tuyển dụng)")
        st.markdown(result["advice_markdown"])

        if result["missing_skills"]:
            st.markdown("### Top kỹ năng còn thiếu theo nhu cầu thực tế")
            top_missing = result["missing_skills"][:12]
            df_gap = pd.DataFrame(
                [
                    {
                        "Kỹ năng còn thiếu": m["skill_name"],
                        "Số tin yêu cầu": m["demand_count"],
                        "Hiển thị": f"{m['demand_count']} / {result['retrieved_count']}",
                        "Tỷ lệ (%)": m["demand_share_pct"],
                        "Trích dẫn": ", ".join(f"[{i}]" for i in m["supporting_job_indices"]),
                    }
                    for m in top_missing
                ]
            )
            col_gap_chart, col_gap_tbl = st.columns([3, 2])
            with col_gap_chart:
                chart_gap = (
                    alt.Chart(df_gap)
                    .mark_bar(color="#e45756")
                    .encode(
                        x=alt.X(
                            "Tỷ lệ (%):Q",
                            title="Tỷ lệ tin yêu cầu (%)",
                            scale=alt.Scale(domain=[0, 100]),
                        ),
                        y=alt.Y("Kỹ năng còn thiếu:N", sort="-x", title="Kỹ năng"),
                        tooltip=["Kỹ năng còn thiếu", "Hiển thị", "Tỷ lệ (%)", "Trích dẫn"],
                    )
                    .properties(height=max(240, 32 * len(df_gap)))
                )
                st.altair_chart(chart_gap, use_container_width=True)
            with col_gap_tbl:
                st.dataframe(
                    df_gap[["Kỹ năng còn thiếu", "Hiển thị", "Tỷ lệ (%)", "Trích dẫn"]],
                    use_container_width=True,
                    hide_index=True,
                )

        st.markdown("### Căn cứ trích dẫn từ tin tuyển dụng thật")
        for c in result["citations"]:
            matched_str = ", ".join(c["matched_skills"]) or "—"
            missing_str = ", ".join(c["missing_skills"]) or "—"
            st.markdown(
                f"**[{c['index']}] [{c['title']}]({c['url']})** — {c['company']} "
                f"({c['city']}, `score={c['similarity_score']:.3f}`)  \n"
                f"- Đã có: `{matched_str}` | Còn thiếu: `{missing_str}`"
            )


def main() -> None:
    st.title("📊 VN IT Job Market Data Platform")
    st.caption(
        "Dữ liệu thu thập hằng ngày từ Official Public Job APIs (SmartRecruiters, Jobicy), "
        "chuẩn hóa qua dbt Star Schema, hỗ trợ phân tích CV bằng RAG (Qdrant + Gemini)."
    )

    try:
        health = fetch_api("/health")
    except Exception as exc:
        st.error(f"Không thể kết nối FastAPI ({API_BASE_URL}): {exc}")
        return

    st.info(
        f"**Cập nhật cuối:** {format_vn_timestamp(health.get('last_updated_at'))}  |  "
        f"**Trạng thái kho dữ liệu:** `{health.get('status')}`  |  "
        f"**Tổng tin hợp lệ (không trùng chéo nguồn):** {health.get('total_jobs', 0):,}"
    )

    st.sidebar.header("Bộ lọc thị trường")
    country_opt = st.sidebar.selectbox("Quốc gia / Phạm vi", ["Tất cả", "Vietnam", "Global/APAC"])
    remote_opt = st.sidebar.selectbox("Hình thức làm việc", ["Tất cả", "On-site", "Remote"])
    role_opt = st.sidebar.selectbox("Nhóm vị trí", ROLE_OPTIONS)

    country_param = None if country_opt == "Tất cả" else country_opt
    is_remote_param = None if remote_opt == "Tất cả" else (remote_opt == "Remote")
    role_param = None if role_opt == "Tất cả" else role_opt

    tab_market, tab_rag = st.tabs(
        ["📊 Phân tích thị trường", "🤖 Phân tích kỹ năng CV (RAG + Gemini)"]
    )
    with tab_market:
        _render_market_tab(country_param, is_remote_param, role_param)
    with tab_rag:
        _render_rag_tab()


if __name__ == "__main__":
    main()
