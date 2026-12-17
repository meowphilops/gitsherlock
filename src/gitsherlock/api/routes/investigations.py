import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from gitsherlock.analyzers.ruff import RuffAnalyzerError
from gitsherlock.api.dependencies import CurrentUser, SessionDep
from gitsherlock.api.schemas.investigation import (
    FindingResponse,
    InvestigationCreate,
    InvestigationFindingResponse,
    InvestigationResponse,
)
from gitsherlock.scanning.orchestrator import ScanOrchestrator
from gitsherlock.storage.orm import (
    Finding as ORMFinding,
)
from gitsherlock.storage.orm import (
    Investigation,
    InvestigationFinding,
    Repository,
)
from gitsherlock.storage.services.investigation_service import (
    InvestigationService,
)
from gitsherlock.storage.services.repository_service import (
    RepositoryOutsideWorkspaceError,
    repository_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/investigations",
    tags=["Investigations"],
)

investigation_service = InvestigationService()


def mark_investigation_failed(
    session: SessionDep,
    investigation_id: int,
    failure_reason: str,
) -> None:
    """Attempt to persist a sanitized investigation failure."""

    try:
        investigation_service.fail_investigation(
            session=session,
            investigation_id=investigation_id,
            failure_reason=failure_reason,
        )
    except Exception:
        logger.exception(
            "Could not mark investigation %s as failed.",
            investigation_id,
        )


@router.post(
    "",
    response_model=InvestigationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_investigation(
    request: InvestigationCreate,
    current_user: CurrentUser,
    session: SessionDep,
) -> Investigation:
    """Scan an owned repository and persist its investigation history."""

    repository = session.scalar(
        select(Repository).where(
            Repository.id == request.repository_id,
            Repository.user_id == current_user.id,
        )
    )

    if repository is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found.",
        )

    repository_id = repository.id

    # End the repository lookup transaction before creating the investigation.
    session.commit()

    investigation = investigation_service.start_investigation(
        session=session,
        repository_id=repository_id,
    )
    investigation_id = investigation.id

    # Revalidate the repository path after creating the history record.
    try:
        repository_path = repository_service.validate_repository_path(
            repository.root_path
        )

    except FileNotFoundError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Repository path does not exist.",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository path does not exist.",
        ) from exc

    except NotADirectoryError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Repository path must be a directory.",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository path must be a directory.",
        ) from exc

    except RepositoryOutsideWorkspaceError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Repository path is outside the configured workspace.",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository path is outside the configured workspace.",
        ) from exc

    try:
        scan_result = ScanOrchestrator().scan(repository_path)

    except FileNotFoundError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Repository path does not exist.",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository path does not exist.",
        ) from exc

    except NotADirectoryError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Repository path must be a directory.",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository path must be a directory.",
        ) from exc

    except ValueError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Repository could not be scanned due to invalid input.",
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository could not be scanned due to invalid input.",
        ) from exc

    except RuffAnalyzerError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Static analysis is temporarily unavailable.",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Static analysis is temporarily unavailable.",
        ) from exc

    except Exception as exc:
        logger.exception(
            "Unexpected error while scanning repository %s.",
            repository_id,
        )
        mark_investigation_failed(
            session,
            investigation_id,
            "Investigation failed due to an internal error.",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Investigation failed due to an internal error.",
        ) from exc

    try:
        return investigation_service.persist_scan(
            session=session,
            repository_id=repository_id,
            scan_result=scan_result,
            investigation_id=investigation_id,
        )

    except ValueError as exc:
        mark_investigation_failed(
            session,
            investigation_id,
            "Investigation results could not be persisted.",
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Investigation results could not be persisted.",
        ) from exc

    except SQLAlchemyError:
        mark_investigation_failed(
            session,
            investigation_id,
            "Investigation results could not be persisted.",
        )
        raise

    except Exception as exc:
        logger.exception(
            "Unexpected error while persisting investigation %s.",
            investigation_id,
        )
        mark_investigation_failed(
            session,
            investigation_id,
            "Investigation failed due to an internal error.",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Investigation failed due to an internal error.",
        ) from exc


@router.get(
    "",
    response_model=list[InvestigationResponse],
)
def list_investigations(
    current_user: CurrentUser,
    session: SessionDep,
) -> list[Investigation]:
    """Return investigation history for the authenticated user."""

    statement = (
        select(Investigation)
        .join(Repository)
        .where(Repository.user_id == current_user.id)
        .order_by(Investigation.started_at.desc())
    )

    return list(session.scalars(statement).all())


@router.get(
    "/{investigation_id}",
    response_model=InvestigationResponse,
)
def get_investigation(
    investigation_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> Investigation:
    """Return one investigation if it belongs to the authenticated user."""

    statement = (
        select(Investigation)
        .join(Repository)
        .where(
            Investigation.id == investigation_id,
            Repository.user_id == current_user.id,
        )
    )

    investigation = session.scalar(statement)

    if investigation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found.",
        )

    return investigation


@router.get(
    "/{investigation_id}/findings",
    response_model=list[InvestigationFindingResponse],
)
def list_investigation_findings(
    investigation_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> list[InvestigationFindingResponse]:
    """Return findings and their dispositions for an owned investigation."""

    statement = (
        select(InvestigationFinding, ORMFinding)
        .join(
            Investigation,
            InvestigationFinding.investigation_id == Investigation.id,
        )
        .join(
            Repository,
            Investigation.repository_id == Repository.id,
        )
        .join(
            ORMFinding,
            InvestigationFinding.finding_id == ORMFinding.id,
        )
        .where(
            Investigation.id == investigation_id,
            Repository.user_id == current_user.id,
        )
    )

    rows = session.execute(statement).all()

    if not rows:
        investigation_exists = session.scalar(
            select(Investigation.id)
            .join(Repository)
            .where(
                Investigation.id == investigation_id,
                Repository.user_id == current_user.id,
            )
        )

        if investigation_exists is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Investigation not found.",
            )

    return [
        InvestigationFindingResponse(
            disposition=link.disposition,
            finding=FindingResponse.model_validate(finding),
        )
        for link, finding in rows
    ]
