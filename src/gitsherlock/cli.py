from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from gitsherlock.repository.profiler import profile_repository

REPOSITORY_PATH_ARGUMENT = typer.Argument(
    Path("."),
    exists=True,
    file_okay=False,
    dir_okay=True,
    readable=True,
)

app = typer.Typer(
    name="gitsherlock",
    help="Evidence-driven bug investigation and verification for developers.",
    no_args_is_help=True,
    invoke_without_command=True,
    pretty_exceptions_enable=False,
)

console = Console()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show the installed GitSherlock version.",
    ),
) -> None:
    """GitSherlock: investigate, reproduce and verify suspected bugs."""
    if version:
        console.print("GitSherlock 0.1.0")
        raise typer.Exit()


@app.command()
def inspect(
    path: Path = REPOSITORY_PATH_ARGUMENT,
) -> None:

    try:
        profile = profile_repository(path)
    except (FileNotFoundError, NotADirectoryError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    table = Table(title="GitSherlock Repository Profile")

    table.add_column("Property", style="cyan")
    table.add_column("Detected Value", style="green")

    table.add_row("Project", profile.project_name)
    table.add_row("Root", str(profile.root))
    table.add_row("Git repository", str(profile.is_git_repository))
    table.add_row("Python project", str(profile.is_python_project))
    table.add_row("Configuration files", ", ".join(profile.config_files) or "None")
    table.add_row("Source directories", ", ".join(profile.source_dirs) or "None")
    table.add_row("Test directories", ", ".join(profile.test_dirs) or "None")
    table.add_row("Python version", profile.python_version or "Not detected")

    console.print(table)
