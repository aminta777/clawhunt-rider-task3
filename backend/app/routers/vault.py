"""Vault mock endpoints (task 5 owns the real vault).

- POST /vault/tokenize {type, value} -> {token}
- POST /vault/detokenize {token, reason} -> {value}; reason is required
  and every call is written to the audit log. The frontend shows the
  value once and does not cache it.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import vault
from ..auth import require_staff
from ..database import get_db
from ..models import AuditLog, Candidate
from ..schemas import DetokenizeIn, DetokenizeOut, TokenizeIn, TokenizeOut

router = APIRouter(prefix="/api/v1/vault", dependencies=[Depends(require_staff)])


@router.post("/tokenize", response_model=TokenizeOut)
def tokenize(body: TokenizeIn):
    if body.type == "phone":
        return TokenizeOut(token=vault.tokenize_phone(body.value))
    return TokenizeOut(token=vault.tokenize_name(body.value))


@router.post("/detokenize", response_model=DetokenizeOut)
def detokenize(body: DetokenizeIn, db: Session = Depends(get_db)):
    if not (body.reason or "").strip():
        raise HTTPException(status_code=400, detail="reason is required to view a full phone number")
    value = vault.detokenize(body.token)
    if value is None:
        raise HTTPException(status_code=404, detail="token not found")
    candidate = db.query(Candidate).filter(Candidate.phone_token == body.token).first()
    db.add(AuditLog(
        action="vault.detokenize",
        actor="staff",
        candidate_id=candidate.id if candidate else None,
        reason=body.reason.strip(),
    ))
    db.commit()
    return DetokenizeOut(value=value)
