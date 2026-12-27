"""Candidate endpoints: list (masked), detail, create, edit (audited),
status change (state machine), confirm-interview / handoff actions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import require_staff
from ..database import get_db
from ..models import Candidate, CandidateAudit
from ..masking import mask_name, mask_phone
from ..schemas import (
    BookingCreate,
    CandidateCreate,
    CandidateDetailOut,
    CandidateListOut,
    CandidateOut,
    CandidateUpdate,
    StatusChange,
)
from ..services import bookings as booking_svc
from ..services import candidates as svc
from ..services import events
from .. import vault

router = APIRouter(prefix="/api/v1/candidates", dependencies=[Depends(require_staff)])


@router.get("", response_model=CandidateListOut)
def list_candidates(
    status: str | None = Query(default=None),
    source_channel: str | None = Query(default=None),
    station_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0),
    db: Session = Depends(get_db),
):
    query = db.query(Candidate)
    if status:
        query = query.filter(Candidate.status == status)
    if source_channel:
        query = query.filter(Candidate.source_channel == source_channel)
    if station_id:
        query = query.filter(Candidate.station_id == station_id)
    total = query.count()
    items = query.order_by(Candidate.created_at.desc()).offset(offset).limit(limit).all()
    out = [CandidateOut(**svc.candidate_out(c)) for c in items]
    if q:
        ql = q.strip().lower()
        out = [
            c for c in out
            if (c.name_masked and ql in c.name_masked.lower())
            or (c.phone_masked and ql in c.phone_masked.lower())
            or ql in c.phone_token.lower()
        ]
        total = len(out)
    return CandidateListOut(total=total, items=out)


@router.post("", response_model=CandidateOut, status_code=201)
def create_candidate(body: CandidateCreate, db: Session = Depends(get_db)):
    cand = Candidate(
        name_token=vault.tokenize_name(body.name),
        phone_token=vault.tokenize_phone(body.phone),
        name_masked=mask_name(body.name),
        phone_masked=mask_phone(body.phone),
        birth_ym=body.birth_ym,
        area_text=body.area_text,
        job_type=body.job_type,
        has_ebike=body.has_ebike,
        start_text=body.start_text,
        experience_text=body.experience_text,
        health_cert=body.health_cert,
        source_channel=body.source_channel,
        station_id=body.station_id,
        consent_version=body.consent_version,
        status="new",
    )
    db.add(cand)
    db.flush()
    events.emit_event(db, "candidate.created", candidate_id=cand.id,
                      payload={"source_channel": cand.source_channel})
    db.commit()
    db.refresh(cand)
    return CandidateOut(**svc.candidate_out(cand))


@router.get("/{candidate_id}", response_model=CandidateDetailOut)
def get_candidate(candidate_id: str, db: Session = Depends(get_db)):
    cand = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if cand is None:
        raise HTTPException(status_code=404, detail="candidate not found")
    audits = (
        db.query(CandidateAudit)
        .filter(CandidateAudit.candidate_id == cand.id)
        .order_by(CandidateAudit.created_at.desc())
        .all()
    )
    return CandidateDetailOut(**svc.candidate_out(cand, audits=audits))


@router.patch("/{candidate_id}", response_model=CandidateDetailOut)
def update_candidate(candidate_id: str, body: CandidateUpdate, db: Session = Depends(get_db)):
    cand = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if cand is None:
        raise HTTPException(status_code=404, detail="candidate not found")
    svc.apply_profile_update(db, cand, body.model_dump())
    audits = (
        db.query(CandidateAudit)
        .filter(CandidateAudit.candidate_id == cand.id)
        .order_by(CandidateAudit.created_at.desc())
        .all()
    )
    return CandidateDetailOut(**svc.candidate_out(cand, audits=audits))


@router.post("/{candidate_id}/status", response_model=CandidateOut)
def change_candidate_status(candidate_id: str, body: StatusChange, db: Session = Depends(get_db)):
    cand = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    if cand is None:
        raise HTTPException(status_code=404, detail="candidate not found")
    svc.change_status(db, cand, body.status, reason=body.reason)
    return CandidateOut(**svc.candidate_out(cand))


@router.post("/{candidate_id}/confirm-interview", response_model=CandidateOut)
def confirm_interview(candidate_id: str, body: BookingCreate, db: Session = Depends(get_db)):
    if body.candidate_id != candidate_id:
        raise HTTPException(status_code=400, detail="candidate_id mismatch")
    booking_svc.create_booking(db, body.candidate_id, body.station_id, body.slot_start)
    cand = db.query(Candidate).filter(Candidate.id == candidate_id).first()
    return CandidateOut(**svc.candidate_out(cand))
