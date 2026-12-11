from sqlalchemy import text

from gitsherlock.storage.orm import Base
from gitsherlock.storage.orm.database import (
    create_database_engine,
    create_session_factory,
)


def test_creates_database_engine():
    engine = create_database_engine("sqlite:///:memory:")

    assert engine.dialect.name == "sqlite"

    engine.dispose()


def test_enables_sqlite_foreign_keys():
    engine = create_database_engine("sqlite:///:memory:")

    with engine.connect() as connection:
        result = connection.execute(text("PRAGMA foreign_keys")).scalar_one()

    assert result == 1

    engine.dispose()


def test_creates_all_orm_tables():
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with engine.connect() as connection:
        tables = set(
            connection.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).scalars()
        )

    assert {
        "users",
        "repositories",
        "findings",
        "investigations",
        "investigation_findings",
    }.issubset(tables)

    engine.dispose()


def test_creates_working_session():
    engine = create_database_engine("sqlite:///:memory:")
    factory = create_session_factory(engine)

    with factory() as session:
        assert session.is_active

    engine.dispose()
