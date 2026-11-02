import os
import re
import io
import warnings
from pathlib import Path
from xml.etree import ElementTree
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user, ensure_org_member, ROLE_HIERARCHY
from app.models import Organization, OrgMember, User
from app.core.config import get_settings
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
    organizations = db.query(Organization).filter(Organization.id.in_(org_ids)).all()
    roles = {member.org_id: member.role for member in member_rows}
    for organization in organizations:
        organization.can_manage = roles.get(organization.id) in {"owner", "admin"}
    return organizations


@router.get("/{org_id}", response_model=OrganizationOut)
def get_organization(org_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    member = ensure_org_member(org_id, db, user)
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    org.can_manage = member.role in {"owner", "admin"}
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
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    allowed = {"image/png", "image/jpeg", "image/webp", "image/gif", "image/svg+xml"}
    if logo.content_type not in allowed:
        raise HTTPException(status_code=415, detail="Use an SVG, PNG, JPEG, WebP, or GIF logo")
    content = logo.file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Logo must be 2 MB or smaller")
    if logo.content_type == "image/svg+xml":
        try:
            if b'<!DOCTYPE' in content.upper() or b'<!ENTITY' in content.upper() or b'<?xml-stylesheet' in content.lower():
                raise ValueError()
            root = ElementTree.fromstring(content)
            if root.tag not in {'svg', '{http://www.w3.org/2000/svg}svg'}: raise ValueError()
            for node in root.iter():
                if node.tag.rsplit('}', 1)[-1].lower() in {'script','foreignobject','iframe','object','embed','a'}: raise ValueError()
                for key, value in node.attrib.items():
                    key = key.rsplit('}', 1)[-1].lower()
                    if key.startswith('on'): raise ValueError()
                    if key in {'href','src'} and not (value.startswith('#') or re.match(r'^data:image/(png|jpeg|webp|gif);base64,', value, re.I)): raise ValueError()
                css = ' '.join([node.text or '', *node.attrib.values()]).lower()
                if any(token in css for token in ['javascript:', '@import', 'expression(']): raise ValueError()
                if any(not target.strip(' \"\'').startswith('#') for target in re.findall(r'url\(([^)]+)\)', css)): raise ValueError()
            extension = '.svg'
        except (ElementTree.ParseError, ValueError):
            raise HTTPException(status_code=400, detail="Use a self-contained SVG without scripts or external resources, or export it as PNG")
    else:
        from PIL import Image, UnidentifiedImageError
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as image:
                    extension = {'PNG':'.png', 'JPEG':'.jpg', 'WEBP':'.webp', 'GIF':'.gif'}.get(image.format)
                    if not extension: raise ValueError()
                    image.verify()
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise HTTPException(status_code=400, detail="This logo could not be read. Try another image file")
    upload_dir = Path(get_settings().upload_dir) / "org-logos"
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{org_id}-{uuid4().hex}{extension}"
    path = upload_dir / filename
    path.write_bytes(content)
    org.logo_url = f"/uploads/org-logos/{filename}"
    db.commit(); db.refresh(org)
    return org


@router.delete("/{org_id}/logo", response_model=OrganizationOut)
def remove_logo(org_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user, min_role="admin")
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    org.logo_url = ""
    db.commit(); db.refresh(org)
    return org


@router.get("/{org_id}/members", response_model=list[OrgMemberOut])
def list_members(org_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_org_member(org_id, db, user)
    members = db.query(OrgMember).filter(OrgMember.org_id == org_id).all()
    return [_member_to_out(m, db) for m in members]


@router.post("/{org_id}/members", response_model=OrgMemberOut)
def add_member(org_id: int, payload: OrgMemberAdd, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    actor = ensure_org_member(org_id, db, user, min_role="admin")
    invitee = db.query(User).filter(User.email == payload.email).first()
    if not invitee:
        raise HTTPException(status_code=404, detail="User not found with that email")
    if db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.user_id == invitee.id).first():
        raise HTTPException(status_code=400, detail="User is already a member")
    if payload.role not in ROLE_HIERARCHY:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {list(ROLE_HIERARCHY.keys())}")
    if ROLE_HIERARCHY[payload.role] > ROLE_HIERARCHY[actor.role]:
        raise HTTPException(status_code=403, detail="Only a studio owner can add another owner")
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
    actor = ensure_org_member(org_id, db, user, min_role="admin")
    member = db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.user_id == user_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if ROLE_HIERARCHY.get(member.role, 0) > ROLE_HIERARCHY.get(actor.role, 0):
        raise HTTPException(status_code=403, detail="Only a studio owner can remove another owner")
    if member.role == "owner":
        owners = db.query(OrgMember).filter(OrgMember.org_id == org_id, OrgMember.role == "owner").count()
        if owners <= 1:
            raise HTTPException(status_code=400, detail="Cannot remove the last owner")
    db.delete(member); db.commit()
    return {"ok": True}
