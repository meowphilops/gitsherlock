from pathlib import Path

import pytest

from gitsherlock.analyzers.diagnostic import (
    RuffDiagnostic,
    SourceLocation,
)
from gitsherlock.analyzers.ruff import RuffAnalyzerError
from gitsherlock.scanning.orchestrator import ScanOrchestrator


class FakeRuffAnalyzer:
    def __init__(self, diagnostics):
        self.diagnostics = diagnostics
        self.received_timeout = None

    def analyze(self, repository, timeout_seconds=30.0):
        self.received_timeout = timeout_seconds
        return self.diagnostics


def create_diagnostic(
    source_file: Path,
    rule_id: str = "F401",
    line: int = 1,
) -> RuffDiagnostic:
    return RuffDiagnostic(
        code=rule_id,
        message="Unused import",
        filename=source_file,
        location=SourceLocation(row=line, column=8),
        severity="error",
    )


def test_scan_returns_normalized_findings(tmp_path):
    source_file = tmp_path / "example.py"
    source_file.write_text(
        "import os\n"
        "import sys\n"
    )

    diagnostics = [
        create_diagnostic(source_file, "F401", 1),
        create_diagnostic(source_file, "F401", 2),
    ]

    analyzer = FakeRuffAnalyzer(diagnostics)
    result = ScanOrchestrator(analyzer=analyzer).scan(tmp_path)

    assert result.repository.project_name == tmp_path.name
    assert result.analyzer == "ruff"
    assert result.total_findings == 2

    assert result.findings[0].file_path == Path("example.py")
    assert result.findings[1].file_path == Path("example.py")

    assert all(
        finding.fingerprint
        for finding in result.findings
    )
    assert all(
        finding.finding_id.startswith("GS-")
        for finding in result.findings
    )


def test_scan_returns_empty_result_when_no_findings(tmp_path):
    analyzer = FakeRuffAnalyzer([])

    result = ScanOrchestrator(analyzer=analyzer).scan(tmp_path)

    assert result.total_findings == 0
    assert result.findings == []


def test_scan_passes_timeout_to_analyzer(tmp_path):
    analyzer = FakeRuffAnalyzer([])

    ScanOrchestrator(analyzer=analyzer).scan(
        tmp_path,
        timeout_seconds=12.0,
    )

    assert analyzer.received_timeout == 12.0


def test_scan_propagates_analyzer_errors(tmp_path):
    class FailingAnalyzer:
        def analyze(self, repository, timeout_seconds=30.0):
            raise RuffAnalyzerError("Ruff execution failed.")

    with pytest.raises(RuffAnalyzerError):
        ScanOrchestrator(
            analyzer=FailingAnalyzer()
        ).scan(tmp_path)

