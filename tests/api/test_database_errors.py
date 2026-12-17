import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from gitsherlock.api.routes import investigations as investigations_route
from gitsherlock.models.scan import ScanResult
from gitsherlock.repository.profiler import profile_repository
from gitsherlock.storage.orm import Repository, User


def create_database_error(error_type: str) -> SQLAlchemyError:
    statement = "INSERT INTO investigations VALUES (...)"
    parameters = {"password": "sensitive-value"}
    original_error = RuntimeError("sensitive database detail")

    if error_type == "integrity":
        return IntegrityError(statement, parameters, original_error)

    if error_type == "operational":
        return OperationalError(statement, parameters, original_error)

    return SQLAlchemyError("sensitive database detail")


@pytest.mark.parametrize(
    ("error_type", "expected_status", "expected_detail", "expected_log"),
    [
        (
            "integrity",
            500,
            "A database integrity error occurred.",
            "Database integrity error while handling request.",
        ),
        (
            "operational",
            503,
            "The database is temporarily unavailable.",
            "Database operational error while handling request.",
        ),
        (
            "generic",
            500,
            "A database error occurred.",
            "Unexpected database error while handling request.",
        ),
    ],
)
def test_database_errors_return_sanitized_responses(
    error_type: str,
    expected_status: int,
    expected_detail: str,
    expected_log: str,
    test_app,
    db_session: Session,
    test_user: User,
    workspace_root,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    repository_path = workspace_root / "test-repository"
    repository_path.mkdir()

    repository = Repository(
        user_id=test_user.id,
        name="Test Repository",
        root_path=str(repository_path.resolve()),
    )
    db_session.add(repository)
    db_session.commit()
    db_session.refresh(repository)

    scan_result = ScanResult(
        repository=profile_repository(repository_path),
        findings=[],
    )

    def mock_scan(self, path):
        return scan_result

    monkeypatch.setattr(
        investigations_route.ScanOrchestrator,
        "scan",
        mock_scan,
    )

    database_error = create_database_error(error_type)

    def raise_database_error(**kwargs):
        raise database_error

    monkeypatch.setattr(
        investigations_route.investigation_service,
        "persist_scan",
        raise_database_error,
    )

    with TestClient(
        test_app,
        raise_server_exceptions=False,
    ) as test_client:
        response = test_client.post(
            "/investigations",
            headers={"X-Test-User-ID": str(test_user.id)},
            json={"repository_id": repository.id},
        )

    assert response.status_code == expected_status
    assert response.json()["detail"] == expected_detail

    assert "sensitive database detail" not in response.text
    assert "sensitive-value" not in response.text
    assert statement_not_exposed(response.text)

    assert expected_log in caplog.text
    assert "sensitive database detail" in caplog.text


def statement_not_exposed(response_text: str) -> bool:
    return "INSERT INTO investigations" not in response_text
