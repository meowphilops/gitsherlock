from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gitsherlock.storage.orm.base import Base

if TYPE_CHECKING:
    from gitsherlock.storage.orm.investigation_finding import (
        InvestigationFinding,
    )
    from gitsherlock.storage.orm.repository import Repository


class Finding(Base):
    __tablename__ = "findings"

    __table_args__ = (
        UniqueConstraint(
            "repository_id",
            "fingerprint",
            name="uq_repository_fingerprint",
        ),
        CheckConstraint(
            "status IN ('active', 'resolved')",
            name="ck_finding_status",
        ),
        CheckConstraint(
            "line >= 1",
            name="ck_finding_line",
        ),
        CheckConstraint(
            "severity IN ('unknown', 'low', 'medium', 'high', 'critical')",
            name="ck_finding_severity",
        ),
        CheckConstraint(
            "column_number IS NULL OR column_number >= 1",
            name="ck_finding_column",
        ),
        CheckConstraint(
            "end_line IS NULL OR end_line >= line",
            name="ck_finding_end_line",
        ),
        CheckConstraint(
            "end_column IS NULL OR end_column >= 1",
            name="ck_finding_end_column",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(32),
        primary_key=True,
    )

    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="RESTRICT"),
        nullable=False,
    )

    fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    analyzer: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    rule_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    analyzer_severity: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        default="unknown",
        server_default="unknown",
        nullable=False,
    )

    file_path: Mapped[str] = mapped_column(
        String(1024),
        nullable=False,
    )

    line: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    column_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    end_line: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    end_column: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default="active",
        nullable=False,
    )

    repository: Mapped["Repository"] = relationship(
        back_populates="findings",
    )

    investigation_links: Mapped[list["InvestigationFinding"]] = relationship(
        back_populates="finding",
    )
