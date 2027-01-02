"""Add durable one-use frozen diagnosis dispatch claim and job binding."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("diagnosis_request_receipts")}
    if "reserved_job_id" not in columns:
        op.add_column("diagnosis_request_receipts", sa.Column("reserved_job_id", sa.Integer(), nullable=True))
    if "dispatch_claimed_at" not in columns:
        op.add_column("diagnosis_request_receipts", sa.Column("dispatch_claimed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    raise RuntimeError("Restore a matching older application/backup; durable diagnosis dispatch receipts must not be discarded.")
