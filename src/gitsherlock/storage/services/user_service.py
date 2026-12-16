import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from gitsherlock.auth.security import hash_password, verify_password
from gitsherlock.storage.orm import User

DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


class UserService:
    """Handle user registration and authentication."""

    def register_user(
        self,
        session: Session,
        email: str,
        password: str,
    ) -> User:
        normalized_email = email.strip().lower()

        existing_user = session.scalar(
            select(User).where(User.email == normalized_email)
        )

        if existing_user is not None:
            raise ValueError("Email is already registered.")

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
        )

        try:
            session.add(user)
            session.commit()
            session.refresh(user)
        except Exception:
            session.rollback()
            raise

        return user

    def authenticate_user(
        self,
        session: Session,
        email: str,
        password: str,
    ) -> User | None:
        normalized_email = email.strip().lower()

        user = session.scalar(select(User).where(User.email == normalized_email))

        if user is None:
            verify_password(password, DUMMY_PASSWORD_HASH)
            return None

        if not verify_password(password, user.password_hash):
            return None

        return user


user_service = UserService()
