from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class SourceLocation(BaseModel):
    row: int = Field(ge=1)
    column: int = Field(ge=1)


class RuffDiagnostic(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: str
    message: str
    filename: Path

    location: SourceLocation
    end_location: SourceLocation | None = None

    severity: str
