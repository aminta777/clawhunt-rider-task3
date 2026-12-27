"""Synthetic data generator for the ClawHunt 1806 task 3/5 MVP.

Deterministic (seed 42): 6 stations in 3 areas, 3 demo staff, 100 lead
rows of which 15 are duplicates of earlier phones — so importing the CSV
yields exactly 85 leads. A subset of leads becomes candidates spread
across the status machine, with a few bookings.

Usage:
    python3 scripts/generate_leads.py [--db DATABASE_URL] [--seed 42]
    python3 scripts/generate_leads.py --csv data/leads.csv   # only write the CSV

All data is synthetic. Phones are 138xxxxxxxx numbers generated from an
index (never real numbers); names are common synthetic names.
"""
from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import vault  # noqa: E402
from app.models import Base, Booking, Candidate, Lead, Staff, Station  # noqa: E402
from app.services import events as event_svc  # noqa: E402
from app.services.leads import import_leads  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent

STATIONS = [
    # name, city, area, lat, lng, open_quota
    ("城东站", "脱敏市", "城东区", 30.01, 120.11, 5),
    ("城东二站", "脱敏市", "城东区", 30.03, 120.13, 5),
    ("城西站", "脱敏市", "城西区", 29.98, 120.02, 5),
    ("城西二站", "脱敏市", "城西区", 29.96, 120.05, 5),
    ("城南站", "脱敏市", "城南区", 29.93, 120.09, 5),
    ("城北站", "脱敏市", "城北区", 30.06, 120.08, 5),
]

STAFF = [
    ("张伟", "GH-10086"),
    ("李娜", "GH-10087"),
    ("王强", "GH-10088"),
]

SURNAMES = ["王", "李", "张", "刘", "陈", "杨", "黄", "周", "吴", "徐"]
GIVEN = ["伟", "娜", "强", "敏", "磊", "军", "涛", "杰", "燕", "静"]
CHANNELS = ["微信", "抖音", "百度", "线下", "转介绍"]
AREAS = ["城东区", "城西区", "城南区", "城北区"]
JOB_TYPES = ["fulltime", "parttime", "undecided"]
HEALTH = ["none", "holding", "processing", "unknown"]


def lead_rows(count: int = 100, duplicates: int = 15, seed: int = 42) -> list[dict]:
    """100 rows: ``count - duplicates`` unique phones + ``duplicates``
    repeats of earlier phones."""
    rng = random.Random(seed)
    unique = count - duplicates
    rows = []
    for i in range(unique):
        phone = f"138{rng.randint(10000000, 99999999):08d}"
        rows.append({
            "phone": phone,
            "name": rng.choice(SURNAMES) + rng.choice(GIVEN),
            "source_channel": rng.choice(CHANNELS),
            "area_text": rng.choice(AREAS),
            "station_preference": rng.choice([s[0] for s in STATIONS] + [None, None]),
        })
    for _ in range(duplicates):
        src = rng.choice(rows)
        rows.append(dict(src))  # exact duplicate phone (+ same name)
    rng.shuffle(rows)
    return rows


def seed_stations_staff(session) -> None:
    if session.query(Station).count() == 0:
        for name, city, area, lat, lng, quota in STATIONS:
            session.add(Station(name=name, city=city, area=area, lat=lat, lng=lng, open_quota=quota))
    if session.query(Staff).count() == 0:
        for name, no in STAFF:
            session.add(Staff(name=name, employee_no=no))
    session.commit()


