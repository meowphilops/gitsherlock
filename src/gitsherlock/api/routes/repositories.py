import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from gitsherlock.api.dependencies import CurrentUser, SessionDep
from gitsherlock.api.schemas.repository import (
    RepositoryCreate,
    RepositoryResponse,
)
from gitsherlock.storage.services.repository_service import (
    RepositoryAlreadyRegisteredError,
    RepositoryOutsideWorkspaceError,
    repository_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/repositories",
    tags=["Repositories"],
)


def is_duplicate_repository_error(exc: IntegrityError) -> bool:
    """Identify the repository-specific unique constraint violation."""

    original_error = exc.orig

    # PostgreSQL
    diagnostic = getattr(original_error, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)

    if constraint_name is not None:
        return constraint_name == "uq_user_repository_path"

    # SQLite
    error_name = getattr(original_error, "sqlite_errorname", None)
    error_message = str(original_error)

    return (
        error_name == "SQLITE_CONSTRAINT_UNIQUE"
        and error_message
        == "UNIQUE constraint failed: repositories.user_id, repositories.root_path"
    )


@router.post(
    "",
    response_model=RepositoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_repository(
    repository_data: RepositoryCreate,
    current_user: CurrentUser,
    session: SessionDep,
) -> RepositoryResponse:
    try:
        repository = repository_service.register_repository(
            session=session,
            user_id=current_user.id,
            root_path=repository_data.root_path,
        )

    except RepositoryAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except RepositoryOutsideWorkspaceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository path does not exist.",
        ) from exc

    except NotADirectoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository path must be a directory.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid repository registration request.",
        ) from exc

    except IntegrityError as exc:
        if is_duplicate_repository_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This repository is already registered.",
            ) from exc

        logger.exception("Unexpected integrity error during repository registration.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Repository registration failed due to a database error.",
        ) from exc

    return repository


@router.get(
    "",
    response_model=list[RepositoryResponse],
)
def list_repositories(
    current_user: CurrentUser,
    session: SessionDep,
) -> list[RepositoryResponse]:
    return repository_service.list_repositories(
        session=session,
        user_id=current_user.id,
    )
