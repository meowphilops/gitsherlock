
import re

from gitsherlock.identifiers.finding_id_generator import (
    FindingIdGenerator,
)


def test_generates_id_with_expected_format():
    finding_id = FindingIdGenerator().generate()

    assert re.fullmatch(r"GS-[A-F0-9]{12}", finding_id)


def test_generates_unique_ids():
    generator = FindingIdGenerator()

    first = generator.generate()
    second = generator.generate()

    assert first != second


def test_generates_multiple_unique_ids():
    generator = FindingIdGenerator()

    finding_ids = {
        generator.generate()
        for _ in range(1000)
    }

    assert len(finding_ids) == 1000

