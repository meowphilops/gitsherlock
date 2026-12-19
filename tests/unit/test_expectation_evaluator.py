from gitsherlock.evidence.models import (
    EvidenceCollection,
    EvidenceItem,
    EvidenceSource,
    EvidenceStrength,
)
from gitsherlock.reproduction.expectations import ExpectationEvaluator
from gitsherlock.reproduction.models import (
    DeveloperExpectation,
    ExpectationStatus,
)


def create_evidence(
    source=EvidenceSource.EXPLICIT_EXPECTATION,
    strength=EvidenceStrength.AUTHORITATIVE,
    content="calculate_discount(100, 20) should return 80.",
):
    return EvidenceItem(
        source=source,
        strength=strength,
        content=content,
        description="Test evidence",
    )


def create_developer_expectation():
    return DeveloperExpectation(
        target_symbol="calculate_discount",
        module_path="pricing.discounts",
        inputs={"price": 100, "percentage": 20},
        expected_output=80,
    )


def test_evaluator_returns_unverified_without_evidence():
    decision = ExpectationEvaluator().evaluate(EvidenceCollection())

    assert decision.status == ExpectationStatus.UNVERIFIED
    assert decision.expectation is None
    assert decision.supporting_evidence == []


def test_evaluator_requires_review_for_docstring_evidence():
    evidence = create_evidence(
        source=EvidenceSource.DOCSTRING,
        strength=EvidenceStrength.SUPPORTING,
        content="Return the price after applying a discount.",
    )

    decision = ExpectationEvaluator().evaluate(EvidenceCollection(items=[evidence]))

    assert decision.status == ExpectationStatus.NEEDS_REVIEW
    assert decision.expectation is None
    assert decision.supporting_evidence == [evidence]


def test_evaluator_requires_review_for_existing_test_evidence():
    evidence = create_evidence(
        source=EvidenceSource.EXISTING_TEST,
        strength=EvidenceStrength.SUPPORTING,
        content="assert calculate_discount(100, 20) == 80",
    )

    decision = ExpectationEvaluator().evaluate(EvidenceCollection(items=[evidence]))

    assert decision.status == ExpectationStatus.NEEDS_REVIEW
    assert decision.expectation is None


def test_evaluator_accepts_authoritative_explicit_expectation():
    evidence = create_evidence()

    decision = ExpectationEvaluator().evaluate(EvidenceCollection(items=[evidence]))

    assert decision.status == ExpectationStatus.ACCEPTED
    assert decision.expectation is not None
    assert decision.expectation.statement == evidence.content
    assert decision.supporting_evidence == [evidence]


def test_evaluator_rejects_non_authoritative_explicit_expectation():
    evidence = create_evidence(
        strength=EvidenceStrength.SUPPORTING,
    )

    decision = ExpectationEvaluator().evaluate(EvidenceCollection(items=[evidence]))

    assert decision.status == ExpectationStatus.NEEDS_REVIEW
    assert decision.expectation is None


def test_evaluator_detects_conflicting_expectations():
    first = create_evidence(
        content="calculate_discount(100, 20) should return 80.",
    )
    second = create_evidence(
        content="calculate_discount(100, 20) should return 20.",
    )

    decision = ExpectationEvaluator().evaluate(
        EvidenceCollection(items=[first, second])
    )

    assert decision.status == ExpectationStatus.NEEDS_REVIEW
    assert decision.expectation is None
    assert len(decision.supporting_evidence) == 2


def test_evaluator_accepts_identical_expectations():
    first = create_evidence()
    second = create_evidence(
        content="  calculate_discount(100, 20) should return 80.  ",
    )

    decision = ExpectationEvaluator().evaluate(
        EvidenceCollection(items=[first, second])
    )

    assert decision.status == ExpectationStatus.ACCEPTED
    assert len(decision.supporting_evidence) == 2


def test_evaluator_does_not_accept_documentation_as_authoritative():
    evidence = create_evidence(
        source=EvidenceSource.DOCUMENTATION,
        strength=EvidenceStrength.AUTHORITATIVE,
        content="The function should return a discounted price.",
    )

    decision = ExpectationEvaluator().evaluate(EvidenceCollection(items=[evidence]))

    assert decision.status == ExpectationStatus.NEEDS_REVIEW
    assert decision.expectation is None


def test_evaluator_accepts_structured_developer_expectation():
    developer_expectation = create_developer_expectation()

    decision = ExpectationEvaluator().evaluate(
        EvidenceCollection(),
        developer_expectation=developer_expectation,
    )

    assert decision.status == ExpectationStatus.ACCEPTED
    assert decision.developer_expectation == developer_expectation
    assert decision.developer_expectation.module_path == "pricing.discounts"
    assert decision.expectation.target_symbol == "calculate_discount"
    assert decision.expectation.expected_result == "80"


def test_evaluator_preserves_structured_inputs_and_output():
    developer_expectation = create_developer_expectation()

    decision = ExpectationEvaluator().evaluate(
        EvidenceCollection(),
        developer_expectation=developer_expectation,
    )

    assert decision.developer_expectation.inputs == {
        "price": 100,
        "percentage": 20,
    }
    assert decision.developer_expectation.expected_output == 80
    assert decision.developer_expectation.module_path == "pricing.discounts"


def test_evaluator_requires_review_for_existing_authoritative_expectation():
    evidence = create_evidence(
        content="calculate_discount should return a different result.",
    )
    developer_expectation = create_developer_expectation()

    decision = ExpectationEvaluator().evaluate(
        EvidenceCollection(items=[evidence]),
        developer_expectation=developer_expectation,
    )

    assert decision.status == ExpectationStatus.NEEDS_REVIEW
    assert decision.developer_expectation == developer_expectation
    assert len(decision.supporting_evidence) == 2


def test_evaluator_accepts_developer_expectation_with_supporting_evidence():
    evidence = create_evidence(
        source=EvidenceSource.DOCSTRING,
        strength=EvidenceStrength.SUPPORTING,
        content="Calculate the discounted price.",
    )
    developer_expectation = create_developer_expectation()

    decision = ExpectationEvaluator().evaluate(
        EvidenceCollection(items=[evidence]),
        developer_expectation=developer_expectation,
    )

    assert decision.status == ExpectationStatus.ACCEPTED
    assert decision.developer_expectation == developer_expectation
    assert len(decision.supporting_evidence) == 2
