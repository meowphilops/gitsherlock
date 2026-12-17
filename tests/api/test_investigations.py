from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from gitsherlock.analyzers.ruff import RuffAnalyzerError
from gitsherlock.api.routes import investigations as investigations_route
from gitsherlock.models.scan import ScanResult
from gitsherlock.repository.profiler import profile_repository
from gitsherlock.storage.orm import (
    Finding as ORMFinding,
)
from gitsherlock.storage.orm import (
    Investigation,
    InvestigationFinding,
    Repository,
    User,
)


def create_repository(
    session: Session,
    user: User,
    root_path: str,
) -> Repository:
    repository = Repository(
        user_id=user.id,
        name="Test Repository",
        root_path=root_path,
    )

    session.add(repository)
    session.commit()
    session.refresh(repository)

    return repository


def create_investigation(
    session: Session,
    repository: Repository,
) -> Investigation:
    now = datetime.now(UTC)

    investigation = Investigation(
        repository_id=repository.id,
        started_at=now,
        completed_at=now,
        status="completed",
    )

    session.add(investigation)
    session.commit()
    session.refresh(investigation)

    return investigation


def test_create_investigation_for_owned_repository(
    client,
    db_session: Session,
    test_user: User,
    workspace_root,
    monkeypatch,
):
    repository_path = workspace_root / "test-repository"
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

    def mock_scan(self, path):
        assert path == repository_path.resolve()
        return scan_result

    monkeypatch.setattr(
        investigations_route.ScanOrchestrator,
        "scan",
        mock_scan,
    )

    response = client.post(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"repository_id": repository.id},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["repository_id"] == repository.id
    assert data["status"] == "completed"
    assert data["completed_at"] is not None


def test_user_cannot_scan_another_users_repository(
    client,
    db_session: Session,
    test_user: User,
    second_user: User,
    tmp_path,
    monkeypatch,
):
    repository = create_repository(
        db_session,
        second_user,
        str(tmp_path.resolve()),
    )

    def unexpected_scan(self, path):
        raise AssertionError("Scan must not run for an unowned repository.")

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

    assert response.status_code == 404
    assert response.json()["detail"] == "Repository not found."


