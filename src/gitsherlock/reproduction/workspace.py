import tempfile
from pathlib import Path
from typing import Self

from gitsherlock.reproduction.test_generator import GeneratedTest


class ReproductionWorkspace:
    """Manage temporary files for a single reproduction investigation."""

    def __init__(self) -> None:
        self._temporary_directory: tempfile.TemporaryDirectory[str] | None = None
        self._path: Path | None = None

    @property
    def path(self) -> Path:
        """Return the active workspace directory."""
        if self._path is None:
            raise RuntimeError("Reproduction workspace is not active.")

        return self._path

    def __enter__(self) -> Self:
        if self._temporary_directory is not None:
            raise RuntimeError("Reproduction workspace is already active.")

        self._temporary_directory = tempfile.TemporaryDirectory(prefix="gitsherlock-")
        self._path = Path(self._temporary_directory.name)

        return self

    def write_test(self, generated: GeneratedTest) -> Path:
        """Write a generated test into the active workspace."""

        if self._temporary_directory is None:
            raise RuntimeError("Reproduction workspace is not active.")

        filename = generated.filename

        if not filename or Path(filename).name != filename or filename in {".", ".."}:
            raise ValueError("Generated test filename must be a plain filename.")

        if not filename.endswith(".py"):
            raise ValueError("Generated test filename must end with .py.")

        test_path = self.path / filename

        if test_path.exists():
            raise ValueError("Generated test file already exists.")

        test_path.write_text(generated.content, encoding="utf-8")

        return test_path

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if self._temporary_directory is not None:
            self._temporary_directory.cleanup()

        self._temporary_directory = None
        self._path = None
