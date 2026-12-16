from collections.abc import Generator
from typing import Annotated

import pytest
from fastapi import Depends, Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from gitsherlock.api.dependencies import get_current_user, get_db
from gitsherlock.api.main import app
from gitsherlock.storage.orm import Base, User
from gitsherlock.storage.orm.database import (
    create_database_engine,
    create_session_factory,
)


@pytest.fixture
def workspace_root(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    monkeypatch.setenv("GITSHERLOCK_WORKSPACE", str(workspace))

    return workspace


@pytest.fixture
def test_engine(tmp_path):
    database_path = tmp_path / "test.db"
    engine = create_database_engine(f"sqlite:///{database_path}")

    Base.metadata.create_all(engine)

    yield engine

    engine.dispose()


@pytest.fixture
def test_session_factory(test_engine):
    return create_session_factory(test_engine)


@pytest.fixture
def db_session(
    test_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    with test_session_factory() as session:
        yield session


@pytest.fixture
def test_app(test_session_factory):
    def override_get_db() -> Generator[Session, None, None]:
        with test_session_factory() as session:
            yield session

    def override_get_current_user(
        user_id: Annotated[int, Header(alias="X-Test-User-ID")],
        session: Annotated[
            Session,
            Depends(override_get_db),
        ],
    ) -> User:
        user = session.get(User, user_id)

        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Test user not found.",
            )

        return user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    yield app

    app.dependency_overrides.clear()


@pytest.fixture
def client(test_app):
    with TestClient(test_app) as test_client:
        yield test_client


@pytest.fixture
def test_user(db_session: Session) -> User:
    user = User(
        email="developer@example.com",
        password_hash="test_password_hash",
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return user


@pytest.fixture
def second_user(db_session: Session) -> User:
    user = User(
        email="second@example.com",
        password_hash="test_password_hash",
    )

    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    return user
