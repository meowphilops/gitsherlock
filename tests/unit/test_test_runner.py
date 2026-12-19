import io
import subprocess
from unittest.mock import Mock

import pytest

from gitsherlock.reproduction.test_runner import (
    ExecutionStatus,
    TestRunner,
)


class FakeProcess:
    """Provide a lightweight fake subprocess for runner unit tests."""

    def __init__(
        self,
        returncode=0,
        stdout=b"",
        stderr=b"",
        wait_side_effect=None,
    ):
        self.returncode = returncode
        self.stdout = io.BytesIO(stdout)
        self.stderr = io.BytesIO(stderr)
        self.wait_side_effect = wait_side_effect
        self.killed = False

    def wait(self, timeout=None):
        if self.wait_side_effect is not None:
            return self.wait_side_effect()

        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9


def mock_process(
    monkeypatch,
    process,
    workspace=None,
    report_content=None,
):
    """Mock Popen and optionally create a fresh JUnit report."""

    def fake_popen(*args, **kwargs):
        if workspace is not None and report_content is not None:
            report_path = workspace / TestRunner.JUNIT_REPORT_FILENAME
            report_path.write_text(
                report_content,
                encoding="utf-8",
            )

        return process

    monkeypatch.setattr(
        "gitsherlock.reproduction.test_runner.subprocess.Popen",
        fake_popen,
    )


def create_directories(tmp_path):
    repository = tmp_path / "repository"
    workspace = tmp_path / "workspace"

    repository.mkdir()
    workspace.mkdir()

    return repository, workspace


def write_junit_report(workspace, content):
    report_path = workspace / TestRunner.JUNIT_REPORT_FILENAME
    report_path.write_text(content, encoding="utf-8")
    return report_path


def passing_report():
    return """<?xml version="1.0" encoding="UTF-8"?>
<testsuites tests="1" failures="0" errors="0">
    <testsuite tests="1" failures="0" errors="0">
        <testcase classname="test_gitsherlock_reproduction"
                  name="test_gitsherlock_reproduction" />
    </testsuite>
</testsuites>
"""


def assertion_failure_report():
    return """<?xml version="1.0" encoding="UTF-8"?>
<testsuites tests="1" failures="1" errors="0">
    <testsuite tests="1" failures="1" errors="0">
        <testcase classname="test_gitsherlock_reproduction"
                  name="test_gitsherlock_reproduction">
            <failure
                message="AssertionError"
                type="AssertionError"
            >
                AssertionError: expected output did not match
            </failure>
        </testcase>
    </testsuite>
</testsuites>
"""


def execution_error_report():
    return """<?xml version="1.0" encoding="UTF-8"?>
<testsuites tests="1" failures="0" errors="1">
    <testsuite tests="1" failures="0" errors="1">
        <testcase classname="test_gitsherlock_reproduction"
                  name="test_gitsherlock_reproduction">
            <error message="RuntimeError">
                RuntimeError: target function failed
            </error>
        </testcase>
    </testsuite>
</testsuites>
"""


def run_runner(runner, repository, workspace):
    return runner.run(
        repository=repository,
        workspace=workspace,
        import_root=repository,
    )


def test_runner_requires_existing_repository(tmp_path):
    runner = TestRunner()
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    with pytest.raises(ValueError, match="repository"):
        runner.run(
            repository=tmp_path / "missing",
            workspace=workspace,
            import_root=tmp_path,
        )


def test_runner_requires_existing_workspace(tmp_path):
    runner = TestRunner()
    repository = tmp_path / "repository"
    repository.mkdir()

    with pytest.raises(ValueError, match="workspace"):
        runner.run(
            repository=repository,
            workspace=tmp_path / "missing",
            import_root=repository,
        )


def test_runner_rejects_import_root_outside_repository(tmp_path):
    runner = TestRunner()
    repository = tmp_path / "repository"
    workspace = tmp_path / "workspace"
    external = tmp_path / "external"

    repository.mkdir()
    workspace.mkdir()
    external.mkdir()

    with pytest.raises(ValueError, match="import"):
        runner.run(
            repository=repository,
            workspace=workspace,
            import_root=external,
        )


