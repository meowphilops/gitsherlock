from pathlib import Path

from gitsherlock.evidence.collector import EvidenceCollector
from gitsherlock.evidence.models import EvidenceSource, EvidenceStrength


def test_collector_extracts_function_docstrings(tmp_path):
    source_file = tmp_path / "calculator.py"
    source_file.write_text(
        "def calculate_discount(price, percentage):\n"
        '    """Return the price after applying a discount."""\n'
        "    return price - (price * percentage / 100)\n",
        encoding="utf-8",
    )

    collection = EvidenceCollector().collect(tmp_path)

    docstrings = [
        item for item in collection.items if item.source == EvidenceSource.DOCSTRING
    ]

    assert len(docstrings) == 1
    assert docstrings[0].content == "Return the price after applying a discount."
    assert docstrings[0].file_path == Path("calculator.py")
    assert docstrings[0].strength == EvidenceStrength.SUPPORTING


def test_collector_discovers_existing_test_functions(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()

    test_file = tests_dir / "test_calculator.py"
    test_file.write_text(
        "def test_calculate_discount():\n"
        "    assert calculate_discount(100, 20) == 80\n",
        encoding="utf-8",
    )

    collection = EvidenceCollector().collect(tmp_path)

    tests = [
        item for item in collection.items if item.source == EvidenceSource.EXISTING_TEST
    ]

    assert len(tests) == 1
    assert "calculate_discount(100, 20) == 80" in tests[0].content
    assert tests[0].file_path == Path("tests/test_calculator.py")
    assert tests[0].strength == EvidenceStrength.SUPPORTING


def test_collector_extracts_markdown_documentation(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(
        "# Calculator\n"
        "\n"
        "This project provides discount calculations.\n"
        "The result should represent the final price.\n",
        encoding="utf-8",
    )

    collection = EvidenceCollector().collect(tmp_path)

    documentation = [
        item for item in collection.items if item.source == EvidenceSource.DOCUMENTATION
    ]

    assert len(documentation) == 1
    assert "discount calculations" in documentation[0].content
    assert documentation[0].file_path == Path("README.md")
    assert documentation[0].start_line == 3
    assert documentation[0].end_line == 4


def test_collector_skips_invalid_python_files(tmp_path):
    source_file = tmp_path / "broken.py"
    source_file.write_text(
        "def broken_function(\n    this is invalid python\n",
        encoding="utf-8",
    )

    collection = EvidenceCollector().collect(tmp_path)

    assert collection.total_items == 0


def test_collector_skips_excluded_directories(tmp_path):
    excluded_dir = tmp_path / ".venv"
    excluded_dir.mkdir()

    source_file = excluded_dir / "test_hidden.py"
    source_file.write_text(
        "def test_hidden():\n"
        '    """This should not be collected."""\n'
        "    assert True\n",
        encoding="utf-8",
    )

    collection = EvidenceCollector().collect(tmp_path)

    assert collection.total_items == 0


def test_collector_skips_oversized_files(tmp_path):
    source_file = tmp_path / "large.py"
    source_file.write_text(
        '"""Large file."""\n',
        encoding="utf-8",
    )

    collector = EvidenceCollector()
    collector.MAX_FILE_SIZE = 5

    collection = collector.collect(tmp_path)

    assert collection.total_items == 0


def test_collector_rejects_repository_root_as_file():
    import pytest

    with pytest.raises(NotADirectoryError):
        EvidenceCollector().collect(Path(__file__).resolve())


def test_collector_skips_symlinks_outside_repository(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    outside_file = tmp_path / "outside.py"
    outside_file.write_text(
        '"""Outside evidence."""\n',
        encoding="utf-8",
    )

    linked_file = repository / "linked.py"

    try:
        linked_file.symlink_to(outside_file)
    except (OSError, NotImplementedError):
        return

    collection = EvidenceCollector().collect(repository)

    assert collection.total_items == 0
