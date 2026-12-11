"""Usage tracking endpoints."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import get_current_user
from app.models import UsageRecord, User
from app.schemas import UsageRecordOut, UsageStatsOut
from app.services.usage import get_usage_stats, to_dollars

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageStatsOut)
def usage_stats(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get aggregated usage stats for the current user."""
    return get_usage_stats(db, user.id, days=days)


@router.get("/records", response_model=list[UsageRecordOut])
def usage_records(
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """List recent usage records for the current user."""
    records = db.query(UsageRecord).filter(
        UsageRecord.user_id == user.id,
    ).order_by(UsageRecord.created_at.desc()).limit(limit).all()
    out = []
    for r in records:
        item = UsageRecordOut.model_validate(r)
        item.cost_estimate = to_dollars(r.cost_estimate)
        out.append(item)
    return out
