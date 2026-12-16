from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from gitsherlock.api.dependencies import get_db
from gitsherlock.api.limiter import limiter
from gitsherlock.api.main import app
from gitsherlock.auth.token import (
    ALGORITHM,
    JWT_SECRET_KEY,
    create_access_token,
)
from gitsherlock.storage.orm import User


@pytest.fixture
def jwt_client(
    test_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    """Use the real JWT dependency with an isolated test database."""

    original_overrides = app.dependency_overrides.copy()
    limiter.reset()

    def override_get_db():
        with test_session_factory() as session:
            yield session

    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        limiter.reset()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


def test_profile_rejects_missing_token(
    jwt_client: TestClient,
):
    response = jwt_client.get("/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == ("Invalid or expired authentication token.")


def test_profile_rejects_invalid_token(
    jwt_client: TestClient,
):
    response = jwt_client.get(
        "/auth/me",
        headers={"Authorization": "Bearer invalid.token.value"},
    )

    assert response.status_code == 401


def test_profile_rejects_expired_token(
    jwt_client: TestClient,
    test_user: User,
):
    expired_payload = {
        "sub": str(test_user.id),
        "exp": datetime.now(UTC) - timedelta(minutes=5),
    }

    expired_token = jwt.encode(
        expired_payload,
        JWT_SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response = jwt_client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401


def test_profile_rejects_token_for_nonexistent_user(
    jwt_client: TestClient,
):
    token = create_access_token(999999)

    response = jwt_client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_profile_accepts_valid_token(
    jwt_client: TestClient,
    test_user: User,
):
    token = create_access_token(test_user.id)

    response = jwt_client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == test_user.id
    assert data["email"] == test_user.email


def test_registration_normalizes_email_and_does_not_expose_password_hash(
    jwt_client: TestClient,
):
    response = jwt_client.post(
        "/auth/register",
        json={
            "email": "DeveloperNew@Example.com",
            "password": "secure_password_123",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == "developernew@example.com"
    assert "password_hash" not in data
    assert "password" not in data


def test_registration_rejects_duplicate_email(
    jwt_client: TestClient,
):
    payload = {
        "email": "duplicate@example.com",
        "password": "secure_password_123",
    }

    first_response = jwt_client.post("/auth/register", json=payload)
    second_response = jwt_client.post("/auth/register", json=payload)

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_registration_rejects_weak_password(
    jwt_client: TestClient,
):
    response = jwt_client.post(
        "/auth/register",
        json={
            "email": "weak@example.com",
            "password": "short",
        },
    )

    assert response.status_code == 422


def test_login_rejects_wrong_password(
    jwt_client: TestClient,
):
    jwt_client.post(
        "/auth/register",
        json={
            "email": "login@example.com",
            "password": "correct_password_123",
        },
    )

    response = jwt_client.post(
        "/auth/login",
        json={
            "email": "login@example.com",
            "password": "wrong_password_123",
        },
    )

    assert response.status_code == 401


def test_login_accepts_normalized_email(
    jwt_client: TestClient,
):
    jwt_client.post(
        "/auth/register",
        json={
            "email": "Normalize@Example.com",
            "password": "secure_password_123",
        },
    )

    response = jwt_client.post(
        "/auth/login",
        json={
            "email": "normalize@example.com",
            "password": "secure_password_123",
        },
    )

    assert response.status_code == 200
    assert "access_token" in response.json()
    assert response.json()["token_type"] == "bearer"


def test_repositories_endpoint_rejects_missing_token(
    jwt_client: TestClient,
):
    response = jwt_client.get("/repositories")

    assert response.status_code == 401


def test_repositories_endpoint_accepts_valid_jwt(
    jwt_client: TestClient,
    test_user: User,
):
    token = create_access_token(test_user.id)

    response = jwt_client.get(
        "/repositories",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_user_cannot_access_another_users_investigation_with_jwt(
    jwt_client: TestClient,
    test_session_factory: sessionmaker[Session],
    test_user: User,
):
    from gitsherlock.storage.orm import Investigation, Repository

    with test_session_factory() as session:
        second_user = User(
            email="jwt-second@example.com",
            password_hash="test_password_hash",
        )
        session.add(second_user)
        session.flush()

        repository = Repository(
            user_id=second_user.id,
            name="Private Repository",
            root_path="/tmp/private-repository",
        )
        session.add(repository)
        session.flush()

        investigation = Investigation(
            repository_id=repository.id,
            started_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
            status="completed",
        )
        session.add(investigation)
        session.commit()

        investigation_id = investigation.id

    token = create_access_token(test_user.id)

    response = jwt_client.get(
        f"/investigations/{investigation_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Investigation not found."


def test_login_rate_limit_returns_429_after_five_requests(
    jwt_client: TestClient,
):
    payload = {
        "email": "unknown@example.com",
        "password": "incorrect_password_123",
    }

    for _ in range(5):
        response = jwt_client.post("/auth/login", json=payload)
        assert response.status_code == 401

    response = jwt_client.post("/auth/login", json=payload)

    assert response.status_code == 429


def test_registration_rate_limit_returns_429_after_three_requests(
    jwt_client: TestClient,
):
    for index in range(3):
        response = jwt_client.post(
            "/auth/register",
            json={
                "email": f"rate-limit-{index}@example.com",
                "password": "secure_password_123",
            },
        )
        assert response.status_code == 201

    response = jwt_client.post(
        "/auth/register",
        json={
            "email": "rate-limit-fourth@example.com",
            "password": "secure_password_123",
        },
    )

    assert response.status_code == 429
