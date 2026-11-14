import logging
from datetime import datetime, timezone

from fastapi import HTTPException

from app.models import ChatMessage, OutputDocument, Project, WorkflowStep
from app.services.prompts import get_workflow_steps, STEP_INSTRUCTIONS, build_step_summary_prompt

TERMINAL_STATUSES = {"completed", "skipped"}
VALID_STATUSES = {"blocked", "not_started", "active", "in_progress", "completed", "skipped"}
# "active": the first open step, the project's main focus.
# "in_progress": a later step the studio started early to work in parallel
#   (e.g. naming alongside the brand story). It keeps its status until it is
#   completed or skipped; later untouched steps stay "blocked" (upcoming).


def ordered_steps(project: Project) -> list[WorkflowStep]:
    return sorted(project.workflow_steps, key=lambda step: step.order_index)


def workflow_step_label(project: Project, step_key: str) -> str:
    return next((step.label for step in project.workflow_steps if step.step_key == step_key), "")


def ensure_workflow_rows(project: Project) -> None:
    existing = {step.step_key for step in project.workflow_steps}
    for index, (key, label) in enumerate(get_workflow_steps(project.project_type)):
        if key not in existing:
            project.workflow_steps.append(
                WorkflowStep(
                    project_id=project.id,
                    step_key=key,
                    label=label,
                    order_index=index,
                    status="blocked",
                )
            )


def _normalize_statuses(steps: list[WorkflowStep]) -> list[WorkflowStep]:
    """Normalize step statuses without ensuring template rows exist."""
    if not steps:
        return steps

    if all(step.status == "not_started" for step in steps):
        steps[0].status = "active"
        steps[0].updated_at = datetime.now(timezone.utc)
        for step in steps[1:]:
            step.status = "blocked"
            step.updated_at = datetime.now(timezone.utc)
        return steps

    active_assigned = False
    for step in steps:
        if step.status not in VALID_STATUSES:
            step.status = "blocked"

        if step.status in TERMINAL_STATUSES:
            continue

        if not active_assigned:
            step.status = "active"
            active_assigned = True
        elif step.status in ("in_progress", "active"):
            # Once started, a step never relocks (e.g. after reopening an earlier one).
            step.status = "in_progress"
        else:
            step.status = "blocked"

    return steps


def normalize_workflow(project: Project) -> list[WorkflowStep]:
    # Only initialize an empty legacy project. Filling every missing template
    # row on each read silently recreated steps a studio deliberately removed.
    if not project.workflow_steps:
        ensure_workflow_rows(project)
    steps = ordered_steps(project)
    return _normalize_statuses(steps)


def mark_step_status(project: Project, step_key: str, status: str) -> WorkflowStep:
    if status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid workflow status")

    normalize_workflow(project)
    steps = ordered_steps(project)
    target = next((step for step in steps if step.step_key == step_key), None)
    if not target:
        raise HTTPException(status_code=404, detail="Workflow step not found")

    if status in ("active", "in_progress") and target.status == "blocked":
        # Starting a later step early: work on it in parallel with the current one.
        status = "in_progress"
    elif status == "active" and target.status in TERMINAL_STATUSES:
        # Reopening a finished step: if it isn't the first open step, keep it in parallel.
        first_open = next((s for s in steps if s.status not in TERMINAL_STATUSES), None)
        if first_open is not None and first_open.order_index < target.order_index:
            status = "in_progress"

    target.status = status
    target.updated_at = datetime.now(timezone.utc)
    normalize_workflow(project)
    return target


def complete_step(project: Project, step_key: str) -> None:
    if not step_key:
        return

    normalize_workflow(project)
    step = next((row for row in ordered_steps(project) if row.step_key == step_key), None)
    if not step or step.status == "completed":
        return

    step.status = "completed"
    step.updated_at = datetime.now(timezone.utc)
    normalize_workflow(project)


