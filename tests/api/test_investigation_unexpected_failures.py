from sqlalchemy import select
from sqlalchemy.orm import Session

from gitsherlock.api.routes import investigations as investigations_route
from gitsherlock.models.scan import ScanResult
from gitsherlock.repository.profiler import profile_repository
from gitsherlock.storage.orm import Investigation, Repository, User


def create_repository(
    session: Session,
    user: User,
    root_path: str,
) -> Repository:
    repository = Repository(
        user_id=user.id,
        name="Unexpected Failure Test Repository",
        root_path=root_path,
    )
    session.add(repository)
    session.commit()
    session.refresh(repository)
    return repository


def assert_failed_investigation(
    session: Session,
    repository: Repository,
) -> Investigation:
    investigations = session.scalars(
        select(Investigation).where(Investigation.repository_id == repository.id)
    ).all()

    assert len(investigations) == 1

    investigation = investigations[0]

    assert investigation.status == "failed"
    assert investigation.completed_at is not None
    assert investigation.failure_reason == (
        "Investigation failed due to an internal error."
    )

    return investigation


def test_unexpected_scan_error_records_failed_investigation(
    client,
    db_session: Session,
    test_user: User,
    workspace_root,
    monkeypatch,
):
    repository_path = workspace_root / "unexpected-scan-error"
    repository_path.mkdir()

    repository = create_repository(
        db_session,
        test_user,
        str(repository_path.resolve()),
    )

    def unexpected_scan(self, path):
        raise RuntimeError("Internal scanner details must not leak.")

    monkeypatch.setattr(
        investigations_route.ScanOrchestrator,
        "scan",
        unexpected_scan,
    )

    response = client.post(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"repository_id": repository.id},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Investigation failed due to an internal error."
    )
    assert "Internal scanner details" not in response.text

    investigation = assert_failed_investigation(
        db_session,
        repository,
    )

    history_response = client.get(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
    )

    assert history_response.status_code == 200

    history = history_response.json()

    assert len(history) == 1
    assert history[0]["id"] == investigation.id
    assert history[0]["status"] == "failed"


def test_unexpected_persistence_error_records_failed_investigation(
    client,
    db_session: Session,
    test_user: User,
    workspace_root,
    monkeypatch,
):
    repository_path = workspace_root / "unexpected-persistence-error"
    repository_path.mkdir()

    repository = create_repository(
        db_session,
        test_user,
        str(repository_path.resolve()),
    )

    scan_result = ScanResult(
        repository=profile_repository(repository_path),
        findings=[],
    )

    def successful_scan(self, path):
        return scan_result

    def unexpected_persistence_error(*args, **kwargs):
        raise RuntimeError("Internal database details must not leak.")

    monkeypatch.setattr(
        investigations_route.ScanOrchestrator,
        "scan",
        successful_scan,
    )

    monkeypatch.setattr(
        investigations_route.investigation_service,
        "persist_scan",
        unexpected_persistence_error,
    )

    response = client.post(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"repository_id": repository.id},
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Investigation failed due to an internal error."
    )
    assert "Internal database details" not in response.text

    investigation = assert_failed_investigation(
        db_session,
        repository,
    )

    history_response = client.get(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
    )

    assert history_response.status_code == 200

    history = history_response.json()

    assert len(history) == 1
    assert history[0]["id"] == investigation.id
    assert history[0]["status"] == "failed"
