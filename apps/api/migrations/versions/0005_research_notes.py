"""Research notes.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "research_notes" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "research_notes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="running"),
        sa.Column("summary", sa.Text, nullable=False, server_default=""),
        sa.Column("findings_json", sa.Text, nullable=False, server_default="[]"),
        sa.Column("sources_json", sa.Text, nullable=False, server_default="[]"),
        sa.Column("contradictions_json", sa.Text, nullable=False, server_default="[]"),
        sa.Column("gaps_json", sa.Text, nullable=False, server_default="[]"),
        sa.Column("implications_json", sa.Text, nullable=False, server_default="[]"),
        sa.Column("unsupported_json", sa.Text, nullable=False, server_default="[]"),
        sa.Column("spec_json", sa.Text, nullable=False, server_default="{}"),
        sa.Column("researched_on", sa.String(10), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_research_notes_project_id", "research_notes", ["project_id"])


def downgrade() -> None:
    if "research_notes" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("research_notes")
