import ast
import keyword
from dataclasses import dataclass
from pathlib import Path


class ModuleResolutionError(ValueError):
    """Raised when a Python module or target function cannot be resolved."""


@dataclass(frozen=True)
class ResolvedModule:
    """Describe a validated Python module and its target function."""

    source_file: Path
    import_root: Path
    module_path: str
    target_symbol: str
    target_line: int


class ModuleResolver:
    """Resolve Python modules and module-level synchronous functions."""

    SOURCE_ROOTS = ("src", "app", "lib")

    def resolve(
        self,
        repository: Path,
        module_path: str,
        target_symbol: str,
    ) -> ResolvedModule:
        """Resolve a module and validate its requested target function."""

        root = self._validate_repository(repository)
        self._validate_module_path(module_path)
        self._validate_target_symbol(target_symbol)

        candidates = self._find_module_candidates(root, module_path)

        if not candidates:
            raise ModuleResolutionError(
                f"Python module '{module_path}' could not be found."
            )

        if len(candidates) > 1:
            raise ModuleResolutionError(
                f"Python module '{module_path}' is ambiguous. "
                "Multiple matching modules were found."
            )

        import_root, source_file = candidates[0]
        target_line = self._find_target_function(source_file, target_symbol)

        return ResolvedModule(
            source_file=source_file,
            import_root=import_root,
            module_path=module_path,
            target_symbol=target_symbol,
            target_line=target_line,
        )

    @staticmethod
    def _validate_repository(repository: Path) -> Path:
        """Validate and resolve the repository directory."""

        try:
            root = Path(repository).expanduser().resolve(strict=True)
        except (OSError, RuntimeError, ValueError) as exc:
            raise ModuleResolutionError(
                "Repository path does not exist or cannot be resolved."
            ) from exc

        if not root.is_dir():
            raise ModuleResolutionError("Repository path must be a directory.")

        return root

    @staticmethod
    def _validate_module_path(module_path: str) -> None:
        """Validate a dotted Python module path."""

        if not isinstance(module_path, str) or not module_path:
            raise ModuleResolutionError("A valid module path is required.")

        parts = module_path.split(".")

        if any(not part.isidentifier() or keyword.iskeyword(part) for part in parts):
            raise ModuleResolutionError(
                "Module path must be a valid dotted Python module path."
            )

    @staticmethod
    def _validate_target_symbol(target_symbol: str) -> None:
        """Validate a Python target symbol."""

        if (
            not isinstance(target_symbol, str)
            or not target_symbol.isidentifier()
            or keyword.iskeyword(target_symbol)
        ):
            raise ModuleResolutionError(
                "Target symbol must be a valid Python identifier."
            )

    def _find_module_candidates(
        self,
        root: Path,
        module_path: str,
    ) -> list[tuple[Path, Path]]:
        """Find matching modules across supported Python import roots."""

        import_roots = [root]

        for directory_name in self.SOURCE_ROOTS:
            source_root = root / directory_name

            if source_root.is_dir():
                import_roots.append(source_root)

        module_parts = module_path.split(".")
        relative_module = Path(*module_parts)

        candidates: list[tuple[Path, Path]] = []
        seen_files: set[Path] = set()

        for import_root in import_roots:
            try:
                resolved_import_root = import_root.resolve(strict=True)

                if not resolved_import_root.is_relative_to(root):
                    continue

                if not resolved_import_root.is_dir():
                    continue

                possible_files = [
                    resolved_import_root / relative_module.with_suffix(".py"),
                    resolved_import_root / relative_module / "__init__.py",
                ]

                for possible_file in possible_files:
                    if not possible_file.is_file():
                        continue

                    resolved_file = possible_file.resolve(strict=True)

                    if not resolved_file.is_relative_to(root):
                        continue

                    if not resolved_file.is_file():
                        continue

                    if resolved_file in seen_files:
                        continue

                    seen_files.add(resolved_file)
                    candidates.append((resolved_import_root, resolved_file))

            except (OSError, RuntimeError, ValueError):
                continue

        return candidates

    @staticmethod
    def _find_target_function(
        source_file: Path,
        target_symbol: str,
    ) -> int:
        """Find a module-level synchronous function using AST only."""

        try:
            source = source_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(source_file))
        except (OSError, UnicodeDecodeError, SyntaxError) as exc:
            raise ModuleResolutionError(
                f"Python module could not be parsed: {source_file.name}."
            ) from exc

        module_level_functions = [
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == target_symbol
        ]

        module_level_async_functions = [
            node
            for node in tree.body
            if isinstance(node, ast.AsyncFunctionDef) and node.name == target_symbol
        ]

        if module_level_async_functions:
            raise ModuleResolutionError(
                f"Target '{target_symbol}' must be a synchronous function."
            )

        if len(module_level_functions) > 1:
            raise ModuleResolutionError(
                f"Target '{target_symbol}' has multiple module-level definitions."
            )

        if module_level_functions:
            return module_level_functions[0].lineno

        nested_matches = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == target_symbol
        ]

        if nested_matches:
            raise ModuleResolutionError(
                f"Target '{target_symbol}' must be a module-level function."
            )

        raise ModuleResolutionError(
            f"target function '{target_symbol}' could not be found in the module."
        )
