"""Hermes agent status and management endpoints."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.deps import get_current_user
from app.db.session import get_db
from app.models import User, SkillMutationLog

router = APIRouter(prefix="/hermes", tags=["hermes"])


@router.get("/status")
async def hermes_status(user: User = Depends(get_current_user)):
    """Check if Hermes agent is enabled and which execution mode is configured."""
    settings = get_settings()
    return {
        "enabled": settings.hermes_enabled,
        "mode": "docker" if settings.hermes_docker_container else "direct",
        "streaming_mode": settings.hermes_streaming_mode,
        "self_improvement": settings.hermes_self_improvement,
    }


@router.get("/skill-mutations")
async def list_skill_mutations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List skill mutation audit logs for the current user."""
    query = db.query(SkillMutationLog).filter(
        SkillMutationLog.user_id == user.id
    ).order_by(SkillMutationLog.created_at.desc())

    total = query.count()
    items = query.offset(offset).limit(limit).all()

    return {
        "total": total,
        "items": [
            {
                "id": item.id,
                "skill_name": item.skill_name,
                "action": item.action,
                "project_id": item.project_id,
                "old_content_hash": item.old_content_hash[:12] if item.old_content_hash else "",
                "new_content_hash": item.new_content_hash[:12] if item.new_content_hash else "",
                "created_at": item.created_at.isoformat(),
            }
            for item in items
        ],
    }
