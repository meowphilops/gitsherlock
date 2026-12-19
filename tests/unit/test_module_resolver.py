from pathlib import Path

import pytest

from gitsherlock.reproduction.module_resolver import (
    ModuleResolutionError,
    ModuleResolver,
)


def create_module(
    root: Path,
    relative_path: str,
    source: str,
) -> Path:
    """Create a Python module inside a temporary repository."""

    module_file = root / relative_path
    module_file.parent.mkdir(parents=True, exist_ok=True)
    module_file.write_text(source, encoding="utf-8")
    return module_file


def test_resolves_module_from_src_layout(tmp_path):
    module_file = create_module(
        tmp_path,
        "src/pricing/discounts.py",
        "def calculate_discount(price, percentage):\n"
        "    return price - (price * percentage / 100)\n",
    )

    result = ModuleResolver().resolve(
        repository=tmp_path,
        module_path="pricing.discounts",
        target_symbol="calculate_discount",
    )

    assert result.source_file == module_file.resolve()
    assert result.import_root == (tmp_path / "src").resolve()
    assert result.module_path == "pricing.discounts"
    assert result.target_symbol == "calculate_discount"
    assert result.target_line == 1


def test_resolves_module_from_flat_layout(tmp_path):
    module_file = create_module(
        tmp_path,
        "pricing/discounts.py",
        "def calculate_discount(price, percentage):\n    return 80\n",
    )

    result = ModuleResolver().resolve(
        repository=tmp_path,
        module_path="pricing.discounts",
        target_symbol="calculate_discount",
    )

    assert result.source_file == module_file.resolve()
    assert result.import_root == tmp_path.resolve()


def test_resolves_module_from_app_layout(tmp_path):
    module_file = create_module(
        tmp_path,
        "app/pricing/discounts.py",
        "def calculate_discount(price, percentage):\n    return 80\n",
    )

    result = ModuleResolver().resolve(
        repository=tmp_path,
        module_path="pricing.discounts",
        target_symbol="calculate_discount",
    )

    assert result.source_file == module_file.resolve()
    assert result.import_root == (tmp_path / "app").resolve()


def test_resolves_module_from_lib_layout(tmp_path):
    module_file = create_module(
        tmp_path,
        "lib/pricing/discounts.py",
        "def calculate_discount(price, percentage):\n    return 80\n",
    )

    result = ModuleResolver().resolve(
        repository=tmp_path,
        module_path="pricing.discounts",
        target_symbol="calculate_discount",
    )

    assert result.source_file == module_file.resolve()
    assert result.import_root == (tmp_path / "lib").resolve()


def test_resolves_package_init_module(tmp_path):
    module_file = create_module(
        tmp_path,
        "src/pricing/__init__.py",
        "def calculate_discount(price, percentage):\n    return 80\n",
    )

    result = ModuleResolver().resolve(
        repository=tmp_path,
        module_path="pricing",
        target_symbol="calculate_discount",
    )

    assert result.source_file == module_file.resolve()
    assert result.module_path == "pricing"


def test_rejects_missing_module(tmp_path):
    with pytest.raises(ModuleResolutionError, match="module"):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_missing_target_function(tmp_path):
    create_module(
        tmp_path,
        "src/pricing/discounts.py",
        "def apply_discount(price):\n    return price\n",
    )

    with pytest.raises(ModuleResolutionError, match="target"):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_class_method_as_target(tmp_path):
    create_module(
        tmp_path,
        "src/pricing/discounts.py",
        "class Discount:\n"
        "    def calculate_discount(self, price):\n"
        "        return price\n",
    )

    with pytest.raises(ModuleResolutionError, match="module-level"):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_nested_function_as_target(tmp_path):
    create_module(
        tmp_path,
        "src/pricing/discounts.py",
        "def outer():\n"
        "    def calculate_discount(price):\n"
        "        return price\n"
        "    return calculate_discount\n",
    )

    with pytest.raises(ModuleResolutionError, match="module-level"):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_async_function_as_target(tmp_path):
    create_module(
        tmp_path,
        "src/pricing/discounts.py",
        "async def calculate_discount(price):\n    return price\n",
    )

    with pytest.raises(ModuleResolutionError, match="synchronous"):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_ambiguous_module(tmp_path):
    create_module(
        tmp_path,
        "src/pricing/discounts.py",
        "def calculate_discount(price):\n    return price\n",
    )
    create_module(
        tmp_path,
        "pricing/discounts.py",
        "def calculate_discount(price):\n    return price\n",
    )

    with pytest.raises(ModuleResolutionError, match="ambiguous"):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_module_outside_repository(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    outside = tmp_path / "outside"
    outside.mkdir()
    external_module = create_module(
        outside,
        "pricing/discounts.py",
        "def calculate_discount(price):\n    return price\n",
    )

    link = repository / "pricing"
    try:
        link.symlink_to(external_module.parent, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks are unavailable.")

    with pytest.raises(ModuleResolutionError):
        ModuleResolver().resolve(
            repository=repository,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_invalid_module_path(tmp_path):
    with pytest.raises(ModuleResolutionError):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing..discounts",
            target_symbol="calculate_discount",
        )


def test_rejects_invalid_target_symbol(tmp_path):
    with pytest.raises(ModuleResolutionError):
        ModuleResolver().resolve(
            repository=tmp_path,
            module_path="pricing.discounts",
            target_symbol="calculate_discount()",
        )


def test_rejects_invalid_repository_path(tmp_path):
    missing_repository = tmp_path / "missing"

    with pytest.raises(ModuleResolutionError):
        ModuleResolver().resolve(
            repository=missing_repository,
            module_path="pricing.discounts",
            target_symbol="calculate_discount",
        )
