import psycopg

from src.config import Settings


def get_connection(settings: Settings) -> psycopg.Connection[tuple]:
    """Open a PostgreSQL connection using application settings."""
    return psycopg.connect(settings.postgres_dsn)
