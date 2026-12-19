import ast
from pathlib import Path
from typing import ClassVar

from gitsherlock.evidence.models import (
    EvidenceCollection,
    EvidenceItem,
    EvidenceSource,
    EvidenceStrength,
)


class EvidenceCollector:
    """Collect existing tests, Python docstrings, and Markdown documentation."""

    MAX_FILE_SIZE = 256 * 1024

    EXCLUDED_DIRECTORIES: ClassVar[set[str]] = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "node_modules",
    }

    DOCUMENTATION_FILES: ClassVar[set[str]] = {
        "README.md",
        "CONTRIBUTING.md",
    }

    def collect(self, repository: Path) -> EvidenceCollection:
        """Collect evidence from a repository without modifying its files."""

        root = Path(repository).expanduser().resolve(strict=True)

        if not root.is_dir():
            raise NotADirectoryError("Repository path must be a directory.")

        collection = EvidenceCollection()

        for source_file in self._python_files(root):
            collection.items.extend(self._collect_python_evidence(source_file, root))

        for documentation_file in self._documentation_files(root):
            collection.items.extend(
                self._collect_documentation(documentation_file, root)
            )

        return collection

    def _python_files(self, root: Path):
        """Yield eligible Python files while excluding generated directories."""

        for source_file in root.rglob("*.py"):
            if self._is_eligible_file(source_file, root):
                yield source_file

    def _documentation_files(self, root: Path):
        """Yield README and Markdown files inside the docs directory."""

        candidates = [
            path for name in self.DOCUMENTATION_FILES if (path := root / name).exists()
        ]

        docs_directory = root / "docs"
        if docs_directory.is_dir():
            candidates.extend(docs_directory.rglob("*.md"))

        for documentation_file in candidates:
            if self._is_eligible_file(documentation_file, root):
                yield documentation_file

    def _is_eligible_file(self, file_path: Path, root: Path) -> bool:
        """Reject files outside the repository and oversized files."""

        try:
            resolved_path = file_path.resolve(strict=True)

            if not resolved_path.is_relative_to(root):
                return False

            if not resolved_path.is_file():
                return False

            if file_path.is_symlink():
                return False

            if any(
                part in self.EXCLUDED_DIRECTORIES
                for part in file_path.relative_to(root).parts
            ):
                return False

            return resolved_path.stat().st_size <= self.MAX_FILE_SIZE

        except (OSError, ValueError):
            return False

    def _collect_python_evidence(
        self,
        source_file: Path,
        root: Path,
    ) -> list[EvidenceItem]:
        """Extract Python docstrings and existing test functions."""

        try:
            source = source_file.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (OSError, UnicodeDecodeError, SyntaxError):
            return []

        relative_path = source_file.relative_to(root)
        evidence: list[EvidenceItem] = []

        for node in ast.walk(tree):
            if not isinstance(
                node,
                (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                continue

            docstring = ast.get_docstring(node)

            if docstring:
                start_line = node.body[0].lineno
                end_line = node.body[0].end_lineno

                evidence.append(
                    EvidenceItem(
                        source=EvidenceSource.DOCSTRING,
                        strength=EvidenceStrength.SUPPORTING,
                        content=docstring,
                        file_path=relative_path,
                        start_line=start_line,
                        end_line=end_line,
                        description="Python docstring",
                    )
                )

            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
                and self._is_test_file(relative_path)
            ):
                evidence.append(
                    EvidenceItem(
                        source=EvidenceSource.EXISTING_TEST,
                        strength=EvidenceStrength.SUPPORTING,
                        content=ast.get_source_segment(source, node) or node.name,
                        file_path=relative_path,
                        start_line=node.lineno,
                        end_line=node.end_lineno,
                        description=f"Existing test function: {node.name}",
                    )
                )

        return evidence

    def _collect_documentation(
        self,
        documentation_file: Path,
        root: Path,
    ) -> list[EvidenceItem]:
        """Collect non-empty Markdown paragraphs, excluding headings."""

        try:
            lines = documentation_file.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return []

        relative_path = documentation_file.relative_to(root)
        evidence: list[EvidenceItem] = []

        paragraph_lines: list[str] = []
        paragraph_start: int | None = None

        def save_paragraph(end_line: int) -> None:
            if not paragraph_lines or paragraph_start is None:
                return

            content = "\n".join(paragraph_lines).strip()

            if content:
                evidence.append(
                    EvidenceItem(
                        source=EvidenceSource.DOCUMENTATION,
                        strength=EvidenceStrength.SUPPORTING,
                        content=content,
                        file_path=relative_path,
                        start_line=paragraph_start,
                        end_line=end_line,
                        description="Markdown documentation",
                    )
                )

        for line_number, line in enumerate(lines, start=1):
            stripped_line = line.strip()

            if not stripped_line or stripped_line.startswith("#"):
                save_paragraph(line_number - 1)
                paragraph_lines = []
                paragraph_start = None
                continue

            if paragraph_start is None:
                paragraph_start = line_number

            paragraph_lines.append(line)

        save_paragraph(len(lines))

        return evidence

    @staticmethod
    def _is_test_file(file_path: Path) -> bool:
        """Identify conventional pytest test files."""

        return file_path.name.startswith("test_") or file_path.name.endswith("_test.py")
