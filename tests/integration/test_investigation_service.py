from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from gitsherlock.models.finding import Finding
from gitsherlock.models.repository import RepositoryProfile
from gitsherlock.models.scan import ScanResult
from gitsherlock.storage.orm import (
    Base,
    Investigation,
    InvestigationFinding,
    Repository,
    User,
)
from gitsherlock.storage.orm import (
    Finding as ORMFinding,
)
from gitsherlock.storage.orm.database import (
    create_database_engine,
    create_session_factory,
)
from gitsherlock.storage.services import InvestigationService


@pytest.fixture
def database(tmp_path):
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    session_factory = create_session_factory(engine)
    session = session_factory()

    user = User(
        email="developer@example.com",
        password_hash="test_hash",
    )
    session.add(user)
    session.flush()

    repository = Repository(
        user_id=user.id,
        name="GitSherlock",
        root_path=str(tmp_path.resolve()),
    )
    session.add(repository)
    session.commit()

    yield session, repository.id, tmp_path

    session.close()
    engine.dispose()


def make_finding(
    finding_id: str = "GS-111111111111",
    fingerprint: str = "fingerprint-001",
    message: str = "Unused variable",
) -> Finding:
    return Finding(
        finding_id=finding_id,
        fingerprint=fingerprint,
        analyzer="ruff",
        rule_id="F841",
        analyzer_severity="error",
        message=message,
        file_path=Path("src/app.py"),
        line=10,
    )


def make_scan(root: Path, findings: list[Finding]) -> ScanResult:
    profile = RepositoryProfile(
        root=root,
        project_name="GitSherlock",
        is_git_repository=True,
        is_python_project=True,
        config_files=["pyproject.toml"],
        source_dirs=["src"],
        test_dirs=["tests"],
    )

    return ScanResult(
        repository=profile,
        findings=findings,
    )


def get_stored_finding(session, repository_id, fingerprint):
    return session.scalar(
        select(ORMFinding).where(
            ORMFinding.repository_id == repository_id,
            ORMFinding.fingerprint == fingerprint,
        )
    )


def get_disposition(session, investigation_id, finding_id):
    link = session.scalar(
        select(InvestigationFinding).where(
            InvestigationFinding.investigation_id == investigation_id,
            InvestigationFinding.finding_id == finding_id,
        )
    )
    return link.disposition


def test_first_scan_creates_new_finding(database):
    session, repository_id, root = database
    service = InvestigationService()

    investigation = service.persist_scan(
        session,
        repository_id,
        make_scan(root, [make_finding()]),
    )

    stored = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )

    assert investigation.status == "completed"
    assert stored is not None
    assert stored.status == "active"
    assert (
        get_disposition(
            session,
            investigation.id,
            stored.id,
        )
        == "new"
    )


def test_second_scan_reuses_existing_finding(database):
    session, repository_id, root = database
    service = InvestigationService()

    service.persist_scan(
        session,
        repository_id,
        make_scan(root, [make_finding()]),
    )

    original = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )
    original_id = original.id

    # End the transaction started by the SELECT query.
    session.commit()

    second = service.persist_scan(
        session,
        repository_id,
        make_scan(
            root,
            [
                make_finding(
                    finding_id="GS-222222222222",
                    message="Updated unused variable message",
                )
            ],
        ),
    )

    stored = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )

    assert stored.id == original_id
    assert stored.message == "Updated unused variable message"
    assert (
        get_disposition(
            session,
            second.id,
            original_id,
        )
        == "existing"
    )


def test_missing_finding_is_resolved_and_reappears(database):
    session, repository_id, root = database
    service = InvestigationService()

    service.persist_scan(
        session,
        repository_id,
        make_scan(root, [make_finding()]),
    )

    original = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )
    original_id = original.id

    # End the transaction started by the SELECT query.
    session.commit()

    service.persist_scan(
        session,
        repository_id,
        make_scan(root, []),
    )

    assert original.status == "resolved"

    reappeared = service.persist_scan(
        session,
        repository_id,
        make_scan(
            root,
            [
                make_finding(
                    finding_id="GS-333333333333",
                )
            ],
        ),
    )

    stored = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )

    assert stored.id == original_id
    assert stored.status == "active"
    assert (
        get_disposition(
            session,
            reappeared.id,
            original_id,
        )
        == "reappeared"
    )


