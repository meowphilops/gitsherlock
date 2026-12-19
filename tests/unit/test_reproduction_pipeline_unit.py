import pytest

from gitsherlock.evidence.models import (
    EvidenceCollection,
    EvidenceItem,
    EvidenceSource,
    EvidenceStrength,
)
from gitsherlock.reproduction.models import (
    DeveloperExpectation,
    ExpectationStatus,
)
from gitsherlock.reproduction.module_resolver import (
    ModuleResolutionError,
    ResolvedModule,
)
from gitsherlock.reproduction.pipeline import (
    PipelineStatus,
    ReproductionPipeline,
)
from gitsherlock.reproduction.test_generator import (
    GeneratedTest,
    TestGenerationError,
)
from gitsherlock.reproduction.test_runner import (
    ExecutionResult,
    ExecutionStatus,
)
from gitsherlock.reproduction.verdict import InvestigationVerdict


def create_developer_expectation():
    return DeveloperExpectation(
        target_symbol="calculate_total",
        module_path="app.calculator",
        inputs={"price": 100, "quantity": 2},
        expected_output=200,
    )


def create_accepted_collection():
    return EvidenceCollection()


def create_free_form_collection():
    return EvidenceCollection(
        items=[
            EvidenceItem(
                source=EvidenceSource.EXPLICIT_EXPECTATION,
                strength=EvidenceStrength.AUTHORITATIVE,
                content="calculate_total should return the correct total.",
            )
        ]
    )


def create_review_collection():
    return EvidenceCollection(
        items=[
            EvidenceItem(
                source=EvidenceSource.DOCSTRING,
                strength=EvidenceStrength.SUPPORTING,
                content="Calculates the total.",
            )
        ]
    )


def create_resolved_module(repository):
    source_file = repository / "app" / "calculator.py"

    return ResolvedModule(
        source_file=source_file,
        import_root=repository,
        module_path="app.calculator",
        target_symbol="calculate_total",
        target_line=1,
    )


def create_execution_result(status):
    return ExecutionResult(
        status=status,
        exit_code=0 if status == ExecutionStatus.PASSED else 1,
        stdout="",
        stderr="",
        duration_seconds=0.1,
    )


class FakeResolver:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.called = False

    def resolve(self, repository, module_path, target_symbol):
        self.called = True

        if self.error:
            raise self.error

        return self.result


class FakeGenerator:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.called = False

    def generate(self, expectation, resolved_module):
        self.called = True

        if self.error:
            raise self.error

        return self.result


class FakeRunner:
    def __init__(self, result):
        self.result = result
        self.called = False
        self.received_workspace = None

    def run(self, repository, workspace, import_root):
        self.called = True
        self.received_workspace = workspace

        assert workspace.is_dir()
        assert (workspace / "test_generated.py").is_file()

        return self.result


class FakeWorkspace:
    def __init__(self, path):
        self.path = path
        self.written_test = None

    def __enter__(self):
        self.path.mkdir(parents=True, exist_ok=True)
        return self

    def write_test(self, generated):
        self.written_test = generated
        test_path = self.path / generated.filename
        test_path.write_text(generated.content, encoding="utf-8")
        return test_path

    def __exit__(self, exc_type, exc_value, traceback):
        return None


class FakeWorkspaceFactory:
    def __init__(self, path):
        self.workspace = FakeWorkspace(path)

    def __call__(self):
        return self.workspace


def test_unverified_expectation_skips_execution(tmp_path):
    runner = FakeRunner(create_execution_result(ExecutionStatus.PASSED))

    pipeline = ReproductionPipeline(test_runner=runner)

    result = pipeline.run(
        repository=tmp_path,
        collection=EvidenceCollection(),
    )

    assert result.status == PipelineStatus.SKIPPED
    assert result.expectation_decision.status == ExpectationStatus.UNVERIFIED
    assert result.execution_result is None
    assert result.verdict_decision.verdict == InvestigationVerdict.UNVERIFIED
    assert not runner.called


def test_expectation_needing_review_skips_execution(tmp_path):
    runner = FakeRunner(create_execution_result(ExecutionStatus.PASSED))

    pipeline = ReproductionPipeline(test_runner=runner)

    result = pipeline.run(
        repository=tmp_path,
        collection=create_review_collection(),
    )

    assert result.status == PipelineStatus.SKIPPED
    assert result.expectation_decision.status == ExpectationStatus.NEEDS_REVIEW
    assert result.verdict_decision.verdict == InvestigationVerdict.NEEDS_REVIEW
    assert not runner.called


