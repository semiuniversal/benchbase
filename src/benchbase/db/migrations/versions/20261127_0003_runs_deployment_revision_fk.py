"""Ensure runs.deployment_revision_id FK and index (idempotent).

Revision ID: 20261127_0003
Revises: 20261127_0002
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261127_0003"
down_revision = "20261127_0002"
branch_labels = None
depends_on = None


def _has_fk_to_deployment_revisions(insp) -> bool:
    for fk in insp.get_foreign_keys("runs"):
        if fk.get("referred_table") == "deployment_revisions":
            return True
    return False


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if "runs" not in insp.get_table_names():
        return

    indexes = {i["name"] for i in insp.get_indexes("runs")}
    if "ix_runs_deployment_revision_id" not in indexes:
        run_cols = {c["name"] for c in insp.get_columns("runs")}
        if "deployment_revision_id" in run_cols:
            op.create_index(
                "ix_runs_deployment_revision_id",
                "runs",
                ["deployment_revision_id"],
            )

    if not _has_fk_to_deployment_revisions(insp):
        run_cols = {c["name"] for c in insp.get_columns("runs")}
        if "deployment_revision_id" not in run_cols:
            op.add_column(
                "runs",
                sa.Column("deployment_revision_id", sa.Integer(), nullable=True),
            )
        with op.batch_alter_table("runs") as batch:
            batch.create_foreign_key(
                "fk_runs_deployment_revision_id",
                "deployment_revisions",
                ["deployment_revision_id"],
                ["id"],
                ondelete="SET NULL",
            )


def downgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    if "ix_runs_deployment_revision_id" in {i["name"] for i in insp.get_indexes("runs")}:
        op.drop_index("ix_runs_deployment_revision_id", table_name="runs")
    if _has_fk_to_deployment_revisions(insp):
        with op.batch_alter_table("runs") as batch:
            batch.drop_constraint("fk_runs_deployment_revision_id", type_="foreignkey")