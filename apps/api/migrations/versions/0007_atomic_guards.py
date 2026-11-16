"""Atomicity guards: one revision row per (project, revision) and at most one
running job per project, so concurrent commits/claims lose instead of racing.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def _exists(name: str) -> bool:
    return name in sa.inspect(op.get_bind()).get_table_names()


def _index_exists(table: str, name: str) -> bool:
    return any(i["name"] == name for i in sa.inspect(op.get_bind()).get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()
    if _exists("project_revisions") and not _index_exists("project_revisions", "uq_project_revision"):
        # Collapse duplicates left by interrupted pre-index runs; keep the newest row.
        bind.execute(sa.text(
            "DELETE FROM project_revisions WHERE id NOT IN "
            "(SELECT MAX(id) FROM project_revisions GROUP BY project_id, revision)"
        ))
        op.create_index("uq_project_revision", "project_revisions", ["project_id", "revision"], unique=True)
    if _exists("jobs") and not _index_exists("jobs", "uq_jobs_one_running_per_project"):
        # A crashed multi-worker run can leave two 'running' rows for one project;
        # requeue all but the newest before the partial unique index goes in.
        bind.execute(sa.text(
            "UPDATE jobs SET status = 'queued', error = 'requeued for unique-index upgrade', "
            "updated_at = CURRENT_TIMESTAMP WHERE status = 'running' AND id NOT IN "
            "(SELECT MAX(id) FROM jobs WHERE status = 'running' GROUP BY project_id)"
        ))
        op.create_index("uq_jobs_one_running_per_project", "jobs", ["project_id"], unique=True,
                        sqlite_where=sa.text("status = 'running'"),
                        postgresql_where=sa.text("status = 'running'"))


def downgrade() -> None:
    if _exists("jobs") and _index_exists("jobs", "uq_jobs_one_running_per_project"):
        op.drop_index("uq_jobs_one_running_per_project", table_name="jobs")
    if _exists("project_revisions") and _index_exists("project_revisions", "uq_project_revision"):
        op.drop_index("uq_project_revision", table_name="project_revisions")
