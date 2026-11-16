"""Agent role settings, durable jobs, replayable project events.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = ("project_events", "jobs", "agent_role_settings")


def _exists(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _exists("agent_role_settings"):
        op.create_table(
            "agent_role_settings",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("role", sa.String(48), nullable=False),
            sa.Column("provider", sa.String(32), nullable=False, server_default="auto"),
            sa.Column("model", sa.String(128), nullable=False, server_default="auto"),
            sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.true()),
            sa.Column("mode", sa.String(16), nullable=False, server_default="shadow"),
            sa.Column("options_json", sa.Text, nullable=False, server_default="{}"),
            sa.Column("updated_at", sa.DateTime, nullable=False),
            sa.UniqueConstraint("user_id", "role", name="uq_agent_role_user"),
        )
        op.create_index("ix_agent_role_settings_user_id", "agent_role_settings", ["user_id"])
    if not _exists("jobs"):
        op.create_table(
            "jobs",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("kind", sa.String(64), nullable=False),
            sa.Column("payload", sa.Text, nullable=False, server_default="{}"),
            sa.Column("idempotency_key", sa.String(190), nullable=True, unique=True),
            sa.Column("status", sa.String(16), nullable=False, server_default="queued"),
            sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
            sa.Column("max_attempts", sa.Integer, nullable=False, server_default="3"),
            sa.Column("run_after", sa.DateTime, nullable=False),
            sa.Column("locked_at", sa.DateTime, nullable=True),
            sa.Column("base_revision", sa.Integer, nullable=False, server_default="0"),
            sa.Column("timeout_sec", sa.Integer, nullable=False, server_default="120"),
            sa.Column("result", sa.Text, nullable=False, server_default="{}"),
            sa.Column("error", sa.Text, nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime, nullable=False),
            sa.Column("updated_at", sa.DateTime, nullable=False),
        )
        op.create_index("ix_jobs_project_id", "jobs", ["project_id"])
        op.create_index("ix_jobs_kind", "jobs", ["kind"])
        op.create_index("ix_jobs_status", "jobs", ["status"])
    if not _exists("project_events"):
        op.create_table(
            "project_events",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id"), nullable=False),
            sa.Column("type", sa.String(64), nullable=False),
            sa.Column("payload", sa.Text, nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime, nullable=False),
        )
        op.create_index("ix_project_events_project_id", "project_events", ["project_id"])


def downgrade() -> None:
    for name in TABLES:
        if _exists(name):
            op.drop_table(name)
