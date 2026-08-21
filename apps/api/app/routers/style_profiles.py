from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user, ensure_org_member
from app.models import StyleProfile, User
from app.schemas import StyleProfileCreate, StyleProfileOut

router = APIRouter(tags=["style-profiles"])


@router.post("/organizations/{org_id}/styles", response_model=StyleProfileOut)
def create_style_profile(org_id: int, payload: StyleProfileCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="admin")
    profile = StyleProfile(org_id=org_id, **payload.model_dump())
    db.add(profile); db.commit(); db.refresh(profile)
    return profile


@router.get("/organizations/{org_id}/styles", response_model=list[StyleProfileOut])
def list_style_profiles(org_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user)
    return db.query(StyleProfile).filter(StyleProfile.org_id == org_id).order_by(StyleProfile.created_at.desc()).all()


@router.patch("/styles/{style_id}", response_model=StyleProfileOut)
def update_style_profile(style_id: int, payload: StyleProfileCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    profile = db.query(StyleProfile).filter(StyleProfile.id == style_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Style profile not found")
    ensure_org_member(profile.org_id, db, user, min_role="admin")
    profile.name = payload.name
    profile.font = payload.font
    profile.accent = payload.accent
    profile.grid = payload.grid
    profile.margin = payload.margin
    db.commit(); db.refresh(profile)
    return profile


@router.delete("/styles/{style_id}")
def delete_style_profile(style_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    profile = db.query(StyleProfile).filter(StyleProfile.id == style_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Style profile not found")
    ensure_org_member(profile.org_id, db, user, min_role="admin")
    db.delete(profile); db.commit()
    return {"ok": True}
