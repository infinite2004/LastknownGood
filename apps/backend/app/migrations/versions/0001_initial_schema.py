"""Initial schema — creates all LastKnownGood tables from the ORM metadata.

Revision ID: 0001
Revises:
Create Date: 2026-08-04
"""

from alembic import op

from app.db.base import Base
from app.db.models import entities  # noqa: F401 - register models

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind())
