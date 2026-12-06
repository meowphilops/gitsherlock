
from pathlib import Path

import pytest

from gitsherlock.fingerprinting.fingerprint_generator import (
    FingerprintGenerator,
)
from gitsherlock.models.finding import Finding


def create_finding(line: int = 1) -> Finding:
    return Finding(
        finding_id="GS-001",
        fingerprint="placeholder",
        analyzer="ruff",
        rule_id="F401",
        analyzer_severity="error",
        message="Unused import",
        file_path=Path("app/example.py"),
        line=line,
        column=8,
    )


def test_generates_deterministic_fingerprint(tmp_path):
    source = tmp_path / "app" / "example.py"
    source.parent.mkdir()
    source.write_text("import os\n")

    generator = FingerprintGenerator()
    finding = create_finding()

    first = generator.generate(finding, tmp_path)
    second = generator.generate(finding, tmp_path)

    assert first == second
    assert len(first) == 64



def test_fingerprint_does_not_depend_on_line_number(tmp_path):
    source = tmp_path / "app" / "example.py"
    source.parent.mkdir()

    generator = FingerprintGenerator()

    source.write_text("import os\n")
    first = generator.generate(create_finding(1), tmp_path)

    # An unrelated line is inserted above the same finding.
    source.write_text("x = 1\nimport os\n")
    second = generator.generate(create_finding(2), tmp_path)

    assert first == second



def test_fingerprint_changes_when_source_line_changes(tmp_path):
    source = tmp_path / "app" / "example.py"
    source.parent.mkdir()
    source.write_text("import os\n")

    generator = FingerprintGenerator()
    finding = create_finding()

    first = generator.generate(finding, tmp_path)

    source.write_text("import sys\n")
    second = generator.generate(finding, tmp_path)

    assert first != second


def test_rejects_source_outside_repository(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    outside = tmp_path / "outside.py"
    outside.write_text("import os\n")

    finding = Finding(
        finding_id="GS-002",
        fingerprint="placeholder",
        analyzer="ruff",
        rule_id="F401",
        message="Unused import",
        file_path=Path("../outside.py"),
        line=1,
    )

    with pytest.raises(ValueError):
        FingerprintGenerator().generate(finding, repository)


def test_rejects_invalid_line_number(tmp_path):
    source = tmp_path / "app" / "example.py"
    source.parent.mkdir()
    source.write_text("import os\n")

    generator = FingerprintGenerator()

    with pytest.raises(ValueError):
        generator.generate(create_finding(5), tmp_path)

