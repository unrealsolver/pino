"""Give published events an identity independent of their refinement."""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "public_events",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "refinement_id",
            sa.String(),
            sa.ForeignKey("refinements.id", deferrable=True, initially="DEFERRED"),
            nullable=False,
            unique=True,
        ),
        if_not_exists=True,
    )
    op.execute(
        """
        INSERT INTO public_events (id, refinement_id)
        SELECT r.id, r.id FROM refinements AS r
        WHERE r.content_kind = 'event'
          AND NOT EXISTS (SELECT 1 FROM public_events AS e WHERE e.refinement_id = r.id)
        """
    )


def downgrade() -> None:
    op.drop_table("public_events")
