from collections.abc import Callable
from pathlib import Path

from gitsherlock.analyzers.ruff import RuffAnalyzer
from gitsherlock.fingerprinting.fingerprint_generator import (
    FingerprintGenerator,
)
from gitsherlock.identifiers.finding_id_generator import (
    FindingIdGenerator,
)
from gitsherlock.models.scan import ScanResult
from gitsherlock.normalization.finding_normalizer import (
    FindingNormalizer,
)
from gitsherlock.repository.profiler import profile_repository


class ScanOrchestrator:
    """Coordinate GitSherlock's static-analysis scan workflow."""

    def __init__(
        self,
        profiler: Callable | None = None,
        analyzer: RuffAnalyzer | None = None,
        normalizer: FindingNormalizer | None = None,
        fingerprint_generator: FingerprintGenerator | None = None,
        id_generator: FindingIdGenerator | None = None,
    ) -> None:
        self._profiler = profiler or profile_repository
        self._analyzer = analyzer or RuffAnalyzer()
        self._normalizer = normalizer or FindingNormalizer()
        self._fingerprints = (
            fingerprint_generator or FingerprintGenerator()
        )
        self._ids = id_generator or FindingIdGenerator()

    def scan(
        self,
        repository: Path,
        timeout_seconds: float = 30.0,
    ) -> ScanResult:
        profile = self._profiler(repository)

        diagnostics = self._analyzer.analyze(
            profile.root,
            timeout_seconds=timeout_seconds,
        )

        findings = []

        for diagnostic in diagnostics:
            provisional_finding = self._normalizer.normalize_ruff(
                diagnostic=diagnostic,
                repository=profile.root,
                finding_id="PENDING",
                fingerprint="PENDING",
            )

            fingerprint = self._fingerprints.generate(
                provisional_finding,
                profile.root,
            )

            finding_id = self._ids.generate()

            final_finding = provisional_finding.model_copy(
                update={
                    "finding_id": finding_id,
                    "fingerprint": fingerprint,
                }
            )

            findings.append(final_finding)

        return ScanResult(
            repository=profile,
            findings=findings,
        )

