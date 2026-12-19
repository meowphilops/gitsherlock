import pytest
from pydantic import ValidationError

from gitsherlock.evidence.models import (
    EvidenceItem,
    EvidenceSource,
    EvidenceStrength,
)
from gitsherlock.reproduction.models import (
    DeveloperExpectation,
    ExpectationDecision,
    ExpectationStatus,
    ExpectedBehavior,
)


def create_evidence():
    return EvidenceItem(
        source=EvidenceSource.EXPLICIT_EXPECTATION,
        strength=EvidenceStrength.AUTHORITATIVE,
        content="calculate_discount(100, 20) should return 80.",
        description="Developer-provided expectation",
    )


def test_expected_behavior_stores_statement_and_result():
    expectation = ExpectedBehavior(
        statement="The function should return the price after discount.",
        expected_result="80",
        target_symbol="calculate_discount",
    )

    assert expectation.statement.startswith("The function")
    assert expectation.expected_result == "80"
    assert expectation.target_symbol == "calculate_discount"


def test_expectation_decision_stores_accepted_status():
    evidence = create_evidence()

    expectation = ExpectedBehavior(
        statement="A 20% discount on 100 should produce 80.",
        expected_result="80",
        target_symbol="calculate_discount",
    )

    decision = ExpectationDecision(
        status=ExpectationStatus.ACCEPTED,
        reason="An explicit developer-provided expectation is available.",
        expectation=expectation,
        supporting_evidence=[evidence],
    )

    assert decision.status == ExpectationStatus.ACCEPTED
    assert decision.expectation.expected_result == "80"
    assert len(decision.supporting_evidence) == 1


def test_expectation_decision_can_represent_needs_review():
    decision = ExpectationDecision(
        status=ExpectationStatus.NEEDS_REVIEW,
        reason="Documentation suggests behaviour but does not establish an exact result.",
    )

    assert decision.status == ExpectationStatus.NEEDS_REVIEW
    assert decision.expectation is None


def test_expectation_decision_can_represent_unverified():
    decision = ExpectationDecision(
        status=ExpectationStatus.UNVERIFIED,
        reason="No reliable expected behaviour was found.",
    )

    assert decision.status == ExpectationStatus.UNVERIFIED
    assert decision.supporting_evidence == []


def test_expected_behavior_is_immutable():
    expectation = ExpectedBehavior(
        statement="Expected result should be 80.",
    )

    with pytest.raises(ValidationError):
        expectation.statement = "Expected result should be 100."


def test_expectation_decision_is_immutable():
    decision = ExpectationDecision(
        status=ExpectationStatus.UNVERIFIED,
        reason="No reliable expectation.",
    )

    with pytest.raises(ValidationError):
        decision.status = ExpectationStatus.ACCEPTED


def test_expected_behavior_rejects_empty_statement():
    with pytest.raises(ValidationError):
        ExpectedBehavior(statement="")


def test_developer_expectation_stores_structured_data():
    expectation = DeveloperExpectation(
        target_symbol="calculate_discount",
        module_path="pricing.discounts",
        inputs={"price": 100, "percentage": 20},
        expected_output=80,
    )

    assert expectation.target_symbol == "calculate_discount"
    assert expectation.module_path == "pricing.discounts"
    assert expectation.inputs == {"price": 100, "percentage": 20}
    assert expectation.expected_output == 80


def test_developer_expectation_defaults_to_empty_inputs():
    expectation = DeveloperExpectation(
        target_symbol="get_status",
        module_path="health.status",
        expected_output="healthy",
    )

    assert expectation.inputs == {}


def test_developer_expectation_supports_json_values():
    expectation = DeveloperExpectation(
        target_symbol="process_data",
        module_path="processing.data",
        inputs={
            "name": "Priyanka",
            "active": True,
            "scores": [80, 90],
            "metadata": {"verified": True},
        },
        expected_output=None,
    )

    assert expectation.inputs["name"] == "Priyanka"
    assert expectation.inputs["active"] is True
    assert expectation.inputs["scores"] == [80, 90]
    assert expectation.inputs["metadata"] == {"verified": True}
    assert expectation.expected_output is None


def test_developer_expectation_rejects_empty_target_symbol():
    with pytest.raises(ValidationError):
        DeveloperExpectation(
            target_symbol="",
            module_path="pricing.discounts",
            expected_output=80,
        )


def test_developer_expectation_requires_expected_output():
    with pytest.raises(ValidationError):
        DeveloperExpectation(
            target_symbol="calculate_discount",
            module_path="pricing.discounts",
        )


def test_developer_expectation_is_immutable():
    expectation = DeveloperExpectation(
        target_symbol="calculate_discount",
        module_path="pricing.discounts",
        inputs={"price": 100},
        expected_output=80,
    )

    with pytest.raises(ValidationError):
        expectation.target_symbol = "another_function"


def test_developer_expectation_rejects_invalid_target_symbol():
    with pytest.raises(ValidationError):
        DeveloperExpectation(
            target_symbol="calculate_discount()",
            module_path="pricing.discounts",
            expected_output=80,
        )


def test_developer_expectation_rejects_invalid_module_path():
    with pytest.raises(ValidationError):
        DeveloperExpectation(
            target_symbol="calculate_discount",
            module_path="pricing..discounts",
            expected_output=80,
        )


def test_developer_expectation_rejects_python_keyword_as_module():
    with pytest.raises(ValidationError):
        DeveloperExpectation(
            target_symbol="calculate_discount",
            module_path="pricing.class",
            expected_output=80,
        )