def seed_candidates(session, leads, seed: int = 42) -> dict:
    """Convert a slice of leads into candidates across statuses."""
    rng = random.Random(seed + 1)
    statuses = ["new", "collecting", "complete", "booked", "interviewed",
                "hired", "rejected", "handoff"]
    stations = session.query(Station).all()
    now = datetime.utcnow()
    created = 0
    bookings = 0
    for i, lead in enumerate(leads[:30]):
        phone = vault.detokenize(lead.phone_token)
        name = vault.detokenize(lead.name_token) or "佚名"
        status = statuses[i % len(statuses)]
        cand = Candidate(
            name_token=lead.name_token,
            phone_token=lead.phone_token,
            name_masked=lead.name_masked,
            phone_masked=lead.phone_masked,
            birth_ym=f"{rng.randint(1990, 2005)}-{rng.randint(1, 12):02d}",
            area_text=lead.area_text,
            job_type=rng.choice(JOB_TYPES),
            has_ebike=rng.choice([True, False, None]),
            start_text=rng.choice(["随时", "下周", "下个月", None]),
            experience_text=rng.choice(["送过外卖", "跑过快递", None]),
            health_cert=rng.choice(HEALTH),
            source_channel=lead.source_channel,
            station_id=lead.station_id,
            status="new",
            intent_score=rng.randint(40, 98),
            summary="（任务 1 mock 摘要）求职者通过 AI 对话完成报名：有电动车，可立即到岗，意向站点为分配站点；政策问题已按知识库回答。",
            consent_version="v1",
            consent_at=now,
            retention_until=now + timedelta(days=180),
        )
        session.add(cand)
        session.flush()
        lead.status = "converted"
        event_svc.emit_event(session, "candidate.created", candidate_id=cand.id,
                             payload={"source_channel": cand.source_channel})
        # Walk the status machine legally to the target status.
        path = {"new": [], "collecting": ["collecting"],
                "complete": ["collecting", "complete"],
                "booked": ["collecting", "complete", "booked"],
                "interviewed": ["collecting", "complete", "booked", "interviewed"],
                "hired": ["collecting", "complete", "booked", "interviewed", "hired"],
                "rejected": ["rejected"],
                "handoff": ["handoff"]}[status]
        for step in path:
            cand.status = step
            event_type = {"complete": "candidate.completed",
                          "handoff": "handoff.requested"}.get(step, "candidate.updated")
            event_svc.emit_event(session, event_type, candidate_id=cand.id,
                                 payload={"to": step})
        if status in ("booked", "interviewed", "hired"):
            station = next((s for s in stations if s.id == cand.station_id), stations[0])
            slot = (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
            from app.services.bookings import get_or_create_quota
            quota = get_or_create_quota(session, station, slot)
            quota.booked_count += 1
            session.add(Booking(candidate_id=cand.id, station_id=station.id,
                                slot_start=slot,
                                status="booked" if status == "booked" else "done"))
            event_svc.emit_event(session, "booking.created", candidate_id=cand.id,
                                 payload={"station_id": station.id})
            bookings += 1
        created += 1
    session.commit()
    return {"candidates": created, "bookings": bookings}


def seed(session, count: int = 100, seed: int = 42) -> dict:
    seed_stations_staff(session)
    rows = lead_rows(count=count, seed=seed)
    result = import_leads(session, rows)
    leads = session.query(Lead).all()
    cand = seed_candidates(session, leads, seed=seed)
    return {**result, **cand, "stations": len(STATIONS), "staff": len(STAFF)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=os.environ.get("DATABASE_URL") or f"sqlite:///{REPO_ROOT / 'data' / 'app.db'}")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--csv", default=None, help="only write the lead CSV to this path")
    args = parser.parse_args()

    rows = lead_rows(count=args.count, seed=args.seed)
    if args.csv:
        path = Path(args.csv)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["phone", "name", "source_channel", "area_text", "station_preference"])
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {len(rows)} rows to {path} "
              f"({args.count - 15} unique phones + 15 duplicates)")
        return

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    connect_args = {"check_same_thread": False} if args.db.startswith("sqlite") else {}
    engine = create_engine(args.db, connect_args=connect_args)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        summary = seed(session, count=args.count, seed=args.seed)
    print(f"seeded: {summary}")


if __name__ == "__main__":
    main()
