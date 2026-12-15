from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from gitsherlock.models.repository import RepositoryProfile
from gitsherlock.repository.profiler import profile_repository
from gitsherlock.storage.orm import Repository


class RepositoryAlreadyRegisteredError(Exception):
    """Raised when a repository is already registered for a user."""


class RepositoryService:
    """Handle repository registration and retrieval."""

    def register_repository(
        self,
        session: Session,
        user_id: int,
        root_path: str,
    ) -> Repository:
        profile: RepositoryProfile = profile_repository(Path(root_path).expanduser())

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
