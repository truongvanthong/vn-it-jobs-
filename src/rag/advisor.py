from collections import defaultdict

from src.parsing.skills import SkillExtractor
from src.rag.gemini_client import LLMClientProtocol
from src.rag.qdrant_store import VectorStoreProtocol
from src.rag.schemas import (
    JobCitation,
    MissingSkillItem,
    SkillGapRequest,
    SkillGapResponse,
)


def _build_synthesis_prompt(
    cv_skills: list[str],
    missing_skills: list[MissingSkillItem],
    citations: list[JobCitation],
    target_role: str | None,
) -> str:
    role_hint = target_role or "các vị trí IT phù hợp nhất với CV"
    cv_list = ", ".join(cv_skills) if cv_skills else "(chưa phát hiện kỹ năng chuẩn nào)"
    missing_lines = "\n".join(
        f"- {m.skill_name}: xuất hiện ở {m.demand_count}/{len(citations)} tin "
        f"(căn cứ {', '.join(f'[{i}]' for i in m.supporting_job_indices)})"
        for m in missing_skills[:10]
    ) or "- Không thiếu kỹ năng nổi bật nào so với các tin truy hồi được."

    job_blocks = []
    for c in citations:
        job_blocks.append(
            f"[{c.index}] {c.title} — {c.company} ({c.city}, "
            f"{'Remote' if c.is_remote else 'On-site'}, {c.role_category}/{c.seniority_level})\n"
            f"    Kỹ năng yêu cầu: {', '.join(c.job_skills) or 'N/A'}\n"
            f"    URL: {c.url}"
        )

    return (
        f"Mục tiêu ứng tuyển: {role_hint}\n"
        f"Kỹ năng trích xuất từ CV ứng viên: {cv_list}\n\n"
        f"Thống kê kỹ năng còn thiếu (tính từ {len(citations)} tin tuyển dụng liên quan nhất):\n"
        f"{missing_lines}\n\n"
        f"Danh sách tin tuyển dụng làm căn cứ:\n" + "\n".join(job_blocks) + "\n\n"
        "Hãy trả lời ngắn gọn theo 3 mục bằng tiếng Việt:\n"
        "1. **Điểm mạnh hiện có** (dựa trên kỹ năng khớp và trích dẫn [1]..[N]).\n"
        "2. **Top kỹ năng còn thiếu ưu tiên bổ sung** (mỗi kỹ năng BẮT BUỘC kèm [số] trích dẫn).\n"
        "3. **Gợi ý bước hành động cụ thể trong 2–4 tuần tới**."
    )


class SkillGapAdvisor:
    """Grounded RAG pipeline: YAML CV skills + Qdrant retrieval + gap math + Gemini."""

    def __init__(
        self,
        skill_extractor: SkillExtractor,
        llm_client: LLMClientProtocol,
        vector_store: VectorStoreProtocol,
    ) -> None:
        self._skill_extractor = skill_extractor
        self._llm = llm_client
        self._store = vector_store

    def analyze(self, request: SkillGapRequest) -> SkillGapResponse:
        cv_skills = self._skill_extractor.extract(request.cv_text)
        cv_skill_set = set(cv_skills)

        query_text = request.cv_text.strip()
        if request.target_role:
            query_text = f"Target role: {request.target_role}\n{query_text}"

        query_vector = self._llm.embed_query(query_text)
        hits = self._store.search(
            query_vector=query_vector,
            limit=request.top_k,
            role_category=request.target_role,
            city=request.city,
            is_remote=request.is_remote,
        )

        # If strict filters yielded 0 hits, fall back to unfiltered semantic search
        if not hits and (request.target_role or request.city or request.is_remote is not None):
            hits = self._store.search(query_vector=query_vector, limit=request.top_k)

        citations: list[JobCitation] = []
        matched_set: set[str] = set()
        missing_to_indices: dict[str, list[int]] = defaultdict(list)

        for idx, (score, payload) in enumerate(hits, start=1):
            job_skills = sorted({str(s) for s in (payload.get("skills") or [])})
            matched = [s for s in job_skills if s in cv_skill_set]
            missing = [s for s in job_skills if s not in cv_skill_set]

            matched_set.update(matched)
            for ms in missing:
                missing_to_indices[ms].append(idx)

            citations.append(
                JobCitation(
                    index=idx,
                    job_key=str(payload.get("job_key", "")),
                    source=str(payload.get("source", "")),
                    title=str(payload.get("title", "")),
                    company=str(payload.get("company", "")),
                    city=str(payload.get("city", "")),
                    country=str(payload.get("country", "")),
                    is_remote=bool(payload.get("is_remote", False)),
                    role_category=str(payload.get("role_category", "")),
                    seniority_level=str(payload.get("seniority_level", "")),
                    similarity_score=round(float(score), 4),
                    job_skills=job_skills,
                    matched_skills=matched,
                    missing_skills=missing,
                    url=str(payload.get("url", "")),
                )
            )

        total_hits = len(citations)
        missing_skills = [
            MissingSkillItem(
                skill_name=skill,
                demand_count=len(indices),
                demand_share_pct=round((len(indices) / total_hits) * 100.0, 1)
                if total_hits > 0
                else 0.0,
                supporting_job_indices=indices,
            )
            for skill, indices in sorted(
                missing_to_indices.items(),
                key=lambda item: (-len(item[1]), item[0]),
            )
        ]

        if not citations:
            advice = (
                "Kho vector Qdrant hiện chưa có tin tuyển dụng nào được index. "
                "Vui lòng chạy `python -m src.cli index-rag` trước khi phân tích."
            )
        else:
            prompt = _build_synthesis_prompt(
                cv_skills=cv_skills,
                missing_skills=missing_skills,
                citations=citations,
                target_role=request.target_role,
            )
            advice = self._llm.generate_skill_gap_advice(prompt)

        return SkillGapResponse(
            cv_skills=cv_skills,
            matched_skills=sorted(matched_set),
            missing_skills=missing_skills,
            retrieved_count=total_hits,
            model_used=self._llm.generation_model,
            advice_markdown=advice,
            citations=citations,
        )
