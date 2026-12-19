import json

from gitsherlock.evidence.models import (
    EvidenceCollection,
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


class ExpectationEvaluator:
    """Evaluate whether collected evidence establishes expected behaviour."""

    def evaluate(
        self,
        collection: EvidenceCollection,
        developer_expectation: DeveloperExpectation | None = None,
    ) -> ExpectationDecision:
        """Return a conservative, evidence-backed expectation decision."""

        if developer_expectation is not None:
            return self._evaluate_developer_expectation(
                collection,
                developer_expectation,
            )

        if not collection.items:
            return ExpectationDecision(
                status=ExpectationStatus.UNVERIFIED,
                reason="No evidence was collected to establish expected behaviour.",
            )

        explicit_expectations = [
            item
            for item in collection.items
            if item.source == EvidenceSource.EXPLICIT_EXPECTATION
            and item.strength == EvidenceStrength.AUTHORITATIVE
        ]

        if not explicit_expectations:
            return ExpectationDecision(
                status=ExpectationStatus.NEEDS_REVIEW,
                reason=(
                    "Evidence was found, but no authoritative explicit "
                    "expectation is available."
                ),
                supporting_evidence=collection.items,
            )

        if self._has_conflicting_expectations(explicit_expectations):
            return ExpectationDecision(
                status=ExpectationStatus.NEEDS_REVIEW,
                reason=(
                    "Multiple authoritative explicit expectations conflict. "
                    "Developer clarification is required."
                ),
                supporting_evidence=explicit_expectations,
            )

        selected_expectation = explicit_expectations[0]

        expectation = ExpectedBehavior(
            statement=selected_expectation.content,
        )

        return ExpectationDecision(
            status=ExpectationStatus.ACCEPTED,
            reason=(
                "An authoritative explicit expectation was provided. "
                "Expected behaviour is established."
            ),
            expectation=expectation,
            supporting_evidence=explicit_expectations,
        )

    def _evaluate_developer_expectation(
        self,
        collection: EvidenceCollection,
        developer_expectation: DeveloperExpectation,
    ) -> ExpectationDecision:
        """Evaluate a structured expectation explicitly provided by a developer."""

        developer_evidence = self._create_developer_evidence(developer_expectation)

        existing_authoritative_expectations = [
            item
            for item in collection.items
            if item.source == EvidenceSource.EXPLICIT_EXPECTATION
            and item.strength == EvidenceStrength.AUTHORITATIVE
        ]

        all_evidence = [*collection.items, developer_evidence]

        if existing_authoritative_expectations:
            return ExpectationDecision(
                status=ExpectationStatus.NEEDS_REVIEW,
                reason=(
                    "A structured developer expectation and existing "
                    "authoritative free-form expectations require manual "
                    "reconciliation."
                ),
                developer_expectation=developer_expectation,
                supporting_evidence=all_evidence,
            )

        expected_output = json.dumps(
            developer_expectation.expected_output,
            sort_keys=True,
        )
        serialized_inputs = json.dumps(
            developer_expectation.inputs,
            sort_keys=True,
        )

        statement = (
            f"Developer expects {developer_expectation.target_symbol} "
            f"with inputs {serialized_inputs} to return {expected_output}."
        )

        expectation = ExpectedBehavior(
            statement=statement,
            expected_result=expected_output,
            target_symbol=developer_expectation.target_symbol,
        )

        return ExpectationDecision(
            status=ExpectationStatus.ACCEPTED,
            reason=(
                "A structured expectation was explicitly provided by the "
                "developer. Expected behaviour is established."
            ),
            expectation=expectation,
            developer_expectation=developer_expectation,
            supporting_evidence=all_evidence,
        )

    @staticmethod
    def _create_developer_evidence(
        expectation: DeveloperExpectation,
    ) -> EvidenceItem:
        """Represent structured developer input as authoritative evidence."""

        serialized_inputs = json.dumps(expectation.inputs, sort_keys=True)
        expected_output = json.dumps(
            expectation.expected_output,
            sort_keys=True,
        )

        return EvidenceItem(
            source=EvidenceSource.EXPLICIT_EXPECTATION,
            strength=EvidenceStrength.AUTHORITATIVE,
            content=(
                f"Developer expects {expectation.target_symbol} "
                f"with inputs {serialized_inputs} to return {expected_output}."
            ),
            description="Structured developer-provided expectation",
        )

    @staticmethod
    def _has_conflicting_expectations(
        expectations: list[EvidenceItem],
    ) -> bool:
        """Check whether explicit expectation statements disagree."""

        normalized_statements = {
            " ".join(item.content.split()).casefold() for item in expectations
        }

        return len(normalized_statements) > 1
