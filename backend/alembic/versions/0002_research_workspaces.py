"""Persist target sequences, dataset releases, research context and assistant history."""
from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def record():
    return (
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("organisation_id", sa.String(64), sa.ForeignKey("organisations.id"), nullable=False, index=True),
    )


def project():
    return sa.Column("project_id", sa.String(64), sa.ForeignKey("projects.id"), nullable=False, index=True)


def scientific():
    return (
        sa.Column("project_id", sa.String(64), sa.ForeignKey("projects.id"), nullable=True, index=True),
        sa.Column("provenance_id", sa.String(64), sa.ForeignKey("provenance.id"), nullable=True),
        sa.Column("validation_status", sa.String(64), nullable=False),
    )


def upgrade():
    op.create_table(
        "target_sequences", *record(), *scientific(),
        sa.Column("target_id", sa.String(64), sa.ForeignKey("targets.id"), nullable=False, index=True),
        sa.Column("accession", sa.String(32), nullable=True),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("length", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("object_key", sa.String(200), nullable=False),
        sa.UniqueConstraint("target_id", "content_hash"),
    )
    op.create_table(
        "dataset_artifacts", *record(), *scientific(),
        sa.Column("dataset_id", sa.String(64), sa.ForeignKey("datasets.id"), nullable=False, unique=True),
        sa.Column("raw_key", sa.String(200), nullable=False),
        sa.Column("records_key", sa.String(200), nullable=False),
        sa.Column("quality", sa.JSON(), nullable=False),
        sa.Column("split", sa.JSON(), nullable=False),
        sa.Column("processing", sa.JSON(), nullable=False),
    )
    op.create_table(
        "research_workspaces", *record(), project(),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("selection", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.UniqueConstraint("user_id", "project_id"),
    )
    op.create_table(
        "research_threads", *record(), project(),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("title", sa.String(200), nullable=False),
    )
    op.create_table(
        "research_turns", *record(),
        sa.Column("thread_id", sa.String(64), sa.ForeignKey("research_threads.id"), nullable=False, index=True),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("reply", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(100), nullable=False),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("proposal", sa.JSON(), nullable=True),
        sa.Column("job_ids", sa.JSON(), nullable=False),
    )


def downgrade():
    for name in ("research_turns", "research_threads", "research_workspaces", "dataset_artifacts", "target_sequences"):
        op.drop_table(name)
