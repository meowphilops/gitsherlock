import keyword
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from gitsherlock.evidence.models import EvidenceItem


class ExpectationStatus(str, Enum):
    """Represent whether expected behaviour has been established."""

    ACCEPTED = "accepted"
    NEEDS_REVIEW = "needs_review"
    UNVERIFIED = "unverified"


class DeveloperExpectation(BaseModel):
    """Represent an expected result explicitly provided by a developer."""

    model_config = ConfigDict(frozen=True)

    target_symbol: str = Field(min_length=1)
    module_path: str = Field(min_length=1)
    inputs: dict[str, JsonValue] = Field(default_factory=dict)
    expected_output: JsonValue

    @field_validator("target_symbol")
    @classmethod
    def validate_target_symbol(cls, value: str) -> str:
        """Ensure the target symbol is a valid Python identifier."""

        if not value.isidentifier() or keyword.iskeyword(value):
            raise ValueError("target_symbol must be a valid Python identifier.")

        return value

    @field_validator("module_path")
    @classmethod
    def validate_module_path(cls, value: str) -> str:
        """Ensure every module path component is a valid Python identifier."""

        parts = value.split(".")

        if any(not part.isidentifier() or keyword.iskeyword(part) for part in parts):
            raise ValueError("module_path must be a valid dotted Python module path.")

        return value


class ExpectedBehavior(BaseModel):
    """Describe the behaviour that the target code is expected to satisfy."""

    model_config = ConfigDict(frozen=True)

    statement: str = Field(min_length=1)
    expected_result: str | None = None
    target_symbol: str | None = None


class ExpectationDecision(BaseModel):
    """Represent the evaluator's decision and its supporting evidence."""

    model_config = ConfigDict(frozen=True)

    status: ExpectationStatus
    reason: str = Field(min_length=1)

    expectation: ExpectedBehavior | None = None
    developer_expectation: DeveloperExpectation | None = None

    supporting_evidence: list[EvidenceItem] = Field(default_factory=list)
