"""Project knowledge records and revision counter.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _exists(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def _index_exists(table: str, name: str) -> bool:
    return any(i["name"] == name for i in sa.inspect(op.get_bind()).get_indexes(table))


def upgrade() -> None:
    # Guarded per table and index: SQLite DDL is not transactional, so an
    # interrupted run can leave some objects behind without a version row.
    if not _exists("knowledge_records"):
        op.create_table(
        "knowledge_records",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("subject", sa.String(128), nullable=False),
        sa.Column("content", sa.Text, nullable=False, server_default=""),
        sa.Column("category", sa.String(32), nullable=False, server_default="fact"),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("source_ref", sa.Text, nullable=False, server_default="{}"),
        sa.Column("status", sa.String(16), nullable=False, server_default="proposed"),
        sa.Column("authority", sa.String(24), nullable=False, server_default="inferred"),
        sa.Column("verified", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("supersedes_id", sa.Integer, sa.ForeignKey("knowledge_records.id"), nullable=True),
        sa.Column("conflicts_with_id", sa.Integer, sa.ForeignKey("knowledge_records.id"), nullable=True),
        sa.Column("reason", sa.Text, nullable=False, server_default=""),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="user"),
        sa.Column("revision", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    if _exists("knowledge_records"):
        for name, cols in (
            ("ix_knowledge_records_project_id", ["project_id"]),
            ("ix_knowledge_records_subject", ["subject"]),
            ("ix_knowledge_records_status", ["status"]),
            ("ix_knowledge_records_supersedes_id", ["supersedes_id"]),
        ):
            if not _index_exists("knowledge_records", name):
                op.create_index(name, "knowledge_records", cols)
    if not _exists("project_revisions"):
        op.create_table(
            "project_revisions",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("revision", sa.Integer, nullable=False),
            sa.Column("actor", sa.String(64), nullable=False, server_default="user"),
            sa.Column("summary", sa.Text, nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime, nullable=False),
        )
    if _exists("project_revisions") and not _index_exists("project_revisions", "ix_project_revisions_project_id"):
        op.create_index("ix_project_revisions_project_id", "project_revisions", ["project_id"])


def downgrade() -> None:
    for name in ("project_revisions", "knowledge_records"):
        if _exists(name):
            op.drop_table(name)
