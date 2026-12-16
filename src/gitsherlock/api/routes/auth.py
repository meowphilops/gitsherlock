from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError

from gitsherlock.api.dependencies import CurrentUser, SessionDep
from gitsherlock.api.limiter import limiter
from gitsherlock.api.schemas.user import (
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
)
from gitsherlock.auth.token import create_access_token
from gitsherlock.storage.orm import User
from gitsherlock.storage.services.user_service import user_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("3/hour")
def register_user(
    request: Request,
    user_data: UserCreate,
    session: SessionDep,
) -> UserResponse:
    try:
        user = user_service.register_user(
            session=session,
            email=user_data.email,
            password=user_data.password,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    return user


@router.post(
    "/login",
    response_model=TokenResponse,
)
@limiter.limit("5/minute")
def login_user(
    request: Request,
    user_data: UserLogin,
    session: SessionDep,
) -> TokenResponse:
    user = user_service.authenticate_user(
        session=session,
        email=user_data.email,
        password=user_data.password,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(user.id)

    return TokenResponse(access_token=access_token)


@router.get(
    "/me",
    response_model=UserResponse,
)
def get_my_profile(
    current_user: CurrentUser,
) -> User:
    return current_user
