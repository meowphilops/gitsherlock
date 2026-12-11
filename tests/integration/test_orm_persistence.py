from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from gitsherlock.storage.orm import Base, Repository, User
from gitsherlock.storage.orm.database import (
    create_database_engine,
    create_session_factory,
)


def test_user_and_repository_persistence():
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    SessionFactory = create_session_factory(engine)

    with SessionFactory() as session:
        user = User(
            email="developer@example.com",
            password_hash="test_hash",
        )

        session.add(user)
        session.flush()

        repository = Repository(
            user_id=user.id,
            name="GitSherlock",
            root_path="/home/dev/projects/gitsherlock",
        )

        session.add(repository)
        session.commit()

        saved_user = session.scalar(
            select(User).where(User.email == "developer@example.com")
        )

        saved_repository = session.scalar(
            select(Repository).where(Repository.name == "GitSherlock")
        )

        assert saved_user is not None
        assert saved_repository is not None
        assert saved_repository.user_id == saved_user.id

    engine.dispose()


def test_duplicate_repository_path_is_rejected():
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    SessionFactory = create_session_factory(engine)

    with SessionFactory() as session:
        user = User(
            email="developer@example.com",
            password_hash="test_hash",
        )
        session.add(user)
        session.flush()

        repository = Repository(
            user_id=user.id,
            name="GitSherlock",
            root_path="/home/dev/projects/gitsherlock",
        )
        session.add(repository)
        session.commit()

        duplicate = Repository(
            user_id=user.id,
            name="GitSherlock Copy",
            root_path="/home/dev/projects/gitsherlock",
        )
        session.add(duplicate)

        try:
            session.commit()
            raise AssertionError("Duplicate repository was accepted")
        except IntegrityError:
            session.rollback()

    engine.dispose()
