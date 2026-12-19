from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from gitsherlock.evidence.models import EvidenceCollection
from gitsherlock.reproduction.expectations import ExpectationEvaluator
from gitsherlock.reproduction.models import (
    DeveloperExpectation,
    ExpectationDecision,
    ExpectationStatus,
)
from gitsherlock.reproduction.module_resolver import (
    ModuleResolutionError,
    ModuleResolver,
)
from gitsherlock.reproduction.test_generator import (
    TestGenerationError,
    TestGenerator,
)
from gitsherlock.reproduction.test_runner import (
    ExecutionResult,
    ExecutionStatus,
    TestRunner,
)
from gitsherlock.reproduction.verdict import (
    VerdictDecision,
    VerdictEngine,
)
from gitsherlock.reproduction.workspace import ReproductionWorkspace


class PipelineStatus(str, Enum):
    """Represent the outcome of the reproduction pipeline."""

    SKIPPED = "skipped"
    UNSUPPORTED = "unsupported"
    RESOLUTION_FAILED = "resolution_failed"
    GENERATION_FAILED = "generation_failed"
    EXECUTED = "executed"
    INFRASTRUCTURE_FAILED = "infrastructure_failed"


@dataclass(frozen=True)
class PipelineResult:
    """Store the complete result of one reproduction investigation."""

    status: PipelineStatus
    reason: str
    expectation_decision: ExpectationDecision
    execution_result: ExecutionResult | None
    verdict_decision: VerdictDecision | None


class ReproductionPipeline:
    """Coordinate expectation evaluation, test generation and execution."""

    def __init__(
        self,
        expectation_evaluator: ExpectationEvaluator | None = None,
        module_resolver: ModuleResolver | None = None,
        test_generator: TestGenerator | None = None,
        test_runner: TestRunner | None = None,
        verdict_engine: VerdictEngine | None = None,
        workspace_factory=ReproductionWorkspace,
    ) -> None:
        self.expectation_evaluator = (
            expectation_evaluator
            if expectation_evaluator is not None
            else ExpectationEvaluator()
        )
        self.module_resolver = (
            module_resolver if module_resolver is not None else ModuleResolver()
        )
        self.test_generator = (
            test_generator if test_generator is not None else TestGenerator()
        )
        self.test_runner = test_runner if test_runner is not None else TestRunner()
        self.verdict_engine = (
            verdict_engine if verdict_engine is not None else VerdictEngine()
        )
        self.workspace_factory = workspace_factory

    def run(
        self,
        repository: Path,
        collection: EvidenceCollection,
        developer_expectation: DeveloperExpectation | None = None,
    ) -> PipelineResult:
        """Run a complete reproduction investigation."""

        repository = Path(repository).resolve()

        expectation_decision = self.expectation_evaluator.evaluate(
            collection,
            developer_expectation,
        )

        if expectation_decision.status != ExpectationStatus.ACCEPTED:
            verdict_decision = self.verdict_engine.evaluate(
                expectation_decision,
                None,
            )

            return PipelineResult(
                status=PipelineStatus.SKIPPED,
                reason=expectation_decision.reason,
                expectation_decision=expectation_decision,
                execution_result=None,
                verdict_decision=verdict_decision,
            )

        accepted_expectation = expectation_decision.developer_expectation

        if accepted_expectation is None:
            return PipelineResult(
                status=PipelineStatus.UNSUPPORTED,
                reason=(
                    "Expected behaviour was accepted, but the current "
                    "test generator requires a structured developer "
                    "expectation to generate an executable test."
                ),
                expectation_decision=expectation_decision,
                execution_result=None,
                verdict_decision=None,
            )

        try:
            resolved_module = self.module_resolver.resolve(
                repository=repository,
                module_path=accepted_expectation.module_path,
                target_symbol=accepted_expectation.target_symbol,
            )
        except ModuleResolutionError as exc:
            return PipelineResult(
                status=PipelineStatus.RESOLUTION_FAILED,
                reason=str(exc),
                expectation_decision=expectation_decision,
                execution_result=None,
                verdict_decision=None,
            )

        try:
            generated_test = self.test_generator.generate(
                expectation=accepted_expectation,
                resolved_module=resolved_module,
            )
        except TestGenerationError as exc:
            return PipelineResult(
                status=PipelineStatus.GENERATION_FAILED,
                reason=str(exc),
                expectation_decision=expectation_decision,
                execution_result=None,
                verdict_decision=None,
            )

        with self.workspace_factory() as workspace:
            workspace.write_test(generated_test)

            execution_result = self.test_runner.run(
                repository=repository,
                workspace=workspace.path,
                import_root=resolved_module.import_root,
            )

        verdict_decision = self.verdict_engine.evaluate(
            expectation_decision,
            execution_result,
        )

        pipeline_status = (
            PipelineStatus.INFRASTRUCTURE_FAILED
            if execution_result.status == ExecutionStatus.INFRASTRUCTURE_ERROR
            else PipelineStatus.EXECUTED
        )

        return PipelineResult(
            status=pipeline_status,
            reason=verdict_decision.reason,
            expectation_decision=expectation_decision,
            execution_result=execution_result,
            verdict_decision=verdict_decision,
        )
