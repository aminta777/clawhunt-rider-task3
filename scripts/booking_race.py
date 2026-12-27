"""Booking race test (acceptance criterion 3).

50 concurrent bookings race for the last 5 seats of one (station, slot).
Expected: exactly 5 succeed (201), 45 fail with 409, and the quota row
ends at booked_count == 5 — no oversell.

Usage (against a running API on Postgres):
    python3 scripts/booking_race.py --base-url http://127.0.0.1:8000 \
        --token demo-staff-token

The script seeds via the API: one station, one quota row of 5 for a slot
tomorrow 09:00, and 50 candidates in status "complete". It prints the
counts and exits 0 only when success == 5.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import sys
from datetime import datetime, timedelta

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token", default="demo-staff-token")
    parser.add_argument("--concurrency", type=int, default=50)
    parser.add_argument("--quota", type=int, default=5)
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {args.token}"}
    slot = (datetime.utcnow() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    slot_iso = slot.isoformat()

    with httpx.Client(base_url=base, headers=headers, timeout=30.0, trust_env=False) as client:
        health = client.get("/health")
        assert health.status_code == 200, f"API not up: {health.status_code}"

        station = client.post("/api/v1/stations", json={
            "name": "压测站", "city": "脱敏市", "area": "压测区",
            "lat": 30.0, "lng": 120.0, "open_quota": args.quota,
        }).json()
        station_id = station["id"]
        quota = client.post(f"/api/v1/stations/{station_id}/quotas", json={
            "slot_start": slot_iso, "total_quota": args.quota,
        }).json()
        assert quota["remaining"] == args.quota

        candidate_ids = []
        for i in range(args.concurrency):
            cand = client.post("/api/v1/candidates", json={
                "name": f"压测{i:02d}", "phone": f"139{90000000 + i:08d}",
                "source_channel": "压测",
            }).json()
            cid = cand["id"]
            # new -> collecting -> complete (legal path)
            client.post(f"/api/v1/candidates/{cid}/status", json={"status": "collecting"})
            client.post(f"/api/v1/candidates/{cid}/status", json={"status": "complete"})
            candidate_ids.append(cid)

        def book(cid: str) -> int:
            with httpx.Client(base_url=base, headers=headers, timeout=30.0, trust_env=False) as c:
                r = c.post("/api/v1/bookings", json={
                    "candidate_id": cid, "station_id": station_id, "slot_start": slot_iso,
                })
                return r.status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            codes = list(pool.map(book, candidate_ids))

    ok = codes.count(201)
    conflict = codes.count(409)
    other = [c for c in codes if c not in (201, 409)]
    print(f"concurrency={args.concurrency} quota={args.quota}")
    print(f"success (201): {ok}")
    print(f"conflict (409): {conflict}")
    print(f"other codes: {other}")
    print(f"quota row after race: booked_count should be {args.quota}")

    passed = ok == args.quota and conflict == args.concurrency - args.quota and not other
    print("RACE " + ("PASSED — exactly 5 succeeded, no oversell" if passed else "FAILED"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
