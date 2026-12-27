"""Station endpoints: CRUD-lite, per-slot quotas, recommendation.

Recommendation sorts by distance first, then remaining quota, and returns
the bookable slots for the requested date (default today).
"""
from __future__ import annotations

import math
from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import require_staff
from ..database import get_db
from ..models import Booking, Station, StationQuota
from ..schemas import QuotaCreate, QuotaOut, RecommendStationOut, SlotOut, StationCreate, StationOut
from ..services.bookings import get_or_create_quota

router = APIRouter(prefix="/api/v1/stations", dependencies=[Depends(require_staff)])

# Bookable interview slots within a day (local time).
SLOT_HOURS = [9, 10, 11, 14, 15, 16]


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _station_out(s: Station) -> StationOut:
    return StationOut(id=s.id, name=s.name, city=s.city, area=s.area,
                      lat=s.lat, lng=s.lng, open_quota=s.open_quota)


def _slots_for_day(db: Session, station: Station, day: datetime) -> list[SlotOut]:
    out = []
    for h in SLOT_HOURS:
        slot = datetime.combine(day.date(), time(h, 0))
        quota = (
            db.query(StationQuota)
            .filter(StationQuota.station_id == station.id, StationQuota.slot_start == slot)
            .first()
        )
        total = quota.total_quota if quota else station.open_quota
        booked = quota.booked_count if quota else 0
        out.append(SlotOut(slot_start=slot, total_quota=total, booked_count=booked, remaining=total - booked))
    return out


@router.get("", response_model=list[StationOut])
def list_stations(db: Session = Depends(get_db)):
    return [_station_out(s) for s in db.query(Station).order_by(Station.name).all()]


@router.post("", response_model=StationOut, status_code=201)
def create_station(body: StationCreate, db: Session = Depends(get_db)):
    station = Station(**body.model_dump())
    db.add(station)
    db.commit()
    db.refresh(station)
    return _station_out(station)


@router.get("/{station_id}", response_model=StationOut)
def get_station(station_id: str, db: Session = Depends(get_db)):
    station = db.query(Station).filter(Station.id == station_id).first()
    if station is None:
        raise HTTPException(status_code=404, detail="station not found")
    return _station_out(station)


@router.patch("/{station_id}", response_model=StationOut)
def update_station(station_id: str, body: StationCreate, db: Session = Depends(get_db)):
    station = db.query(Station).filter(Station.id == station_id).first()
    if station is None:
        raise HTTPException(status_code=404, detail="station not found")
    for field, value in body.model_dump().items():
        setattr(station, field, value)
    db.commit()
    db.refresh(station)
    return _station_out(station)


@router.get("/{station_id}/quotas", response_model=list[QuotaOut])
def list_quotas(station_id: str, db: Session = Depends(get_db)):
    quotas = (
        db.query(StationQuota)
        .filter(StationQuota.station_id == station_id)
        .order_by(StationQuota.slot_start)
        .all()
    )
    return [
        QuotaOut(id=q.id, station_id=q.station_id, slot_start=q.slot_start,
                 total_quota=q.total_quota, booked_count=q.booked_count,
                 remaining=q.total_quota - q.booked_count)
        for q in quotas
    ]


@router.post("/{station_id}/quotas", response_model=QuotaOut, status_code=201)
def set_quota(station_id: str, body: QuotaCreate, db: Session = Depends(get_db)):
    station = db.query(Station).filter(Station.id == station_id).first()
    if station is None:
        raise HTTPException(status_code=404, detail="station not found")
    quota = (
        db.query(StationQuota)
        .filter(StationQuota.station_id == station_id, StationQuota.slot_start == body.slot_start)
        .first()
    )
    if quota is None:
        quota = StationQuota(station_id=station_id, slot_start=body.slot_start,
                            total_quota=body.total_quota, booked_count=0)
        db.add(quota)
    else:
        quota.total_quota = body.total_quota
    db.commit()
    db.refresh(quota)
    return QuotaOut(id=quota.id, station_id=quota.station_id, slot_start=quota.slot_start,
                    total_quota=quota.total_quota, booked_count=quota.booked_count,
                    remaining=quota.total_quota - quota.booked_count)


@router.get("/recommend/list", response_model=list[RecommendStationOut])
def recommend_stations(
    lat: float = Query(...),
    lng: float = Query(...),
    date: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
):
    day = date or datetime.utcnow()
    ranked = []
    for station in db.query(Station).all():
        slots = [s for s in _slots_for_day(db, station, day) if s.remaining > 0]
        remaining_total = sum(s.remaining for s in slots)
        ranked.append((
            _haversine_km(lat, lng, station.lat, station.lng),
            -remaining_total,
            station,
            slots,
        ))
    ranked.sort(key=lambda t: (t[0], t[1]))
    return [
        RecommendStationOut(station=_station_out(s), distance_km=round(d, 2), slots=slots)
        for d, _neg, s, slots in ranked
    ]
