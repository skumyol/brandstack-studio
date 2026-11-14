import re
from urllib.parse import quote
from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user
from app.models import OutputDocument, User
from app.routers.projects import ensure_owner
from app.services.deck import build_deck_json, validate_deck
from app.services.exports import export_docx, export_pptx
from app.services.pdf_export import export_pdf
from app.services.idml_export import export_idml
from app.services.indesign import generate_idjs

router = APIRouter(prefix="/projects/{project_id}/exports", tags=["exports"])

def _download_header(project_name: str, suffix: str, extension: str) -> str:
    name = re.sub(r'[\x00-\x1f\x7f/\\]+', '_', project_name).strip() or 'BrandStack'
    filename = f"{name}_{suffix}.{extension}"
    return f"attachment; filename=\"brandstack_{suffix}.{extension}\"; filename*=UTF-8''{quote(filename, safe='')}"

def _outputs(project_id: int, db: Session):
    return db.query(OutputDocument).filter(OutputDocument.project_id == project_id).order_by(OutputDocument.created_at.asc()).all()

@router.post("/deck-json")
def export_deck_json(project_id: int, template: str = "strategy_deck", visual_style: str = "editorial_minimal", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    deck = build_deck_json(project, _outputs(project_id, db), template, visual_style, db=db)
    errors = validate_deck(deck)
    if errors:
        deck["_validation_errors"] = errors
    return deck

@router.post("/indesign", response_class=PlainTextResponse)
def export_indesign(project_id: int, template: str = "strategy_deck", visual_style: str = "editorial_minimal", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    return generate_idjs(build_deck_json(project, _outputs(project_id, db), template, visual_style, db=db))

@router.post("/markdown", response_class=PlainTextResponse)
def export_markdown(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    parts = [f"# {project.name}\n\nBrand Strategy Export\n"]
    for output in _outputs(project_id, db):
        parts.append(f"\n\n---\n\n## {output.title}\n\n{output.content_markdown}")
    return "\n".join(parts)

@router.post("/docx")
def export_docx_file(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    content = export_docx(project, _outputs(project_id, db))
    return Response(content=content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": _download_header(project.name, "export", "docx")})

@router.post("/pdf")
def export_pdf_file(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    content = export_pdf(project, _outputs(project_id, db))
    return Response(content=content, media_type="application/pdf", headers={"Content-Disposition": _download_header(project.name, "export", "pdf")})

@router.post("/idml")
def export_idml_file(project_id: int, template: str = "strategy_deck", visual_style: str = "editorial_minimal", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    deck = build_deck_json(project, _outputs(project_id, db), template, visual_style, db=db)
    content = export_idml(deck)
    return Response(content=content, media_type="application/vnd.adobe-indesign-idml-package", headers={"Content-Disposition": _download_header(project.name, "deck", "idml")})

@router.post("/pptx")
def export_pptx_file(project_id: int, template: str = "strategy_deck", visual_style: str = "editorial_minimal", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    content = export_pptx(project, _outputs(project_id, db), template, visual_style, db=db)
    return Response(content=content, media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation", headers={"Content-Disposition": _download_header(project.name, "deck", "pptx")})
