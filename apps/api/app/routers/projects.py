import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.db.session import get_db
from app.deps import get_current_user, ensure_project_access, ensure_org_member, visible_projects
from app.models import BriefVersion, ChatMessage, Critique, DecisionLog, FeedbackItem, OrgMember, OutputDocument, Project, ProjectBrief, SourceMaterial, User, WorkflowStep
from app.schemas import BriefOut, BriefUpsert, BriefVersionOut, ProjectCreate, ProjectOut, WorkflowStepOut, WorkflowStepUpdate, WorkflowStepCreate, WorkflowStepReorder
from app.services.prompts import get_brief_template, get_brief_fields, brief_fields_to_markdown, build_brief_generation_prompt, get_workflow_steps
from app.services.workflow import complete_step, mark_step_status, normalize_workflow, add_workflow_step, remove_workflow_step, reorder_workflow_steps, _normalize_statuses, ordered_steps

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/search-context")
async def search_context(q: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Search across all of the user's projects for outputs matching the query."""
    from app.services.context_retrieval import search_cross_project
    results = await search_cross_project(db, user, q)
    return {"query": q, "results": results}


def ensure_owner(project_id: int, db: Session, user: User, min_role: str = "viewer") -> Project:
    """Compatibility entry point for the shared project access policy."""
    return ensure_project_access(project_id, db, user, min_role)


def ensure_editor(project_id: int, db: Session, user: User) -> Project:
    return ensure_owner(project_id, db, user, min_role="member")

@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    org_member_rows = db.query(OrgMember).filter(OrgMember.user_id == user.id).all()
    projects = visible_projects(db, user).order_by(Project.updated_at.desc()).all()
    roles = {member.org_id: member.role for member in org_member_rows}
    for project in projects:
        project.can_edit = roles.get(project.org_id) in {"member", "admin", "owner"} if project.org_id else True
    return projects

@router.post("", response_model=ProjectOut)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = payload.model_dump(exclude={"template_id"})
    if data.get("org_id"):
        ensure_org_member(data["org_id"], db, user, min_role="member")
    project = Project(owner_id=user.id, **data)
    db.add(project); db.commit(); db.refresh(project)
    db.add(ProjectBrief(project_id=project.id))
    for idx, (key, label) in enumerate(get_workflow_steps(payload.project_type)):
        status = "active" if idx == 0 else "blocked"
        db.add(WorkflowStep(project_id=project.id, step_key=key, label=label, order_index=idx, status=status))
    db.commit()
    return project

@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ensure_owner(project_id, db, user)

@router.get("/{project_id}/brief", response_model=BriefOut)
def get_brief(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ensure_owner(project_id, db, user).brief

@router.put("/{project_id}/brief", response_model=BriefOut)
def upsert_brief(project_id: int, payload: BriefUpsert, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_editor(project_id, db, user)
    brief = project.brief or ProjectBrief(project_id=project.id)
    # Snapshot old version before updating
    if brief.id and brief.content_markdown:
        db.add(BriefVersion(
            brief_id=brief.id,
            project_id=project.id,
            version=brief.version,
            content_markdown=brief.content_markdown,
            content_json=brief.content_json,
            source="manual",
        ))
    content_json = payload.content_json or {}
    if content_json.get("fields"):
        markdown = brief_fields_to_markdown(content_json["fields"], project.project_type)
        if payload.content_markdown.strip():
            markdown = markdown + "\n" + payload.content_markdown
        brief.content_markdown = markdown
    else:
        brief.content_markdown = payload.content_markdown
    brief.content_json = json.dumps(content_json)
    brief.version += 1
    brief.updated_at = datetime.now(timezone.utc)
    if brief.content_markdown.strip():
        complete_step(project, "intake")
    db.add(brief); db.commit(); db.refresh(brief)
    return brief

@router.get("/{project_id}/brief/versions", response_model=list[BriefVersionOut])
def list_brief_versions(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    if not project.brief:
        return []
    return db.query(BriefVersion).filter(BriefVersion.brief_id == project.brief.id).order_by(BriefVersion.version.desc()).all()

@router.post("/{project_id}/brief/versions/{version}/restore", response_model=BriefOut)
def restore_brief_version(project_id: int, version: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Restore a previous brief version. Creates a new version with the old content."""
    project = ensure_editor(project_id, db, user)
    brief = project.brief or ProjectBrief(project_id=project.id)
    old_version = db.query(BriefVersion).filter(
        BriefVersion.brief_id == brief.id,
        BriefVersion.version == version,
    ).first()
    if not old_version:
        raise HTTPException(status_code=404, detail=f"Brief version {version} not found")
    # Snapshot current before restoring
    if brief.id and brief.content_markdown:
        db.add(BriefVersion(
            brief_id=brief.id,
            project_id=project.id,
            version=brief.version,
            content_markdown=brief.content_markdown,
            content_json=brief.content_json,
            source="manual",
        ))
    brief.content_markdown = old_version.content_markdown
    brief.content_json = old_version.content_json
    brief.version += 1
    brief.updated_at = datetime.now(timezone.utc)
    db.add(brief); db.commit(); db.refresh(brief)
    return brief

@router.get("/{project_id}/workflow", response_model=list[WorkflowStepOut])
def get_workflow(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    steps = normalize_workflow(project)
    db.commit()
    return steps

@router.patch("/{project_id}/workflow/{step_key}", response_model=list[WorkflowStepOut])
async def update_workflow_step(project_id: int, step_key: str, payload: WorkflowStepUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_editor(project_id, db, user)
    mark_step_status(project, step_key, payload.status)
    db.commit()
    steps = normalize_workflow(project)
    # Auto-summarize when marking a step complete
    if payload.status == "completed":
        from app.services.workflow import summarize_step
        await summarize_step(project, step_key, db, user)
    return steps

@router.post("/{project_id}/workflow", response_model=list[WorkflowStepOut])
def add_workflow_step_endpoint(project_id: int, payload: WorkflowStepCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Add a new custom workflow step to a project."""
    project = ensure_editor(project_id, db, user)
    add_workflow_step(project, payload.step_key, payload.label)
    db.commit()
    return normalize_workflow(project)

@router.delete("/{project_id}/workflow/{step_key}", response_model=list[WorkflowStepOut])
def remove_workflow_step_endpoint(project_id: int, step_key: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Remove a workflow step from a project."""
    project = ensure_editor(project_id, db, user)
    remove_workflow_step(project, step_key)
    db.commit()
    return _normalize_statuses(ordered_steps(project))

@router.put("/{project_id}/workflow/reorder", response_model=list[WorkflowStepOut])
def reorder_workflow_endpoint(project_id: int, payload: WorkflowStepReorder, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Reorder workflow steps."""
    project = ensure_editor(project_id, db, user)
    reorder_workflow_steps(project, payload.step_keys)
    db.commit()
    return normalize_workflow(project)

@router.get("/{project_id}/workflow/available")
def get_available_workflow_steps(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Return template steps not yet added to this project."""
    project = ensure_owner(project_id, db, user)
    existing_keys = {s.step_key for s in project.workflow_steps}
    template = get_workflow_steps(project.project_type)
    available = [{"step_key": key, "label": label} for key, label in template if key not in existing_keys]
    return {"available": available}

@router.get("/{project_id}/brief-template")
def get_brief_template_endpoint(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    return {"template": get_brief_template(project.project_type)}

@router.get("/{project_id}/brief-fields")
def get_brief_fields_endpoint(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    return {"fields": get_brief_fields(project.project_type), "project_type": project.project_type}

@router.post("/{project_id}/brief/generate")
async def generate_brief(
    project_id: int,
    payload: dict = {},
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = ensure_editor(project_id, db, user)
    provider = payload.get("provider", "mock")
    model = payload.get("model", "mock-brandstack")

    # Use context retrieval service for comprehensive context
    from app.services.context_retrieval import retrieve_project_context
    ctx = retrieve_project_context(db, project)
    chat_history = ctx["chat_history"]
    brainstorm_context = ctx["brainstorm_context"]

    existing_fields = {}
    if project.brief and project.brief.content_json:
        try:
            parsed = json.loads(project.brief.content_json) if isinstance(project.brief.content_json, str) else project.brief.content_json
            existing_fields = parsed.get("fields", {})
        except Exception:
            pass

    messages = build_brief_generation_prompt(
        project.name, project.project_type, project.market or "",
        project.client_name or "", project.operator_name or "",
        chat_history, existing_fields, brainstorm_context,
    )

    from app.services.model_router import ModelRouter
    json_providers = {"openai", "deepseek", "qwen", "openrouter"}
    response_format = {"type": "json_object"} if provider in json_providers else None
    raw = await ModelRouter(db, user).complete(
        provider, model, messages,
        temperature=0.2,
        response_format=response_format,
        usage={"project_id": project.id, "agent": "brief_draft", "workflow_step": "intake"},
    )

    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        generated = json.loads(cleaned)
    except Exception:
        generated = {}

    valid_keys = set()
    for section in get_brief_fields(project.project_type):
        for f in section["fields"]:
            valid_keys.add(f["key"])
    generated = {k: v for k, v in generated.items() if k in valid_keys}

    merged = {**existing_fields, **generated}

    return {"fields": merged, "generated": generated, "raw": raw}

@router.get("/{project_id}/next-step")
def get_next_step(project_id: int, step: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Guidance for a workflow step: starter prompts, tips, and what comes next.

    ``step`` selects the step being viewed; it defaults to the project's active step.
    ``suggestions`` are prompts that can be sent as-is; ``tips`` are informational.
    """
    project = ensure_project_access(project_id, db, user)
    from app.services.workflow import ordered_steps
    steps = ordered_steps(project)
    if not steps:
        return {
            "step_key": "intake",
            "label": "Intake",
            "instruction": "",
            "suggestion": "Start by setting up the project.",
            "suggestions": ["Start by setting up the project."],
            "tips": [],
            "context": {
                "has_brief": bool(project.brief and project.brief.content_markdown),
                "outputs_for_step": 0,
                "chats_for_step": 0,
                "next_step": None,
            },
        }
    current = next((s for s in steps if step and s.step_key == step), None)
    if not current:
        current = next((s for s in steps if s.status == "active"), None)
    if not current:
        current = next((s for s in steps if s.status not in ("completed", "skipped")), steps[0])
    from app.services.prompts import STEP_INSTRUCTIONS

    # Context-aware suggestions based on project state
    has_brief = bool(project.brief and project.brief.content_markdown)
    output_count = db.query(func.count(OutputDocument.id)).filter(
        OutputDocument.project_id == project_id,
        OutputDocument.output_type == current.step_key,
    ).scalar() or 0
    chat_count = db.query(func.count(ChatMessage.id)).filter(
        ChatMessage.project_id == project_id,
        ChatMessage.workflow_step == current.step_key,
    ).scalar() or 0

    label = current.label
    suggestions = {
        "intake": [
            "Turn what we know into a working project brief and list the open questions for the client.",
            "What is the single strategic challenge for this project, and what decisions does it force?",
            "Which missing inputs would most change the strategy? Rank them.",
        ],
        "context_analysis": [
            "Write the full context analysis, ending each observation with its brand implication.",
            "What does each competitor actually own in customers' minds, and where is the white space?",
            "Which local or cultural truths could this brand credibly use, and which are clichés to avoid?",
        ],
        "audience": [
            "Define 2–4 audience segments by motivation and decision trigger, ranked, with who this is not for.",
            "What words would our primary audience use to describe what they want from a place like this?",
            "What does each segment imply for positioning and experience design?",
        ],
        "brand_opportunity": [
            "Define the brand opportunity: the tension, the white space, and why only this project can own it.",
            "What would the brand have to give up to own this opportunity?",
            "Stress-test the opportunity: is the gap real, or is there no demand?",
        ],
        "positioning": [
            "Develop 3 positioning routes, evaluate each, and recommend one with a positioning statement.",
            "Which route could a competitor claim too? Sharpen or cut it.",
            "Write the 'this brand is not / will never' boundaries for the recommended route.",
        ],
        "brand_story": [
            "Write the brand story from the approved positioning: narrative logic, core story, and short version.",
            "What tension or 'villain' does this brand stand against?",
            "Give me 5 tagline thought-starters and say which is strongest.",
        ],
        "pillars": [
            "Build 3–5 brand pillars with meaning, proof, and experience implication.",
            "Which pillars overlap or lack proof? Tighten them.",
            "Turn each pillar into a do / don't rule for designers and operators.",
        ],
        "naming": [
            "Develop 4–6 naming territories with options, a shortlist table, and a recommendation.",
            "Run the seven naming tests on our current shortlist and rank the names.",
            "Which names have pronunciation or meaning risks in our target languages?",
        ],
        "experience_blueprint": [
            "Map the guest or customer journey with touchpoints, delivery detail, and owners, plus 3–5 signature experiences.",
            "Which signature experience is hardest to operate, and how do we make it feasible?",
            "Where in the journey should the brand be felt most strongly, and why?",
        ],
        "design_sensory_cues": [
            "Translate each pillar into 4–6 specific design and sensory cues a designer can brief from.",
            "Which cues conflict with each other, and how do we resolve them?",
            "Name real materials, finishes, and light temperatures for the arrival sequence.",
        ],
        "visual_identity_brief": [
            "Write the visual identity brief: strategy statement, logo, color, type, imagery, and layout.",
            "Which visual clichés in this category should the identity deliberately avoid?",
            "Suggest real typeface pairings and a palette with HEX values, with rationale.",
        ],
        "deck_outline": [
            "Outline the client deck slide by slide, one key message per slide, marking decision slides.",
            "Write the opening script for the presentation.",
            "What will a skeptical client challenge, and which slide answers it?",
        ],
        "critique": [
            "Run a red-team critique of our saved outputs with scores and a revision direction.",
            "Where are we using generic or inflated language? Quote it and suggest rewrites.",
            "What would a skeptical client or operator challenge first?",
        ],
        "client_review": [
            "Turn the client feedback into a feedback matrix with a revision plan.",
            "Which feedback is preference and which is a strategic issue? Recommend what to push back on.",
            "Draft our response to the client's main concerns.",
        ],
        "client_email": [
            "Draft a client email presenting the latest work with one clear ask and a deadline.",
            "Write a short follow-up confirming the decisions from our last review.",
            "Draft an email asking the client for the missing inputs, ranked by importance.",
        ],
        "final_handover": [
            "Compile the final handover: approved deliverables, key decisions, open items, and team notes.",
            "List every open item with an owner and a due date.",
            "Write handover notes a new designer could act on without a meeting.",
        ],
    }

    step_suggestions = suggestions.get(current.step_key, [f"Draft the full {label} deliverable from the brief and saved outputs."])

    # Prompts the strategist can send as-is
    all_suggestions: list[str] = []
    if not has_brief and current.step_key != "intake":
        all_suggestions.append("Draft a working project brief from what we know so far, and list what is missing.")
    all_suggestions.extend(step_suggestions)

    # Informational tips (not sendable)
    tips: list[str] = []
    if not has_brief:
        tips.append("No project brief yet. Responses improve a lot once the brief is filled in.")
    if output_count > 0 and current.step_key != "critique":
        tips.append(f"{output_count} saved output(s) for this step. Ask for a critique to stress-test them.")

    next_step = None
    found_current = False
    for s in steps:
        if found_current and s.status not in ("completed", "skipped"):
            next_step = s
            break
        if s.id == current.id:
            found_current = True

    if next_step and output_count > 0:
        tips.append(f"Ready to move on? {next_step.label} is next.")

    return {
        "step_key": current.step_key,
        "label": current.label,
        "instruction": STEP_INSTRUCTIONS.get(current.step_key, ""),
        "suggestion": step_suggestions[0],
        "suggestions": all_suggestions,
        "tips": tips,
        "context": {
            "has_brief": has_brief,
            "outputs_for_step": output_count,
            "chats_for_step": chat_count,
            "next_step": {"step_key": next_step.step_key, "label": next_step.label} if next_step else None,
        },
    }


@router.get("/{project_id}/context")
def get_project_context(project_id: int, workflow_step: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Preview the context that would be retrieved for AI prompts."""
    project = ensure_owner(project_id, db, user)
    from app.services.context_retrieval import retrieve_project_context, context_to_prompt_sections, _count_tokens
    ctx = retrieve_project_context(db, project, workflow_step=workflow_step)
    prompt_text = context_to_prompt_sections(ctx)
    return {
        "sections": ctx,
        "prompt_text": prompt_text,
        "stats": {
            "chat_messages": len(ctx["chat_history"]),
            "has_brief": bool(ctx["brief"]),
            "has_outputs": bool(ctx["outputs"]),
            "has_brainstorm": bool(ctx["brainstorm_context"]),
            "has_decisions": bool(ctx["decisions"]),
            "has_feedback": bool(ctx["feedback"]),
            "has_sources": bool(ctx["sources"]),
            "estimated_tokens": _count_tokens(prompt_text),
        },
    }


@router.get("/{project_id}/analytics")
def get_project_analytics(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Get detailed analytics for a single project."""
    project = ensure_project_access(project_id, db, user)

    steps = ordered_steps(project)
    total_steps = len(steps)
    completed_steps = sum(1 for s in steps if s.status == "completed")
    active_step = next((s for s in steps if s.status == "active"), None)
    progress_pct = round((completed_steps / total_steps * 100), 1) if total_steps > 0 else 0

    output_count = db.query(func.count(OutputDocument.id)).filter(OutputDocument.project_id == project_id).scalar() or 0
    outputs_by_type = db.query(
        OutputDocument.output_type, func.count(OutputDocument.id)
    ).filter(OutputDocument.project_id == project_id).group_by(OutputDocument.output_type).all()
    outputs_by_status = db.query(
        OutputDocument.status, func.count(OutputDocument.id)
    ).filter(OutputDocument.project_id == project_id).group_by(OutputDocument.status).all()

    chat_count = db.query(func.count(ChatMessage.id)).filter(ChatMessage.project_id == project_id).scalar() or 0
    critique_count = db.query(func.count(Critique.id)).join(
        OutputDocument, Critique.output_document_id == OutputDocument.id
    ).filter(OutputDocument.project_id == project_id).scalar() or 0
    decision_count = db.query(func.count(DecisionLog.id)).filter(DecisionLog.project_id == project_id).scalar() or 0
    feedback_count = db.query(func.count(FeedbackItem.id)).filter(FeedbackItem.project_id == project_id).scalar() or 0
    source_count = db.query(func.count(SourceMaterial.id)).filter(SourceMaterial.project_id == project_id).scalar() or 0

    has_brief = bool(project.brief and project.brief.content_markdown)
    brief_version = project.brief.version if project.brief else 0

    last_activity = db.query(func.max(ChatMessage.created_at)).filter(ChatMessage.project_id == project_id).scalar()
    last_output = db.query(func.max(OutputDocument.updated_at)).filter(OutputDocument.project_id == project_id).scalar()
    latest_activity = max(last_activity or datetime.min, last_output or datetime.min)
    if latest_activity == datetime.min:
        latest_activity = project.created_at

    return {
        "project_id": project_id,
        "project_name": project.name,
        "project_type": project.project_type,
        "stage": project.stage,
        "progress": {
            "total_steps": total_steps,
            "completed_steps": completed_steps,
            "percentage": progress_pct,
            "active_step": {"step_key": active_step.step_key, "label": active_step.label} if active_step else None,
        },
        "outputs": {
            "total": output_count,
            "by_type": {t: c for t, c in outputs_by_type},
            "by_status": {s: c for s, c in outputs_by_status},
        },
        "activity": {
            "chat_messages": chat_count,
            "critiques": critique_count,
            "decisions": decision_count,
            "feedback": feedback_count,
            "sources": source_count,
        },
        "brief": {
            "has_brief": has_brief,
            "version": brief_version,
        },
        "last_activity": latest_activity.isoformat() if latest_activity else None,
        "created_at": project.created_at.isoformat() if project.created_at else None,
    }


@router.get("/dashboard/stats")
def get_dashboard_stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Get aggregated stats across all user's projects for the dashboard."""
    user_projects = visible_projects(db, user).all()

    project_ids = [p.id for p in user_projects]

    total_projects = len(user_projects)
    total_outputs = db.query(func.count(OutputDocument.id)).filter(
        OutputDocument.project_id.in_(project_ids)
    ).scalar() or 0 if project_ids else 0

    total_messages = db.query(func.count(ChatMessage.id)).filter(
        ChatMessage.project_id.in_(project_ids)
    ).scalar() or 0 if project_ids else 0

    total_critiques = db.query(func.count(Critique.id)).join(
        OutputDocument, Critique.output_document_id == OutputDocument.id
    ).filter(OutputDocument.project_id.in_(project_ids)).scalar() or 0 if project_ids else 0

    projects_by_type = {}
    for p in user_projects:
        projects_by_type[p.project_type] = projects_by_type.get(p.project_type, 0) + 1

    project_summaries = []
    for p in user_projects:
        steps = ordered_steps(p)
        total_steps = len(steps)
        completed = sum(1 for s in steps if s.status == "completed")
        active = next((s for s in steps if s.status == "active"), None)
        output_count = db.query(func.count(OutputDocument.id)).filter(OutputDocument.project_id == p.id).scalar() or 0
        msg_count = db.query(func.count(ChatMessage.id)).filter(ChatMessage.project_id == p.id).scalar() or 0
        last_msg = db.query(func.max(ChatMessage.created_at)).filter(ChatMessage.project_id == p.id).scalar()
        project_summaries.append({
            "id": p.id,
            "name": p.name,
            "project_type": p.project_type,
            "stage": p.stage,
            "market": p.market or "",
            "client_name": p.client_name or "",
            "progress_pct": round((completed / total_steps * 100), 1) if total_steps > 0 else 0,
            "completed_steps": completed,
            "total_steps": total_steps,
            "active_step": active.label if active else None,
            "output_count": output_count,
            "message_count": msg_count,
            "last_activity": last_msg.isoformat() if last_msg else (p.created_at.isoformat() if p.created_at else None),
            "org_id": p.org_id,
        })

    project_summaries.sort(key=lambda x: x["last_activity"] or "", reverse=True)

    return {
        "total_projects": total_projects,
        "total_outputs": total_outputs,
        "total_messages": total_messages,
        "total_critiques": total_critiques,
        "projects_by_type": projects_by_type,
        "projects": project_summaries,
    }
