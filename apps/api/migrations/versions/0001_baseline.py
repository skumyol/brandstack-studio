"""Baseline: the legacy schema.

Legacy tables are still created by Base.metadata.create_all plus the guarded
ALTER TABLE blocks in app/main.py, so this revision is intentionally empty.
It exists so every database (new or existing) has a version to build on.
New tables and columns must be added as Alembic revisions from now on.

Revision ID: 0001
Revises:
"""
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
