import pytest

from gitsherlock.reproduction.test_generator import GeneratedTest
from gitsherlock.reproduction.workspace import ReproductionWorkspace


def create_generated_test():
    return GeneratedTest(
        filename="test_gitsherlock_reproduction.py",
        content="def test_example():\n    assert 1 == 1\n",
    )


def test_creates_temporary_workspace():
    with ReproductionWorkspace() as workspace:
        assert workspace.path.exists()
        assert workspace.path.is_dir()


def test_writes_generated_test_to_workspace():
    generated = create_generated_test()

    with ReproductionWorkspace() as workspace:
        test_path = workspace.write_test(generated)

        assert test_path.exists()
        assert test_path.name == generated.filename
        assert test_path.read_text() == generated.content


def test_workspace_does_not_modify_repository(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()

    original_file = repository / "app.py"
    original_file.write_text("def example():\n    return 1\n")

    with ReproductionWorkspace() as workspace:
        workspace.write_test(create_generated_test())

        assert original_file.read_text() == ("def example():\n    return 1\n")
        assert not (repository / "test_gitsherlock_reproduction.py").exists()


def test_cleans_up_workspace_after_context_exit():
    with ReproductionWorkspace() as workspace:
        workspace_path = workspace.path
        assert workspace_path.exists()

    assert not workspace_path.exists()


def test_cleans_up_workspace_after_exception():
    workspace_path = None

    with pytest.raises(RuntimeError), ReproductionWorkspace() as workspace:
        workspace_path = workspace.path
        raise RuntimeError("Simulated execution failure")

    assert workspace_path is not None
    assert not workspace_path.exists()


def test_rejects_invalid_generated_test_filename():
    generated = GeneratedTest(
        filename="../outside.py",
        content="print('unsafe')",
    )

    with ReproductionWorkspace() as workspace, pytest.raises(ValueError):
        workspace.write_test(generated)
