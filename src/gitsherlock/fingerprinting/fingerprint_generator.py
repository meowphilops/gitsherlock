
import hashlib
import json
from pathlib import Path

from gitsherlock.models.finding import Finding


class FingerprintGenerator:
    """Generate deterministic fingerprints for findings."""

    def generate(
        self,
        finding: Finding,
        repository: Path,
    ) -> str:
        root = repository.resolve()
        source_path = (root / finding.file_path).resolve()

        try:
            source_path.relative_to(root)
        except ValueError as exc:
            raise ValueError(
                "Finding source file is outside the repository."
            ) from exc

        if not source_path.is_file():
            raise FileNotFoundError(
                f"Finding source file does not exist: {finding.file_path}"
            )

        lines = source_path.read_text(
            encoding="utf-8"
        ).splitlines()

        if finding.line > len(lines):
            raise ValueError(
                "Finding line number exceeds source file length."
            )

        source_line = " ".join(lines[finding.line - 1].split())

        identity = {
            "analyzer": finding.analyzer,
            "rule_id": finding.rule_id,
            "file_path": finding.file_path.as_posix(),
            "message": " ".join(finding.message.split()),
            "source_line": source_line,
        }

        canonical_data = json.dumps(
            identity,
            sort_keys=True,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            canonical_data.encode("utf-8")
        ).hexdigest()

