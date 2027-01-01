import io
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from src.ingestion.pii import scrub_text_pii
from src.parsing.skills import SkillExtractor

MAX_CV_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_CV_TEXT_CHARS = 12_000
ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".docx", ".txt", ".md"})

# Lightweight skill-to-role heuristic to suggest a default target_role filter for uploaded CVs.
ROLE_SKILL_HINTS: dict[str, frozenset[str]] = {
    "data": frozenset(
        {
            "Apache Airflow",
            "Apache Spark",
            "Apache Kafka",
            "Apache Flink",
            "dbt",
            "Databricks",
            "Snowflake",
            "BigQuery",
            "ClickHouse",
            "Power BI",
            "Tableau",
            "ETL",
        }
    ),
    "ai_ml": frozenset({"Machine Learning", "PyTorch", "TensorFlow", "LLM"}),
    "devops_cloud": frozenset({"Kubernetes", "Terraform", "CI/CD", "Prometheus", "Linux"}),
    "frontend": frozenset({"React", "Next.js", "Angular", "Vue.js", "TypeScript", "JavaScript"}),
    "mobile": frozenset({"Flutter", "React Native", "Android", "iOS", "Kotlin", "Swift"}),
    "embedded": frozenset({"AUTOSAR", "C", "C++"}),
    "qa_testing": frozenset({"Selenium"}),
    "erp_sap": frozenset({"SAP"}),
    "backend": frozenset(
        {"FastAPI", "Django", "Flask", "Spring Boot", ".NET", "Node.js", "Go", "Java", "gRPC"}
    ),
}


@dataclass(frozen=True)
class ExtractedCV:
    filename: str
    file_type: str
    page_count: int | None
    char_count: int
    redacted_text: str
    detected_skills: list[str]
    inferred_role_category: str | None


def _extract_pdf_text(content: bytes) -> tuple[str, int]:
    try:
        reader = PdfReader(io.BytesIO(content))
    except Exception as exc:
        raise ValueError(f"Không đọc được file PDF (file lỗi hoặc bị mã hóa): {exc}") from exc

    if reader.is_encrypted:
        raise ValueError("File PDF đang đặt mật khẩu. Vui lòng gỡ mật khẩu trước khi tải lên.")

    pages_text: list[str] = []
    for page in reader.pages:
        page_text = (page.extract_text() or "").strip()
        if page_text:
            pages_text.append(page_text)

    combined = "\n\n".join(pages_text).strip()
    if not combined:
        raise ValueError(
            "Không trích xuất được chữ từ PDF (có thể đây là PDF dạng ảnh scan). "
            "Vui lòng dùng PDF có text, file .docx, hoặc dán kỹ năng trực tiếp."
        )
    return combined, len(reader.pages)


def _extract_docx_text(content: bytes) -> str:
    try:
        doc = Document(io.BytesIO(content))
    except Exception as exc:
        raise ValueError(f"Không đọc được file DOCX: {exc}") from exc

    chunks: list[str] = []
    for para in doc.paragraphs:
        txt = para.text.strip()
        if txt:
            chunks.append(txt)

    # Many CVs place skills and experience inside Word tables; extract them too.
    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                chunks.append(" | ".join(row_cells))

    combined = "\n".join(chunks).strip()
    if not combined:
        raise ValueError("File DOCX không có nội dung văn bản để phân tích.")
    return combined


def _extract_plain_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
        try:
            text = content.decode(encoding).strip()
            if text:
                return text
        except UnicodeDecodeError:
            continue
    raise ValueError("File văn bản trống hoặc không đọc được bảng mã.")


def infer_role_category(skills: list[str]) -> str | None:
    """Suggest the most likely role_category from extracted canonical skills."""
    if not skills:
        return None
    skill_set = set(skills)
    best_role: str | None = None
    best_score = 0
    for role, hint_skills in ROLE_SKILL_HINTS.items():
        score = len(skill_set & hint_skills)
        if score > best_score:
            best_score = score
            best_role = role
    return best_role if best_score > 0 else None


def parse_cv_upload(
    filename: str,
    content: bytes,
    skill_extractor: SkillExtractor,
) -> ExtractedCV:
    """Extract CV text in memory (PDF/DOCX/TXT/MD), scrub PII, and extract canonical skills."""
    safe_name = Path(filename or "cv.txt").name
    ext = Path(safe_name).suffix.lower()

    if ext == ".doc":
        raise ValueError(
            "Định dạng .doc cũ chưa được hỗ trợ. Vui lòng lưu lại thành .docx hoặc .pdf."
        )
    if ext not in ALLOWED_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValueError(f"Định dạng '{ext or 'unknown'}' không được hỗ trợ. Hỗ trợ: {allowed_str}")

    if not content:
        raise ValueError("File tải lên đang trống.")
    if len(content) > MAX_CV_FILE_BYTES:
        raise ValueError("File CV vượt quá giới hạn 5 MB.")

    page_count: int | None = None
    if ext == ".pdf":
        raw_text, page_count = _extract_pdf_text(content)
    elif ext == ".docx":
        raw_text = _extract_docx_text(content)
    else:
        raw_text = _extract_plain_text(content)

    # Privacy-by-design: redact personal emails & VN phone numbers immediately in memory.
    redacted = scrub_text_pii(raw_text)
    if len(redacted) > MAX_CV_TEXT_CHARS:
        redacted = redacted[:MAX_CV_TEXT_CHARS].rsplit(" ", 1)[0]

    detected_skills = skill_extractor.extract(redacted)
    inferred_role = infer_role_category(detected_skills)

    return ExtractedCV(
        filename=safe_name,
        file_type=ext.lstrip("."),
        page_count=page_count,
        char_count=len(redacted),
        redacted_text=redacted,
        detected_skills=detected_skills,
        inferred_role_category=inferred_role,
    )
