"""Project revision tracking and database-enforced one-active-test invariant.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "revision" not in {c["name"] for c in sa.inspect(bind).get_columns("projects")}:
        op.add_column("projects", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    if "project_revision" not in {c["name"] for c in sa.inspect(bind).get_columns("experiments")}:
        op.add_column("experiments", sa.Column("project_revision", sa.Integer(), nullable=True))
    if "proposal_digest" not in {c["name"] for c in sa.inspect(bind).get_columns("experiments")}:
        op.add_column("experiments", sa.Column("proposal_digest", sa.String(64), nullable=True))
    # Existing proposed tests have no trustworthy revision; preserve their history
    # but require diagnosis again. Never silently resolve multiple active tests.
    bind.execute(sa.text("UPDATE experiments SET status='cancelled' WHERE status='proposed' AND project_revision IS NULL"))
    bind.execute(sa.text("UPDATE projects SET workflow_state='observing' WHERE workflow_state='test_proposed'"))
    if "uq_active_experiment_per_project" not in {i["name"] for i in sa.inspect(bind).get_indexes("experiments")}:
        op.create_index(
            "uq_active_experiment_per_project",
            "experiments",
            ["project_id"],
            unique=True,
            sqlite_where=sa.text("status IN ('running', 'result_required')"),
        )


def downgrade() -> None:
    op.drop_index("uq_active_experiment_per_project", table_name="experiments")
    op.drop_column("experiments", "proposal_digest")
    op.drop_column("experiments", "project_revision")
    op.drop_column("projects", "revision")
