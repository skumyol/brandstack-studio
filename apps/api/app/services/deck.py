import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import OutputDocument, Project
from app.services.export_text import paginate_markdown

_SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent.parent.parent / "packages" / "schemas" / "brand-deck.schema.json"

EXPORT_TEMPLATES = {
    "strategy_deck": {"layout_mode": "text_statement", "max_body": 1600},
    "naming_presentation": {"layout_mode": "naming_routes", "max_body": 1200},
    "brand_guidelines": {"layout_mode": "guideline_block", "max_body": 2000},
    "experience_blueprint": {"layout_mode": "journey_map", "max_body": 1800},
}

VISUAL_STYLES = {
    "editorial_minimal": {"grid": "12-column", "margin": 48, "font": "Georgia", "accent": "#1a1a1a"},
    "luxury_classic": {"grid": "6-column", "margin": 64, "font": "Didot", "accent": "#8B7355"},
    "cultural_contemporary": {"grid": "12-column", "margin": 40, "font": "Inter", "accent": "#2D5F7C"},
}

def build_deck_json(project: Project, outputs: list[OutputDocument], template: str = "strategy_deck", visual_style: str = "editorial_minimal", db: Session | None = None) -> dict:
    tmpl = EXPORT_TEMPLATES.get(template, EXPORT_TEMPLATES["strategy_deck"])
    style = VISUAL_STYLES.get(visual_style, VISUAL_STYLES["editorial_minimal"])
    # Check for project-level style profile override
    if db is not None and hasattr(project, 'style_profile_id') and project.style_profile_id:
        from app.models import StyleProfile
        profile = db.query(StyleProfile).filter(StyleProfile.id == project.style_profile_id).first()
        if profile:
            style = {
                "grid": profile.grid,
                "margin": profile.margin,
                "font": profile.font,
                "accent": profile.accent,
            }
    max_body = tmpl["max_body"]
    layout_mode = tmpl["layout_mode"]

    slides = [{
        "id": "slide_01",
        "type": "cover",
        "title": project.name,
        "subtitle": "Brand Strategy Direction",
        "layout": "large_title"
    }]
    for output in outputs:
        pages = paginate_markdown(output.content_markdown, max_chars=min(max_body, 1000))
        for page_index, body in enumerate(pages):
            slides.append({
                "id": f"slide_{len(slides)+1:02d}",
                "type": output.output_type,
                "title": output.title if page_index == 0 else f"{output.title} (continued {page_index+1})",
                "body": body,
                "layout": layout_mode,
                "status": output.status,
            })
    slides.append({
        "id": f"slide_{len(slides)+1:02d}",
        "type": "closing",
        "title": "Next Steps",
        "body": "Review, refine, approve, and prepare client-facing design development.",
        "layout": "closing"
    })
    return {
        "document_type": "brand_strategy_deck",
        "project": project.name,
        "page_size": "16:9",
        "style": {"template": template, "visual_style": visual_style, "grid": style["grid"], "margin": style["margin"], "font": style["font"], "accent": style["accent"]},
        "slides": slides
    }


def validate_deck(deck: dict) -> list[str]:
    """Validate deck JSON against schema. Returns list of error messages (empty if valid)."""
    try:
        import jsonschema
    except ImportError:
        return []
    try:
        schema = json.loads(_SCHEMA_PATH.read_text())
        jsonschema.validate(deck, schema)
        return []
    except jsonschema.ValidationError as e:
        return [str(e)]
    except Exception as e:
        return [f"Schema validation error: {e}"]
