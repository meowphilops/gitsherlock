import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from gitsherlock.storage.orm import User
from gitsherlock.storage.services.repository_service import repository_service


def create_integrity_error(*, duplicate_repository_path: bool) -> IntegrityError:
    connection = sqlite3.connect(":memory:")

    connection.execute(
        """
        CREATE TABLE repositories (
            user_id INTEGER NOT NULL,
            root_path TEXT NOT NULL,
            name TEXT NOT NULL UNIQUE,
            UNIQUE(user_id, root_path)
        )
        """
    )

    connection.execute("INSERT INTO repositories VALUES (1, 'repo-one', 'first')")

    if duplicate_repository_path:
        statement = "INSERT INTO repositories VALUES (1, 'repo-one', 'second')"
    else:
        statement = "INSERT INTO repositories VALUES (2, 'repo-two', 'first')"

    try:
        connection.execute(statement)
    except sqlite3.IntegrityError as exc:
        return IntegrityError(statement, None, exc)
    finally:
        connection.close()

    raise AssertionError("Expected SQLite integrity error was not raised.")


def test_duplicate_repository_constraint_returns_conflict(
    client: TestClient,
    test_user: User,
    monkeypatch: pytest.MonkeyPatch,
):
    database_error = create_integrity_error(
        duplicate_repository_path=True,
    )

    def raise_integrity_error(**kwargs):
        raise database_error

    monkeypatch.setattr(
        repository_service,
        "register_repository",
        raise_integrity_error,
    )

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": "/workspace/repository"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == ("This repository is already registered.")


def test_unexpected_integrity_error_returns_generic_server_error(
    client: TestClient,
    test_user: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    database_error = create_integrity_error(
        duplicate_repository_path=False,
    )

    def raise_integrity_error(**kwargs):
        raise database_error

    monkeypatch.setattr(
        repository_service,
        "register_repository",
        raise_integrity_error,
    )

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": "/workspace/repository"},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Repository registration failed due to a database error."
    )

    assert "UNIQUE constraint failed" not in response.text
    assert "Unexpected integrity error during repository registration." in caplog.text
