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


def format_vn_timestamp(iso_str: str | None) -> str:
    if not iso_str:
        return "Chưa có dữ liệu"
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    return dt.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M:%S (GMT+7)")


def format_vnd_millions(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val / 1_000_000:,.1f} triệu VND"


def main() -> None:
    st.title("📊 VN IT Job Market Data Platform")
    st.caption(
        "Dữ liệu thu thập hằng ngày từ Official Public Job APIs (SmartRecruiters, Jobicy), "
        "chuẩn hóa qua dbt Star Schema."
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

    # Sidebar filters
    st.sidebar.header("Bộ lọc thị trường")
    country_opt = st.sidebar.selectbox("Quốc gia / Phạm vi", ["Tất cả", "Vietnam", "Global/APAC"])
    remote_opt = st.sidebar.selectbox("Hình thức làm việc", ["Tất cả", "On-site", "Remote"])
    role_opt = st.sidebar.selectbox(
        "Nhóm vị trí",
        [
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
        ],
    )

    country_param = None if country_opt == "Tất cả" else country_opt
    is_remote_param = None if remote_opt == "Tất cả" else (remote_opt == "Remote")
    role_param = None if role_opt == "Tất cả" else role_opt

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

    # KPI Row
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

    # Section 1: Top skills & Weekly trends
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

    # Section 2: Salary distribution (MUST always show disclosed salary count!)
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

    # Section 3: Location distribution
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

    # Section 4: Interactive Job Explorer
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


if __name__ == "__main__":
    main()
