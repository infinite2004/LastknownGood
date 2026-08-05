"""Persist structured visual inspection results.

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-05
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("diagnoses")}
    if "visual_inspection_json" not in columns:
        with op.batch_alter_table("diagnoses") as batch:
            batch.add_column(sa.Column("visual_inspection_json", sa.Text(), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("diagnoses")}
    if "visual_inspection_json" in columns:
        with op.batch_alter_table("diagnoses") as batch:
            batch.drop_column("visual_inspection_json")
