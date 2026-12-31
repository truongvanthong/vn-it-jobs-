import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

UNDISCLOSED_PATTERNS = re.compile(
    r"(?i)\b(?:th[oỏ]a\s*thu[aậ]n|negotiable|competitive|tbd|n/a|unspecified|open|undisclosed)\b"
)

# Captures numbers such as 35,3k / 52k / 3,000 / 20.5 / 50,000,000 / 35 triệu / 35tr
AMOUNT_TOKEN_PATTERN = re.compile(
    r"(?P<num>\d+(?:[.,]\d+)*)\s*(?P<unit>k|m|tri[eệ]u|tr|million)?\b",
    flags=re.IGNORECASE,
)

UP_TO_PATTERN = re.compile(r"(?i)\b(?:up\s*to|t[oớ]i|đ[eế]n|max(?:imum)?)\b")
FROM_PATTERN = re.compile(r"(?i)\b(?:from|t[uừ]|min(?:imum)?|at\s*least|starting)\b")


@dataclass(frozen=True)
class ParsedSalary:
    salary_raw: str | None
    salary_min_orig: Decimal | None
    salary_max_orig: Decimal | None
    salary_currency: str | None
    salary_period: str | None


def _to_positive_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    if dec <= 0:
        return None
    return dec.quantize(Decimal("0.01"))


def _parse_numeric_token(num_str: str, unit: str | None) -> Decimal | None:
    cleaned = num_str.strip()
    unit_lower = (unit or "").lower()

    # Handle shorthand decimal commas like "35,3k" -> 35.3 * 1000
    if "," in cleaned and "." not in cleaned:
        parts = cleaned.split(",")
        if (
            len(parts) == 2
            and len(parts[1]) in (1, 2)
            and unit_lower in ("k", "m", "tr", "triệu", "trieu", "million")
        ):
            cleaned = f"{parts[0]}.{parts[1]}"
        else:
            cleaned = cleaned.replace(",", "")
    elif "." in cleaned and "," not in cleaned:
        parts = cleaned.split(".")
        # Treat "50.000.000" or "20.000" as thousands separators
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and not unit_lower):
            cleaned = cleaned.replace(".", "")
    elif "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")

    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None

    if unit_lower == "k":
        value *= Decimal("1000")
    elif unit_lower in ("m", "million", "tr", "triệu", "trieu"):
        value *= Decimal("1000000")

    if value <= 0:
        return None
    return value.quantize(Decimal("0.01"))


def _detect_currency(text: str) -> str | None:
    lower = text.lower()
    if any(tok in lower for tok in ("vnd", "vnđ", "đồng", "triệu", "trieu")) or re.search(
        r"\d\s*tr\b", lower
    ):
        return "VND"
    if "sgd" in lower or "s$" in lower:
        return "SGD"
    if "aud" in lower or "a$" in lower:
        return "AUD"
    if "cad" in lower or "c$" in lower:
        return "CAD"
    if "eur" in lower or "€" in text:
        return "EUR"
    if "gbp" in lower or "£" in text:
        return "GBP"
    if "jpy" in lower or "¥" in text:
        return "JPY"
    if "usd" in lower or "$" in text:
        return "USD"
    return None


def _detect_period(text: str, currency: str | None, ref_amount: Decimal | None) -> str:
    lower = text.lower()
    if re.search(r"(?:/\s*(?:hr|hour)|per\s+hour|\bhourly\b|/h\b)", lower):
        return "hourly"
    if re.search(
        r"(?:/\s*(?:yr|year)|per\s+(?:year|annum)|\byearly\b|\bannual(?:ly)?\b|\bp\.?a\.?\b)",
        lower,
    ):
        return "yearly"
    if re.search(r"(?:/\s*(?:mo|month)|per\s+month|\bmonthly\b|/tháng|\btháng\b)", lower):
        return "monthly"

    if ref_amount is not None:
        if currency == "VND":
            return "monthly" if ref_amount >= Decimal("1000000") else "unknown"
        if currency in ("USD", "EUR", "GBP", "SGD", "AUD", "CAD"):
            if ref_amount >= Decimal("15000"):
                return "yearly"
            if ref_amount >= Decimal("300"):
                return "monthly"
            if ref_amount <= Decimal("250"):
                return "hourly"
    return "unknown"


