from fastapi import APIRouter, Query
from app.schemas import ModelInfo, OpenRouterModelInfo
from app.services.models import SUPPORTED_MODELS
from app.services.openrouter_models import list_openrouter_models

router = APIRouter(prefix="/models", tags=["models"])

@router.get("", response_model=list[ModelInfo])
def list_models():
    return SUPPORTED_MODELS

@router.get("/openrouter", response_model=list[OpenRouterModelInfo])
async def list_openrouter(q: str = Query("", max_length=100)):
    """Live OpenRouter catalog (cached 30 min). Optional ?q= filters by id/name/vendor."""
    models = await list_openrouter_models()
    if q:
        needle = q.lower()
        models = [m for m in models if needle in m["id"].lower() or needle in m["name"].lower() or needle in m["vendor"].lower()]
    return models
