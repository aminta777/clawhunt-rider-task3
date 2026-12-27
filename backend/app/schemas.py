"""Pydantic request/response models.

List/detail responses NEVER contain a full phone number or full name —
only masked values (phone ``138****8000``, name ``王**``) plus the vault
tokens. The full phone is returned only by POST /vault/detokenize, which
requires a reason and writes an audit record.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    code: str
    message: str


# ---- staff / watermark -------------------------------------------------

class WatermarkResponse(BaseModel):
    name: str
    employee_no: str
    date: str


class StaffOut(BaseModel):
    id: str
    name: str
    employee_no: str


# ---- stations ----------------------------------------------------------

class StationCreate(BaseModel):
    name: str
    city: str = "脱敏市"
    area: str = ""
    lat: float = 0.0
    lng: float = 0.0
    open_quota: int = 5


class StationOut(BaseModel):
    id: str
    name: str
    city: str
    area: str
    lat: float
    lng: float
    open_quota: int


class QuotaCreate(BaseModel):
    slot_start: datetime
    total_quota: int


class QuotaOut(BaseModel):
    id: str
    station_id: str
    slot_start: datetime
    total_quota: int
    booked_count: int
    remaining: int


class SlotOut(BaseModel):
    slot_start: datetime
    total_quota: int
    booked_count: int
    remaining: int


class RecommendStationOut(BaseModel):
    station: StationOut
    distance_km: float
    slots: list[SlotOut]


# ---- leads -------------------------------------------------------------

class LeadIn(BaseModel):
    phone: str
    name: str | None = None
    source_channel: str = "线下"
    area_text: str | None = None
    station_preference: str | None = None


class LeadImportResult(BaseModel):
    total: int
    imported: int
    duplicates: int
    assigned_by_station: dict[str, int]
    assigned_by_staff: dict[str, int]


class LeadOut(BaseModel):
    id: str
    phone_masked: str | None
    name_masked: str | None
    source_channel: str
    area_text: str | None
    station_id: str | None
    assignee_id: str | None
    status: str
    created_at: datetime


# ---- candidates ----------------------------------------------------------

class CandidateCreate(BaseModel):
    name: str
    phone: str
    birth_ym: str | None = None
    area_text: str | None = None
    job_type: str | None = None
    has_ebike: bool | None = None
    start_text: str | None = None
    experience_text: str | None = None
    health_cert: str | None = None
    source_channel: str = "线下"
    station_id: str | None = None
    consent_version: str | None = None


class CandidateUpdate(BaseModel):
    """AI-filing fields editable in the workbench; every change is audited."""

    birth_ym: str | None = None
    area_text: str | None = None
    job_type: str | None = None
    has_ebike: bool | None = None
    start_text: str | None = None
    experience_text: str | None = None
    health_cert: str | None = None
    station_id: str | None = None
    intent_score: int | None = None
    summary: str | None = None


class StatusChange(BaseModel):
    status: str
    reason: str | None = None


class ScreeningItem(BaseModel):
    key: str
    label: str
    ok: bool
    note: str


class AuditEntry(BaseModel):
    field: str
    old_value: str | None
    new_value: str | None
    changed_by: str
    created_at: datetime


class CandidateOut(BaseModel):
    id: str
    name_masked: str | None
    phone_masked: str | None
    name_token: str
    phone_token: str
    birth_ym: str | None
    area_text: str | None
    job_type: str | None
    has_ebike: bool | None
    start_text: str | None
    experience_text: str | None
    health_cert: str | None
    source_channel: str
    station_id: str | None
    status: str
    intent_score: int | None
    screening: list[ScreeningItem]
    summary: str | None
    reject_reason: str | None
    consent_version: str | None
    consent_at: datetime | None
    retention_until: datetime | None
    created_at: datetime
    updated_at: datetime


class CandidateDetailOut(CandidateOut):
    audits: list[AuditEntry] = []


class CandidateListOut(BaseModel):
    total: int
    items: list[CandidateOut]


# ---- bookings / schedule -------------------------------------------------

class BookingCreate(BaseModel):
    candidate_id: str
    station_id: str
    slot_start: datetime


class BookingOut(BaseModel):
    id: str
    candidate_id: str
    station_id: str
    slot_start: datetime
    status: str
    candidate_name_masked: str | None = None
    candidate_phone_masked: str | None = None
    created_at: datetime


class ScheduleDay(BaseModel):
    date: str
    bookings: list[BookingOut]


# ---- vault (mock) --------------------------------------------------------

class TokenizeIn(BaseModel):
    type: str = Field(pattern="^(phone|name)$")
    value: str


class TokenizeOut(BaseModel):
    token: str


class DetokenizeIn(BaseModel):
    token: str
    reason: str | None = None


class DetokenizeOut(BaseModel):
    value: str


# ---- events / webhooks ---------------------------------------------------

class OutboxEventOut(BaseModel):
    id: str
    event_type: str
    candidate_id: str | None
    booking_id: str | None
    idempotency_key: str
    status: str
    attempts: int
    created_at: datetime
    delivered_at: datetime | None


class WebhookCreate(BaseModel):
    url: str
    secret: str = "demo-webhook-secret"
    events: str = "*"


class WebhookOut(BaseModel):
    id: str
    url: str
    events: str
    created_at: datetime


class DeliverResult(BaseModel):
    attempted: int
    sent: int
    failed: int
