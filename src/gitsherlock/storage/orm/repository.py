from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gitsherlock.storage.orm.base import Base

if TYPE_CHECKING:
    from gitsherlock.storage.orm.finding import Finding
    from gitsherlock.storage.orm.investigation import Investigation
    from gitsherlock.storage.orm.user import User


class Repository(Base):
    __tablename__ = "repositories"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "root_path",
            name="uq_user_repository_path",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    root_path: Mapped[str] = mapped_column(
        String(1024),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(
        back_populates="repositories",
    )

    investigations: Mapped[list["Investigation"]] = relationship(
        back_populates="repository",
    )

    findings: Mapped[list["Finding"]] = relationship(
        back_populates="repository",
    )
