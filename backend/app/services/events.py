"""Event outbox + Webhook delivery (contract v1).

Every candidate/booking status change writes an OutboxEvent row with a
unique idempotency key (``<event_type>:<entity_id>:<seq>`` derived from a
uuid — unique per event row). Delivery POSTs the event JSON to every
matching subscription with:

- ``X-ClawHunt-Signature``: ``sha256=<hmac-sha256(secret, body)>``
- ``X-ClawHunt-Event``: the event type
- ``Idempotency-Key``: the event's idempotency key

Failed deliveries stay ``pending`` with an incremented attempt count and
are retried on the next delivery pass (max 3 attempts, then ``failed``).
A receiver that has already seen an idempotency key must ignore the
duplicate — the contract test verifies this with a local receiver.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from ..models import OutboxEvent, WebhookSubscription

MAX_ATTEMPTS = 3


def emit_event(
    db: Session,
    event_type: str,
    candidate_id: str | None = None,
    booking_id: str | None = None,
    payload: dict | None = None,
) -> OutboxEvent:
    event = OutboxEvent(
        event_type=event_type,
        candidate_id=candidate_id,
        booking_id=booking_id,
        payload=payload or {},
        idempotency_key=f"{event_type}:{uuid.uuid4().hex}",
        status="pending",
        attempts=0,
    )
    db.add(event)
    return event


def sign(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def event_body(event: OutboxEvent) -> dict:
    return {
        "id": event.id,
        "event_type": event.event_type,
        "candidate_id": event.candidate_id,
        "booking_id": event.booking_id,
        "payload": event.payload or {},
        "idempotency_key": event.idempotency_key,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


def _matches(sub: WebhookSubscription, event_type: str) -> bool:
    if sub.events.strip() == "*":
        return True
    return event_type in {e.strip() for e in sub.events.split(",") if e.strip()}


def deliver_pending(db: Session, client: httpx.Client | None = None) -> dict:
    """One delivery pass over pending outbox rows. Returns counts."""
    own_client = client is None
    # trust_env=False: never route webhook delivery through a local
    # HTTP(S)_PROXY env var (the build VM sets one; webhooks go direct).
    client = client or httpx.Client(timeout=5.0, trust_env=False)
    attempted = sent = failed = 0
    try:
        pending = (
            db.query(OutboxEvent)
            .filter(OutboxEvent.status == "pending", OutboxEvent.attempts < MAX_ATTEMPTS)
            .order_by(OutboxEvent.created_at)
            .all()
        )
        subs = db.query(WebhookSubscription).all()
        for event in pending:
            attempted += 1
            body = json.dumps(event_body(event), ensure_ascii=False).encode()
            ok_any = False
            for sub in subs:
                if not _matches(sub, event.event_type):
                    continue
                headers = {
                    "Content-Type": "application/json",
                    "X-ClawHunt-Event": event.event_type,
                    "X-ClawHunt-Signature": sign(sub.secret, body),
                    "Idempotency-Key": event.idempotency_key,
                }
                try:
                    resp = client.post(sub.url, content=body, headers=headers)
                    ok_any = ok_any or (200 <= resp.status_code < 300)
                except httpx.HTTPError:
                    ok_any = False
            event.attempts += 1
            if ok_any or not subs:
                # No subscriptions configured: nothing to deliver to — mark
                # sent so the outbox does not grow unbounded in the demo.
                event.status = "sent"
                event.delivered_at = datetime.utcnow()
                sent += 1
            elif event.attempts >= MAX_ATTEMPTS:
                event.status = "failed"
                failed += 1
            db.commit()
    finally:
        if own_client:
            client.close()
    return {"attempted": attempted, "sent": sent, "failed": failed}
