"""Interview schedule: day / week views over bookings."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import require_staff
from ..database import get_db
from ..models import Booking
from ..schemas import ScheduleDay
from .bookings import _out

router = APIRouter(prefix="/api/v1/schedule", dependencies=[Depends(require_staff)])


@router.get("", response_model=list[ScheduleDay])
def get_schedule(
    date: datetime | None = Query(default=None),
    view: str = Query(default="day", pattern="^(day|week)$"),
    station_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    start = (date or datetime.utcnow()).replace(hour=0, minute=0, second=0, microsecond=0)
    days = 1 if view == "day" else 7
    result = []
    for i in range(days):
        day_start = start + timedelta(days=i)
        day_end = day_start + timedelta(days=1)
        query = db.query(Booking).filter(
            Booking.slot_start >= day_start, Booking.slot_start < day_end,
            Booking.status == "booked",
        )
        if station_id:
            query = query.filter(Booking.station_id == station_id)
        bookings = query.order_by(Booking.slot_start).all()
        result.append(ScheduleDay(date=day_start.date().isoformat(),
                                  bookings=[_out(db, b) for b in bookings]))
    return result
