import io

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from src.api.main import app, get_rag_advisor
from src.config import load_yaml_config
from src.parsing.cv_reader import MAX_CV_FILE_BYTES, infer_role_category, parse_cv_upload
from src.parsing.skills import SkillExtractor
from src.rag.advisor import SkillGapAdvisor
from src.rag.indexer import index_jobs_to_qdrant
from tests.test_rag import FakeLLMClient, InMemoryVectorStore, _sample_jobs


def _make_sample_docx_bytes() -> bytes:
    """Create a synthetic in-memory .docx CV with skills in paragraphs and a Word table + PII."""
    doc = Document()
    doc.add_heading("Nguyen Van Sample - Data Engineer", level=1)
    doc.add_paragraph("Email: sample.candidate@example.vn | Phone: 0901 234 567")
    doc.add_paragraph("Experience building ETL pipelines using Python, SQL, and Apache Airflow.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Databases"
    table.cell(0, 1).text = "PostgreSQL, Redis"
    table.cell(1, 0).text = "Tools"
    table.cell(1, 1).text = "Docker, FastAPI, Git"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_minimal_pdf_bytes(text: str) -> bytes:
    """Build a valid single-page PDF containing plain ASCII text (no extra libs required)."""
    safe_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 50 750 Td ({safe_text}) Tj ET".encode("latin-1")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"\nendstream endobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    pdf.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(pdf)


@pytest.fixture(scope="module")
def extractor() -> SkillExtractor:
    return SkillExtractor(load_yaml_config("skills.yaml"))


def test_parse_docx_extracts_table_skills_and_scrubs_pii(extractor: SkillExtractor) -> None:
    parsed = parse_cv_upload("candidate_cv.docx", _make_sample_docx_bytes(), extractor)

    assert parsed.file_type == "docx"
    assert "sample.candidate@example.vn" not in parsed.redacted_text
    assert "0901 234 567" not in parsed.redacted_text
    assert "[REDACTED_EMAIL]" in parsed.redacted_text
    assert "[REDACTED_PHONE]" in parsed.redacted_text

    for expected in ("Python", "SQL", "Apache Airflow", "PostgreSQL", "Docker", "FastAPI"):
        assert expected in parsed.detected_skills
    assert parsed.inferred_role_category == "data"


def test_parse_pdf_extracts_skills_and_scrubs_pii(extractor: SkillExtractor) -> None:
    pdf_bytes = _make_minimal_pdf_bytes(
        "CV: Python SQL Postgres Docker Airflow Contact test@demo.vn 0912345678"
    )
    parsed = parse_cv_upload("my_cv.pdf", pdf_bytes, extractor)

    assert parsed.file_type == "pdf"
    assert parsed.page_count == 1
    assert "test@demo.vn" not in parsed.redacted_text
    assert "0912345678" not in parsed.redacted_text
    assert "Python" in parsed.detected_skills
    assert "PostgreSQL" in parsed.detected_skills
    assert "Apache Airflow" in parsed.detected_skills


def test_parse_cv_rejects_invalid_extensions_empty_pdf_and_oversized(
    extractor: SkillExtractor,
) -> None:
    with pytest.raises(ValueError, match=r"\.doc"):
        parse_cv_upload("legacy.doc", b"abc", extractor)

    with pytest.raises(ValueError, match="không được hỗ trợ"):
        parse_cv_upload("malware.exe", b"abc", extractor)

    with pytest.raises(ValueError, match="5 MB"):
        parse_cv_upload("huge.txt", b"a" * (MAX_CV_FILE_BYTES + 1), extractor)

    # Blank PDF (simulating scanned image-only PDF without selectable text)
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    blank_buf = io.BytesIO()
    writer.write(blank_buf)
    with pytest.raises(ValueError, match="scan"):
        parse_cv_upload("scanned.pdf", blank_buf.getvalue(), extractor)


def test_infer_role_category_heuristics() -> None:
    assert infer_role_category(["React", "TypeScript", "Next.js"]) == "frontend"
    assert infer_role_category(["Kubernetes", "Terraform", "CI/CD"]) == "devops_cloud"
    assert infer_role_category(["PyTorch", "Machine Learning", "LLM"]) == "ai_ml"
    assert infer_role_category([]) is None


def test_api_parse_cv_and_skill_gap_file_endpoints_offline(extractor: SkillExtractor) -> None:
    llm = FakeLLMClient()
    store = InMemoryVectorStore()
    index_jobs_to_qdrant(_sample_jobs(), llm, store)
    advisor = SkillGapAdvisor(skill_extractor=extractor, llm_client=llm, vector_store=store)

    app.dependency_overrides[get_rag_advisor] = lambda: advisor
    try:
        client = TestClient(app)

        # 1. Parse-only endpoint
        resp_parse = client.post(
            "/rag/parse-cv",
            files={
                "file": (
                    "cv.docx",
                    _make_sample_docx_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert resp_parse.status_code == 200
        body = resp_parse.json()
        assert body["file_type"] == "docx"
        assert "PostgreSQL" in body["detected_skills"]
        assert body["inferred_role_category"] == "data"
        assert "sample.candidate@example.vn" not in body["redacted_text"]

        # 2. One-shot skill-gap-file endpoint
        resp_gap = client.post(
            "/rag/skill-gap-file",
            files={"file": ("cv.docx", _make_sample_docx_bytes(), "application/octet-stream")},
            data={"top_k": "5"},
        )
        assert resp_gap.status_code == 200
        gap_body = resp_gap.json()
        assert "Python" in gap_body["cv_skills"]
        assert any(m["skill_name"] == "dbt" for m in gap_body["missing_skills"])
        assert len(gap_body["citations"]) == 2
    finally:
        app.dependency_overrides.pop(get_rag_advisor, None)
