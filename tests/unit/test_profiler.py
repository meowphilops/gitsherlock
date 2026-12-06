from gitsherlock.repository.profiler import profile_repository


def test_detects_python_project(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'sample'\n"
    )

    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / ".git").mkdir()

    profile = profile_repository(tmp_path)

    assert profile.is_python_project is True
    assert profile.is_git_repository is True
    assert profile.source_dirs == ["src"]
    assert profile.test_dirs == ["tests"]
    assert "pyproject.toml" in profile.config_files


def test_detects_non_python_directory(tmp_path):
    profile = profile_repository(tmp_path)

    assert profile.is_python_project is False
    assert profile.is_git_repository is False
    assert profile.config_files == []


def test_reads_python_version(tmp_path):
    (tmp_path / ".python-version").write_text("3.12\n")

    profile = profile_repository(tmp_path)

    assert profile.python_version == "3.12"
