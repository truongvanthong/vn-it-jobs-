import re
from typing import Any

# Sensitive recruiter / personal contact keys stripped recursively from raw JSON payloads.
SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "creator",
        "recruiter",
        "hiringmanager",
        "contactemail",
        "contactphone",
        "email",
        "phone",
        "phonenumber",
        "mobile",
    }
)

EMAIL_PATTERN = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")

# Matches Vietnamese mobile (0[35789]...) and landline (02x...) numbers in
# 0xxx / +84 / 84 forms while avoiding job IDs and salary numbers.
VN_PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:\+?84[\s.\-]?|0)(?:[35789]|2\d)(?:[\s.\-]?\d){8}(?!\w)"
)


def scrub_text_pii(text: str) -> str:
    """Redact personal emails and Vietnamese phone numbers from free text."""
    cleaned = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
    cleaned = VN_PHONE_PATTERN.sub("[REDACTED_PHONE]", cleaned)
    return cleaned


def scrub_pii(value: Any) -> Any:
    """Recursively strip personal recruiter keys and redact PII strings."""
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            normalized_key = key.lower().replace("_", "").replace("-", "")
            if normalized_key in SENSITIVE_KEYS:
                continue
            result[key] = scrub_pii(item)
        return result
    if isinstance(value, list):
        return [scrub_pii(item) for item in value]
    if isinstance(value, str):
        return scrub_text_pii(value)
    return value
