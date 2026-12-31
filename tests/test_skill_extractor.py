import pytest

from src.config import load_yaml_config
from src.parsing.skills import SkillExtractor


@pytest.fixture(scope="module")
def extractor() -> SkillExtractor:
    return SkillExtractor(load_yaml_config("skills.yaml"))


def test_alias_normalization_postgres_and_k8s(extractor: SkillExtractor) -> None:
    skills = extractor.extract(
        "<p>Experience with Postgres, psql, k8s, PySpark, and dbt-core.</p>"
    )
    assert "PostgreSQL" in skills
    assert "Kubernetes" in skills
    assert "Apache Spark" in skills
    assert "dbt" in skills


def test_java_does_not_match_javascript(extractor: SkillExtractor) -> None:
    js_only = extractor.extract("Frontend Engineer using JavaScript, ReactJS, and TypeScript.")
    assert "JavaScript" in js_only
    assert "TypeScript" in js_only
    assert "React" in js_only
    assert "Java" not in js_only

    java_only = extractor.extract("Backend Engineer using Java 17 and Spring Boot.")
    assert "Java" in java_only
    assert "Spring Boot" in java_only
    assert "JavaScript" not in java_only


def test_c_cpp_csharp_disambiguation(extractor: SkillExtractor) -> None:
    cpp_only = extractor.extract("Build high-performance engines in C++ and Rust.")
    assert "C++" in cpp_only
    assert "Rust" in cpp_only
    assert "C" not in cpp_only
    assert "C#" not in cpp_only

    csharp_only = extractor.extract("Backend Developer with C# and .NET Core.")
    assert "C#" in csharp_only
    assert ".NET" in csharp_only
    assert "C" not in csharp_only
    assert "C++" not in csharp_only

    embedded_c = extractor.extract(
        "Firmware engineer skilled in Embedded C and C/C++ with AUTOSAR."
    )
    assert "C" in embedded_c
    assert "C++" in embedded_c
    assert "AUTOSAR" in embedded_c

    prose_c = extractor.extract("Work closely with C-level executives on Objective-C legacy apps.")
    assert "C" not in prose_c


def test_r_language_avoids_rd_and_hr_false_positives(extractor: SkillExtractor) -> None:
    false_pos = extractor.extract("Join our R&D lab and collaborate with HR teams on Python apps.")
    assert "Python" in false_pos
    assert "R" not in false_pos

    true_pos_1 = extractor.extract("Data Scientist proficient in Python, R, and SQL.")
    assert "R" in true_pos_1
    assert "Python" in true_pos_1
    assert "SQL" in true_pos_1

    true_pos_2 = extractor.extract("Strong R programming and tidyverse background.")
    assert "R" in true_pos_2


def test_go_language_avoids_english_verb_go(extractor: SkillExtractor) -> None:
    false_pos = extractor.extract(
        "We go to market fast, go beyond expectations, and help teams go live with Docker."
    )
    assert "Docker" in false_pos
    assert "Go" not in false_pos

    true_pos_1 = extractor.extract("Backend Engineer (Golang, PostgreSQL, Kubernetes).")
    assert "Go" in true_pos_1

    true_pos_2 = extractor.extract("Experience with Python/Go microservices on AWS.")
    assert "Go" in true_pos_2
    assert "Python" in true_pos_2
    assert "AWS" in true_pos_2
