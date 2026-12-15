from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from gitsherlock.auth.token import decode_access_token
from gitsherlock.storage.config import get_database_url
from gitsherlock.storage.orm import User
from gitsherlock.storage.orm.database import (
    create_database_engine,
    create_session_factory,
)

DATABASE_URL = get_database_url("sqlite:///./.gitsherlock/gitsherlock.db")

engine: Engine = create_database_engine(DATABASE_URL)
SessionLocal: sessionmaker[Session] = create_session_factory(engine)

bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]

CredentialsDep = Annotated[
    HTTPAuthorizationCredentials | None,
    Depends(bearer_scheme),
]


def get_current_user(
    credentials: CredentialsDep,
    session: SessionDep,
) -> User:
    """Verify the JWT and retrieve the authenticated user."""

    unauthorized = HTTPException(
        status_code=401,
        detail="Invalid or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorized

    try:
        payload = decode_access_token(credentials.credentials)
        subject = payload.get("sub")

        if not isinstance(subject, str) or not subject.isdigit():
            raise unauthorized

        user_id = int(subject)

    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized from None

    user = session.get(User, user_id)

    if user is None:
        raise unauthorized

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
