"""Booking endpoints: create (quota-safe), cancel, reschedule, list."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import vault
from ..auth import require_staff
from ..database import get_db
from ..models import Booking, Candidate
from ..schemas import BookingCreate, BookingOut
from ..services import bookings as svc

router = APIRouter(prefix="/api/v1/bookings", dependencies=[Depends(require_staff)])


def _out(db: Session, b: Booking) -> BookingOut:
    cand = db.query(Candidate).filter(Candidate.id == b.candidate_id).first()
    name = phone = None
    if cand is not None:
        name = cand.name_masked
        phone = cand.phone_masked
    return BookingOut(
        id=b.id, candidate_id=b.candidate_id, station_id=b.station_id,
        slot_start=b.slot_start, status=b.status,
        candidate_name_masked=name,
        candidate_phone_masked=phone,
        created_at=b.created_at,
    )


@router.post("", response_model=BookingOut, status_code=201)
def create_booking(body: BookingCreate, db: Session = Depends(get_db)):
    booking = svc.create_booking(db, body.candidate_id, body.station_id, body.slot_start)
    return _out(db, booking)


@router.get("", response_model=list[BookingOut])
def list_bookings(
    station_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Booking)
    if station_id:
        query = query.filter(Booking.station_id == station_id)
    if status:
        query = query.filter(Booking.status == status)
    return [_out(db, b) for b in query.order_by(Booking.slot_start).all()]


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: str, db: Session = Depends(get_db)):
    booking = svc.cancel_booking(db, booking_id)
    return _out(db, booking)


@router.post("/{booking_id}/reschedule", response_model=BookingOut)
def reschedule_booking(booking_id: str, body: BookingCreate, db: Session = Depends(get_db)):
    """Cancel the old booking (frees its seat) and book the new slot."""
    old = db.query(Booking).filter(Booking.id == booking_id).first()
    if old is None:
        raise HTTPException(status_code=404, detail="booking not found")
    if old.status != "booked":
        raise HTTPException(status_code=400, detail=f"booking status {old.status} cannot be rescheduled")
    svc.cancel_booking(db, booking_id)
    booking = svc.create_booking(db, body.candidate_id, body.station_id, body.slot_start)
    return _out(db, booking)
