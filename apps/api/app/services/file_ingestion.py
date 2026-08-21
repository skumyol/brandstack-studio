"""File ingestion service — extract text from uploaded files and persist to disk."""
from __future__ import annotations

import io
import logging
import os
from pathlib import Path

from app.core.config import get_settings

log = logging.getLogger("brandstack")

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/plain",
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
    "image/gif",
}

IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}


def _ensure_upload_dir(project_id: int) -> Path:
    """Create and return the upload directory for a project."""
    settings = get_settings()
    upload_dir = Path(settings.upload_dir) / str(project_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def save_file(project_id: int, filename: str, content: bytes) -> Path:
    """Save uploaded file content to disk under the project's upload directory.

    Returns the full path to the saved file.
    """
    upload_dir = _ensure_upload_dir(project_id)
    # Sanitize filename — keep only the basename, replace spaces
    safe_name = os.path.basename(filename).replace(" ", "_")
    file_path = upload_dir / safe_name

    # If file already exists, append a counter
    counter = 1
    stem = file_path.stem
    suffix = file_path.suffix
    while file_path.exists():
        file_path = upload_dir / f"{stem}_{counter}{suffix}"
        counter += 1

    file_path.write_bytes(content)
    return file_path


def extract_text(filename: str, mime_type: str, content: bytes) -> str:
    """Extract text content from a file based on its MIME type.

    - PDF: Uses pypdf to extract text from all pages.
    - Text: Decodes as UTF-8.
    - Images: Returns a placeholder note (vision analysis happens via multimodal chat).
    """
    if mime_type == "application/pdf":
        return _extract_pdf_text(content)
    if mime_type.startswith("text/"):
        return content.decode("utf-8", errors="replace")
    if mime_type in IMAGE_MIME_TYPES:
        return f"[Image file: {filename}. Use multimodal chat for visual analysis.]"
    return f"[Unsupported file type: {mime_type}]"


def _extract_pdf_text(content: bytes) -> str:
    """Extract text from PDF bytes using pypdf."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        pages = []
        for page in reader.pages:
            text = page.extract_text() or ""
            pages.append(text.strip())
        extracted = "\n\n".join(p for p in pages if p)
        if not extracted:
            return "[PDF file: no extractable text. May be scanned/image-based.]"
        return extracted
    except Exception as e:
        log.error(f"PDF text extraction failed: {e}")
        return f"[PDF text extraction failed: {e}]"


def delete_file(file_path: str) -> None:
    """Delete a file from disk if it exists."""
    if not file_path:
        return
    try:
        path = Path(file_path)
        if path.exists():
            path.unlink()
    except Exception as e:
        log.warning(f"Failed to delete file {file_path}: {e}")
