"""Deployment revision v1 columns and run FK.

Revision ID: 20261127_0002
Revises: 20261123_0001
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261127_0002"
down_revision = "20261123_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    rev_cols = {c["name"] for c in insp.get_columns("deployment_revisions")}
    if "fingerprint_hash" not in rev_cols:
        op.add_column("deployment_revisions", sa.Column("fingerprint_hash", sa.String(64)))
        op.create_index(
            "ix_deployment_revisions_fingerprint_hash",
            "deployment_revisions",
            ["fingerprint_hash"],
        )
    if "schema_version" not in rev_cols:
        op.add_column("deployment_revisions", sa.Column("schema_version", sa.String(64)))
    if "completeness" not in rev_cols:
        op.add_column("deployment_revisions", sa.Column("completeness", sa.String(32)))
    if "observed_at" not in rev_cols:
        op.add_column("deployment_revisions", sa.Column("observed_at", sa.DateTime()))

    run_cols = {c["name"] for c in insp.get_columns("runs")}
    if "deployment_revision_id" not in run_cols:
        op.add_column(
            "runs",
            sa.Column("deployment_revision_id", sa.Integer(), nullable=True),
        )
        op.create_foreign_key(
            "fk_runs_deployment_revision_id",
            "runs",
            "deployment_revisions",
            ["deployment_revision_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_index("ix_runs_deployment_revision_id", "runs", ["deployment_revision_id"])


def downgrade() -> None:
    op.drop_index("ix_runs_deployment_revision_id", table_name="runs")
    op.drop_constraint("fk_runs_deployment_revision_id", "runs", type_="foreignkey")
    op.drop_column("runs", "deployment_revision_id")
    op.drop_index("ix_deployment_revisions_fingerprint_hash", table_name="deployment_revisions")
    op.drop_column("deployment_revisions", "observed_at")
    op.drop_column("deployment_revisions", "completeness")
    op.drop_column("deployment_revisions", "schema_version")
    op.drop_column("deployment_revisions", "fingerprint_hash")