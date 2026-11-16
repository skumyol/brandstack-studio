"""Typed specialist tasks. The Lead Strategist delegates through this contract
instead of free-form agent calls: every task states its objective, scope, the
project revision it was planned against, allowed tools, expected output shape,
budget, and whether the user must approve it first."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.models import Job, Project
from app.services import jobs
from app.services.knowledge import current_revision
from app.services.agent_tool_policy import ROLE_TOOLS

TaskKind = Literal["research", "critique"]
JOB_KIND = {"research": "research.run", "critique": "critique.run"}
OUTPUT_SHAPE = {
    "research": "research_note{summary, findings[{claim, source_ids}], contradictions, gaps, implications}",
    "critique": "critique{verdict, issues[{severity, rationale, suggestion}], missing_evidence}",
}


class Budget(BaseModel):
    max_queries: int = Field(4, ge=1, le=8)
    max_sources: int = Field(12, ge=1, le=30)
    timeout_sec: int = Field(600, ge=10, le=900)


class TaskSpec(BaseModel):
    kind: TaskKind
    objective: str = Field(min_length=8, max_length=1000)
    scope: str = Field("", max_length=1000)
    allowed_tools: list[str] = ["web_search"]
    budget: Budget = Budget()
    initiated_by: Literal["user", "lead_strategist"] = "user"
    requires_approval: bool | None = None  # None → policy default
    artifact_id: int | None = None  # critique target
    snapshot_revision: int | None = None

    @model_validator(mode="before")
    @classmethod
    def tool_defaults(cls, data):
        if isinstance(data, dict) and data.get("kind") == "critique" and "allowed_tools" not in data:
            return {**data, "allowed_tools": list(ROLE_TOOLS["strategy_critic"])}
        return data

    @model_validator(mode="after")
    def validate_tools(self):
        role = "research_analyst" if self.kind == "research" else "strategy_critic"
        if set(self.allowed_tools) - set(ROLE_TOOLS[role]):
            raise ValueError(f"Tools must be allowed for {role}")
        return self

    def approval_needed(self) -> bool:
        if self.requires_approval is not None:
            return self.requires_approval
        # Cost-bearing work the Lead decides on its own needs the user's OK.
        return self.initiated_by == "lead_strategist" and self.kind == "research"


def delegate(db: Session, project: Project, spec: TaskSpec, *, user_id: int, key: str | None = None) -> Job | None:
    spec.snapshot_revision = current_revision(db, project.id)
    job = jobs.enqueue(
        db, project.id, JOB_KIND[spec.kind], {"spec": spec.model_dump(), "expected_output": OUTPUT_SHAPE[spec.kind]},
        user_id=user_id, key=key, timeout_sec=spec.budget.timeout_sec,
    )
    if job and spec.approval_needed() and job.status == "queued":
        job.status = "awaiting_approval"
        db.commit()
        jobs.emit_event(db, project.id, "task.approval_needed",
                        {"job_id": job.id, "kind": spec.kind, "objective": spec.objective})
    return job


def approve(db: Session, job: Job) -> bool:
    if job.status != "awaiting_approval":
        return False
    job.status, job.run_after = "queued", jobs._now()
    db.commit()
    return True


def reject(db: Session, job: Job) -> bool:
    if job.status != "awaiting_approval":
        return False
    job.status = "cancelled"
    db.commit()
    return True
