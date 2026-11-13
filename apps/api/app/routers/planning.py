"""Project planning and studio collaboration.

- Step owners and due dates (``PATCH /projects/{id}/workflow/{step}/plan``)
- Assignable people for a project (``GET /projects/{id}/members``)
- Cross-project "My work" feed with due/overdue steps and new client feedback
  (``GET /work``)
- Internal comments on outputs, never shown to clients
  (``/projects/{id}/outputs/{output_id}/comments``)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import ROLE_HIERARCHY, ensure_project_access, get_current_user, visible_projects
from app.models import FeedbackItem, OrgMember, OutputComment, OutputDocument, Project, User, WorkflowStep
from app.schemas import OutputCommentCreate, OutputCommentOut, ProjectMemberOut, WorkflowStepOut, WorkflowStepPlan
from app.services.workflow import TERMINAL_STATUSES, normalize_workflow

router = APIRouter(tags=["planning"])


def _assignable_users(db: Session, project: Project) -> list[User]:
    """The project owner plus studio members who can edit (member role or higher)."""
    users: dict[int, User] = {}
    owner = db.query(User).filter(User.id == project.owner_id).first()
    if owner:
        users[owner.id] = owner
    if project.org_id:
        rows = db.query(OrgMember).filter(OrgMember.org_id == project.org_id).all()
        for row in rows:
            if ROLE_HIERARCHY.get(row.role, 0) >= ROLE_HIERARCHY["member"] and row.user:
                users[row.user.id] = row.user
    return sorted(users.values(), key=lambda u: (u.name or u.email).lower())


def _parse_due(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise HTTPException(status_code=422, detail="Due date must be YYYY-MM-DD")


@router.get("/projects/{project_id}/members", response_model=list[ProjectMemberOut])
def list_project_members(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_project_access(project_id, db, user)
    return [ProjectMemberOut(id=u.id, name=u.name or "", email=u.email) for u in _assignable_users(db, project)]


@router.patch("/projects/{project_id}/workflow/{step_key}/plan", response_model=list[WorkflowStepOut])
def plan_workflow_step(project_id: int, step_key: str, payload: WorkflowStepPlan,
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_project_access(project_id, db, user, min_role="member")
    step = next((s for s in project.workflow_steps if s.step_key == step_key), None)
    if not step:
        raise HTTPException(status_code=404, detail="Workflow step not found")
    fields = payload.model_fields_set
    if "assignee_id" in fields:
        if payload.assignee_id is None:
            step.assignee_id = None
        else:
            allowed = {u.id for u in _assignable_users(db, project)}
            if payload.assignee_id not in allowed:
                raise HTTPException(status_code=422, detail="That person can't edit this project")
            step.assignee_id = payload.assignee_id
    if "due_date" in fields:
        step.due_date = _parse_due(payload.due_date or "")
    db.commit()
    return normalize_workflow(project)


@router.get("/work")
def my_work(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Steps that need attention across every project the user can see."""
    today = date.today()
    soon = today + timedelta(days=7)
    projects = visible_projects(db, user).filter(Project.status != "archived").all()
    project_names = {p.id: p.name for p in projects}
    ids = list(project_names)
    if not ids:
        return {"today": today.isoformat(), "steps": [], "feedback": []}

    steps = db.query(WorkflowStep).filter(WorkflowStep.project_id.in_(ids)).all()
    items = []
    for s in steps:
        if s.status in TERMINAL_STATUSES:
            continue
        mine = s.assignee_id == user.id
        due = date.fromisoformat(s.due_date) if s.due_date else None
        started = s.status in ("active", "in_progress")
        # Show: my steps, anything with a due date in the next week, and steps in progress.
        if not (mine or (due and due <= soon) or (started and s.assignee_id is None)):
            continue
        items.append({
            "project_id": s.project_id,
            "project_name": project_names[s.project_id],
            "step_key": s.step_key,
            "label": s.label,
            "status": s.status,
            "assignee_id": s.assignee_id,
            "assignee_name": s.assignee_name,
            "mine": mine,
            "due_date": s.due_date,
            "overdue": bool(due and due < today),
            "due_soon": bool(due and today <= due <= soon),
        })
    items.sort(key=lambda i: (not i["overdue"], i["due_date"] or "9999-99-99", not i["mine"], i["project_name"]))

    feedback_rows = (
        db.query(FeedbackItem.project_id, func.count(FeedbackItem.id), func.max(FeedbackItem.created_at))
        .filter(FeedbackItem.project_id.in_(ids), FeedbackItem.status == "open")
        .group_by(FeedbackItem.project_id)
        .all()
    )
    feedback = sorted(
        [{"project_id": pid, "project_name": project_names[pid], "open": count,
          "latest_at": latest.isoformat() if latest else None} for pid, count, latest in feedback_rows],
        key=lambda f: f["latest_at"] or "", reverse=True,
    )
    return {"today": today.isoformat(), "steps": items[:50], "feedback": feedback}


def _comment_out(c: OutputComment) -> OutputCommentOut:
    author = (c.user.name or c.user.email) if c.user else "Former member"
    return OutputCommentOut(id=c.id, output_document_id=c.output_document_id, user_id=c.user_id,
                            author=author, body=c.body, created_at=c.created_at)


def _output(db: Session, project_id: int, output_id: int) -> OutputDocument:
    output = db.query(OutputDocument).filter(OutputDocument.id == output_id, OutputDocument.project_id == project_id).first()
    if not output:
        raise HTTPException(status_code=404, detail="Output not found")
    return output


@router.get("/projects/{project_id}/outputs/{output_id}/comments", response_model=list[OutputCommentOut])
def list_comments(project_id: int, output_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user)
    _output(db, project_id, output_id)
    rows = (db.query(OutputComment)
            .filter(OutputComment.project_id == project_id, OutputComment.output_document_id == output_id)
            .order_by(OutputComment.created_at.asc(), OutputComment.id.asc()).all())
    return [_comment_out(c) for c in rows]


@router.post("/projects/{project_id}/outputs/{output_id}/comments", response_model=OutputCommentOut)
def add_comment(project_id: int, output_id: int, payload: OutputCommentCreate,
                db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    _output(db, project_id, output_id)
    body = payload.body.strip()
    if not body:
        raise HTTPException(status_code=422, detail="Comment can't be empty")
    comment = OutputComment(project_id=project_id, output_document_id=output_id, user_id=user.id,
                            body=body, created_at=datetime.utcnow())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return _comment_out(comment)


@router.delete("/projects/{project_id}/outputs/{output_id}/comments/{comment_id}")
def delete_comment(project_id: int, output_id: int, comment_id: int,
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_project_access(project_id, db, user, min_role="member")
    comment = db.query(OutputComment).filter(
        OutputComment.id == comment_id, OutputComment.project_id == project_id,
        OutputComment.output_document_id == output_id,
    ).first()
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    if comment.user_id != user.id:
        is_admin = False
        if project.org_id:
            member = db.query(OrgMember).filter(OrgMember.org_id == project.org_id, OrgMember.user_id == user.id).first()
            is_admin = bool(member and ROLE_HIERARCHY.get(member.role, 0) >= ROLE_HIERARCHY["admin"])
        if not is_admin:
            raise HTTPException(status_code=403, detail="You can only delete your own comments")
    db.delete(comment)
    db.commit()
    return {"ok": True}
