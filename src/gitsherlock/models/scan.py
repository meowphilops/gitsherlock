from pydantic import BaseModel

from gitsherlock.models.finding import Finding
from gitsherlock.models.repository import RepositoryProfile


class ScanResult(BaseModel):
    repository: RepositoryProfile
    findings: list[Finding]
    analyzer: str = "ruff"

    @property
    def total_findings(self) -> int:
        return len(self.findings)

