"""Historical evidence tombstones, unverified origin claims, and paid request receipts."""

from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns: list[tuple[str, str, sa.types.TypeEngine[Any]]] = [
        ("evidence", "deleted_at", sa.DateTime(timezone=True)),
        ("reports", "checksum", sa.String(64)),
        ("capture_items", "provenance", sa.String(40)),
    ]
    for table, name, type_ in columns:
        if name not in {column["name"] for column in sa.inspect(bind).get_columns(table)}:
            op.add_column(table, sa.Column(name, type_, nullable=True))
    bind.execute(
        sa.text(
            "UPDATE capture_items SET provenance=CASE source WHEN 'wearable_import' THEN 'claimed_wearable' WHEN 'manual' THEN 'manual_import' ELSE 'unknown' END WHERE provenance IS NULL"
        )
    )
    if not sa.inspect(bind).has_table("diagnosis_request_receipts"):
        op.create_table(
            "diagnosis_request_receipts",
            sa.Column("request_key", sa.String(64), primary_key=True),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
            sa.Column("context_digest", sa.String(64), nullable=False),
            sa.Column("diagnosis_id", sa.Integer(), sa.ForeignKey("diagnoses.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    raise RuntimeError("Restore a matching older application/backup; provenance and request receipts must not be discarded.")
