import os

from dotenv import load_dotenv
from sqlalchemy.engine import URL

load_dotenv()


def get_database_url(default_url: str) -> str:
    """Build the database URL from environment variables.

    Priority:
    1. Explicit GITSHERLOCK_DATABASE_URL
    2. PostgreSQL configuration from POSTGRES_* variables
    3. Provided default URL (SQLite)
    """

    explicit_url = os.getenv("GITSHERLOCK_DATABASE_URL")

    if explicit_url:
        return explicit_url

    postgres_db = os.getenv("POSTGRES_DB")
    postgres_user = os.getenv("POSTGRES_USER")
    postgres_password = os.getenv("POSTGRES_PASSWORD")

    postgres_values = (
        postgres_db,
        postgres_user,
        postgres_password,
    )

    if not any(postgres_values):
        return default_url

    if not all(postgres_values):
        raise ValueError(
            "POSTGRES_DB, POSTGRES_USER and POSTGRES_PASSWORD must all be configured."
        )

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=postgres_user,
        password=postgres_password,
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=postgres_db,
    )

    return database_url.render_as_string(hide_password=False)
