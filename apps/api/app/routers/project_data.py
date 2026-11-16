import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.deps import get_current_user
from app.models import (
    DecisionLog,
    DocumentChunk,
    ExportJob,
    FeedbackItem,
    SourceMaterial,
    User,
)
from app.routers.projects import ensure_owner, ensure_editor
from app.services.event_bus import publish
from app.schemas import (
    DecisionCreate,
    DecisionOut,
    ExportJobOut,
    FeedbackItemCreate,
    FeedbackItemOut,
    FeedbackItemUpdate,
    SourceMaterialCreate,
    SourceMaterialOut,
)
from app.services.file_ingestion import (
    ALLOWED_MIME_TYPES,
    IMAGE_MIME_TYPES,
    delete_file,
    extract_text,
    save_file,
)

router = APIRouter(tags=["project-data"])


def _chunk_source_material(db: Session, source_id: int, project_id: int, content: str) -> None:
    """Chunk source material text and store in DocumentChunk for retrieval."""
    from app.services.embedding_service import chunk_text, _content_hash
    chunks = chunk_text(content)
    if not chunks:
        return
    new_hash = _content_hash(content)
    for i, chunk_content in enumerate(chunks):
        db.add(DocumentChunk(
            source_type="source_material",
            source_id=source_id,
            project_id=project_id,
            chunk_index=i,
            content=chunk_content,
            content_hash=new_hash,
        ))
    db.commit()