def test_runner_command_disables_network(tmp_path):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    command = runner._build_docker_command(
        repository=repository,
        workspace=workspace,
        import_root=repository,
    )

    assert "--network=none" in command


def test_runner_mounts_repository_read_only(tmp_path):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    command = runner._build_docker_command(
        repository=repository,
        workspace=workspace,
        import_root=repository,
    )

    repository_mounts = [
        argument for argument in command if str(repository) in argument
    ]

    assert repository_mounts
    assert any("readonly" in mount or ":ro" in mount for mount in repository_mounts)


def test_runner_mounts_workspace_as_writable(tmp_path):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    command = runner._build_docker_command(
        repository=repository,
        workspace=workspace,
        import_root=repository,
    )

    workspace_mounts = [argument for argument in command if str(workspace) in argument]

    assert workspace_mounts
    assert any(":rw" in mount for mount in workspace_mounts)


def test_runner_applies_resource_limits(tmp_path):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    command = runner._build_docker_command(
        repository=repository,
        workspace=workspace,
        import_root=repository,
    )

    assert "--memory" in command
    assert "--cpus" in command
    assert "--pids-limit" in command


def test_runner_does_not_run_container_as_root(tmp_path):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    command = runner._build_docker_command(
        repository=repository,
        workspace=workspace,
        import_root=repository,
    )

    user_index = command.index("--user")

    assert command[user_index + 1] != "0"
    assert command[user_index + 1] != "root"


def test_runner_command_requests_junit_xml_report(tmp_path):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    command = runner._build_docker_command(
        repository=repository,
        workspace=workspace,
        import_root=repository,
    )

    junit_argument = f"--junitxml=/workspace/tests/{TestRunner.JUNIT_REPORT_FILENAME}"

    assert junit_argument in command


def test_execution_status_values():
    assert ExecutionStatus.PASSED.value == "passed"
    assert ExecutionStatus.ASSERTION_FAILED.value == "assertion_failed"
    assert ExecutionStatus.TIMED_OUT.value == "timed_out"
    assert ExecutionStatus.EXECUTION_ERROR.value == "execution_error"
    assert ExecutionStatus.INFRASTRUCTURE_ERROR.value == "infrastructure_error"


