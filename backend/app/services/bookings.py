"""Bookings with quota-safe decrement.

Concurrency rule: the (station, slot) quota row is locked for the whole
check-and-increment, so 50 concurrent bookings against the last 5 seats
produce exactly 5 successes.

- PostgreSQL: ``SELECT ... FOR UPDATE`` on the quota row.
- SQLite: a process-wide lock around the booking transaction (SQLite has
  no row locks; the lock + BEGIN IMMEDIATE via the session transaction
  keeps the file DB consistent for the in-process race test). The real
  deployment is Postgres — see the race script + README.
"""
from __future__ import annotations

import threading
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Booking, Candidate, Station, StationQuota
from . import events

_sqlite_lock = threading.Lock()


def get_or_create_quota(db: Session, station: Station, slot_start: datetime) -> StationQuota:
    quota = (
        db.query(StationQuota)
        .filter(
            StationQuota.station_id == station.id,
            StationQuota.slot_start == slot_start,
        )
        .first()
    )
    if quota is None:
        quota = StationQuota(
            station_id=station.id, slot_start=slot_start,
            total_quota=station.open_quota, booked_count=0,
        )
        db.add(quota)
        db.flush()
    return quota


def create_booking(db: Session, candidate_id: str, station_id: str, slot_start: datetime) -> Booking:
    is_sqlite = db.bind.dialect.name == "sqlite" if db.bind else False
    lock = _sqlite_lock if is_sqlite else None
    if lock is not None:
        lock.acquire()
    try:
        candidate = db.query(Candidate).filter(Candidate.id == candidate_id).first()
        if candidate is None:
            raise HTTPException(status_code=404, detail="candidate not found")
        station = db.query(Station).filter(Station.id == station_id).first()
        if station is None:
            raise HTTPException(status_code=404, detail="station not found")
        if candidate.status not in ("complete", "booked"):
            raise HTTPException(
                status_code=400,
                detail=f"candidate status {candidate.status} cannot be booked",
            )

        if is_sqlite:
            quota = get_or_create_quota(db, station, slot_start)
        else:
            quota = (
                db.query(StationQuota)
                .filter(
                    StationQuota.station_id == station.id,
                    StationQuota.slot_start == slot_start,
                )
                .with_for_update()
                .first()
            )
            if quota is None:
                quota = StationQuota(
                    station_id=station.id, slot_start=slot_start,
                    total_quota=station.open_quota, booked_count=0,
                )
                db.add(quota)
                db.flush()
                # Re-lock the freshly inserted row so the next transaction
                # in line waits on it.
                quota = (
                    db.query(StationQuota)
                    .filter(StationQuota.id == quota.id)
                    .with_for_update()
                    .one()
                )
        if quota.booked_count >= quota.total_quota:
            db.rollback()
            raise HTTPException(status_code=409, detail="slot is fully booked")
        quota.booked_count += 1
        booking = Booking(
            candidate_id=candidate.id, station_id=station.id,
            slot_start=slot_start, status="booked",
        )
        db.add(booking)
        candidate.status = "booked"
        db.flush()
        events.emit_event(
            db, "booking.created", candidate_id=candidate.id, booking_id=booking.id,
            payload={"station_id": station.id, "slot_start": slot_start.isoformat()},
        )
        events.emit_event(db, "candidate.updated", candidate_id=candidate.id,
                          payload={"status": "booked"})
        db.commit()
        db.refresh(booking)
        return booking
    finally:
        if lock is not None:
            lock.release()


def cancel_booking(db: Session, booking_id: str) -> Booking:
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if booking is None:
        raise HTTPException(status_code=404, detail="booking not found")
    if booking.status != "booked":
        raise HTTPException(status_code=400, detail=f"booking status {booking.status} cannot be cancelled")
    quota = (
        db.query(StationQuota)
        .filter(
            StationQuota.station_id == booking.station_id,
            StationQuota.slot_start == booking.slot_start,
        )
        .first()
    )
    if quota is not None and quota.booked_count > 0:
        quota.booked_count -= 1
    booking.status = "cancelled"
    candidate = db.query(Candidate).filter(Candidate.id == booking.candidate_id).first()
    if candidate is not None and candidate.status == "booked":
        candidate.status = "complete"
    events.emit_event(
        db, "booking.cancelled", candidate_id=booking.candidate_id,
        booking_id=booking.id,
        payload={"station_id": booking.station_id, "slot_start": booking.slot_start.isoformat()},
    )
    if candidate is not None:
        events.emit_event(db, "candidate.updated", candidate_id=candidate.id,
                          payload={"status": "complete"})
    db.commit()
    db.refresh(booking)
    return booking
