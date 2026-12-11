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


def test_integrity_error_rolls_back_entire_investigation(database):
    session, repository_id, root = database
    service = InvestigationService()

    service.persist_scan(
        session,
        repository_id,
        make_scan(root, [make_finding()]),
    )

    # End the transaction started by the SELECT query.
    session.commit()

    conflicting_finding = make_finding(
        finding_id="GS-111111111111",
        fingerprint="fingerprint-002",
    )

    with pytest.raises(IntegrityError):
        service.persist_scan(
            session,
            repository_id,
            make_scan(root, [conflicting_finding]),
        )

    investigation_count = session.scalar(
        select(func.count()).select_from(Investigation)
    )

    new_finding = get_stored_finding(
        session,
        repository_id,
        "fingerprint-002",
    )

    assert investigation_count == 1
    assert new_finding is None