def parse_salary_string(salary_raw: str | None) -> ParsedSalary:
    """Parse free-text salary string into structured fields. Undisclosed/'Thỏa thuận' -> NULL."""
    if salary_raw is None:
        return ParsedSalary(None, None, None, None, None)

    raw_clean = salary_raw.strip()
    if not raw_clean:
        return ParsedSalary(None, None, None, None, None)

    if UNDISCLOSED_PATTERNS.search(raw_clean):
        return ParsedSalary(raw_clean, None, None, None, None)

    currency = _detect_currency(raw_clean)

    # Extract all positive numeric amounts; propagate trailing unit (e.g. "20 - 35 triệu VND")
    matches = list(AMOUNT_TOKEN_PATTERN.finditer(raw_clean))
    parsed_amounts: list[Decimal] = []
    trailing_unit: str | None = None
    for m in reversed(matches):
        if m.group("unit"):
            trailing_unit = m.group("unit")
            break

    for idx, m in enumerate(matches):
        unit = m.group("unit")
        if unit is None and trailing_unit and len(matches) == 2 and idx == 0:
            # Propagate unit in ranges like "20 - 35 triệu" or "$30 - 50k"
            try:
                raw_num = Decimal(m.group("num").replace(",", ""))
            except InvalidOperation:
                raw_num = Decimal("999999")
            if raw_num < Decimal("1000"):
                unit = trailing_unit
        val = _parse_numeric_token(m.group("num"), unit)
        if val is not None:
            parsed_amounts.append(val)

    if not parsed_amounts:
        return ParsedSalary(raw_clean, None, None, None, None)

    if len(parsed_amounts) >= 2:
        low, high = sorted(parsed_amounts[:2])
        period = _detect_period(raw_clean, currency, high)
        return ParsedSalary(raw_clean, low, high, currency, period)

    single = parsed_amounts[0]
    period = _detect_period(raw_clean, currency, single)
    if UP_TO_PATTERN.search(raw_clean):
        return ParsedSalary(raw_clean, None, single, currency, period)
    if FROM_PATTERN.search(raw_clean):
        return ParsedSalary(raw_clean, single, None, currency, period)
    return ParsedSalary(raw_clean, single, single, currency, period)


def parse_structured_salary(
    min_val: Any,
    max_val: Any,
    currency: str | None,
    period: str | None,
    salary_raw: str | None = None,
) -> ParsedSalary:
    """Parse already-structured numeric salary fields (e.g. from Jobicy / Himalayas APIs)."""
    low = _to_positive_decimal(min_val)
    high = _to_positive_decimal(max_val)
    if low is None and high is None:
        return parse_salary_string(salary_raw)

    if low is not None and high is not None and low > high:
        low, high = high, low

    norm_currency = (
        currency.strip().upper() if isinstance(currency, str) and currency.strip() else None
    )
    norm_period = (
        period.strip().lower() if isinstance(period, str) and period.strip() else "unknown"
    )
    if norm_period not in ("hourly", "monthly", "yearly", "unknown"):
        norm_period = "unknown"

    display_raw = salary_raw
    if not display_raw:
        if low is not None and high is not None:
            display_raw = f"{low:,.0f} - {high:,.0f} {norm_currency or ''} ({norm_period})".strip()
        elif low is not None:
            display_raw = f"From {low:,.0f} {norm_currency or ''} ({norm_period})".strip()
        else:
            display_raw = f"Up to {high:,.0f} {norm_currency or ''} ({norm_period})".strip()

    return ParsedSalary(
        salary_raw=display_raw,
        salary_min_orig=low,
        salary_max_orig=high,
        salary_currency=norm_currency,
        salary_period=norm_period,
    )