async def summarize_step(project: Project, step_key: str, db, user) -> str | None:
    """Generate an AI summary of a completed workflow step and save it as an output.
    Returns the summary text, or None if there was nothing to summarize."""
    from app.services.model_router import ModelRouter

    log = logging.getLogger("brandstack")

    step = next((s for s in ordered_steps(project) if s.step_key == step_key), None)
    if not step:
        return None

    # Collect chat messages for this step (all threads)
    chat_rows = db.query(ChatMessage).filter(
        ChatMessage.project_id == project.id,
        ChatMessage.workflow_step == step_key,
        ChatMessage.agent != "brainstorm",
    ).order_by(ChatMessage.created_at.asc()).all()
    chat_history = [{"role": r.role, "content": r.content} for r in chat_rows]

    # Collect outputs for this step (exclude existing summaries)
    summary_type = f"{step_key}_summary"
    output_rows = db.query(OutputDocument).filter(
        OutputDocument.project_id == project.id,
        OutputDocument.output_type == step_key,
    ).order_by(OutputDocument.updated_at.desc()).all()
    outputs = [{"title": o.title, "status": o.status, "content_markdown": o.content_markdown} for o in output_rows]

    if not chat_history and not outputs:
        log.info(f"No content to summarize for step {step_key}")
        return None

    step_instruction = STEP_INSTRUCTIONS.get(step_key, "")
    messages = build_step_summary_prompt(
        project.name, step_key, step.label, step_instruction, chat_history, outputs
    )

    # Determine provider/model from user's keys
    router = ModelRouter(db, user)
    all_keys = router._get_all_keys()
    if not all_keys:
        log.warning("No provider keys available for step summarization")
        return None

    # Use first available provider
    from app.services.model_router import PROVIDER_DEFAULT_MODEL, FALLBACK_CHAIN
    provider = next((p for p in FALLBACK_CHAIN if p in all_keys), list(all_keys.keys())[0])
    model = PROVIDER_DEFAULT_MODEL.get(provider, "mock-brandstack")

    log.info(f"Generating step summary for {step_key} using {provider}/{model}")

    try:
        summary = await router.complete(provider, model, messages, usage={"project_id": project.id, "agent": "step_summary", "workflow_step": step_key})
    except Exception as e:
        log.error(f"Step summary generation failed: {e}")
        return None

    if not summary or not summary.strip():
        return None

    # Remove any existing summary for this step
    existing = db.query(OutputDocument).filter(
        OutputDocument.project_id == project.id,
        OutputDocument.output_type == summary_type,
    ).all()
    for o in existing:
        db.delete(o)

    # Save the new summary
    db.add(OutputDocument(
        project_id=project.id,
        title=f"{step.label} — Step Summary",
        output_type=summary_type,
        content_markdown=summary,
        # Step summaries can contain internal reasoning and private brief details.
        # A strategist must review and submit them before client links show them.
        status="draft",
        agent_id="system_summary",
        model_id=f"{provider}/{model}",
    ))
    db.commit()

    log.info(f"Step summary saved for {step_key}")
    return summary


def add_workflow_step(project: Project, step_key: str, label: str) -> WorkflowStep:
    """Add a new custom workflow step to a project. Appends at the end."""
    existing_keys = {s.step_key for s in project.workflow_steps}
    if step_key in existing_keys:
        raise HTTPException(status_code=409, detail=f"Step '{step_key}' already exists")
    max_order = max((s.order_index for s in project.workflow_steps), default=-1)
    step = WorkflowStep(
        project_id=project.id,
        step_key=step_key,
        label=label,
        order_index=max_order + 1,
        status="blocked",
    )
    project.workflow_steps.append(step)
    return step


def remove_workflow_step(project: Project, step_key: str) -> None:
    """Remove a workflow step from a project. Prevents removing the active step."""
    step = next((s for s in project.workflow_steps if s.step_key == step_key), None)
    if not step:
        raise HTTPException(status_code=404, detail="Workflow step not found")
    if step.status == "active":
        raise HTTPException(status_code=409, detail="Cannot remove the active step")
    project.workflow_steps.remove(step)
    _normalize_statuses(ordered_steps(project))


def reorder_workflow_steps(project: Project, step_keys: list[str]) -> list[WorkflowStep]:
    """Reorder workflow steps by providing the desired order of step_keys."""
    existing_map = {s.step_key: s for s in project.workflow_steps}
    if len(step_keys) != len(existing_map) or len(set(step_keys)) != len(existing_map):
        raise HTTPException(status_code=400, detail="Must provide all step keys for reordering")
    for key in step_keys:
        if key not in existing_map:
            raise HTTPException(status_code=400, detail=f"Unknown step key: {key}")
    for new_idx, key in enumerate(step_keys):
        existing_map[key].order_index = new_idx
    return ordered_steps(project)
