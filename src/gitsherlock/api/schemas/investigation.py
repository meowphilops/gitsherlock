from datetime import datetime

from pydantic import BaseModel, ConfigDict


class InvestigationCreate(BaseModel):
    repository_id: int


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    fingerprint: str
    analyzer: str
    rule_id: str
    severity: str
    message: str
    file_path: str
    line: int
    column_number: int | None
    end_line: int | None
    end_column: int | None
    first_seen_at: datetime
    last_seen_at: datetime
    status: str


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    repository_id: int
    started_at: datetime
    completed_at: datetime | None
    status: str
    failure_reason: str | None


class InvestigationFindingResponse(BaseModel):
    disposition: str
    finding: FindingResponse
