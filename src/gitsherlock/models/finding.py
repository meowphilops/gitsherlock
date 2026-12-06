from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field


class Severity(str, Enum):
    UNKNOWN = "unknown"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Finding(BaseModel):
    finding_id: str
    fingerprint: str

    analyzer: str
    rule_id: str
    analyzer_severity: str | None = None

    message: str
    severity: Severity = Severity.UNKNOWN

    file_path: Path
    line: int = Field(ge=1)
    column: int | None = Field(default=None, ge=1)

    end_line: int | None = Field(default=None, ge=1)
    end_column: int | None = Field(default=None, ge=1)
