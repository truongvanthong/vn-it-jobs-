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

# Matches Vietnamese mobile/landline formats (e.g. 0901 234 567, +84 912-345-678, 028.3822.1234)
# while avoiding job IDs, dates, and salary ranges.
VN_PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:\+?84[\s.\-]?|0)(?:3|5|7|8|9|2\d)\d(?:[\s.\-]?\d{3,4}){2}(?!\w)"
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
