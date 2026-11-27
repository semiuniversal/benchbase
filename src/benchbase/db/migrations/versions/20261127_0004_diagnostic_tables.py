"""Diagnostic findings, recommendations, experiments, conclusions.

Revision ID: 20261127_0004
Revises: 20261127_0003
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261127_0004"
down_revision = "20261127_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "diagnostic_findings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rule_id", sa.String(64), nullable=False),
        sa.Column("rule_version", sa.String(16), nullable=False),
        sa.Column("model_id", sa.Integer(), sa.ForeignKey("models.id"), nullable=False),
        sa.Column("logical_deployment_key", sa.String(255)),
        sa.Column("revision_a", sa.Integer(), sa.ForeignKey("deployment_revisions.id")),
        sa.Column("revision_b", sa.Integer(), sa.ForeignKey("deployment_revisions.id")),
        sa.Column("severity", sa.String(16), nullable=False, server_default="info"),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
    )
    op.create_index(
        "ix_diagnostic_findings_model_id",
        "diagnostic_findings",
        ["model_id"],
    )

    op.create_table(
        "diagnostic_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "finding_id",
            sa.Integer(),
            sa.ForeignKey("diagnostic_findings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("template_id", sa.String(64), nullable=False),
        sa.Column("params_json", sa.Text()),
        sa.Column("confidence", sa.String(16), server_default="exploratory"),
        sa.Column("rationale", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
    )

    op.create_table(
        "diagnostic_experiments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("label", sa.String(128), nullable=False),
        sa.Column("model_id", sa.Integer(), sa.ForeignKey("models.id"), nullable=False),
        sa.Column("revision_a", sa.Integer(), sa.ForeignKey("deployment_revisions.id")),
        sa.Column("revision_b", sa.Integer(), sa.ForeignKey("deployment_revisions.id")),
        sa.Column("run_ids_json", sa.Text()),
        sa.Column("external_experiment_id", sa.String(128)),
        sa.Column("status", sa.String(32), server_default="registered"),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
        sa.Column("completed_at", sa.DateTime()),
    )

    op.create_table(
        "diagnostic_conclusions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "experiment_id",
            sa.Integer(),
            sa.ForeignKey("diagnostic_experiments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "finding_id",
            sa.Integer(),
            sa.ForeignKey("diagnostic_findings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("evidence_json", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
        ),
    )


def downgrade() -> None:
    op.drop_table("diagnostic_conclusions")
    op.drop_table("diagnostic_experiments")
    op.drop_table("diagnostic_recommendations")
    op.drop_table("diagnostic_findings")