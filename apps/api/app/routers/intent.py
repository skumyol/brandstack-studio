"""Intent classification router — auto-classify user messages to agent + workflow step."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import IntentClassifyRequest, IntentClassifyOut
from app.services.intent_classifier import classify_by_keywords, classify_by_llm

router = APIRouter(tags=["intent"])


@router.post("/intent/classify", response_model=IntentClassifyOut)
async def classify_intent(
    payload: IntentClassifyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Classify a user message to determine the best agent and workflow step."""
    # Try keywords first (fast, no API call)
    result = classify_by_keywords(payload.message)
    if result:
        return IntentClassifyOut(
            agent=result[0],
            workflow_step=result[1],
            method="keywords",
        )

    # Try LLM classification
    result = await classify_by_llm(payload.message, db, user)
    if result:
        return IntentClassifyOut(
            agent=result[0],
            workflow_step=result[1],
            method="llm",
        )

    # Fallback to current step's default agent
    from app.services.prompts import STEP_AGENT_DEFAULTS
    agent = STEP_AGENT_DEFAULTS.get(payload.current_step, "brand_strategist")
    return IntentClassifyOut(
        agent=agent,
        workflow_step=payload.current_step or "intake",
        method="fallback",
    )
