"""SQLAlchemy models for the ClawHunt 1806 task 3/5 MVP.

Tables: stations, station_quotas, leads, candidates, candidate_audits,
bookings, outbox_events, webhook_subscriptions, audit_logs, staff.

Contract fields (shared interface contract v1):
- candidate: id, name_token, phone_token, birth_ym, area_text,
  job_type(fulltime|parttime|undecided), has_ebike, start_text,
  experience_text, health_cert(none|holding|processing|unknown),
  source_channel, station_id,
  status(new|collecting|complete|booked|interviewed|hired|rejected|handoff),
  consent_version, consent_at, retention_until, created_at, updated_at.
- station: id, name, lat, lng, open_quota.
- booking: id, candidate_id, station_id, slot_start,
  status(booked|cancelled|done|no_show).
- events: candidate.created / candidate.updated / candidate.completed /
  booking.created / booking.cancelled / handoff.requested.

Real personal data never lives here: name/phone are stored only as vault
tokens (mock vault in this MVP, task 5 owns the real vault). Synthetic
tokens look like ``tok_<sha256[:16]>``.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.utcnow()


class Staff(Base):
    """Demo staff pool (synthetic). Used for round-robin lead assignment
    and for the page watermark (name · employee number · date)."""

    __tablename__ = "staff"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, nullable=False)
    employee_no: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    # rr_index drives round-robin assignment; kept as a plain counter.
    rr_counter: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Station(Base):
    __tablename__ = "stations"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, nullable=False)
    city: Mapped[str] = mapped_column(String, nullable=False, default="脱敏市")
    area: Mapped[str] = mapped_column(String, nullable=False, default="")
    lat: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    lng: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    # Default quota per interview slot (a station's open_quota).
    open_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)

    quotas: Mapped[list["StationQuota"]] = relationship(back_populates="station")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="station")


class StationQuota(Base):
    """Remaining seats for one (station, slot_start). Row-locked on
    booking so concurrent bookings can never oversell."""

    __tablename__ = "station_quotas"
    __table_args__ = (UniqueConstraint("station_id", "slot_start", name="uq_quota_slot"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    station_id: Mapped[str] = mapped_column(String, ForeignKey("stations.id"), nullable=False)
    slot_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    total_quota: Mapped[int] = mapped_column(Integer, nullable=False)
    booked_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    station: Mapped["Station"] = relationship(back_populates="quotas")


class Lead(Base):
    """Channel lead. Deduplicated on phone_token (unique index): the same
    phone token can only ever create one lead row."""

    __tablename__ = "leads"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    phone_token: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name_token: Mapped[str] = mapped_column(String, nullable=True)
    # Masked display values (138****8000 / 王**) — not sensitive, stored
    # with the row so lists work without a vault round-trip.
    phone_masked: Mapped[str | None] = mapped_column(String, nullable=True)
    name_masked: Mapped[str | None] = mapped_column(String, nullable=True)
    source_channel: Mapped[str] = mapped_column(String, nullable=False, default="线下")
    area_text: Mapped[str] = mapped_column(String, nullable=True)
    station_preference: Mapped[str] = mapped_column(String, nullable=True)
    station_id: Mapped[str | None] = mapped_column(String, ForeignKey("stations.id"), nullable=True)
    assignee_id: Mapped[str | None] = mapped_column(String, ForeignKey("staff.id"), nullable=True)
    # new|assigned|converted|duplicate
    status: Mapped[str] = mapped_column(String, nullable=False, default="new")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)

    station: Mapped["Station | None"] = relationship()
    assignee: Mapped["Staff | None"] = relationship()


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    name_token: Mapped[str] = mapped_column(String, nullable=False)
    phone_token: Mapped[str] = mapped_column(String, nullable=False)
    # Masked display values (138****8000 / 王**) — not sensitive.
    name_masked: Mapped[str | None] = mapped_column(String, nullable=True)
    phone_masked: Mapped[str | None] = mapped_column(String, nullable=True)
    birth_ym: Mapped[str | None] = mapped_column(String, nullable=True)  # YYYY-MM
    area_text: Mapped[str | None] = mapped_column(String, nullable=True)
    job_type: Mapped[str | None] = mapped_column(String, nullable=True)  # fulltime|parttime|undecided
    has_ebike: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    start_text: Mapped[str | None] = mapped_column(String, nullable=True)
    experience_text: Mapped[str | None] = mapped_column(String, nullable=True)
    health_cert: Mapped[str | None] = mapped_column(String, nullable=True)  # none|holding|processing|unknown
    source_channel: Mapped[str] = mapped_column(String, nullable=False, default="线下")
    station_id: Mapped[str | None] = mapped_column(String, ForeignKey("stations.id"), nullable=True)
    # new|collecting|complete|booked|interviewed|hired|rejected|handoff
    status: Mapped[str] = mapped_column(String, nullable=False, default="new")
    # Mock AI-filing fields (task 1 output, mocked here): 0-100 intent score,
    # eligibility screening items, conversation summary.
    intent_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    screening: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    summary: Mapped[str | None] = mapped_column(String, nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    consent_version: Mapped[str | None] = mapped_column(String, nullable=True)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    retention_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now, onupdate=_now)

    bookings: Mapped[list["Booking"]] = relationship(back_populates="candidate")
    audits: Mapped[list["CandidateAudit"]] = relationship(back_populates="candidate")


class CandidateAudit(Base):
    """Edit trail for AI-filing fields: every change is recorded."""

    __tablename__ = "candidate_audits"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    candidate_id: Mapped[str] = mapped_column(String, ForeignKey("candidates.id"), nullable=False)
    field: Mapped[str] = mapped_column(String, nullable=False)
    old_value: Mapped[str | None] = mapped_column(String, nullable=True)
    new_value: Mapped[str | None] = mapped_column(String, nullable=True)
    changed_by: Mapped[str] = mapped_column(String, nullable=False, default="staff")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)

    candidate: Mapped["Candidate"] = relationship(back_populates="audits")


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    candidate_id: Mapped[str] = mapped_column(String, ForeignKey("candidates.id"), nullable=False)
    station_id: Mapped[str] = mapped_column(String, ForeignKey("stations.id"), nullable=False)
    slot_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    # booked|cancelled|done|no_show
    status: Mapped[str] = mapped_column(String, nullable=False, default="booked")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)

    candidate: Mapped["Candidate"] = relationship(back_populates="bookings")
    station: Mapped["Station"] = relationship(back_populates="bookings")


class OutboxEvent(Base):
    """Event outbox: every status change writes one row here; a delivery
    pass POSTs pending rows to the webhook subscriptions."""

    __tablename__ = "outbox_events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    event_type: Mapped[str] = mapped_column(String, nullable=False)
    candidate_id: Mapped[str | None] = mapped_column(String, nullable=True)
    booking_id: Mapped[str | None] = mapped_column(String, nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    # pending|sent|failed
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class WebhookSubscription(Base):
    __tablename__ = "webhook_subscriptions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    url: Mapped[str] = mapped_column(String, nullable=False)
    # HMAC-SHA256 secret shared with the receiver (mock in the MVP).
    secret: Mapped[str] = mapped_column(String, nullable=False, default="demo-webhook-secret")
    events: Mapped[str] = mapped_column(String, nullable=False, default="*")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)


class AuditLog(Base):
    """Audit trail for sensitive reads (task 5 owns the real audit log;
    this MVP table is the mock). Written on every detokenize call."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    action: Mapped[str] = mapped_column(String, nullable=False)
    actor: Mapped[str] = mapped_column(String, nullable=False, default="staff")
    candidate_id: Mapped[str | None] = mapped_column(String, nullable=True)
    reason: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