def test_duplicate_fingerprints_roll_back_transaction(database):
    session, repository_id, root = database
    service = InvestigationService()

    duplicate_findings = [
        make_finding(
            finding_id="GS-111111111111",
            fingerprint="duplicate",
        ),
        make_finding(
            finding_id="GS-222222222222",
            fingerprint="duplicate",
        ),
    ]

    with pytest.raises(ValueError, match="duplicate finding"):
        service.persist_scan(
            session,
            repository_id,
            make_scan(root, duplicate_findings),
        )

    investigation_count = session.scalar(
        select(func.count()).select_from(Investigation)
    )

    assert investigation_count == 0


def test_wrong_repository_path_is_rejected(database, tmp_path):
    session, repository_id, _root = database
    service = InvestigationService()

    wrong_root = tmp_path / "another-repository"
    wrong_root.mkdir()

    with pytest.raises(ValueError, match="does not match"):
        service.persist_scan(
            session,
            repository_id,
            make_scan(wrong_root, [make_finding()]),
        )

    investigation_count = session.scalar(
        select(func.count()).select_from(Investigation)
    )

    assert investigation_count == 0


def test_empty_successful_scan_resolves_active_findings(database):
    session, repository_id, root = database
    service = InvestigationService()

    service.persist_scan(
        session,
        repository_id,
        make_scan(root, [make_finding()]),
    )

    service.persist_scan(
        session,
        repository_id,
        make_scan(root, []),
    )

    stored = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )

    assert stored.status == "resolved"


def test_integrity_error_rolls_back_all_investigation_changes(database):
    session, repository_id, root = database
    service = InvestigationService()

    # First successful scan creates two existing findings.
    service.persist_scan(
        session,
        repository_id,
        make_scan(
            root,
            [
                make_finding(
                    finding_id="GS-111111111111",
                    fingerprint="fingerprint-001",
                    message="Original message",
                ),
                make_finding(
                    finding_id="GS-222222222222",
                    fingerprint="fingerprint-002",
                    message="Another existing finding",
                ),
            ],
        ),
    )

    original = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )
    original_last_seen_at = original.last_seen_at

    # End the transaction started by the SELECT query.
    session.commit()

    # The first finding gets updated.
    # The second finding is omitted and would eventually be resolved.
    # The new finding deliberately reuses an existing primary key,
    # causing a database integrity error.
    conflicting_scan = make_scan(
        root,
        [
            make_finding(
                finding_id="GS-999999999999",
                fingerprint="fingerprint-001",
                message="Updated message",
            ),
            make_finding(
                finding_id="GS-222222222222",
                fingerprint="fingerprint-003",
                message="New finding",
            ),
        ],
    )

    with pytest.raises(IntegrityError):
        service.persist_scan(
            session,
            repository_id,
            conflicting_scan,
        )

    # The failed investigation must not be saved.
    investigation_count = session.scalar(
        select(func.count()).select_from(Investigation)
    )

    assert investigation_count == 1

    # The existing finding's update must have been rolled back.
    original_after_failure = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )

    assert original_after_failure.message == "Original message"
    assert original_after_failure.status == "active"
    assert original_after_failure.last_seen_at == original_last_seen_at

    # The conflicting new finding must not exist.
    new_finding = get_stored_finding(
        session,
        repository_id,
        "fingerprint-003",
    )

    assert new_finding is None

    # The previously existing second finding must still be active.
    second_finding = get_stored_finding(
        session,
        repository_id,
        "fingerprint-002",
    )

    assert second_finding is not None
    assert second_finding.status == "active"

    # Only the two association records from the first scan should remain.
    link_count = session.scalar(select(func.count()).select_from(InvestigationFinding))

    assert link_count == 2


