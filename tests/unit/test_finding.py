from pathlib import Path

import pytest
from pydantic import ValidationError

from gitsherlock.models.finding import Finding, Severity


def test_creates_valid_finding():
    finding = Finding(
        finding_id="GS-001",
        fingerprint="abc123",
        analyzer="ruff",
        rule_id="B006",
        message="Mutable default argument detected",
        file_path=Path("app/example.py"),
        line=10,
    )

    assert finding.finding_id == "GS-001"
    assert finding.rule_id == "B006"
    assert finding.severity == Severity.UNKNOWN


def test_rejects_invalid_line_number():
    with pytest.raises(ValidationError):
        Finding(
            finding_id="GS-002",
            fingerprint="xyz789",
            analyzer="ruff",
            rule_id="B006",
            message="Test finding",
            file_path=Path("app/example.py"),
            line=0,
        )


def test_accepts_explicit_severity():
    finding = Finding(
        finding_id="GS-003",
        fingerprint="def456",
        analyzer="ruff",
        rule_id="B006",
        message="Mutable default argument detected",
        severity=Severity.HIGH,
        file_path=Path("app/example.py"),
        line=12,
    )

    assert finding.severity == Severity.HIGH
