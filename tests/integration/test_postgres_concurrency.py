from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import OperationalError

from gitsherlock.models.finding import Finding
from gitsherlock.models.repository import RepositoryProfile
from gitsherlock.models.scan import ScanResult
from gitsherlock.storage.config import get_database_url
from gitsherlock.storage.orm import (
    Finding as ORMFinding,
)
from gitsherlock.storage.orm import (
    Investigation,
    InvestigationFinding,
    Repository,
    User,
)
from gitsherlock.storage.orm.database import (
    create_database_engine,
    create_session_factory,
)
from gitsherlock.storage.services.investigation_service import (
    InvestigationService,
)


def test_postgres_repository_row_lock_blocks_second_transaction(tmp_path):
    database_url = get_database_url("sqlite://")

    if not database_url.startswith("postgresql"):
        pytest.skip("PostgreSQL is not configured for integration tests.")

    engine = create_database_engine(database_url)
    session_factory = create_session_factory(engine)

    email = f"lock-test-{uuid4().hex}@example.com"

    try:
        with session_factory() as session_a, session_factory() as session_b:
            user = User(
                email=email,
                password_hash="test_hash",
            )
            session_a.add(user)
            session_a.flush()

            user_id = user.id

            repository = Repository(
                user_id=user_id,
                name="Lock Test Repository",
                root_path=str(tmp_path.resolve()),
            )
            session_a.add(repository)
            session_a.commit()

            repository_id = repository.id

            try:
                # Transaction A acquires the repository row lock.
                session_a.begin()

                locked_repository = session_a.scalar(
                    select(Repository)
                    .where(Repository.id == repository_id)
                    .with_for_update()
                )

                assert locked_repository is not None

                # Transaction B must fail immediately because NOWAIT
                # does not allow it to wait for the existing lock.
                with pytest.raises(OperationalError):
                    session_b.execute(
                        select(Repository)
                        .where(Repository.id == repository_id)
                        .with_for_update(nowait=True)
                    ).scalar_one()

                session_b.rollback()

                # Releasing transaction A's lock allows B to proceed.
                session_a.commit()

                session_b.begin()

                acquired_repository = session_b.scalar(
                    select(Repository)
                    .where(Repository.id == repository_id)
                    .with_for_update(nowait=True)
                )

                assert acquired_repository is not None

                session_b.commit()

            finally:
                session_a.rollback()
                session_b.rollback()

                test_repository = session_a.get(Repository, repository_id)

                if test_repository is not None:
                    session_a.delete(test_repository)

                test_user = session_a.get(User, user_id)

                if test_user is not None:
                    session_a.delete(test_user)

                session_a.commit()

    finally:
        engine.dispose()


def test_concurrent_scans_do_not_create_duplicate_findings(tmp_path):
    database_url = get_database_url("sqlite://")

    if not database_url.startswith("postgresql"):
        pytest.skip("PostgreSQL is not configured for integration tests.")

    engine = create_database_engine(database_url)
    session_factory = create_session_factory(engine)

    email = f"concurrent-test-{uuid4().hex}@example.com"
    root = tmp_path.resolve()

    try:
        with session_factory() as session:
            user = User(
                email=email,
                password_hash="test_hash",
            )
            session.add(user)
            session.flush()

            user_id = user.id

            repository = Repository(
                user_id=user_id,
                name="Concurrency Test Repository",
                root_path=str(root),
            )
            session.add(repository)
            session.commit()

            repository_id = repository.id

        finding = Finding(
            finding_id="GS-ABCDEF123456",
            fingerprint="concurrent-fingerprint",
            analyzer="ruff",
            rule_id="F841",
            analyzer_severity="error",
            message="Unused variable",
            file_path="src/app.py",
            line=10,
        )

        profile = RepositoryProfile(
            root=root,
            project_name="Concurrency Test Repository",
            is_git_repository=True,
            is_python_project=True,
            config_files=["pyproject.toml"],
            source_dirs=["src"],
            test_dirs=["tests"],
        )

        scan_result = ScanResult(
            repository=profile,
            findings=[finding],
        )

        barrier = Barrier(2)
        service = InvestigationService()

        def run_scan():
            with session_factory() as session:
                barrier.wait(timeout=10)

                return service.persist_scan(
                    session=session,
                    repository_id=repository_id,
                    scan_result=scan_result,
                )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(run_scan),
                executor.submit(run_scan),
            ]

            investigations = [future.result(timeout=20) for future in futures]

        assert all(
            investigation.status == "completed" for investigation in investigations
        )

        with session_factory() as session:
            finding_count = session.scalar(
                select(func.count())
                .select_from(ORMFinding)
                .where(
                    ORMFinding.repository_id == repository_id,
                    ORMFinding.fingerprint == "concurrent-fingerprint",
                )
            )

            investigation_count = session.scalar(
                select(func.count())
                .select_from(Investigation)
                .where(
                    Investigation.repository_id == repository_id,
                )
            )

            dispositions = session.scalars(
                select(InvestigationFinding.disposition)
                .join(
                    Investigation,
                    InvestigationFinding.investigation_id == Investigation.id,
                )
                .where(Investigation.repository_id == repository_id)
            ).all()

            assert finding_count == 1
            assert investigation_count == 2
            assert sorted(dispositions) == ["existing", "new"]

    finally:
        with session_factory() as session:
            repository = session.get(Repository, repository_id)

            if repository is not None:
                session.execute(
                    delete(Investigation).where(
                        Investigation.repository_id == repository_id
                    )
                )

                session.execute(
                    delete(ORMFinding).where(ORMFinding.repository_id == repository_id)
                )

                session.delete(repository)

            user = session.get(User, user_id)

            if user is not None:
                session.delete(user)

            session.commit()

        engine.dispose()