def test_session_can_be_reused_after_transaction_rollback(database):
    session, repository_id, root = database
    service = InvestigationService()

    # Create an initial finding.
    service.persist_scan(
        session,
        repository_id,
        make_scan(root, [make_finding()]),
    )

    # End the transaction started by the following SELECT.
    session.commit()

    # Trigger an integrity error using an existing finding ID.
    conflicting_scan = make_scan(
        root,
        [
            make_finding(
                finding_id="GS-999999999999",
                fingerprint="fingerprint-002",
            ),
            make_finding(
                finding_id="GS-111111111111",
                fingerprint="fingerprint-003",
            ),
        ],
    )

    with pytest.raises(IntegrityError):
        service.persist_scan(
            session,
            repository_id,
            conflicting_scan,
        )

    # Verify the session can execute queries after rollback.
    stored_count = session.scalar(select(func.count()).select_from(ORMFinding))
    assert stored_count == 1

    session.commit()

    # Reuse the same session for another successful scan.
    investigation = service.persist_scan(
        session,
        repository_id,
        make_scan(
            root,
            [
                make_finding(
                    finding_id="GS-222222222222",
                    fingerprint="fingerprint-002",
                )
            ],
        ),
    )

    assert investigation.status == "completed"

    recovered_finding = get_stored_finding(
        session,
        repository_id,
        "fingerprint-002",
    )

    assert recovered_finding is not None
    assert recovered_finding.status == "active"


def test_start_investigation_creates_running_record(database):
    session, repository_id, _root = database
    service = InvestigationService()

    investigation = service.start_investigation(
        session,
        repository_id,
    )

    assert investigation.id is not None
    assert investigation.repository_id == repository_id
    assert investigation.status == "running"
    assert investigation.completed_at is None
    assert investigation.failure_reason is None


def test_fail_investigation_records_failure_details(database):
    session, repository_id, _root = database
    service = InvestigationService()

    investigation = service.start_investigation(
        session,
        repository_id,
    )

    failed = service.fail_investigation(
        session,
        investigation.id,
        "Static analysis is temporarily unavailable.",
    )

    assert failed.id == investigation.id
    assert failed.status == "failed"
    assert failed.completed_at is not None
    assert failed.failure_reason == "Static analysis is temporarily unavailable."


def test_fail_investigation_rejects_unapproved_failure_reason(database):
    session, repository_id, _root = database
    service = InvestigationService()

    investigation = service.start_investigation(
        session,
        repository_id,
    )

    with pytest.raises(ValueError, match="Invalid investigation failure reason"):
        service.fail_investigation(
            session,
            investigation.id,
            "Database password leaked: secret-value",
        )

    stored = session.get(Investigation, investigation.id)

    assert stored.status == "running"
    assert stored.completed_at is None
    assert stored.failure_reason is None


def test_completed_investigation_cannot_be_marked_failed(database):
    session, repository_id, root = database
    service = InvestigationService()

    investigation = service.persist_scan(
        session,
        repository_id,
        make_scan(root, []),
    )

    with pytest.raises(ValueError, match="Only running investigations"):
        service.fail_investigation(
            session,
            investigation.id,
            "Investigation failed due to an internal error.",
        )

    assert investigation.status == "completed"


def test_failed_investigation_cannot_be_failed_again(database):
    session, repository_id, _root = database
    service = InvestigationService()

    investigation = service.start_investigation(
        session,
        repository_id,
    )

    service.fail_investigation(
        session,
        investigation.id,
        "Static analysis is temporarily unavailable.",
    )

    with pytest.raises(ValueError, match="Only running investigations"):
        service.fail_investigation(
            session,
            investigation.id,
            "Investigation failed due to an internal error.",
        )

    stored = session.get(Investigation, investigation.id)

    assert stored.status == "failed"
    assert stored.failure_reason == "Static analysis is temporarily unavailable."


def test_persist_scan_completes_existing_investigation(database):
    session, repository_id, root = database
    service = InvestigationService()

    started = service.start_investigation(
        session,
        repository_id,
    )

    completed = service.persist_scan(
        session,
        repository_id,
        make_scan(root, [make_finding()]),
        investigation_id=started.id,
    )

    investigation_count = session.scalar(
        select(func.count()).select_from(Investigation)
    )

    assert completed.id == started.id
    assert completed.status == "completed"
    assert completed.completed_at is not None
    assert completed.failure_reason is None
    assert investigation_count == 1

    stored_finding = get_stored_finding(
        session,
        repository_id,
        "fingerprint-001",
    )

    assert stored_finding is not None
    assert (
        get_disposition(
            session,
            started.id,
            stored_finding.id,
        )
        == "new"
    )
