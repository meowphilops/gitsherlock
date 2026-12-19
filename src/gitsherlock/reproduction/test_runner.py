import os
import subprocess
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import BinaryIO


class ExecutionStatus(str, Enum):
    PASSED = "passed"
    ASSERTION_FAILED = "assertion_failed"
    TIMED_OUT = "timed_out"
    EXECUTION_ERROR = "execution_error"
    INFRASTRUCTURE_ERROR = "infrastructure_error"


@dataclass(frozen=True)
class ExecutionResult:
    status: ExecutionStatus
    exit_code: int | None
    stdout: str
    stderr: str
    duration_seconds: float
    stdout_truncated: bool = False
    stderr_truncated: bool = False


class TestRunner:
    """Execute generated reproduction tests inside restricted Docker containers."""

    __test__ = False

    IMAGE = "gitsherlock-runner:latest"

    JUNIT_REPORT_FILENAME = "gitsherlock-report.xml"
    MAX_JUNIT_REPORT_BYTES = 1024 * 1024

    DEFAULT_MAX_OUTPUT_BYTES = 1024 * 1024
    READ_CHUNK_SIZE = 64 * 1024

    DOCKER_RUNTIME_ERROR_EXIT_CODE = 125
    COMMAND_NOT_FOUND_EXIT_CODE = 127

    def __init__(
        self,
        timeout_seconds: int = 30,
        max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout must be greater than zero.")

        if max_output_bytes <= 0:
            raise ValueError("max_output_bytes must be greater than zero.")

        self.timeout_seconds = timeout_seconds
        self.max_output_bytes = max_output_bytes

    @staticmethod
    def _read_bounded_output(
        stream: BinaryIO,
        max_bytes: int,
    ) -> tuple[bytes, bool]:
        """Read an entire stream while retaining only a bounded amount."""

        captured = bytearray()
        truncated = False

        while True:
            chunk = stream.read(TestRunner.READ_CHUNK_SIZE)

            if not chunk:
                break

            remaining = max_bytes - len(captured)

            if remaining > 0:
                captured.extend(chunk[:remaining])

            if len(chunk) > remaining:
                truncated = True

        return bytes(captured), truncated

    def _start_output_reader(
        self,
        stream: BinaryIO,
    ) -> tuple[threading.Thread, list[tuple[bytes, bool]]]:
        """Start a background reader that prevents pipe-buffer blockage."""

        result: list[tuple[bytes, bool]] = []

        thread = threading.Thread(
            target=lambda: result.append(
                self._read_bounded_output(
                    stream,
                    self.max_output_bytes,
                )
            ),
            daemon=True,
        )

        thread.start()

        return thread, result

    @staticmethod
    def _decode_output(
        result: list[tuple[bytes, bool]],
    ) -> tuple[str, bool]:
        """Decode captured output without failing on invalid UTF-8."""

        if not result:
            return "", False

        output, truncated = result[0]

        return output.decode(errors="replace"), truncated

    def _build_docker_command(
        self,
        repository: Path,
        workspace: Path,
        import_root: Path,
        container_name: str | None = None,
    ) -> list[str]:
        repository = repository.resolve()
        workspace = workspace.resolve()
        import_root = import_root.resolve()

        try:
            relative_import_root = import_root.relative_to(repository)
        except ValueError as exc:
            raise ValueError("import root must be inside the repository.") from exc

        container_import_root = Path("/workspace/repository")

        if str(relative_import_root) != ".":
            container_import_root /= relative_import_root

        uid = os.getuid()
        gid = os.getgid()

        name = container_name or f"gitsherlock-{uuid.uuid4().hex[:12]}"

        return [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--memory",
            "512m",
            "--cpus",
            "1",
            "--pids-limit",
            "128",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--user",
            f"{uid}:{gid}",
            "-v",
            f"{repository}:/workspace/repository:ro",
            "-v",
            f"{workspace}:/workspace/tests:rw",
            "-w",
            "/workspace/repository",
            "-e",
            f"PYTHONPATH={container_import_root}",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            self.IMAGE,
            "python",
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            f"--junitxml=/workspace/tests/{self.JUNIT_REPORT_FILENAME}",
            "/workspace/tests/test_gitsherlock_reproduction.py",
        ]

    @staticmethod
    def _cleanup_container(container_name: str) -> None:
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    @staticmethod
    def _is_assertion_failure(failure: ET.Element) -> bool:
        """Recognize generated assertion mismatches from JUnit data."""

        failure_type = failure.attrib.get("type")

        if failure_type == "AssertionError":
            return True

        if failure_type:
            return False

        message = failure.attrib.get("message", "").strip()
        failure_text = "".join(failure.itertext()).strip()

        # Pytest may omit the failure type and use the assertion
        # expression as the JUnit failure message instead.
        return (
            message.startswith("assert ") or "assert actual == expected" in failure_text
        )

    @classmethod
    def _classify_execution(
        cls,
        returncode: int,
        report_path: Path,
    ) -> ExecutionStatus:
        """Classify execution using pytest's structured JUnit XML report."""

        if returncode in {
            cls.DOCKER_RUNTIME_ERROR_EXIT_CODE,
            cls.COMMAND_NOT_FOUND_EXIT_CODE,
        }:
            return ExecutionStatus.INFRASTRUCTURE_ERROR

        try:
            with report_path.open("rb") as report_file:
                report_content = report_file.read(cls.MAX_JUNIT_REPORT_BYTES + 1)

            if not report_content or len(report_content) > cls.MAX_JUNIT_REPORT_BYTES:
                return ExecutionStatus.EXECUTION_ERROR

            root = ET.fromstring(report_content)

        except (OSError, ET.ParseError, ValueError):
            return ExecutionStatus.EXECUTION_ERROR

        if root.tag not in {"testsuite", "testsuites"}:
            return ExecutionStatus.EXECUTION_ERROR

        test_cases = root.findall(".//testcase")

        if len(test_cases) != 1:
            return ExecutionStatus.EXECUTION_ERROR

        test_case = test_cases[0]

        failures = test_case.findall("failure")
        errors = test_case.findall("error")
        skipped = test_case.findall("skipped")

        if errors or skipped:
            return ExecutionStatus.EXECUTION_ERROR

        if failures:
            if returncode == 0 or len(failures) != 1:
                return ExecutionStatus.EXECUTION_ERROR

            if cls._is_assertion_failure(failures[0]):
                return ExecutionStatus.ASSERTION_FAILED

            return ExecutionStatus.EXECUTION_ERROR

        if returncode == 0:
            return ExecutionStatus.PASSED

        return ExecutionStatus.EXECUTION_ERROR

    def run(
        self,
        repository: Path,
        workspace: Path,
        import_root: Path,
    ) -> ExecutionResult:
        repository = Path(repository).resolve()
        workspace = Path(workspace).resolve()
        import_root = Path(import_root).resolve()

        if not repository.is_dir():
            raise ValueError("repository must be an existing directory.")

        if not workspace.is_dir():
            raise ValueError("workspace must be an existing directory.")

        if repository == workspace or repository in workspace.parents:
            raise ValueError("workspace must be outside the repository.")

        if not import_root.is_dir() or not import_root.is_relative_to(repository):
            raise ValueError("import root must be a directory inside the repository.")

        report_path = workspace / self.JUNIT_REPORT_FILENAME

        # Remove any previous report so stale results cannot be reused.
        report_path.unlink(missing_ok=True)

        container_name = f"gitsherlock-{uuid.uuid4().hex[:12]}"

        command = self._build_docker_command(
            repository=repository,
            workspace=workspace,
            import_root=import_root,
            container_name=container_name,
        )

        started_at = time.monotonic()

        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            if process.stdout is None or process.stderr is None:
                raise OSError("Unable to capture Docker process output.")

            stdout_thread, stdout_capture = self._start_output_reader(process.stdout)
            stderr_thread, stderr_capture = self._start_output_reader(process.stderr)

            timed_out = False

            try:
                returncode = process.wait(timeout=self.timeout_seconds)

            except subprocess.TimeoutExpired:
                timed_out = True

                try:
                    process.kill()
                    process.wait()
                except (OSError, subprocess.SubprocessError):
                    pass

                self._cleanup_container(container_name)
                returncode = None

            stdout_thread.join()
            stderr_thread.join()

            stdout, stdout_truncated = self._decode_output(stdout_capture)
            stderr, stderr_truncated = self._decode_output(stderr_capture)

            duration = time.monotonic() - started_at

            if timed_out:
                return ExecutionResult(
                    status=ExecutionStatus.TIMED_OUT,
                    exit_code=None,
                    stdout=stdout,
                    stderr=stderr or "Test execution exceeded the time limit.",
                    duration_seconds=duration,
                    stdout_truncated=stdout_truncated,
                    stderr_truncated=stderr_truncated,
                )

            status = self._classify_execution(
                returncode=returncode,
                report_path=report_path,
            )

            return ExecutionResult(
                status=status,
                exit_code=returncode,
                stdout=stdout,
                stderr=stderr,
                duration_seconds=duration,
                stdout_truncated=stdout_truncated,
                stderr_truncated=stderr_truncated,
            )

        except OSError as exc:
            return ExecutionResult(
                status=ExecutionStatus.INFRASTRUCTURE_ERROR,
                exit_code=None,
                stdout="",
                stderr=str(exc),
                duration_seconds=time.monotonic() - started_at,
            )
