"""Prompt template management — CRUD for custom prompt versions."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import get_current_user
from app.models import PromptTemplate, User
from app.schemas import PromptTemplateCreate, PromptTemplateOut, PromptTemplateUpdate

router = APIRouter(tags=["prompt-templates"])


@router.get("/prompt-templates", response_model=list[PromptTemplateOut])
def list_prompt_templates(
    key: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(PromptTemplate).filter(PromptTemplate.user_id == user.id)
    if key:
        q = q.filter(PromptTemplate.key == key)
    return q.order_by(PromptTemplate.key, PromptTemplate.version.desc()).all()


@router.post("/prompt-templates", response_model=PromptTemplateOut)
def create_prompt_template(
    payload: PromptTemplateCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # Deactivate previous active version of same key
    existing = db.query(PromptTemplate).filter(
        PromptTemplate.user_id == user.id,
        PromptTemplate.key == payload.key,
        PromptTemplate.is_active == True,
    ).all()
    # Determine next version number
    max_version = db.query(PromptTemplate).filter(
        PromptTemplate.user_id == user.id,
        PromptTemplate.key == payload.key,
    ).order_by(PromptTemplate.version.desc()).first()
    next_version = (max_version.version + 1) if max_version else 1

    for old in existing:
        old.is_active = False

    row = PromptTemplate(
        user_id=user.id,
        name=payload.name,
        key=payload.key,
        version=next_version,
        content=payload.content,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.patch("/prompt-templates/{template_id}", response_model=PromptTemplateOut)
def update_prompt_template(
    template_id: int,
    payload: PromptTemplateUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = db.query(PromptTemplate).filter(
        PromptTemplate.id == template_id,
        PromptTemplate.user_id == user.id,
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Prompt template not found")
    if payload.name is not None:
        row.name = payload.name
    if payload.content is not None:
        row.content = payload.content
    if payload.is_active is not None:
        if payload.is_active:
            # Deactivate other active versions of same key
            others = db.query(PromptTemplate).filter(
                PromptTemplate.user_id == user.id,
                PromptTemplate.key == row.key,
                PromptTemplate.is_active == True,
                PromptTemplate.id != row.id,
            ).all()
            for o in others:
                o.is_active = False
        row.is_active = payload.is_active
    db.commit()
    db.refresh(row)
    return row


@router.delete("/prompt-templates/{template_id}")
def delete_prompt_template(
    template_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = db.query(PromptTemplate).filter(
        PromptTemplate.id == template_id,
        PromptTemplate.user_id == user.id,
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Prompt template not found")
    db.delete(row)
    db.commit()
    return {"ok": True}


def get_active_prompt_template(db: Session, user_id: int, key: str) -> str | None:
    """Get the active prompt template content for a user + key, or None."""
    row = db.query(PromptTemplate).filter(
        PromptTemplate.user_id == user_id,
        PromptTemplate.key == key,
        PromptTemplate.is_active == True,
    ).first()
    return row.content if row else None
