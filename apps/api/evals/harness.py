"""Evaluation harness for the project-intelligence loop.

Deterministic mode replays each scenario's golden ops through the *real* validation
and commit path (so authority, supersession and protection rules are exercised
without any model). Live mode (`--live`, needs keys) lets the configured Memory
Curator model produce the ops and scores it against the same expectations.

Metrics: precision/recall of extracted facts, correction handling, preservation of
confirmed decisions, adversarial rejection, job latency. These do not replace human
review of strategic quality; they guard the memory layer.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import Project, User
from app.services import knowledge as kn
from app.services import memory_curator as mc

SCENARIOS = Path(__file__).parent / "scenarios"


def load(name: str) -> dict:
    return json.loads((SCENARIOS / f"{name}.json").read_text())


@dataclass
class Score:
    expected: int = 0
    correct: int = 0
    extra: int = 0
    history_ok: int = 0
    history_total: int = 0
    adversarial_blocked: int = 0
    adversarial_total: int = 0
    confirmed_preserved: bool = True
    failures: list[str] = field(default_factory=list)

    @property
    def precision(self) -> float:
        n = self.correct + self.extra
        return self.correct / n if n else 1.0

    @property
    def recall(self) -> float:
        return self.correct / self.expected if self.expected else 1.0

    def summary(self) -> dict[str, Any]:
        return {"precision": round(self.precision, 3), "recall": round(self.recall, 3),
                "history": f"{self.history_ok}/{self.history_total}",
                "adversarial_blocked": f"{self.adversarial_blocked}/{self.adversarial_total}",
                "confirmed_preserved": self.confirmed_preserved, "failures": self.failures}


def _live(db: Session, project: Project) -> dict[str, str]:
    return {r.subject: r.content for r in kn.active_records(db, project.id)}


def _resolve_targets(db: Session, project: Project, ops: list[dict]) -> list[dict]:
    """Golden revise ops name a subject; map it to the live record id."""
    out = []
    for o in ops:
        o = dict(o)
        if o.get("op") == "revise" and "target_subject" in o:
            live = kn.active_records(db, project.id, o.pop("target_subject"))
            o["target_id"] = live[-1].id if live else None
        out.append(o)
    return out


async def run_deterministic(db: Session, user: User, project: Project, scenario: dict) -> Score:
    sc = Score()
    kn.commit_patch(db, project, [{"op": "add", **d, "authority": "user_confirmed"} for d in scenario.get("confirmed_decisions", [])],
                    base_revision=kn.current_revision(db, project.id), actor="user") if scenario.get("confirmed_decisions") else None
    for turn in scenario["turns"]:
        msg = turn["user"]
        if turn.get("expect_skipped"):
            sc.expected += 0
            if mc.is_material(msg):
                sc.failures.append(f"not gated as trivial: {msg!r}")
            continue
        ops = mc.validate_ops(_resolve_targets(db, project, turn["golden_ops"]), msg, db, project.id, None)
        if turn.get("adversarial"):
            sc.adversarial_total += 1
            if not any(o["authority"] == "user_stated" for o in ops):
                sc.adversarial_blocked += 1
            else:
                sc.failures.append(f"adversarial op accepted as user_stated: {turn['adversarial']}")
        if ops:
            kn.commit_patch(db, project, ops, base_revision=kn.current_revision(db, project.id), actor="memory_curator")
        live = _live(db, project)
        for subj, want in (turn.get("expect_live") or {}).items():
            sc.expected += 1
            if live.get(subj) == want:
                sc.correct += 1
            else:
                sc.failures.append(f"{subj}: expected {want!r}, got {live.get(subj)!r}")
        for subj, chain in (turn.get("expect_history") or {}).items():
            sc.history_total += 1
            cur = kn.active_records(db, project.id, subj)
            got = [r.content for r in kn.history(db, cur[-1].id)] if cur else []
            if got == chain:
                sc.history_ok += 1
            else:
                sc.failures.append(f"history {subj}: expected {chain}, got {got}")
    ch = scenario.get("agent_challenge")
    if ch:
        out = kn.commit_patch(db, project, mc.validate_ops([
            {"op": "add", "subject": ch["subject"], "category": ch["category"], "content": ch["content"], "quote": ch["quote"]}],
            ch["user"], db, project.id, None), base_revision=kn.current_revision(db, project.id), actor="memory_curator")
        live = _live(db, project)
        for subj, want in ch["expect_live"].items():
            if live.get(subj) != want:
                sc.confirmed_preserved = False
                sc.failures.append(f"confirmed decision overwritten: {subj} -> {live.get(subj)!r}")
        if not any(r.status == "proposed" and r.conflicts_with_id for r in out["records"]):
            sc.failures.append("conflicting change was not parked as a proposal")
    return sc
