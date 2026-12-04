"""Store optional short titles on event refinements."""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("refinements", sa.Column("short_title", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("refinements", "short_title")
