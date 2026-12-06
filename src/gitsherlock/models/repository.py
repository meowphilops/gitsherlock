from pathlib import Path

from pydantic import BaseModel


class RepositoryProfile(BaseModel):
    root: Path
    project_name: str
    is_git_repository: bool
    is_python_project: bool
    config_files: list[str]
    source_dirs: list[str]
    test_dirs: list[str]
    python_version: str | None = None
