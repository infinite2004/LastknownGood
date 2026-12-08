"""Preserve optional validated hypothesis provenance without changing action v1."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "grounding_json" not in {column["name"] for column in sa.inspect(op.get_bind()).get_columns("hypotheses")}:
        op.add_column("hypotheses", sa.Column("grounding_json", sa.Text(), nullable=True))


def downgrade() -> None:
    raise RuntimeError("Use a matching older application and pre-upgrade backup; historical provenance must not be discarded.")
