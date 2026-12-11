from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gitsherlock.storage.orm.base import Base

if TYPE_CHECKING:
    from gitsherlock.storage.orm.finding import Finding
    from gitsherlock.storage.orm.investigation import Investigation


class InvestigationFinding(Base):
    __tablename__ = "investigation_findings"

    __table_args__ = (
        CheckConstraint(
            "disposition IN ('new', 'existing', 'reappeared')",
            name="ck_investigation_finding_disposition",
        ),
    )

    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("investigations.id", ondelete="CASCADE"),
        primary_key=True,
    )

    finding_id: Mapped[str] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"),
        primary_key=True,
    )

    disposition: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    investigation: Mapped["Investigation"] = relationship(
        back_populates="finding_links",
    )

    finding: Mapped["Finding"] = relationship(
        back_populates="investigation_links",
    )