@router.get("/projects/{project_id}/source-materials", response_model=list[SourceMaterialOut])
def list_source_materials(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_owner(project_id, db, user)
    return db.query(SourceMaterial).filter(SourceMaterial.project_id == project_id).order_by(SourceMaterial.created_at.desc()).all()


@router.post("/projects/{project_id}/source-materials", response_model=SourceMaterialOut)
def create_source_material(project_id: int, payload: SourceMaterialCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    row = SourceMaterial(project_id=project_id, **payload.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    if row.content:
        _chunk_source_material(db, row.id, project_id, row.content)
    return row


@router.post("/projects/{project_id}/source-materials/upload", response_model=SourceMaterialOut)
async def upload_source_material(
    project_id: int,
    file: UploadFile = File(...),
    title: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Upload a file as a source material. Extracts text content and persists the file to disk."""
    ensure_editor(project_id, db, user)
    settings = get_settings()

    # Validate MIME type
    mime_type = file.content_type or ""
    if mime_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=422, detail=f"Unsupported file type: {mime_type}. Allowed: PDF, text, PNG, JPEG, WebP, GIF.")

    # Read file content
    content_bytes = await file.read()
    file_size = len(content_bytes)
    if file_size > settings.upload_max_size:
        raise HTTPException(status_code=422, detail=f"File too large ({file_size} bytes). Max {settings.upload_max_size} bytes.")
    if file_size == 0:
        raise HTTPException(status_code=422, detail="Empty file.")

    # Save file to disk
    file_path = save_file(project_id, file.filename or "upload", content_bytes)

    # Extract text content
    extracted_text = extract_text(file.filename or "upload", mime_type, content_bytes)

    # Determine source type
    source_type = "image" if mime_type in IMAGE_MIME_TYPES else ("pdf" if mime_type == "application/pdf" else "text")

    # Create SourceMaterial record
    row = SourceMaterial(
        project_id=project_id,
        title=title or file.filename or "Untitled",
        source_type=source_type,
        content=extracted_text,
        file_path=str(file_path),
        mime_type=mime_type,
        file_size=file_size,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    if extracted_text and not extracted_text.startswith("["):
        _chunk_source_material(db, row.id, project_id, extracted_text)
    # Staged ingestion (OCR/vision, fragments, embeddings, knowledge proposals) runs as a durable job.
    from app.services.source_pipeline import queue_processing
    queue_processing(db, row, user.id)
    return row


BOARD_MAX_IMAGES = 8
BOARD_MAX_IMAGE_BYTES = 4 * 1024 * 1024

BOARD_PROMPT = """You are the design director on a brand project. Read this moodboard of {count} reference image(s) for "{project}" ({project_type}).

Write in plain, specific language. No hype words. Use this exact structure:

# Moodboard read

## Palette
A Markdown table with columns: Colour | HEX | Where it appears | Role (base / accent / avoid). 5–8 rows, HEX values sampled from the images.

## Materials and textures
Bullets naming concrete materials and finishes you can see.

## Light and mood
2–3 sentences on light quality, temperature, and the feeling the set creates.

## Typography cues
If any lettering is visible, describe its character (serif / sans, weight, spacing). Otherwise say what type character would suit the board.

## What to keep, what to avoid
Two short bullet lists. Name the images by number (Image 1, Image 2, …).

## Consistency check
One paragraph: do the images agree? Call out any outlier by number."""


@router.post("/projects/{project_id}/source-materials/board-analysis")
async def analyze_board(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Read the project's image references with a multimodal model (Qwen by default)."""
    import base64
    from app.models import Project
    from app.services.model_router import ModelRouter
    from app.services.tools import vision_model_for

    ensure_editor(project_id, db, user)
    project = db.query(Project).filter(Project.id == project_id).first()
    rows = (db.query(SourceMaterial)
            .filter(SourceMaterial.project_id == project_id, SourceMaterial.source_type == "image")
            .order_by(SourceMaterial.id.asc()).all())
    parts, used = [], []
    for row in rows:
        if len(used) >= BOARD_MAX_IMAGES:
            break
        if not row.file_path or not os.path.exists(row.file_path) or (row.file_size or 0) > BOARD_MAX_IMAGE_BYTES:
            continue
        data = Path(row.file_path).read_bytes()
        used.append(row.title)
        parts.append({"type": "text", "text": f"Image {len(used)}: {row.title}"})
        parts.append({"type": "image_url", "image_url": {"url": f"data:{row.mime_type or 'image/png'};base64,{base64.b64encode(data).decode()}"}})
    if not used:
        raise HTTPException(status_code=422, detail="Upload at least one image (under 4 MB) to read the board.")

    router_ = ModelRouter(db, user)
    if "openrouter" not in router_._get_all_keys():
        raise HTTPException(status_code=422, detail="Reading the board needs an OpenRouter key (it uses a Qwen multimodal model). Add one in Settings → AI.")
    provider, model = vision_model_for("openrouter", "", router_)
    prompt = BOARD_PROMPT.format(count=len(used), project=project.name, project_type=project.project_type)
    messages = [{"role": "user", "content": [{"type": "text", "text": prompt}, *parts]}]
    try:
        content = await router_.complete(provider, model, messages, temperature=0.3,
                                         usage={"project_id": project_id, "agent": "design_director", "workflow_step": "visual_identity_brief"})
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"The vision model could not read the board: {str(e)[:200]}")
    return {"content": content, "images": used, "model": router_.last_model or model}


@router.get("/source-materials/{material_id}/download")
def download_source_material(material_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Download the original file for a source material."""
    row = db.query(SourceMaterial).filter(SourceMaterial.id == material_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Source material not found")
    ensure_owner(row.project_id, db, user)
    if not row.file_path or not os.path.exists(row.file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    filename = os.path.basename(row.file_path)
    return FileResponse(row.file_path, filename=filename, media_type=row.mime_type or "application/octet-stream")


@router.delete("/source-materials/{material_id}")
def delete_source_material(material_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.query(SourceMaterial).filter(SourceMaterial.id == material_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Source material not found")
    ensure_editor(row.project_id, db, user)
    # Delete file from disk if it exists
    if row.file_path:
        delete_file(row.file_path)
    from app.models import SourcePage
    from app.services.retrieval import delete_chunks
    delete_chunks(db, row.project_id, "source", row.id)
    db.query(SourcePage).filter(SourcePage.source_id == row.id).delete()
    db.delete(row); db.commit()
    return {"ok": True}


@router.get("/projects/{project_id}/sources/{source_id}/status")
def source_processing_status(project_id: int, source_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.deps import ensure_project_access
    from app.services.source_pipeline import source_status
    ensure_project_access(project_id, db, user)
    if not db.query(SourceMaterial).filter(SourceMaterial.id == source_id, SourceMaterial.project_id == project_id).first():
        raise HTTPException(status_code=404, detail="Source material not found")
    return source_status(db, source_id)


@router.post("/projects/{project_id}/sources/{source_id}/reprocess")
def reprocess_source(project_id: int, source_id: int, payload: dict | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.services.source_pipeline import queue_processing
    ensure_editor(project_id, db, user)
    row = db.query(SourceMaterial).filter(SourceMaterial.id == source_id, SourceMaterial.project_id == project_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Source material not found")
    pages = [int(p) for p in (payload or {}).get("pages", []) if str(p).isdigit()] or None
    job = queue_processing(db, row, user.id, pages=pages)
    return {"job_id": job.id if job else None}


@router.get("/projects/{project_id}/feedback", response_model=list[FeedbackItemOut])
def list_feedback(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_owner(project_id, db, user)
    return db.query(FeedbackItem).filter(FeedbackItem.project_id == project_id).order_by(FeedbackItem.created_at.desc()).all()


@router.post("/projects/{project_id}/feedback", response_model=FeedbackItemOut)
async def create_feedback(project_id: int, payload: FeedbackItemCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    row = FeedbackItem(project_id=project_id, **payload.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    await publish(project_id, {"type": "client_feedback", "feedback_id": row.id, "output_id": row.output_document_id, "action": row.action})
    return row


@router.patch("/feedback/{feedback_id}", response_model=FeedbackItemOut)
async def update_feedback(feedback_id: int, payload: FeedbackItemUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.query(FeedbackItem).filter(FeedbackItem.id == feedback_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Feedback item not found")
    ensure_editor(row.project_id, db, user)
    if payload.status:
        row.status = payload.status
    db.commit(); db.refresh(row)
    await publish(row.project_id, {"type": "feedback_updated", "feedback_id": row.id, "status": row.status})
    return row


@router.get("/projects/{project_id}/decisions", response_model=list[DecisionOut])
def list_decisions(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_owner(project_id, db, user)
    return db.query(DecisionLog).filter(DecisionLog.project_id == project_id).order_by(DecisionLog.created_at.desc()).all()


@router.post("/projects/{project_id}/decisions", response_model=DecisionOut)
def create_decision(project_id: int, payload: DecisionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    row = DecisionLog(
        project_id=project_id,
        decision=payload.decision,
        rationale=payload.rationale,
        linked_output_ids=json.dumps(payload.linked_output_ids),
    )
    db.add(row); db.commit(); db.refresh(row)
    return row


@router.get("/projects/{project_id}/export-jobs", response_model=list[ExportJobOut])
def list_export_jobs(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_owner(project_id, db, user)
    return db.query(ExportJob).filter(ExportJob.project_id == project_id).order_by(ExportJob.created_at.desc()).all()
