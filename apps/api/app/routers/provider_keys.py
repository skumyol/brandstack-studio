from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.security import encrypt_secret
from app.db.session import get_db
from app.deps import get_current_user
from app.models import ProviderKey, User
from app.schemas import ProviderKeyCreate, ProviderKeyOut

router = APIRouter(prefix="/provider-keys", tags=["provider-keys"])

@router.get("", response_model=list[ProviderKeyOut])
def list_keys(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(ProviderKey).filter(ProviderKey.user_id == user.id).all()

@router.post("", response_model=ProviderKeyOut)
def create_key(payload: ProviderKeyCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.is_default:
        db.query(ProviderKey).filter(ProviderKey.user_id == user.id).update({"is_default": False})
    row = db.query(ProviderKey).filter(ProviderKey.user_id == user.id, ProviderKey.provider == payload.provider).first()
    if row:
        row.encrypted_api_key = encrypt_secret(payload.api_key)
        row.label = payload.label
        row.default_model = payload.default_model
        row.is_default = payload.is_default
    else:
        row = ProviderKey(
            user_id=user.id,
            provider=payload.provider,
            label=payload.label,
            encrypted_api_key=encrypt_secret(payload.api_key),
            default_model=payload.default_model,
            is_default=payload.is_default
        )
        db.add(row)
    db.commit(); db.refresh(row)
    return row

@router.delete("/{key_id}")
def delete_key(key_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.query(ProviderKey).filter(ProviderKey.id == key_id, ProviderKey.user_id == user.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Provider key not found")
    db.delete(row); db.commit()
    return {"ok": True}