def test_list_investigations_returns_only_users_history(
    client,
    db_session: Session,
    test_user: User,
    second_user: User,
    tmp_path,
):
    first_repository = create_repository(
        db_session,
        test_user,
        str(tmp_path / "first"),
    )

    second_repository = create_repository(
        db_session,
        second_user,
        str(tmp_path / "second"),
    )

    first_investigation = create_investigation(
        db_session,
        first_repository,
    )

    create_investigation(
        db_session,
        second_repository,
    )

    response = client.get(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == first_investigation.id
    assert data[0]["repository_id"] == first_repository.id


def test_user_can_get_own_investigation_and_empty_findings(
    client,
    db_session: Session,
    test_user: User,
    tmp_path,
):
    repository = create_repository(
        db_session,
        test_user,
        str(tmp_path.resolve()),
    )

    investigation = create_investigation(
        db_session,
        repository,
    )

    headers = {"X-Test-User-ID": str(test_user.id)}

    detail_response = client.get(
        f"/investigations/{investigation.id}",
        headers=headers,
    )

    findings_response = client.get(
        f"/investigations/{investigation.id}/findings",
        headers=headers,
    )

    assert detail_response.status_code == 200
    assert detail_response.json()["id"] == investigation.id

    assert findings_response.status_code == 200
    assert findings_response.json() == []


def test_user_cannot_access_another_users_investigation(
    client,
    db_session: Session,
    test_user: User,
    second_user: User,
    tmp_path,
):
    repository = create_repository(
        db_session,
        second_user,
        str(tmp_path.resolve()),
    )

    investigation = create_investigation(
        db_session,
        repository,
    )

    headers = {"X-Test-User-ID": str(test_user.id)}

    detail_response = client.get(
        f"/investigations/{investigation.id}",
        headers=headers,
    )

    findings_response = client.get(
        f"/investigations/{investigation.id}/findings",
        headers=headers,
    )

    assert detail_response.status_code == 404
    assert findings_response.status_code == 404


def test_investigation_findings_returns_disposition(
    client,
    db_session: Session,
    test_user: User,
    tmp_path,
):
    repository = create_repository(
        db_session,
        test_user,
        str(tmp_path.resolve()),
    )

    investigation = create_investigation(
        db_session,
        repository,
    )

    finding = ORMFinding(
        id="GS-123456789ABC",
        repository_id=repository.id,
        fingerprint="test-fingerprint",
        analyzer="ruff",
        rule_id="F401",
        analyzer_severity="error",
        message="Unused import detected.",
        severity="high",
        file_path="src/example.py",
        line=10,
        status="active",
    )

    db_session.add(finding)
    db_session.flush()

    link = InvestigationFinding(
        investigation_id=investigation.id,
        finding_id=finding.id,
        disposition="new",
    )

    db_session.add(link)
    db_session.commit()

    response = client.get(
        f"/investigations/{investigation.id}/findings",
        headers={"X-Test-User-ID": str(test_user.id)},
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["disposition"] == "new"
    assert data[0]["finding"]["id"] == finding.id
    assert data[0]["finding"]["rule_id"] == "F401"
    assert data[0]["finding"]["file_path"] == "src/example.py"


def test_failed_scan_is_recorded_in_investigation_history(
    client,
    db_session: Session,
    test_user: User,
    workspace_root,
    monkeypatch,
):
    repository_path = workspace_root / "failed-scan-repository"
    repository_path.mkdir()

    repository = create_repository(
        db_session,
        test_user,
        str(repository_path.resolve()),
    )

    def failed_scan(self, path):
        raise RuffAnalyzerError("Ruff execution failed.")

    monkeypatch.setattr(
        investigations_route.ScanOrchestrator,
        "scan",
        failed_scan,
    )

    response = client.post(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"repository_id": repository.id},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == ("Static analysis is temporarily unavailable.")
    assert "Ruff execution failed." not in response.text

    investigations = db_session.scalars(
        select(Investigation).where(Investigation.repository_id == repository.id)
    ).all()

    assert len(investigations) == 1

    investigation = investigations[0]

    assert investigation.status == "failed"
    assert investigation.completed_at is not None
    assert investigation.failure_reason == (
        "Static analysis is temporarily unavailable."
    )

    # Verify that failed investigations are visible in API history.
    history_response = client.get(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
    )

    assert history_response.status_code == 200

    history = history_response.json()

    assert len(history) == 1
    assert history[0]["id"] == investigation.id
    assert history[0]["status"] == "failed"
    assert history[0]["failure_reason"] == (
        "Static analysis is temporarily unavailable."
    )

    findings = db_session.scalars(
        select(ORMFinding).where(ORMFinding.repository_id == repository.id)
    ).all()

    links = db_session.scalars(
        select(InvestigationFinding).where(
            InvestigationFinding.investigation_id == investigation.id
        )
    ).all()

    assert findings == []
    assert links == []


def test_create_investigation_rejects_nonexistent_repository(
    client,
    test_user: User,
    monkeypatch,
):
    def unexpected_scan(self, path):
        raise AssertionError("Scan must not run for a nonexistent repository.")

    monkeypatch.setattr(
        investigations_route.ScanOrchestrator,
        "scan",
        unexpected_scan,
    )

    response = client.post(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"repository_id": 999999},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Repository not found."


def test_user_cannot_access_another_users_actual_findings(
    client,
    db_session: Session,
    test_user: User,
    second_user: User,
    tmp_path,
):
    repository = create_repository(
        db_session,
        second_user,
        str(tmp_path.resolve()),
    )

    investigation = create_investigation(
        db_session,
        repository,
    )

    finding = ORMFinding(
        id="GS-987654321ABC",
        repository_id=repository.id,
        fingerprint="private-fingerprint",
        analyzer="ruff",
        rule_id="F401",
        analyzer_severity="error",
        message="Private finding.",
        severity="high",
        file_path="src/private.py",
        line=10,
        status="active",
    )

    db_session.add(finding)
    db_session.flush()

    link = InvestigationFinding(
        investigation_id=investigation.id,
        finding_id=finding.id,
        disposition="new",
    )

    db_session.add(link)
    db_session.commit()

    response = client.get(
        f"/investigations/{investigation.id}/findings",
        headers={"X-Test-User-ID": str(test_user.id)},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Investigation not found."


def test_investigation_rejects_missing_repository_path(
    client,
    db_session: Session,
    test_user: User,
    workspace_root,
):
    repository_path = workspace_root / "deleted-repository"
    repository_path.mkdir()

    repository = create_repository(
        db_session,
        test_user,
        str(repository_path.resolve()),
    )

    repository_path.rmdir()

    response = client.post(
        "/investigations",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"repository_id": repository.id},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Repository path does not exist."
    assert str(workspace_root) not in response.text

    investigations = db_session.scalars(
        select(Investigation).where(Investigation.repository_id == repository.id)
    ).all()

    assert len(investigations) == 1
    assert investigations[0].status == "failed"
    assert investigations[0].completed_at is not None
    assert investigations[0].failure_reason == ("Repository path does not exist.")


def test_investigation_rejects_repository_moved_outside_workspace(
    client,
    db_session: Session,
    test_user: User,
    workspace_root,
    tmp_path,
    monkeypatch,
):
    repository_path = workspace_root / "movable-repository"
    repository_path.mkdir()

    repository = create_repository(
        db_session,
        test_user,
        str(repository_path.resolve()),
    )

    external_path = tmp_path / "external-repository"
    repository_path.rename(external_path)

    repository.root_path = str(external_path.resolve())
    db_session.commit()

    def unexpected_scan(self, path):
        raise AssertionError("Scan must not run outside the workspace.")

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

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Repository path is outside the configured workspace."
    )

    investigations = db_session.scalars(
        select(Investigation).where(Investigation.repository_id == repository.id)
    ).all()

    assert len(investigations) == 1
    assert investigations[0].status == "failed"
    assert investigations[0].completed_at is not None
    assert investigations[0].failure_reason == (
        "Repository path is outside the configured workspace."
    )


def test_investigation_rejects_external_symlink(
    client,
    db_session: Session,
    test_user: User,
    workspace_root,
    tmp_path,
    monkeypatch,
):
    external_path = tmp_path / "external-repository"
    external_path.mkdir()

    symlink_path = workspace_root / "linked-repository"
    symlink_path.symlink_to(external_path, target_is_directory=True)

    repository = create_repository(
        db_session,
        test_user,
        str(symlink_path),
    )

    def unexpected_scan(self, path):
        raise AssertionError("Scan must not run through an external symlink.")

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

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Repository path is outside the configured workspace."
    )

    investigations = db_session.scalars(
        select(Investigation).where(Investigation.repository_id == repository.id)
    ).all()

    assert len(investigations) == 1
    assert investigations[0].status == "failed"
    assert investigations[0].completed_at is not None
    assert investigations[0].failure_reason == (
        "Repository path is outside the configured workspace."
    )
