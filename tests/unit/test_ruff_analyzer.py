import json
import subprocess

import pytest

from gitsherlock.analyzers.ruff import (
    RuffAnalyzer,
    RuffAnalyzerError,
)


def test_parses_diagnostics_with_exit_code_one(tmp_path, monkeypatch):
    payload = [
        {
            "code": "I001",
            "message": "Import block is unsorted",
            "filename": str(tmp_path / "example.py"),
            "location": {"row": 2, "column": 1},
            "end_location": {"row": 5, "column": 1},
            "severity": "error",
            "fix": {
                "applicability": "safe",
                "edits": [],
                "message": "Organize imports",
            },
        }
    ]

    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.shutil.which",
        lambda _: "/fake/ruff",
    )

    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args,
            returncode=1,
            stdout=json.dumps(payload),
            stderr="",
        ),
    )

    diagnostics = RuffAnalyzer().analyze(tmp_path)

    assert len(diagnostics) == 1
    assert diagnostics[0].code == "I001"
    assert diagnostics[0].location.row == 2
    assert diagnostics[0].fix["message"] == "Organize imports"


def test_returns_empty_list_when_no_findings(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.shutil.which",
        lambda _: "/fake/ruff",
    )

    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout="[]",
            stderr="",
        ),
    )

    diagnostics = RuffAnalyzer().analyze(tmp_path)

    assert diagnostics == []


def test_raises_error_for_unexpected_exit_code(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.shutil.which",
        lambda _: "/fake/ruff",
    )

    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args,
            returncode=2,
            stdout="",
            stderr="Invalid configuration",
        ),
    )

    with pytest.raises(RuffAnalyzerError):
        RuffAnalyzer().analyze(tmp_path)


def test_raises_error_when_ruff_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.shutil.which",
        lambda _: None,
    )

    with pytest.raises(RuffAnalyzerError, match="Ruff executable not found"):
        RuffAnalyzer().analyze(tmp_path)


def test_raises_error_on_timeout(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.shutil.which",
        lambda _: "/fake/ruff",
    )

    def raise_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="ruff", timeout=1)

    monkeypatch.setattr(
        "gitsherlock.analyzers.ruff.subprocess.run",
        raise_timeout,
    )

    with pytest.raises(RuffAnalyzerError, match="timed out"):
        RuffAnalyzer().analyze(tmp_path)
