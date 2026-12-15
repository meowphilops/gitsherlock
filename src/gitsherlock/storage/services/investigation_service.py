from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from gitsherlock.models.scan import ScanResult
from gitsherlock.storage.orm import (
    Finding as ORMFinding,
)
from gitsherlock.storage.orm import (
    Investigation,
    InvestigationFinding,
    Repository,
)


class InvestigationService:
    """Persist successful GitSherlock scans and their findings."""

    def persist_scan(
        self,
        session: Session,
        repository_id: int,
        scan_result: ScanResult,
    ) -> Investigation:
        """Persist a completed scan in a single transaction.

        The caller must provide a fresh session with no active transaction.
        """

        with session.begin():
            repository = session.scalar(
                select(Repository)
                .where(Repository.id == repository_id)
                .with_for_update()
            )

            if repository is None:
                raise ValueError(f"Repository with ID {repository_id} does not exist.")

            stored_root = Path(repository.root_path).resolve()
            scanned_root = scan_result.repository.root.resolve()

            if stored_root != scanned_root:
                raise ValueError(
                    "Scan repository path does not match the registered repository."
                )

            fingerprints = [finding.fingerprint for finding in scan_result.findings]

            if len(fingerprints) != len(set(fingerprints)):
                raise ValueError("Scan contains duplicate finding fingerprints.")

            seen_fingerprints = set(fingerprints)
            now = datetime.now(UTC)

            investigation = Investigation(
                repository_id=repository_id,
                status="running",
            )
            session.add(investigation)
            session.flush()

            for finding in scan_result.findings:
                existing = session.scalar(
                    select(ORMFinding).where(
                        ORMFinding.repository_id == repository_id,
                        ORMFinding.fingerprint == finding.fingerprint,
                    )
                )

                if existing is None:
                    stored_finding = ORMFinding(
                        id=finding.finding_id,
                        repository_id=repository_id,
                        fingerprint=finding.fingerprint,
                        analyzer=finding.analyzer,
                        rule_id=finding.rule_id,
                        analyzer_severity=finding.analyzer_severity,
                        message=finding.message,
                        severity=finding.severity.value,
                        file_path=str(finding.file_path),
                        line=finding.line,
                        column_number=finding.column,
                        end_line=finding.end_line,
                        end_column=finding.end_column,
                        status="active",
                    )

                    disposition = "new"
                    session.add(stored_finding)

                else:
                    disposition = (
                        "reappeared" if existing.status == "resolved" else "existing"
                    )

                    existing.analyzer = finding.analyzer
                    existing.rule_id = finding.rule_id
                    existing.analyzer_severity = finding.analyzer_severity
                    existing.message = finding.message
                    existing.severity = finding.severity.value
                    existing.file_path = str(finding.file_path)
                    existing.line = finding.line
                    existing.column_number = finding.column
                    existing.end_line = finding.end_line
                    existing.end_column = finding.end_column
                    existing.last_seen_at = now
                    existing.status = "active"

                    stored_finding = existing

                session.add(
                    InvestigationFinding(
                        investigation_id=investigation.id,
                        finding_id=stored_finding.id,
                        disposition=disposition,
                    )
                )

            active_findings = session.scalars(
                select(ORMFinding).where(
                    ORMFinding.repository_id == repository_id,
                    ORMFinding.status == "active",
                )
            ).all()

            for existing in active_findings:
                if existing.fingerprint not in seen_fingerprints:
                    existing.status = "resolved"

            investigation.status = "completed"
            investigation.completed_at = now

        return investigation
