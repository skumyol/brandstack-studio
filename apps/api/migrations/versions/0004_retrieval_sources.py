"""Unified search index and per-page source processing state.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _exists(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _exists("search_chunks"):
        op.create_table(
            "search_chunks",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("collection", sa.String(16), nullable=False),
            sa.Column("ref_type", sa.String(32), nullable=False, server_default=""),
            sa.Column("ref_id", sa.Integer, nullable=False, server_default="0"),
            sa.Column("kind", sa.String(16), nullable=False, server_default="text"),
            sa.Column("page", sa.Integer, nullable=True),
            sa.Column("locator", sa.Text, nullable=False, server_default="{}"),
            sa.Column("content", sa.Text, nullable=False, server_default=""),
            sa.Column("content_hash", sa.String(64), nullable=False, server_default=""),
            sa.Column("authority", sa.String(24), nullable=False, server_default="inferred"),
            sa.Column("embedding", sa.Text, nullable=False, server_default=""),
            sa.Column("embed_model", sa.String(128), nullable=False, server_default=""),
            sa.Column("embed_dim", sa.Integer, nullable=False, server_default="0"),
            sa.Column("index_version", sa.String(32), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime, nullable=False),
        )
        op.create_index("ix_search_chunks_project_id", "search_chunks", ["project_id"])
        op.create_index("ix_search_chunks_collection", "search_chunks", ["collection"])
        op.create_index("ix_search_chunks_ref_id", "search_chunks", ["ref_id"])
    if not _exists("source_pages"):
        op.create_table(
            "source_pages",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("source_id", sa.Integer, sa.ForeignKey("source_materials.id"), nullable=False),
            sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("page", sa.Integer, nullable=False),
            sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
            sa.Column("method", sa.String(16), nullable=False, server_default=""),
            sa.Column("error", sa.Text, nullable=False, server_default=""),
            sa.Column("updated_at", sa.DateTime, nullable=False),
            sa.UniqueConstraint("source_id", "page", name="uq_source_page"),
        )
        op.create_index("ix_source_pages_source_id", "source_pages", ["source_id"])
        op.create_index("ix_source_pages_project_id", "source_pages", ["project_id"])


def downgrade() -> None:
    for name in ("source_pages", "search_chunks"):
        if _exists(name):
            op.drop_table(name)
