from enum import Enum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvidenceSource(str, Enum):
    """Identify where an evidence item originated."""

    EXISTING_TEST = "existing_test"
    DOCSTRING = "docstring"
    DOCUMENTATION = "documentation"
    EXPLICIT_EXPECTATION = "explicit_expectation"
    CODE_INVARIANT = "code_invariant"


class EvidenceStrength(str, Enum):
    """Describe how strongly an evidence item supports an expectation."""

    AUTHORITATIVE = "authoritative"
    SUPPORTING = "supporting"
    INSUFFICIENT = "insufficient"


class EvidenceItem(BaseModel):
    """Represent one piece of evidence collected during an investigation."""

    model_config = ConfigDict(frozen=True)

    source: EvidenceSource
    strength: EvidenceStrength

    content: str = Field(min_length=1)
    description: str | None = None

    file_path: Path | None = None
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_source_location(self):
        """Validate that source locations are internally consistent."""

        if self.end_line is not None and self.start_line is None:
            raise ValueError("start_line is required when end_line is provided.")

        if (
            self.start_line is not None
            and self.end_line is not None
            and self.end_line < self.start_line
        ):
            raise ValueError("end_line cannot be before start_line.")

        return self


class EvidenceCollection(BaseModel):
    """Group evidence items collected for one investigation."""

    items: list[EvidenceItem] = Field(default_factory=list)

    @property
    def total_items(self) -> int:
        return len(self.items)

    @property
    def has_authoritative_evidence(self) -> bool:
        return any(
            item.strength == EvidenceStrength.AUTHORITATIVE for item in self.items
        )
