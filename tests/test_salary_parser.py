from decimal import Decimal

import pytest

from src.parsing.salary import parse_salary_string, parse_structured_salary


@pytest.mark.parametrize(
    "raw_value",
    [
        None,
        "",
        "   ",
        "Thỏa thuận",
        "Lương thỏa thuận",
        "Competitive",
        "Negotiable",
        "0 - 0 VND",
    ],
)
def test_undisclosed_or_zero_salary_becomes_null_never_zero(raw_value: str | None) -> None:
    parsed = parse_salary_string(raw_value)
    assert parsed.salary_min_orig is None
    assert parsed.salary_max_orig is None
    if raw_value and raw_value.strip():
        assert parsed.salary_raw == raw_value.strip()


def test_parse_usd_shorthand_with_decimal_comma() -> None:
    parsed = parse_salary_string("$35,3k - $52k")
    assert parsed.salary_raw == "$35,3k - $52k"
    assert parsed.salary_min_orig == Decimal("35300.00")
    assert parsed.salary_max_orig == Decimal("52000.00")
    assert parsed.salary_currency == "USD"
    assert parsed.salary_period == "yearly"


def test_parse_hourly_usd_range() -> None:
    parsed = parse_salary_string("$50-$75 /hour")
    assert parsed.salary_min_orig == Decimal("50.00")
    assert parsed.salary_max_orig == Decimal("75.00")
    assert parsed.salary_currency == "USD"
    assert parsed.salary_period == "hourly"


def test_parse_up_to_monthly_usd() -> None:
    parsed = parse_salary_string("Up to $3,000/month")
    assert parsed.salary_min_orig is None
    assert parsed.salary_max_orig == Decimal("3000.00")
    assert parsed.salary_currency == "USD"
    assert parsed.salary_period == "monthly"


def test_parse_vnd_million_range_propagates_unit() -> None:
    parsed = parse_salary_string("20 - 35 triệu VND")
    assert parsed.salary_min_orig == Decimal("20000000.00")
    assert parsed.salary_max_orig == Decimal("35000000.00")
    assert parsed.salary_currency == "VND"
    assert parsed.salary_period == "monthly"


def test_parse_structured_salary_normalizes_and_blocks_zero() -> None:
    parsed = parse_structured_salary(80000, 120000, "usd", "yearly")
    assert parsed.salary_min_orig == Decimal("80000.00")
    assert parsed.salary_max_orig == Decimal("120000.00")
    assert parsed.salary_currency == "USD"
    assert parsed.salary_period == "yearly"
    assert parsed.salary_raw is not None

    zero_case = parse_structured_salary(0, 0, "USD", "yearly")
    assert zero_case.salary_min_orig is None
    assert zero_case.salary_max_orig is None