def test_accepted_free_form_expectation_is_unsupported(tmp_path):
    runner = FakeRunner(create_execution_result(ExecutionStatus.PASSED))

    pipeline = ReproductionPipeline(test_runner=runner)

    result = pipeline.run(
        repository=tmp_path,
        collection=create_free_form_collection(),
    )

    assert result.status == PipelineStatus.UNSUPPORTED
    assert result.execution_result is None
    assert result.verdict_decision is None
    assert not runner.called


def test_module_resolution_failure_is_reported(tmp_path):
    resolver = FakeResolver(error=ModuleResolutionError("Module not found."))
    runner = FakeRunner(create_execution_result(ExecutionStatus.PASSED))

    pipeline = ReproductionPipeline(
        module_resolver=resolver,
        test_runner=runner,
    )

    result = pipeline.run(
        repository=tmp_path,
        collection=create_accepted_collection(),
        developer_expectation=create_developer_expectation(),
    )

    assert result.status == PipelineStatus.RESOLUTION_FAILED
    assert "Module not found." in result.reason
    assert resolver.called
    assert not runner.called
    assert result.verdict_decision is None


def test_test_generation_failure_is_reported(tmp_path):
    resolver = FakeResolver(result=create_resolved_module(tmp_path))
    generator = FakeGenerator(error=TestGenerationError("Cannot generate test."))
    runner = FakeRunner(create_execution_result(ExecutionStatus.PASSED))

    pipeline = ReproductionPipeline(
        module_resolver=resolver,
        test_generator=generator,
        test_runner=runner,
    )

    result = pipeline.run(
        repository=tmp_path,
        collection=create_accepted_collection(),
        developer_expectation=create_developer_expectation(),
    )

    assert result.status == PipelineStatus.GENERATION_FAILED
    assert "Cannot generate test." in result.reason
    assert generator.called
    assert not runner.called
    assert result.verdict_decision is None


@pytest.mark.parametrize(
    ("execution_status", "expected_verdict", "expected_pipeline_status"),
    [
        (
            ExecutionStatus.PASSED,
            InvestigationVerdict.NOT_REPRODUCED,
            PipelineStatus.EXECUTED,
        ),
        (
            ExecutionStatus.ASSERTION_FAILED,
            InvestigationVerdict.REPRODUCED,
            PipelineStatus.EXECUTED,
        ),
        (
            ExecutionStatus.TIMED_OUT,
            InvestigationVerdict.EXECUTION_FAILED,
            PipelineStatus.EXECUTED,
        ),
        (
            ExecutionStatus.EXECUTION_ERROR,
            InvestigationVerdict.EXECUTION_FAILED,
            PipelineStatus.EXECUTED,
        ),
        (
            ExecutionStatus.INFRASTRUCTURE_ERROR,
            InvestigationVerdict.EXECUTION_FAILED,
            PipelineStatus.INFRASTRUCTURE_FAILED,
        ),
    ],
)
def test_pipeline_returns_correct_status_and_verdict(
    tmp_path,
    execution_status,
    expected_verdict,
    expected_pipeline_status,
):
    resolver = FakeResolver(result=create_resolved_module(tmp_path))
    generator = FakeGenerator(
        result=GeneratedTest(
            filename="test_generated.py",
            content="def test_generated():\n    assert True\n",
        )
    )
    runner = FakeRunner(create_execution_result(execution_status))

    pipeline = ReproductionPipeline(
        module_resolver=resolver,
        test_generator=generator,
        test_runner=runner,
    )

    result = pipeline.run(
        repository=tmp_path,
        collection=create_accepted_collection(),
        developer_expectation=create_developer_expectation(),
    )

    assert result.status == expected_pipeline_status
    assert result.execution_result.status == execution_status
    assert result.verdict_decision.verdict == expected_verdict
    assert resolver.called
    assert generator.called
    assert runner.called


def test_pipeline_writes_generated_test_to_workspace(tmp_path):
    resolver = FakeResolver(result=create_resolved_module(tmp_path))
    generated_test = GeneratedTest(
        filename="test_generated.py",
        content="def test_generated():\n    assert True\n",
    )
    generator = FakeGenerator(result=generated_test)
    runner = FakeRunner(create_execution_result(ExecutionStatus.PASSED))
    workspace_factory = FakeWorkspaceFactory(tmp_path / "workspace")

    pipeline = ReproductionPipeline(
        module_resolver=resolver,
        test_generator=generator,
        test_runner=runner,
        workspace_factory=workspace_factory,
    )

    result = pipeline.run(
        repository=tmp_path,
        collection=create_accepted_collection(),
        developer_expectation=create_developer_expectation(),
    )

    assert result.status == PipelineStatus.EXECUTED
    assert workspace_factory.workspace.written_test == generated_test
