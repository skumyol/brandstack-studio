from fastapi import APIRouter
from app.schemas import ModelInfo
from app.services.models import SUPPORTED_MODELS

router = APIRouter(prefix="/models", tags=["models"])

@router.get("", response_model=list[ModelInfo])
def list_models():
    return SUPPORTED_MODELS
