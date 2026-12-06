from pathlib import Path

from gitsherlock.analyzers.diagnostic import RuffDiagnostic
from gitsherlock.models.finding import Finding, Severity


class FindingNormalizationError(Exception):
    """Raised when a diagnostic cannot be normalized."""


class FindingNormalizer:
    def normalize_ruff(
        self,
        diagnostic: RuffDiagnostic,
        repository: Path,
        finding_id: str,
        fingerprint: str,
    ) -> Finding:
        root = repository.resolve()
        source_path = diagnostic.filename.resolve()

        try:
            relative_path = source_path.relative_to(root)
        except ValueError as exc:
            raise FindingNormalizationError(
                "Diagnostic file is outside the target repository."
            ) from exc

        if not source_path.is_file():
            raise FindingNormalizationError(
                f"Diagnostic source file does not exist: {relative_path}"
            )

        return Finding(
            finding_id=finding_id,
            fingerprint=fingerprint,
            analyzer="ruff",
            rule_id=diagnostic.code,
            analyzer_severity=diagnostic.severity,
            message=diagnostic.message,
            severity=Severity.UNKNOWN,
            file_path=relative_path,
            line=diagnostic.location.row,
            column=diagnostic.location.column,
            end_line=(
                diagnostic.end_location.row
                if diagnostic.end_location
                else None
            ),
            end_column=(
                diagnostic.end_location.column
                if diagnostic.end_location
                else None
            ),
        )
