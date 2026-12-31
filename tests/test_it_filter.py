import pytest

from src.config import load_yaml_config
from src.ingestion.it_filter import ITJobFilter


@pytest.fixture(scope="module")
def it_filter() -> ITJobFilter:
    return ITJobFilter(load_yaml_config("it_filter.yaml"))


@pytest.mark.parametrize(
    ("title", "function_label", "expected"),
    [
        ("Senior Backend Engineer (Java/Kotlin)", "Engineering", True),
        ("Senior Frontend Developer", "Information Technology", True),
        ("AI Research Scientist II", "Research", True),
        ("Data Engineer - Marketing Analytics", "Marketing", True),
        ("Software Engineer, Supply Chain Platform", "Supply Chain", True),
        ("Embedded C++ Firmware Engineer", "Engineering", True),
        ("DevOps / SRE Engineer", None, True),
        ("Logistics Intern", "Supply Chain", False),
        ("Customer Service Executive", "Customer Service", False),
        ("Associate, Sales Projects - Expansion", "Sales", False),
        ("Senior Accountant", "Finance", False),
        ("Talent Acquisition Specialist (IT)", "Human Resources", False),
        ("Warehouse Operations Supervisor", "Operations", False),
    ],
)
def test_it_job_filter(
    it_filter: ITJobFilter, title: str, function_label: str | None, expected: bool
) -> None:
    assert it_filter.is_it_job(title=title, function_label=function_label) is expected
