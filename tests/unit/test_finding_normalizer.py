from pathlib import Path

import pytest

from gitsherlock.analyzers.diagnostic import (
    RuffDiagnostic,
    SourceLocation,
)
from gitsherlock.models.finding import Severity
from gitsherlock.normalization.finding_normalizer import (
    FindingNormalizationError,
    FindingNormalizer,
)


def test_normalizes_ruff_diagnostic(tmp_path):
    source_file = tmp_path / "app" / "example.py"
    source_file.parent.mkdir()
    source_file.write_text("import os\n")

    diagnostic = RuffDiagnostic(
        code="F401",
        message="Unused import",
        filename=source_file,
        location=SourceLocation(row=1, column=8),
        severity="error",
    )

    finding = FindingNormalizer().normalize_ruff(
        diagnostic=diagnostic,
        repository=tmp_path,
        finding_id="GS-001",
        fingerprint="abc123",
    )

    assert finding.finding_id == "GS-001"
    assert finding.file_path == Path("app/example.py")
    assert finding.rule_id == "F401"
    assert finding.analyzer_severity == "error"
    assert finding.severity == Severity.UNKNOWN


def test_rejects_file_outside_repository(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    outside_file = tmp_path / "outside.py"
    outside_file.write_text("print('outside')\n")

    diagnostic = RuffDiagnostic(
        code="F401",
        message="Unused import",
        filename=outside_file,
        location=SourceLocation(row=1, column=1),
        severity="error",
    )

    with pytest.raises(FindingNormalizationError):
        FindingNormalizer().normalize_ruff(
            diagnostic,
            repository,
            "GS-002",
            "def456",
        )


def test_rejects_missing_source_file(tmp_path):
    missing_file = tmp_path / "missing.py"

    diagnostic = RuffDiagnostic(
        code="F401",
        message="Unused import",
        filename=missing_file,
        location=SourceLocation(row=1, column=1),
        severity="error",
    )

    with pytest.raises(FindingNormalizationError):
        FindingNormalizer().normalize_ruff(
            diagnostic,
            tmp_path,
            "GS-003",
            "ghi789",
        )
