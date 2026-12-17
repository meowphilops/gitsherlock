"""add investigation failure reason

Revision ID: 109cc4320029
Revises: dca1de69da19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "109cc4320029"
down_revision: str | Sequence[str] | None = "dca1de69da19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add failure reason to investigations."""
    op.add_column(
        "investigations",
        sa.Column("failure_reason", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Remove failure reason from investigations."""
    op.drop_column("investigations", "failure_reason")
