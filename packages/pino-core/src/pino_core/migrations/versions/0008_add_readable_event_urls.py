"""Assign stable URL suffixes and freeze existing short titles for links."""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("public_events", sa.Column("short_id", sa.String()))
    op.add_column("public_events", sa.Column("url_title", sa.Text()))
    op.execute(
        """
        WITH compact_ids AS (
            SELECT id, replace(lower(id), '-', '') AS compact_id FROM public_events
        ), prefixes AS (
            SELECT id, compact_id, substr(compact_id, 1, 10) AS prefix,
                   count(*) OVER (PARTITION BY substr(compact_id, 1, 10)) AS prefix_count
            FROM compact_ids
        )
        UPDATE public_events
        SET short_id = CASE WHEN prefixes.prefix_count = 1 THEN prefixes.prefix
                            ELSE prefixes.compact_id END,
            url_title = (
                SELECT nullif(trim(refinements.short_title), '')
                FROM refinements WHERE refinements.id = public_events.refinement_id
            )
        FROM prefixes WHERE public_events.id = prefixes.id
        """
    )
    op.create_index("ix_public_events_short_id", "public_events", ["short_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_public_events_short_id", table_name="public_events")
    op.drop_column("public_events", "url_title")
    op.drop_column("public_events", "short_id")
