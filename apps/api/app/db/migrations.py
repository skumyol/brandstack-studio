"""Programmatic Alembic runner + the set of tables Alembic owns."""
from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

# Tables created by Alembic revisions (not by the legacy create_all bootstrap).
ALEMBIC_MANAGED_TABLES = {
    "knowledge_records", "project_revisions",
    "agent_role_settings", "jobs", "project_events",
    "search_chunks", "source_pages", "research_notes",
    "artifacts", "artifact_versions", "artifact_dependencies", "artifact_critiques",
}

_API_ROOT = Path(__file__).resolve().parents[2]


def alembic_config(url: str | None = None, connection=None) -> Config:
    cfg = Config(str(_API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_ROOT / "migrations"))
    if url:
        cfg.attributes["url"] = url
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def legacy_tables(metadata):
    return [t for t in metadata.sorted_tables if t.name not in ALEMBIC_MANAGED_TABLES]


def upgrade_to_head(engine) -> None:
    with engine.begin() as conn:
        command.upgrade(alembic_config(connection=conn), "head")
