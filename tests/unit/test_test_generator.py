import json

import pytest

from gitsherlock.reproduction.models import DeveloperExpectation
from gitsherlock.reproduction.module_resolver import ResolvedModule
from gitsherlock.reproduction.test_generator import (
    GeneratedTest,
    TestGenerationError,
    TestGenerator,
)


def create_expectation():
    return DeveloperExpectation(
        target_symbol="calculate_discount",
        module_path="pricing.discounts",
        inputs={
            "price": 100,
            "percentage": 20,
        },
        expected_output=80,
    )


def create_resolved_module():
    return ResolvedModule(
        source_file="/tmp/project/src/pricing/discounts.py",
        import_root="/tmp/project/src",
        module_path="pricing.discounts",
        target_symbol="calculate_discount",
        target_line=1,
    )


def test_generates_test_artifact():
    generated = TestGenerator().generate(
        expectation=create_expectation(),
        resolved_module=create_resolved_module(),
    )

    assert isinstance(generated, GeneratedTest)
    assert generated.filename == "test_gitsherlock_reproduction.py"
    assert generated.content


def test_generated_test_imports_resolved_module():
    generated = TestGenerator().generate(
        expectation=create_expectation(),
        resolved_module=create_resolved_module(),
    )

    assert 'importlib.import_module("pricing.discounts")' in generated.content


def test_generated_test_resolves_target_symbol():
    generated = TestGenerator().generate(
        expectation=create_expectation(),
        resolved_module=create_resolved_module(),
    )

    assert 'getattr(module, "calculate_discount")' in generated.content


def test_generated_test_preserves_inputs_and_expected_output():
    expectation = create_expectation()

    generated = TestGenerator().generate(
        expectation=expectation,
        resolved_module=create_resolved_module(),
    )

    serialized_inputs = json.dumps(expectation.inputs, sort_keys=True)
    serialized_output = json.dumps(expectation.expected_output, sort_keys=True)

    assert serialized_inputs in generated.content
    assert serialized_output in generated.content


def test_generated_test_contains_assertion():
    generated = TestGenerator().generate(
        expectation=create_expectation(),
        resolved_module=create_resolved_module(),
    )

    assert "assert actual == expected" in generated.content


def test_generated_test_supports_json_special_values():
    expectation = DeveloperExpectation(
        target_symbol="process_data",
        module_path="processing.data",
        inputs={
            "name": "Priyanka",
            "active": True,
            "metadata": {"verified": False},
            "values": [None, 10, "hello"],
        },
        expected_output={"status": "success", "count": 3},
    )

    resolved_module = ResolvedModule(
        source_file="/tmp/project/processing/data.py",
        import_root="/tmp/project",
        module_path="processing.data",
        target_symbol="process_data",
        target_line=5,
    )

    generated = TestGenerator().generate(
        expectation=expectation,
        resolved_module=resolved_module,
    )

    assert "json.loads(" in generated.content
    assert "assert actual == expected" in generated.content


def test_generated_test_does_not_execute_target_during_generation():
    generated = TestGenerator().generate(
        expectation=create_expectation(),
        resolved_module=create_resolved_module(),
    )

    assert "importlib.import_module(" in generated.content
    assert "importlib.import_module(" not in TestGenerator.generate.__code__.co_names


def test_generator_rejects_mismatched_module_paths():
    expectation = create_expectation()

    resolved_module = ResolvedModule(
        source_file="/tmp/project/src/other/module.py",
        import_root="/tmp/project/src",
        module_path="other.module",
        target_symbol="calculate_discount",
        target_line=1,
    )

    with pytest.raises(TestGenerationError, match="module"):
        TestGenerator().generate(
            expectation=expectation,
            resolved_module=resolved_module,
        )


def test_generator_rejects_mismatched_target_symbols():
    resolved_module = ResolvedModule(
        source_file="/tmp/project/src/pricing/discounts.py",
        import_root="/tmp/project/src",
        module_path="pricing.discounts",
        target_symbol="another_function",
        target_line=1,
    )

    with pytest.raises(TestGenerationError, match="target"):
        TestGenerator().generate(
            expectation=create_expectation(),
            resolved_module=resolved_module,
        )


def test_generated_test_calls_target_directly():
    generated = TestGenerator().generate(
        expectation=create_expectation(),
        resolved_module=create_resolved_module(),
    )

    assert "actual = target(**inputs)" in generated.content
    assert "try:" not in generated.content
    assert "except Exception" not in generated.content


def test_generated_test_uses_standard_assertion_without_markers():
    generated = TestGenerator().generate(
        expectation=create_expectation(),
        resolved_module=create_resolved_module(),
    )

    assert "assert actual == expected" in generated.content
    assert "GITSHERLOCK_ASSERTION_MISMATCH" not in generated.content
    assert "GITSHERLOCK_TARGET_EXECUTION_ERROR" not in generated.content
