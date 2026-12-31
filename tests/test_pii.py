from src.ingestion.pii import scrub_pii, scrub_text_pii


def test_scrub_pii_removes_recruiter_keys_and_redacts_contacts() -> None:
    sample = {
        "id": "744000169494829",
        "name": "Senior Python Engineer",
        "creator": {"name": "Synthetic Recruiter"},
        "contact_email": "recruiter@example.com",
        "nested": {
            "phoneNumber": "0909123456",
            "description": (
                "Email jane.doe@company.vn or call 0901 234 567 / +84 912-345-678. "
                "Python 3.12 and PostgreSQL 16 experience."
            ),
        },
    }

    cleaned = scrub_pii(sample)

    assert "creator" not in cleaned
    assert "contact_email" not in cleaned
    assert "phoneNumber" not in cleaned["nested"]
    assert cleaned["id"] == "744000169494829"
    desc = cleaned["nested"]["description"]
    assert "jane.doe@company.vn" not in desc
    assert "0901 234 567" not in desc
    assert "+84 912-345-678" not in desc
    assert "[REDACTED_EMAIL]" in desc
    assert "[REDACTED_PHONE]" in desc
    assert "Python 3.12" in desc
    assert "PostgreSQL 16" in desc


def test_scrub_text_pii_preserves_job_ids_and_salary_numbers() -> None:
    text = "Job ID 744000169494829 - Salary $2,000 - $3,500 or 50,000,000 VND"
    assert scrub_text_pii(text) == text


def test_scrub_text_pii_redacts_vn_landline() -> None:
    cleaned = scrub_text_pii("Office: 028.3822.1234 or 090 123 4567")
    assert "028.3822.1234" not in cleaned
    assert "090 123 4567" not in cleaned
    assert cleaned.count("[REDACTED_PHONE]") == 2
