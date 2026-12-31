from src.config import Settings


def test_settings_builds_dsn_from_individual_fields() -> None:
    s = Settings(
        _env_file=None,
        POSTGRES_HOST="db.example.local",
        POSTGRES_PORT=5432,
        POSTGRES_DB="vn_it_jobs",
        POSTGRES_USER="tester",
        POSTGRES_PASSWORD="secret",
        POSTGRES_SSLMODE="require",
    )
    assert "host=db.example.local" in s.postgres_dsn
    assert "sslmode=require" in s.postgres_dsn


def test_settings_prefers_database_url_and_appends_sslmode_when_missing() -> None:
    s1 = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://user:pass@ep-demo.neon.tech/neondb",
        POSTGRES_SSLMODE="require",
    )
    assert s1.postgres_dsn == "postgresql://user:pass@ep-demo.neon.tech/neondb?sslmode=require"

    s2 = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://user:pass@ep-demo.neon.tech/neondb?sslmode=verify-full",
        POSTGRES_SSLMODE="require",
    )
    assert s2.postgres_dsn == "postgresql://user:pass@ep-demo.neon.tech/neondb?sslmode=verify-full"
