"""Lead import (CSV/JSON) + dedup + assignment rules.

Dedup: phone token is unique — the same phone token can only create one
lead; later rows with the same token are counted as duplicates.

Assignment (in order):
1. Preferred station: if the lead names a station (id or name) and it
   exists, assign there.
2. Area: stations in the same area as the lead, round-robin among them.
3. Fallback: round-robin across all stations.
Assignee: round-robin across the demo staff pool.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .. import vault
from ..masking import mask_name, mask_phone, name_token, phone_token
from ..models import Lead, Staff, Station


def _round_robin(items: list, counter: int) -> tuple[object | None, int]:
    if not items:
        return None, counter
    item = items[counter % len(items)]
    return item, counter + 1


def assign_lead(
    db: Session,
    lead: Lead,
    station_counter: int,
    staff_counter: int,
    area_station_counters: dict[str, int],
) -> tuple[int, int, dict[str, int]]:
    stations = db.query(Station).order_by(Station.created_at).all()
    chosen: Station | None = None
    if lead.station_preference:
        for s in stations:
            if s.id == lead.station_preference or s.name == lead.station_preference:
                chosen = s
                break
    if chosen is None and lead.area_text:
        area_stations = [s for s in stations if s.area == lead.area_text]
        if area_stations:
            idx = area_station_counters.get(lead.area_text, 0)
            chosen = area_stations[idx % len(area_stations)]
            area_station_counters[lead.area_text] = idx + 1
    if chosen is None:
        chosen, station_counter = _round_robin(stations, station_counter)
    if chosen is not None:
        lead.station_id = chosen.id

    staff = db.query(Staff).order_by(Staff.employee_no).all()
    assignee, staff_counter = _round_robin(staff, staff_counter)
    if assignee is not None:
        lead.assignee_id = assignee.id
    lead.status = "assigned" if (chosen is not None or assignee is not None) else "new"
    return station_counter, staff_counter, area_station_counters


def import_leads(db: Session, rows: list[dict]) -> dict:
    """rows: dicts with phone/name/source_channel/area_text/
    station_preference. Returns the import summary."""
    total = len(rows)
    imported = duplicates = 0
    by_station: dict[str, int] = {}
    by_staff: dict[str, int] = {}
    station_counter = staff_counter = 0
    area_counters: dict[str, int] = {}

    for row in rows:
        phone = str(row.get("phone") or "").strip()
        if not phone:
            continue
        token = phone_token(phone)
        existing = db.query(Lead).filter(Lead.phone_token == token).first()
        if existing is not None:
            duplicates += 1
            continue
        name = (row.get("name") or "").strip() or None
        lead = Lead(
            phone_token=vault.tokenize_phone(phone),
            name_token=vault.tokenize_name(name) if name else None,
            phone_masked=mask_phone(phone),
            name_masked=mask_name(name) if name else None,
            source_channel=str(row.get("source_channel") or "线下").strip(),
            area_text=(row.get("area_text") or "").strip() or None,
            station_preference=(row.get("station_preference") or "").strip() or None,
        )
        db.add(lead)
        db.flush()
        station_counter, staff_counter, area_counters = assign_lead(
            db, lead, station_counter, staff_counter, area_counters
        )
        imported += 1
        if lead.station_id:
            by_station[lead.station_id] = by_station.get(lead.station_id, 0) + 1
        if lead.assignee_id:
            by_staff[lead.assignee_id] = by_staff.get(lead.assignee_id, 0) + 1
    db.commit()
    return {
        "total": total,
        "imported": imported,
        "duplicates": duplicates,
        "assigned_by_station": by_station,
        "assigned_by_staff": by_staff,
    }
