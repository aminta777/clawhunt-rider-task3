"""Events outbox + webhook subscriptions + delivery trigger."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import require_staff
from ..database import get_db
from ..models import OutboxEvent, WebhookSubscription
from ..schemas import DeliverResult, OutboxEventOut, WebhookCreate, WebhookOut
from ..services import events

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_staff)])


@router.get("/events", response_model=list[OutboxEventOut])
def list_events(db: Session = Depends(get_db)):
    rows = db.query(OutboxEvent).order_by(OutboxEvent.created_at.desc()).limit(200).all()
    return [
        OutboxEventOut(
            id=r.id, event_type=r.event_type, candidate_id=r.candidate_id,
            booking_id=r.booking_id, idempotency_key=r.idempotency_key,
            status=r.status, attempts=r.attempts, created_at=r.created_at,
            delivered_at=r.delivered_at,
        )
        for r in rows
    ]


@router.post("/webhooks", response_model=WebhookOut, status_code=201)
def create_webhook(body: WebhookCreate, db: Session = Depends(get_db)):
    sub = WebhookSubscription(url=body.url, secret=body.secret, events=body.events)
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return WebhookOut(id=sub.id, url=sub.url, events=sub.events, created_at=sub.created_at)


@router.get("/webhooks", response_model=list[WebhookOut])
def list_webhooks(db: Session = Depends(get_db)):
    return [
        WebhookOut(id=s.id, url=s.url, events=s.events, created_at=s.created_at)
        for s in db.query(WebhookSubscription).order_by(WebhookSubscription.created_at).all()
    ]


@router.post("/webhooks/deliver", response_model=DeliverResult)
def deliver_webhooks(db: Session = Depends(get_db)):
    return DeliverResult(**events.deliver_pending(db))
