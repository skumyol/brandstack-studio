import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user, ensure_org_member
from app.models import Project, ProjectBrief, ProjectTemplate, User, WorkflowStep
from app.routers.projects import ensure_owner
from app.schemas import ProjectCreate, ProjectOut, ProjectTemplateCreate, ProjectTemplateOut
from app.services.prompts import get_workflow_steps

router = APIRouter(tags=["templates"])


@router.post("/organizations/{org_id}/templates", response_model=ProjectTemplateOut)
def create_template(org_id: int, payload: ProjectTemplateCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="admin")
    template = ProjectTemplate(
        org_id=org_id,
        name=payload.name,
        project_type=payload.project_type,
        workflow_steps_json=json.dumps(payload.workflow_steps),
        brief_template_json=json.dumps(payload.brief_template),
    )
    db.add(template); db.commit(); db.refresh(template)
    return template


@router.get("/organizations/{org_id}/templates", response_model=list[ProjectTemplateOut])
def list_org_templates(org_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user)
    return db.query(ProjectTemplate).filter(ProjectTemplate.org_id == org_id).order_by(ProjectTemplate.created_at.desc()).all()


@router.get("/templates", response_model=list[ProjectTemplateOut])
def list_global_templates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(ProjectTemplate).filter(ProjectTemplate.org_id.is_(None)).order_by(ProjectTemplate.created_at.desc()).all()


@router.post("/projects/from-template", response_model=ProjectOut)
def create_project_from_template(payload: ProjectCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    data = payload.model_dump(exclude={"template_id"})
    if data.get("org_id"):
        ensure_org_member(data["org_id"], db, user, min_role="member")
    project = Project(owner_id=user.id, **data)
    db.add(project); db.commit(); db.refresh(project)
    db.add(ProjectBrief(project_id=project.id))

    template = None
    if payload.template_id:
        template = db.query(ProjectTemplate).filter(ProjectTemplate.id == payload.template_id).first()

    if template and template.workflow_steps_json:
        steps = json.loads(template.workflow_steps_json)
        for idx, step in enumerate(steps):
            db.add(WorkflowStep(
                project_id=project.id,
                step_key=step.get("step_key", f"step_{idx}"),
                label=step.get("label", f"Step {idx+1}"),
                order_index=idx,
                status="active" if idx == 0 else "blocked",
            ))
    else:
        for idx, (key, label) in enumerate(get_workflow_steps(payload.project_type)):
            status = "active" if idx == 0 else "blocked"
            db.add(WorkflowStep(project_id=project.id, step_key=key, label=label, order_index=idx, status=status))

    if template and template.brief_template_json and template.brief_template_json != "{}":
        brief = project.brief
        brief.content_json = template.brief_template_json
        db.add(brief)

    db.commit()
    return project


@router.delete("/templates/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    template = db.query(ProjectTemplate).filter(ProjectTemplate.id == template_id).first()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    if template.org_id:
        ensure_org_member(template.org_id, db, user, min_role="admin")
    else:
        raise HTTPException(status_code=403, detail="Cannot delete global templates")
    db.delete(template); db.commit()
    return {"ok": True}
