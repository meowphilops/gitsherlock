from dataclasses import dataclass
from enum import Enum

from gitsherlock.reproduction.models import (
    ExpectationDecision,
    ExpectationStatus,
)
from gitsherlock.reproduction.test_runner import (
    ExecutionResult,
    ExecutionStatus,
)


class InvestigationVerdict(str, Enum):
    """Represent the final outcome of a bug investigation."""

    REPRODUCED = "reproduced"
    NOT_REPRODUCED = "not_reproduced"
    NEEDS_REVIEW = "needs_review"
    EXECUTION_FAILED = "execution_failed"
    UNVERIFIED = "unverified"


@dataclass(frozen=True)
class VerdictDecision:
    """Store the final verdict and its supporting context."""

    verdict: InvestigationVerdict
    reason: str
    expectation_status: ExpectationStatus
    execution_status: ExecutionStatus | None


class VerdictEngine:
    """Determine an investigation verdict from expectation and execution."""

    def evaluate(
        self,
        expectation_decision: ExpectationDecision,
        execution_result: ExecutionResult | None,
    ) -> VerdictDecision:
        """Evaluate the final outcome without overstating bug confirmation."""

        expectation_status = expectation_decision.status
        execution_status = (
            execution_result.status if execution_result is not None else None
        )

        if expectation_status == ExpectationStatus.NEEDS_REVIEW:
            return VerdictDecision(
                verdict=InvestigationVerdict.NEEDS_REVIEW,
                reason=(
                    "Expected behaviour requires manual review. "
                    "Execution results cannot establish a confirmed bug."
                ),
                expectation_status=expectation_status,
                execution_status=execution_status,
            )

        if expectation_status == ExpectationStatus.UNVERIFIED:
            return VerdictDecision(
                verdict=InvestigationVerdict.UNVERIFIED,
                reason=(
                    "Expected behaviour has not been established. "
                    "A bug cannot be confirmed."
                ),
                expectation_status=expectation_status,
                execution_status=execution_status,
            )

        if execution_result is None:
            return VerdictDecision(
                verdict=InvestigationVerdict.EXECUTION_FAILED,
                reason=(
                    "Expected behaviour was established, but no execution "
                    "result is available."
                ),
                expectation_status=expectation_status,
                execution_status=None,
            )

        if execution_status == ExecutionStatus.ASSERTION_FAILED:
            return VerdictDecision(
                verdict=InvestigationVerdict.REPRODUCED,
                reason=(
                    "The generated test failed against an accepted "
                    "expectation. The suspected behaviour was reproduced."
                ),
                expectation_status=expectation_status,
                execution_status=execution_status,
            )

        if execution_status == ExecutionStatus.PASSED:
            return VerdictDecision(
                verdict=InvestigationVerdict.NOT_REPRODUCED,
                reason=(
                    "The generated test passed against the accepted "
                    "expectation. The suspected behaviour was not reproduced."
                ),
                expectation_status=expectation_status,
                execution_status=execution_status,
            )

        if execution_status == ExecutionStatus.INFRASTRUCTURE_ERROR:
            return VerdictDecision(
                verdict=InvestigationVerdict.EXECUTION_FAILED,
                reason=(
                    "Execution infrastructure failed. The reproduction "
                    "test could not run reliably, so no confirmed bug "
                    "verdict can be issued."
                ),
                expectation_status=expectation_status,
                execution_status=execution_status,
            )

        return VerdictDecision(
            verdict=InvestigationVerdict.EXECUTION_FAILED,
            reason=(
                "The reproduction test could not complete successfully. "
                "No confirmed bug verdict can be issued."
            ),
            expectation_status=expectation_status,
            execution_status=execution_status,
        )
