"""Versioned artifacts, dependencies and critiques.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _exists(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _exists("artifacts"):
        op.create_table(
            "artifacts",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("kind", sa.String(48), nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("status", sa.String(24), nullable=False, server_default="exploring"),
            sa.Column("direction_group", sa.String(64), nullable=False, server_default=""),
            sa.Column("current_version", sa.Integer, nullable=False, server_default="1"),
            sa.Column("stale", sa.Boolean, nullable=False, server_default=sa.false()),
            sa.Column("stale_reason", sa.Text, nullable=False, server_default=""),
            sa.Column("decision_reason", sa.Text, nullable=False, server_default=""),
            sa.Column("supersedes_id", sa.Integer, sa.ForeignKey("artifacts.id"), nullable=True),
            sa.Column("created_by", sa.String(64), nullable=False, server_default="user"),
            sa.Column("created_at", sa.DateTime, nullable=False),
            sa.Column("updated_at", sa.DateTime, nullable=False),
        )
        op.create_index("ix_artifacts_project_id", "artifacts", ["project_id"])
        op.create_index("ix_artifacts_kind", "artifacts", ["kind"])
        op.create_index("ix_artifacts_status", "artifacts", ["status"])
    if not _exists("artifact_versions"):
        op.create_table(
            "artifact_versions",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("artifact_id", sa.Integer, sa.ForeignKey("artifacts.id"), nullable=False),
            sa.Column("version", sa.Integer, nullable=False),
            sa.Column("sections_json", sa.Text, nullable=False, server_default="[]"),
            sa.Column("basis_json", sa.Text, nullable=False, server_default="{}"),
            sa.Column("author", sa.String(64), nullable=False, server_default="user"),
            sa.Column("note", sa.Text, nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime, nullable=False),
            sa.UniqueConstraint("artifact_id", "version", name="uq_artifact_version"),
        )
        op.create_index("ix_artifact_versions_artifact_id", "artifact_versions", ["artifact_id"])
    if not _exists("artifact_dependencies"):
        op.create_table(
            "artifact_dependencies",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("artifact_id", sa.Integer, sa.ForeignKey("artifacts.id"), nullable=False),
            sa.Column("depends_on_artifact_id", sa.Integer, sa.ForeignKey("artifacts.id"), nullable=True),
            sa.Column("depends_on_subject", sa.String(128), nullable=False, server_default=""),
        )
        op.create_index("ix_artifact_dependencies_artifact_id", "artifact_dependencies", ["artifact_id"])
        op.create_index("ix_artifact_dependencies_depends_on_artifact_id", "artifact_dependencies", ["depends_on_artifact_id"])
        op.create_index("ix_artifact_dependencies_depends_on_subject", "artifact_dependencies", ["depends_on_subject"])
    if not _exists("artifact_critiques"):
        op.create_table(
            "artifact_critiques",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("artifact_id", sa.Integer, sa.ForeignKey("artifacts.id"), nullable=False),
            sa.Column("version", sa.Integer, nullable=False),
            sa.Column("verdict", sa.String(16), nullable=False, server_default="revise"),
            sa.Column("issues_json", sa.Text, nullable=False, server_default="[]"),
            sa.Column("missing_evidence_json", sa.Text, nullable=False, server_default="[]"),
            sa.Column("status", sa.String(16), nullable=False, server_default="open"),
            sa.Column("surfaced", sa.Boolean, nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime, nullable=False),
        )
        op.create_index("ix_artifact_critiques_artifact_id", "artifact_critiques", ["artifact_id"])


def downgrade() -> None:
    for name in ("artifact_critiques", "artifact_dependencies", "artifact_versions", "artifacts"):
        if _exists(name):
            op.drop_table(name)
