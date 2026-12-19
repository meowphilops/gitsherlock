import pytest

from gitsherlock.reproduction.models import (
    ExpectationDecision,
    ExpectationStatus,
)
from gitsherlock.reproduction.test_runner import (
    ExecutionResult,
    ExecutionStatus,
)
from gitsherlock.reproduction.verdict import (
    InvestigationVerdict,
    VerdictEngine,
)


def create_expectation_decision(status=ExpectationStatus.ACCEPTED):
    return ExpectationDecision(
        status=status,
        reason="Test expectation decision",
    )


def create_execution_result(status):
    return ExecutionResult(
        status=status,
        exit_code=0 if status == ExecutionStatus.PASSED else 1,
        stdout="",
        stderr="",
        duration_seconds=0.1,
    )


def test_verdict_is_reproduced_when_accepted_expectation_fails():
    decision = VerdictEngine().evaluate(
        create_expectation_decision(),
        create_execution_result(ExecutionStatus.ASSERTION_FAILED),
    )

    assert decision.verdict == InvestigationVerdict.REPRODUCED
    assert decision.execution_status == ExecutionStatus.ASSERTION_FAILED


def test_verdict_is_not_reproduced_when_test_passes():
    decision = VerdictEngine().evaluate(
        create_expectation_decision(),
        create_execution_result(ExecutionStatus.PASSED),
    )

    assert decision.verdict == InvestigationVerdict.NOT_REPRODUCED


@pytest.mark.parametrize(
    "status",
    [
        ExpectationStatus.NEEDS_REVIEW,
        ExpectationStatus.UNVERIFIED,
    ],
)
def test_unaccepted_expectation_never_confirms_bug(status):
    decision = VerdictEngine().evaluate(
        create_expectation_decision(status),
        create_execution_result(ExecutionStatus.ASSERTION_FAILED),
    )

    expected_verdict = (
        InvestigationVerdict.NEEDS_REVIEW
        if status == ExpectationStatus.NEEDS_REVIEW
        else InvestigationVerdict.UNVERIFIED
    )

    assert decision.verdict == expected_verdict


@pytest.mark.parametrize(
    "status",
    [
        ExecutionStatus.TIMED_OUT,
        ExecutionStatus.EXECUTION_ERROR,
        ExecutionStatus.INFRASTRUCTURE_ERROR,
    ],
)
def test_execution_problem_does_not_confirm_bug(status):
    decision = VerdictEngine().evaluate(
        create_expectation_decision(),
        create_execution_result(status),
    )

    assert decision.verdict == InvestigationVerdict.EXECUTION_FAILED


def test_infrastructure_failure_has_specific_verdict_reason():
    decision = VerdictEngine().evaluate(
        create_expectation_decision(),
        create_execution_result(ExecutionStatus.INFRASTRUCTURE_ERROR),
    )

    assert decision.verdict == InvestigationVerdict.EXECUTION_FAILED
    assert "infrastructure" in decision.reason.lower()
    assert decision.execution_status == ExecutionStatus.INFRASTRUCTURE_ERROR


def test_missing_execution_result_is_execution_failed():
    decision = VerdictEngine().evaluate(
        create_expectation_decision(),
        None,
    )

    assert decision.verdict == InvestigationVerdict.EXECUTION_FAILED
    assert decision.execution_status is None


def test_verdict_preserves_expectation_and_execution_status():
    decision = VerdictEngine().evaluate(
        create_expectation_decision(),
        create_execution_result(ExecutionStatus.ASSERTION_FAILED),
    )

    assert decision.expectation_status == ExpectationStatus.ACCEPTED
    assert decision.execution_status == ExecutionStatus.ASSERTION_FAILED
    assert decision.reason
