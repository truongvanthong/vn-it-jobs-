import csv
from pathlib import Path

from src.config import PROJECT_ROOT, load_yaml_config


def test_skills_yaml_matches_dbt_skills_catalog_seed() -> None:
    yaml_cfg = load_yaml_config("skills.yaml")
    yaml_map = {entry["name"]: entry["category"] for entry in yaml_cfg["skills"]}

    seed_path = Path(PROJECT_ROOT) / "dbt" / "seeds" / "skills_catalog.csv"
    with seed_path.open("r", encoding="utf-8", newline="") as fh:
        seed_map = {row["skill_name"]: row["skill_category"] for row in csv.DictReader(fh)}

    assert seed_map == yaml_map


def test_fx_rates_yaml_matches_dbt_fx_rates_seed() -> None:
    yaml_cfg = load_yaml_config("fx_rates.yaml")
    yaml_rates = {k: float(v) for k, v in yaml_cfg["rates_to_vnd"].items()}
    yaml_date = str(yaml_cfg["effective_date"])

    seed_path = Path(PROJECT_ROOT) / "dbt" / "seeds" / "fx_rates.csv"
    with seed_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    seed_rates = {row["currency"]: float(row["rate_to_vnd"]) for row in rows}
    assert seed_rates == yaml_rates
    assert all(row["effective_date"] == yaml_date for row in rows)
