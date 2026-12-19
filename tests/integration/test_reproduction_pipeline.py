import shutil
import subprocess

import pytest

from gitsherlock.evidence.models import EvidenceCollection
from gitsherlock.reproduction.models import DeveloperExpectation
from gitsherlock.reproduction.module_resolver import ModuleResolver
from gitsherlock.reproduction.pipeline import (
    PipelineStatus,
    ReproductionPipeline,
)
from gitsherlock.reproduction.test_generator import TestGenerator
from gitsherlock.reproduction.test_runner import (
    ExecutionStatus,
    TestRunner,
)
from gitsherlock.reproduction.verdict import InvestigationVerdict
from gitsherlock.reproduction.workspace import ReproductionWorkspace


@pytest.fixture(autouse=True)
def require_docker_image():
    """Skip integration tests when Docker or the runner image is unavailable."""

    if shutil.which("docker") is None:
        pytest.skip("Docker is not installed.")

    result = subprocess.run(
        ["docker", "image", "inspect", TestRunner.IMAGE],
        capture_output=True,
        check=False,
    )

    if result.returncode != 0:
        pytest.skip("GitSherlock runner image is not available.")


@pytest.mark.parametrize(
    ("expected_output", "expected_status"),
    [
        (5, ExecutionStatus.PASSED),
        (6, ExecutionStatus.ASSERTION_FAILED),
    ],
)
def test_reproduction_pipeline_detects_output_match_and_mismatch(
    tmp_path,
    expected_output,
    expected_status,
):
    repository = tmp_path / "repository"
    repository.mkdir()

    (repository / "calculator.py").write_text("def add(a, b):\n    return a + b\n")

    expectation = DeveloperExpectation(
        module_path="calculator",
        target_symbol="add",
        inputs={"a": 2, "b": 3},
        expected_output=expected_output,
    )

    resolved = ModuleResolver().resolve(
        repository=repository,
        module_path="calculator",
        target_symbol="add",
    )

    generated = TestGenerator().generate(expectation, resolved)

    with ReproductionWorkspace() as workspace:
        workspace.write_test(generated)

        result = TestRunner().run(
            repository=repository,
            workspace=workspace.path,
            import_root=resolved.import_root,
        )

    assert result.status == expected_status

    if expected_status == ExecutionStatus.PASSED:
        assert result.exit_code == 0
        assert "1 passed" in result.stdout
    else:
        assert result.exit_code != 0
        assert "assert 5 == 6" in result.stdout


def test_reproduction_pipeline_classifies_target_exception_as_execution_error(
    tmp_path,
):
    repository = tmp_path / "repository"
    repository.mkdir()

    (repository / "calculator.py").write_text(
        "def calculate():\n    raise ValueError('bad input')\n"
    )

    expectation = DeveloperExpectation(
        module_path="calculator",
        target_symbol="calculate",
        inputs={},
        expected_output=None,
    )

    resolved = ModuleResolver().resolve(
        repository=repository,
        module_path="calculator",
        target_symbol="calculate",
    )

    generated = TestGenerator().generate(expectation, resolved)

    with ReproductionWorkspace() as workspace:
        workspace.write_test(generated)

        result = TestRunner().run(
            repository=repository,
            workspace=workspace.path,
            import_root=resolved.import_root,
        )

    assert result.status == ExecutionStatus.EXECUTION_ERROR
    assert result.exit_code != 0


def test_reproduction_pipeline_enforces_execution_timeout(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    (repository / "slow.py").write_text(
        "def calculate():\n    while True:\n        pass\n"
    )

    expectation = DeveloperExpectation(
        module_path="slow",
        target_symbol="calculate",
        inputs={},
        expected_output=None,
    )

    resolved = ModuleResolver().resolve(
        repository=repository,
        module_path="slow",
        target_symbol="calculate",
    )

    generated = TestGenerator().generate(expectation, resolved)

    with ReproductionWorkspace() as workspace:
        workspace.write_test(generated)

        result = TestRunner(timeout_seconds=2).run(
            repository=repository,
            workspace=workspace.path,
            import_root=resolved.import_root,
        )

    assert result.status == ExecutionStatus.TIMED_OUT
    assert result.exit_code is None
    assert result.duration_seconds < 10


@pytest.mark.parametrize(
    ("expected_output", "expected_verdict"),
    [
        (5, InvestigationVerdict.NOT_REPRODUCED),
        (6, InvestigationVerdict.REPRODUCED),
    ],
)
def test_full_reproduction_pipeline_produces_investigation_verdict(
    tmp_path,
    expected_output,
    expected_verdict,
):
    repository = tmp_path / "repository"
    repository.mkdir()

    (repository / "calculator.py").write_text("def add(a, b):\n    return a + b\n")

    developer_expectation = DeveloperExpectation(
        module_path="calculator",
        target_symbol="add",
        inputs={"a": 2, "b": 3},
        expected_output=expected_output,
    )

    pipeline = ReproductionPipeline()

    result = pipeline.run(
        repository=repository,
        collection=EvidenceCollection(),
        developer_expectation=developer_expectation,
    )

    assert result.status == PipelineStatus.EXECUTED

    assert result.expectation_decision.developer_expectation == developer_expectation

    assert result.execution_result is not None
    assert result.execution_result.status in {
        ExecutionStatus.PASSED,
        ExecutionStatus.ASSERTION_FAILED,
    }

    assert result.verdict_decision is not None
    assert result.verdict_decision.verdict == expected_verdict
