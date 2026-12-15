"""Typed diagnostic authorization v1 and optional Capture Inbox.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "action_json" not in {column["name"] for column in sa.inspect(bind).get_columns("experiments")}:
        op.add_column("experiments", sa.Column("action_json", sa.Text(), nullable=True))
    # Historical active/completed results are preserved. Only an unstarted legacy
    # proposal loses authorization; free text cannot be silently reinterpreted.
    bind.execute(sa.text("UPDATE experiments SET status='cancelled' WHERE status='proposed' AND action_json IS NULL"))
    bind.execute(sa.text("UPDATE projects SET workflow_state='observing' WHERE workflow_state='test_proposed'"))
    from app.db.models.entities import CaptureItem

    CaptureItem.metadata.tables["capture_items"].create(bind, checkfirst=True)


def downgrade() -> None:
    # Never discard captured photographs/history on downgrade. Use a compatible
    # backup/application pair for rollback rather than destructive schema loss.
    raise RuntimeError("Restore a pre-upgrade backup with the previous application; destructive downgrade is disabled.")
