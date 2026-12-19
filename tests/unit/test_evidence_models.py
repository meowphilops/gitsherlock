from pathlib import Path

import pytest
from pydantic import ValidationError

from gitsherlock.evidence.models import (
    EvidenceCollection,
    EvidenceItem,
    EvidenceSource,
    EvidenceStrength,
)


def test_evidence_item_stores_source_and_content():
    item = EvidenceItem(
        source=EvidenceSource.EXISTING_TEST,
        strength=EvidenceStrength.AUTHORITATIVE,
        content="Expected discount result is 80.",
        file_path=Path("tests/test_discount.py"),
        start_line=10,
        end_line=12,
    )

    assert item.source == EvidenceSource.EXISTING_TEST
    assert item.strength == EvidenceStrength.AUTHORITATIVE
    assert item.content == "Expected discount result is 80."
    assert item.file_path == Path("tests/test_discount.py")
    assert item.start_line == 10
    assert item.end_line == 12


def test_evidence_collection_defaults_to_empty():
    collection = EvidenceCollection()

    assert collection.items == []
    assert collection.total_items == 0
    assert collection.has_authoritative_evidence is False


def test_evidence_collection_counts_items():
    items = [
        EvidenceItem(
            source=EvidenceSource.DOCSTRING,
            strength=EvidenceStrength.SUPPORTING,
            content="Returns the discounted price.",
        ),
        EvidenceItem(
            source=EvidenceSource.EXISTING_TEST,
            strength=EvidenceStrength.AUTHORITATIVE,
            content="Expected result is 80.",
        ),
    ]

    collection = EvidenceCollection(items=items)

    assert collection.total_items == 2
    assert collection.has_authoritative_evidence is True


def test_evidence_without_authoritative_source_is_not_authoritative():
    item = EvidenceItem(
        source=EvidenceSource.DOCUMENTATION,
        strength=EvidenceStrength.SUPPORTING,
        content="The function calculates a discount.",
    )

    collection = EvidenceCollection(items=[item])

    assert collection.has_authoritative_evidence is False


def test_evidence_rejects_end_line_without_start_line():
    with pytest.raises(ValidationError):
        EvidenceItem(
            source=EvidenceSource.EXISTING_TEST,
            strength=EvidenceStrength.AUTHORITATIVE,
            content="Expected result is 80.",
            end_line=12,
        )


def test_evidence_rejects_end_line_before_start_line():
    with pytest.raises(ValidationError):
        EvidenceItem(
            source=EvidenceSource.DOCSTRING,
            strength=EvidenceStrength.SUPPORTING,
            content="Returns a discounted price.",
            start_line=12,
            end_line=10,
        )


def test_evidence_item_is_immutable():
    item = EvidenceItem(
        source=EvidenceSource.EXPLICIT_EXPECTATION,
        strength=EvidenceStrength.AUTHORITATIVE,
        content="calculate_discount(100, 20) should return 80.",
    )

    with pytest.raises(ValidationError):
        item.content = "Changed expectation."
