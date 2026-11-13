from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, select
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import ChatThread, Organization, OrgMember, Project, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)

ROLE_HIERARCHY = {"viewer": 0, "member": 1, "admin": 2, "owner": 3}


def ensure_project_thread(project_id: int, thread_id: int, db: Session) -> ChatThread | None:
    """Validate a thread after project access is checked; zero is legacy chat."""
    if thread_id == 0:
        return None
    thread = db.query(ChatThread).filter(ChatThread.id == thread_id, ChatThread.project_id == project_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    return thread

def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    cookie_token = request.cookies.get("brandstack_token")
    raw_token = cookie_token or token
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    subject = decode_access_token(raw_token)
    if not subject:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = db.query(User).filter(User.id == int(subject)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def ensure_org_member(org_id: int, db: Session, user: User, min_role: str = "viewer") -> OrgMember:
    member = db.query(OrgMember).filter(
        OrgMember.org_id == org_id, OrgMember.user_id == user.id
    ).first()
    if not member:
        raise HTTPException(status_code=403, detail="Not a member of this organization")
    if ROLE_HIERARCHY.get(member.role, 0) < ROLE_HIERARCHY.get(min_role, 0):
        raise HTTPException(status_code=403, detail=f"Requires {min_role} role or higher")
    return member


def visible_projects(db: Session, user: User):
    """Personal ownership or current studio membership grants read access."""
    organizations = select(OrgMember.org_id).where(OrgMember.user_id == user.id)
    return db.query(Project).filter(or_(
        and_(Project.owner_id == user.id, Project.org_id.is_(None)),
        Project.org_id.in_(organizations),
    ))


def ensure_project_access(project_id: int, db: Session, user: User, min_role: str = "viewer") -> Project:
    project = visible_projects(db, user).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    # Studio roles apply even to the person who originally created the project.
    if project.org_id:
        member = ensure_org_member(project.org_id, db, user)
        project.can_edit = ROLE_HIERARCHY.get(member.role, 0) >= ROLE_HIERARCHY["member"]
        if ROLE_HIERARCHY.get(member.role, 0) < ROLE_HIERARCHY.get(min_role, 0):
            raise HTTPException(status_code=403, detail="This project is view-only. Ask a studio editor to make changes.")
    else:
        project.can_edit = True
    return project
