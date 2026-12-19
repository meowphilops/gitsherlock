import json
from dataclasses import dataclass

from gitsherlock.reproduction.models import DeveloperExpectation
from gitsherlock.reproduction.module_resolver import ResolvedModule


class TestGenerationError(ValueError):
    """Raised when a reproduction test cannot be generated."""

    __test__ = False


@dataclass(frozen=True)
class GeneratedTest:
    """Represent generated pytest source code."""

    filename: str
    content: str


class TestGenerator:
    """Generate deterministic pytest tests from developer expectations."""

    __test__ = False

    FILENAME = "test_gitsherlock_reproduction.py"

    def generate(
        self,
        expectation: DeveloperExpectation,
        resolved_module: ResolvedModule,
    ) -> GeneratedTest:
        """Generate a pytest test without executing target code."""

        if expectation.module_path != resolved_module.module_path:
            raise TestGenerationError(
                "Expectation module does not match the resolved module."
            )

        if expectation.target_symbol != resolved_module.target_symbol:
            raise TestGenerationError(
                "Expectation target does not match the resolved target."
            )

        serialized_inputs = json.dumps(
            expectation.inputs,
            sort_keys=True,
            ensure_ascii=True,
        )

        serialized_output = json.dumps(
            expectation.expected_output,
            sort_keys=True,
            ensure_ascii=True,
        )

        content = f'''"""GitSherlock-generated reproduction test."""

import importlib
import json


def test_gitsherlock_reproduction():
    module = importlib.import_module({json.dumps(resolved_module.module_path)})
    target = getattr(module, {json.dumps(resolved_module.target_symbol)})

    inputs = json.loads("""{serialized_inputs}""")
    expected = json.loads("""{serialized_output}""")

    actual = target(**inputs)

    assert actual == expected
'''

        return GeneratedTest(
            filename=self.FILENAME,
            content=content,
        )
