"""Use six-character event URL IDs and preserve the original aliases."""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

_ALPHABET = "abcdefghijklmnpqrstuvwxyz123456789"


def upgrade() -> None:
    op.add_column("public_events", sa.Column("legacy_short_id", sa.String()))
    radix = len(_ALPHABET)
    capacity = radix**6
    digits = " || ".join(
        f"substr('{_ALPHABET}', CAST((slot / {radix**place}) % {radix} AS INTEGER) + 1, 1)"
        for place in reversed(range(6))
    )
    # Randomly order existing events and spread their distinct positions over
    # the code space with a multiplier coprime to the alphabet size.
    op.execute(
        f"""
        WITH assignments AS (
            SELECT id, (row_number() OVER (ORDER BY random(), id) * 104729) % {capacity} AS slot
            FROM public_events
        )
        UPDATE public_events
        SET legacy_short_id = public_events.short_id, short_id = {digits}
        FROM assignments WHERE public_events.id = assignments.id
        """
    )
    op.create_index("ix_public_events_legacy_short_id", "public_events", ["legacy_short_id"], unique=True)


def downgrade() -> None:
    op.execute(
        """
        UPDATE public_events
        SET short_id = coalesce(legacy_short_id, replace(lower(id), '-', ''))
        """
    )
    op.drop_index("ix_public_events_legacy_short_id", table_name="public_events")
    op.drop_column("public_events", "legacy_short_id")
