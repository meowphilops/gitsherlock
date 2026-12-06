from pathlib import Path

from gitsherlock.models.repository import RepositoryProfile

CONFIG_FILES = [
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "requirements.txt",
    "Pipfile",
]

SOURCE_DIRS = [
    "src",
    "app",
    "lib",
]

TEST_DIRS = [
    "tests",
    "test",
]


def profile_repository(path: Path) -> RepositoryProfile:
    root = path.resolve()

    if not root.exists():
        raise FileNotFoundError(f"Directory does not exist: {root}")

    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    config_files = [
        name for name in CONFIG_FILES
        if (root / name).is_file()
    ]

    source_dirs = [
        name for name in SOURCE_DIRS
        if (root / name).is_dir()
    ]

    test_dirs = [
        name for name in TEST_DIRS
        if (root / name).is_dir()
    ]

    git_path = root / ".git"

    python_version_file = root / ".python-version"
    python_version = (
        python_version_file.read_text().strip()
        if python_version_file.is_file()
        else None
    )

    return RepositoryProfile(
        root=root,
        project_name=root.name,
        is_git_repository=git_path.exists(),
        is_python_project=bool(config_files),
        config_files=config_files,
        source_dirs=source_dirs,
        test_dirs=test_dirs,
        python_version=python_version,
    )
