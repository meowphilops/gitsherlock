from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from gitsherlock.models.repository import RepositoryProfile
from gitsherlock.repository.profiler import profile_repository
from gitsherlock.storage.config import get_workspace_root
from gitsherlock.storage.orm import Repository


class RepositoryAlreadyRegisteredError(Exception):
    """Raised when a repository is already registered for a user."""


class RepositoryOutsideWorkspaceError(ValueError):
    """Raised when a repository is outside the configured workspace."""


class RepositoryService:
    """Handle repository registration and retrieval."""

    @staticmethod
    def validate_repository_path(root_path: str | Path) -> Path:
        """Resolve and validate a repository path against the workspace."""

        workspace_root = get_workspace_root()

        try:
            repository_path = Path(root_path).expanduser().resolve(strict=True)
        except FileNotFoundError as exc:
            raise FileNotFoundError("Repository path does not exist.") from exc

        if not repository_path.is_dir():
            raise NotADirectoryError("Repository path must be a directory.")

        if repository_path == workspace_root:
            raise RepositoryOutsideWorkspaceError(
                "The workspace root itself cannot be registered."
            )

        if not repository_path.is_relative_to(workspace_root):
            raise RepositoryOutsideWorkspaceError(
                "Repository must be located inside the configured workspace."
            )

        return repository_path

    def register_repository(
        self,
        session: Session,
        user_id: int,
        root_path: str,
    ) -> Repository:
        repository_path = self.validate_repository_path(root_path)

        profile: RepositoryProfile = profile_repository(repository_path)

        normalized_path = str(profile.root)

        existing = session.scalar(
            select(Repository).where(
                Repository.user_id == user_id,
                Repository.root_path == normalized_path,
            )
        )

        if existing is not None:
            raise RepositoryAlreadyRegisteredError("Repository is already registered.")

        repository = Repository(
            user_id=user_id,
            name=profile.project_name,
            root_path=normalized_path,
        )

        try:
            session.add(repository)
            session.commit()
            session.refresh(repository)
        except Exception:
            session.rollback()
            raise

        return repository

    def list_repositories(
        self,
        session: Session,
        user_id: int,
    ) -> list[Repository]:
        statement = (
            select(Repository)
            .where(Repository.user_id == user_id)
            .order_by(Repository.id)
        )

        return list(session.scalars(statement).all())


repository_service = RepositoryService()