def test_runner_returns_passed_result(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=0,
        stdout=b"1 passed",
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        passing_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.PASSED
    assert result.exit_code == 0
    assert "1 passed" in result.stdout


def test_runner_returns_assertion_failed_result(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=1,
        stdout=b"1 failed",
        stderr=b"AssertionError: expected output did not match",
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        assertion_failure_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.ASSERTION_FAILED
    assert result.exit_code == 1
    assert "AssertionError" in result.stderr


def test_runner_classifies_target_execution_error(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=1,
        stdout=b"1 error",
        stderr=b"RuntimeError: target function failed",
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        execution_error_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.EXECUTION_ERROR


def test_runner_classifies_unexpected_pytest_failure_as_execution_error(
    tmp_path, monkeypatch
):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=1,
        stdout=b"1 error",
        stderr=b"ModuleNotFoundError: No module named 'example'",
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        execution_error_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.EXECUTION_ERROR


def test_runner_does_not_trust_marker_strings_in_output(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=0,
        stdout=b"GITSHERLOCK_ASSERTION_MISMATCH",
        stderr=b"GITSHERLOCK_TARGET_EXECUTION_ERROR",
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        passing_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.PASSED


def test_runner_handles_timeout(tmp_path, monkeypatch):
    runner = TestRunner(timeout_seconds=1)
    repository, workspace = create_directories(tmp_path)

    calls = 0

    def wait_side_effect():
        nonlocal calls
        calls += 1

        if calls == 1:
            raise subprocess.TimeoutExpired(
                cmd="docker",
                timeout=runner.timeout_seconds,
            )

        return -9

    process = FakeProcess(wait_side_effect=wait_side_effect)
    mock_process(monkeypatch, process)

    cleanup = Mock()

    monkeypatch.setattr(
        runner,
        "_cleanup_container",
        cleanup,
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.TIMED_OUT
    assert process.killed
    cleanup.assert_called_once()


def test_runner_handles_docker_execution_error(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    def raise_error(*args, **kwargs):
        raise OSError("Docker is unavailable")

    monkeypatch.setattr(
        "gitsherlock.reproduction.test_runner.subprocess.Popen",
        raise_error,
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.INFRASTRUCTURE_ERROR
    assert "Docker is unavailable" in result.stderr


def test_runner_classifies_docker_runtime_failure_as_infrastructure_error(
    tmp_path, monkeypatch
):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=125,
        stderr=b"Cannot connect to the Docker daemon",
    )
    mock_process(monkeypatch, process)

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.INFRASTRUCTURE_ERROR
    assert result.exit_code == 125


def test_runner_classifies_missing_container_command_as_infrastructure_error(
    tmp_path, monkeypatch
):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=127,
        stderr=b"executable file not found",
    )
    mock_process(monkeypatch, process)

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.INFRASTRUCTURE_ERROR
    assert result.exit_code == 127


def test_runner_classifies_missing_junit_report_as_execution_error(
    tmp_path, monkeypatch
):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(returncode=0)
    mock_process(monkeypatch, process)

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.EXECUTION_ERROR


def test_runner_classifies_malformed_junit_report_as_execution_error(
    tmp_path, monkeypatch
):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(returncode=0)
    mock_process(
        monkeypatch,
        process,
        workspace,
        "<testsuites><testcase>",
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.EXECUTION_ERROR


def test_runner_classifies_empty_junit_report_as_execution_error(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(returncode=0)
    mock_process(
        monkeypatch,
        process,
        workspace,
        "",
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.EXECUTION_ERROR


def test_runner_classifies_oversized_junit_report_as_execution_error(
    tmp_path, monkeypatch
):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    oversized_report = "A" * (TestRunner.MAX_JUNIT_REPORT_BYTES + 1)

    process = FakeProcess(returncode=0)
    mock_process(
        monkeypatch,
        process,
        workspace,
        oversized_report,
    )

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.EXECUTION_ERROR


def test_runner_does_not_reuse_stale_junit_report(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    report_path = write_junit_report(workspace, passing_report())

    process = FakeProcess(returncode=0)
    mock_process(monkeypatch, process)

    result = run_runner(runner, repository, workspace)

    assert result.status == ExecutionStatus.EXECUTION_ERROR
    assert not report_path.exists()


def test_runner_captures_execution_duration(tmp_path, monkeypatch):
    runner = TestRunner()
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=0,
        stdout=b"1 passed",
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        passing_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert result.duration_seconds >= 0


def test_runner_rejects_non_positive_output_limit():
    with pytest.raises(ValueError, match="max_output_bytes"):
        TestRunner(max_output_bytes=0)


def test_runner_rejects_non_positive_timeout():
    with pytest.raises(ValueError, match="timeout"):
        TestRunner(timeout_seconds=0)


def test_runner_truncates_stdout_when_output_exceeds_limit(tmp_path, monkeypatch):
    runner = TestRunner(max_output_bytes=100)
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=0,
        stdout=b"A" * 200,
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        passing_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert len(result.stdout.encode()) == 100
    assert result.stdout_truncated is True


def test_runner_truncates_stderr_when_output_exceeds_limit(tmp_path, monkeypatch):
    runner = TestRunner(max_output_bytes=100)
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=1,
        stdout=b"1 failed",
        stderr=b"B" * 200,
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        assertion_failure_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert len(result.stderr.encode()) == 100
    assert result.stderr_truncated is True


def test_runner_does_not_mark_output_truncated_within_limit(tmp_path, monkeypatch):
    runner = TestRunner(max_output_bytes=100)
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=0,
        stdout=b"Small output",
        stderr=b"Small error",
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        passing_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert result.stdout_truncated is False
    assert result.stderr_truncated is False


def test_runner_continues_draining_output_after_limit(tmp_path, monkeypatch):
    runner = TestRunner(max_output_bytes=100)
    repository, workspace = create_directories(tmp_path)

    process = FakeProcess(
        returncode=0,
        stdout=b"A" * 100_000,
    )
    mock_process(
        monkeypatch,
        process,
        workspace,
        passing_report(),
    )

    result = run_runner(runner, repository, workspace)

    assert len(result.stdout.encode()) == 100
    assert result.stdout_truncated is True
