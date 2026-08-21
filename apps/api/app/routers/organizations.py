import os
import re
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user, ensure_org_member, ROLE_HIERARCHY
from app.models import Organization, OrgMember, User
from app.schemas import (
    OrganizationCreate, OrganizationOut, OrganizationBrandingUpdate,
    OrgMemberAdd, OrgMemberOut, OrgMemberUpdate,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()
    return slug or "org"


def _member_to_out(member: OrgMember, db: Session) -> dict:
    u = db.query(User).filter(User.id == member.user_id).first()
    return {
        "id": member.id,
        "org_id": member.org_id,
        "user_id": member.user_id,
        "role": member.role,
        "email": u.email if u else "",
        "name": u.name if u else "",
        "created_at": member.created_at,
    }


@router.post("", response_model=OrganizationOut)
def create_organization(payload: OrganizationCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    slug = payload.slug or _slugify(payload.name)
    if db.query(Organization).filter(Organization.slug == slug).first():
        raise HTTPException(status_code=400, detail="Slug already taken")
    org = Organization(name=payload.name, slug=slug)
    db.add(org); db.commit(); db.refresh(org)
    db.add(OrgMember(org_id=org.id, user_id=user.id, role="owner"))
    db.commit()
    return org


@router.get("", response_model=list[OrganizationOut])
def list_organizations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    member_rows = db.query(OrgMember).filter(OrgMember.user_id == user.id).all()
    org_ids = [m.org_id for m in member_rows]
    if not org_ids:
        return []
    return db.query(Organization).filter(Organization.id.in_(org_ids)).all()


@router.get("/{org_id}", response_model=OrganizationOut)
def get_organization(org_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user)
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


@router.patch("/{org_id}/branding", response_model=OrganizationOut)
def update_branding(org_id: int, payload: OrganizationBrandingUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="admin")
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    org.primary_color = payload.primary_color
    org.secondary_color = payload.secondary_color
    org.portal_welcome_message = payload.portal_welcome_message
    db.commit(); db.refresh(org)
    return org


@router.post("/{org_id}/logo", response_model=OrganizationOut)
def upload_logo(org_id: int, logo: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="admin")
    if not logo.content_type or not logo.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Logo must be an image")
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    upload_dir = os.path.join("uploads", "org-logos")
    os.makedirs(upload_dir, exist_ok=True)
    extension = os.path.splitext(logo.filename or "logo")[1][:10] or ".img"
    filename = f"{org_id}-{uuid4().hex}{extension}"
    path = os.path.join(upload_dir, filename)
    with open(path, "wb") as handle:
        handle.write(logo.file.read())
    org.logo_url = f"/uploads/org-logos/{filename}"
    db.commit(); db.refresh(org)
    return org


@router.get("/{org_id}/members", response_model=list[OrgMemberOut])
def list_members(org_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user)
    members = db.query(OrgMember).filter(OrgMember.org_id == org_id).all()
    return [_member_to_out(m, db) for m in members]


@router.post("/{org_id}/members", response_model=OrgMemberOut)
def add_member(org_id: int, payload: OrgMemberAdd, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="admin")
    invitee = db.query(User).filter(User.email == payload.email).first()
    if not invitee:
        raise HTTPException(status_code=404, detail="User not found with that email")
    if db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.user_id == invitee.id).first():
        raise HTTPException(status_code=400, detail="User is already a member")
    if payload.role not in ROLE_HIERARCHY:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {list(ROLE_HIERARCHY.keys())}")
    member = OrgMember(org_id=org_id, user_id=invitee.id, role=payload.role)
    db.add(member); db.commit(); db.refresh(member)
    return _member_to_out(member, db)


@router.patch("/{org_id}/members/{user_id}", response_model=OrgMemberOut)
def update_member_role(org_id: int, user_id: int, payload: OrgMemberUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="owner")
    if payload.role not in ROLE_HIERARCHY:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {list(ROLE_HIERARCHY.keys())}")
    member = db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.user_id == user_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if member.role == "owner" and payload.role != "owner":
        owners = db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.role == "owner").count()
        if owners <= 1:
            raise HTTPException(status_code=400, detail="Cannot demote the last owner")
    member.role = payload.role
    db.commit(); db.refresh(member)
    return _member_to_out(member, db)


@router.delete("/{org_id}/members/{user_id}")
def remove_member(org_id: int, user_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="admin")
    member = db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.user_id == user_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if member.role == "owner":
        owners = db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.role == "owner").count()
        if owners <= 1:
            raise HTTPException(status_code=400, detail="Cannot remove the last owner")
    db.delete(member); db.commit()
    return {"ok": True}
