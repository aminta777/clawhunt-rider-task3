"""Candidate helpers: masking, eligibility screening (mock of the task-1
screening output), and status changes with the state machine + events."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import vault
from ..masking import mask_name, mask_phone
from ..models import Candidate, CandidateAudit
from ..state_machine import can_transition, event_for_transition
from . import events

EDITABLE_FIELDS = (
    "birth_ym", "area_text", "job_type", "has_ebike", "start_text",
    "experience_text", "health_cert", "station_id", "intent_score", "summary",
)


def compute_screening(c: Candidate) -> list[dict]:
    """Eligibility pre-screening (mock): each item is ✓ / ! with a note."""
    items = []
    items.append({
        "key": "age", "label": "年龄",
        "ok": bool(c.birth_ym),
        "note": "已采集出生年月" if c.birth_ym else "未采集出生年月，需人工确认是否成年",
    })
    items.append({
        "key": "ebike", "label": "电动车",
        "ok": c.has_ebike is True,
        "note": "自有电动车" if c.has_ebike is True else ("无电动车，需确认平台配车" if c.has_ebike is False else "未确认是否有电动车"),
    })
    items.append({
        "key": "health_cert", "label": "健康证",
        "ok": c.health_cert in ("holding", "processing"),
        "note": {"holding": "持有健康证", "processing": "健康证办理中",
                 "none": "无健康证，需办理后上岗", "unknown": "未确认健康证状态"}.get(c.health_cert or "unknown", ""),
    })
    items.append({
        "key": "start", "label": "到岗时间",
        "ok": bool(c.start_text),
        "note": f"可到岗：{c.start_text}" if c.start_text else "未确认到岗时间",
    })
    items.append({
        "key": "experience", "label": "经验",
        "ok": True,
        "note": c.experience_text or "无配送经验记录",
    })
    return items


def candidate_out(c: Candidate, audits: list[CandidateAudit] | None = None) -> dict:
    # Masked values come from the row; the vault is only consulted as a
    # fallback for rows created before the masked columns existed.
    phone_masked = c.phone_masked or mask_phone(vault.detokenize(c.phone_token))
    name_masked = c.name_masked or mask_name(vault.detokenize(c.name_token))
    data = {
        "id": c.id,
        "name_masked": name_masked,
        "phone_masked": phone_masked,
        "name_token": c.name_token,
        "phone_token": c.phone_token,
        "birth_ym": c.birth_ym,
        "area_text": c.area_text,
        "job_type": c.job_type,
        "has_ebike": c.has_ebike,
        "start_text": c.start_text,
        "experience_text": c.experience_text,
        "health_cert": c.health_cert,
        "source_channel": c.source_channel,
        "station_id": c.station_id,
        "status": c.status,
        "intent_score": c.intent_score,
        "screening": compute_screening(c),
        "summary": c.summary,
        "reject_reason": c.reject_reason,
        "consent_version": c.consent_version,
        "consent_at": c.consent_at,
        "retention_until": c.retention_until,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }
    if audits is not None:
        data["audits"] = [
            {
                "field": a.field,
                "old_value": a.old_value,
                "new_value": a.new_value,
                "changed_by": a.changed_by,
                "created_at": a.created_at,
            }
            for a in audits
        ]
    return data


def change_status(db: Session, candidate: Candidate, to_status: str, reason: str | None = None) -> Candidate:
    from_status = candidate.status
    if not can_transition(from_status, to_status):
        raise HTTPException(
            status_code=400,
            detail=f"illegal status transition {from_status} -> {to_status}",
        )
    if to_status == "rejected" and not (reason or "").strip():
        raise HTTPException(status_code=400, detail="reject reason is required")
    if from_status == to_status:
        return candidate
    candidate.status = to_status
    if to_status == "rejected":
        candidate.reject_reason = reason
    event_type = event_for_transition(from_status, to_status)
    if event_type:
        events.emit_event(
            db, event_type, candidate_id=candidate.id,
            payload={"from": from_status, "to": to_status},
        )
    if event_type not in (None, "candidate.updated"):
        # Specific events (completed / handoff) are in addition to the
        # generic updated event, so consumers see both.
        events.emit_event(
            db, "candidate.updated", candidate_id=candidate.id,
            payload={"from": from_status, "to": to_status},
        )
    db.commit()
    db.refresh(candidate)
    return candidate


def apply_profile_update(db: Session, candidate: Candidate, updates: dict, changed_by: str = "staff") -> Candidate:
    for field in EDITABLE_FIELDS:
        if field not in updates or updates[field] is None:
            continue
        old = getattr(candidate, field)
        new = updates[field]
        if str(old) == str(new):
            continue
        setattr(candidate, field, new)
        db.add(CandidateAudit(
            candidate_id=candidate.id,
            field=field,
            old_value=None if old is None else str(old),
            new_value=None if new is None else str(new),
            changed_by=changed_by,
        ))
    db.commit()
    db.refresh(candidate)
    return candidate
