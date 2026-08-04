"""Add bounded evidence extraction metadata.

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    columns = {column["name"] for column in sa.inspect(connection).get_columns("evidence")}
    with op.batch_alter_table("evidence") as batch:
        if "extracted_text" not in columns:
            batch.add_column(sa.Column("extracted_text", sa.Text(), nullable=True))
        if "extraction_status" not in columns:
            batch.add_column(sa.Column("extraction_status", sa.String(length=20), nullable=False, server_default="pending"))
        if "extraction_metadata_json" not in columns:
            batch.add_column(sa.Column("extraction_metadata_json", sa.Text(), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("evidence")}
    with op.batch_alter_table("evidence") as batch:
        for name in ("extraction_metadata_json", "extraction_status", "extracted_text"):
            if name in columns:
                batch.drop_column(name)
