import json
import shutil
import subprocess
from pathlib import Path

from pydantic import ValidationError

from gitsherlock.analyzers.diagnostic import RuffDiagnostic


class RuffAnalyzerError(Exception):
    """Raised when Ruff cannot execute or return valid diagnostics."""


class RuffAnalyzer:
    def analyze(
        self,
        repository: Path,
        timeout_seconds: float = 30.0,
    ) -> list[RuffDiagnostic]:

        root = repository.resolve()

        if not root.exists():
            raise FileNotFoundError(f"Repository does not exist: {root}")

        if not root.is_dir():
            raise NotADirectoryError(f"Not a directory: {root}")

        if timeout_seconds <= 0:
            raise ValueError("Timeout must be greater than zero.")

        executable = shutil.which("ruff")

        if executable is None:
            raise RuffAnalyzerError(
                "Ruff executable not found. Install GitSherlock "
                "with its runtime dependencies."
            )

        command = [
            executable,
            "check",
            "--output-format",
            "json",
            str(root),
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )

        except subprocess.TimeoutExpired as exc:
            raise RuffAnalyzerError(
                f"Ruff execution timed out after {timeout_seconds} seconds."
            ) from exc

        except OSError as exc:
            raise RuffAnalyzerError(
                f"Could not execute Ruff: {exc}"
            ) from exc

        if result.returncode not in (0, 1):
            raise RuffAnalyzerError(
                f"Ruff exited unexpectedly with code "
                f"{result.returncode}: {result.stderr.strip()}"
            )

        try:
            raw_diagnostics = json.loads(result.stdout)

        except json.JSONDecodeError as exc:
            raise RuffAnalyzerError(
                "Ruff returned invalid JSON output."
            ) from exc

        if not isinstance(raw_diagnostics, list):
            raise RuffAnalyzerError(
                "Expected Ruff diagnostics to be a JSON list."
            )

        try:
            return [
                RuffDiagnostic.model_validate(item)
                for item in raw_diagnostics
            ]

        except ValidationError as exc:
            raise RuffAnalyzerError(
                "Ruff returned diagnostics with an unexpected structure."
            ) from exc
