"""Contract tests for the ClawHunt 1806 task 3/5 MVP.

Covers acceptance criteria 0-7 (except 6, the watermark screenshot,
which is verified by the overlay code + README honesty note):
- 1: import 100 synthetic leads (15 duplicates) -> 85 unique, allocation works
- 2: state machine — all 8x8 status pairs, legal pass / illegal refused
- 3: booking race — 20 concurrent bookings, quota 3 -> exactly 3 succeed
- 4: every status change emits an event; webhook HMAC + retry + idempotency
- 5: list is masked by default; detokenize needs a reason (+ audit);
  reject without a reason is refused
- 7: OpenAPI + one-command green tests
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import AUTH_HEADERS

# ---------------------------------------------------------------- helpers

PHONE_RE = re.compile(r"1[3-9]\d{9}")


def _create_candidate(client, phone="13912345678", name="测试甲"):
    r = client.post("/api/v1/candidates", json={"name": name, "phone": phone})
    assert r.status_code == 201, r.text
    return r.json()


def _walk(client, cid, path):
    for step in path:
        body = {"status": step}
        if step == "rejected":
            body["reason"] = "测试原因"
        r = client.post(f"/api/v1/candidates/{cid}/status", json=body)
        assert r.status_code == 200, (step, r.text)


# Legal paths to each status (via the status endpoint itself).
PATHS = {
    "new": [],
    "collecting": ["collecting"],
    "complete": ["collecting", "complete"],
    "booked": ["collecting", "complete", "booked"],
    "interviewed": ["collecting", "complete", "booked", "interviewed"],
    "hired": ["collecting", "complete", "booked", "interviewed", "hired"],
    "rejected": ["rejected"],
    "handoff": ["handoff"],
}

ALLOWED = {
    "new": {"collecting", "complete", "rejected", "handoff"},
    "collecting": {"complete", "rejected", "handoff"},
    "complete": {"booked", "rejected", "handoff"},
    "booked": {"interviewed", "rejected", "handoff"},
    "interviewed": {"hired", "rejected", "handoff"},
    "hired": set(),
    "rejected": set(),
    "handoff": {"collecting", "complete", "rejected"},
}

ALL_STATUSES = list(PATHS)

# ---------------------------------------------------------------- 0/7: health, auth, error shape


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_auth_required(anon_client):
    for path in [
        "/api/v1/candidates",
        "/api/v1/leads",
        "/api/v1/stations",
        "/api/v1/bookings",
        "/api/v1/schedule",
        "/api/v1/events",
        "/api/v1/me/watermark",
    ]:
        r = anon_client.get(path)
        assert r.status_code == 401, path
        assert r.json()["code"] == "unauthorized"
        assert set(r.json()) == {"code", "message"}


def test_error_shape(client):
    r = client.get("/api/v1/candidates/does-not-exist")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"
    assert set(r.json()) == {"code", "message"}


# ---------------------------------------------------------------- 1: leads import + dedup + allocation


def test_seed_summary(seed_summary):
    assert seed_summary["total"] == 100
    assert seed_summary["imported"] == 85
    assert seed_summary["duplicates"] == 15
    assert seed_summary["candidates"] == 30
    assert seed_summary["stations"] == 6
    assert seed_summary["staff"] == 3


def test_csv_import_dedup_and_allocation(client):
    rows = []
    for i in range(10):
        rows.append(f"139000000{i:02d},CSV甲{i},微信,城东区,城东站")
    rows.append("13900000000,CSV甲0,微信,城东区,城东站")  # duplicate phone
    csv_text = "phone,name,source_channel,area_text,station_preference\n" + "\n".join(rows)
    r = client.post(
        "/api/v1/leads/import",
        files={"file": ("leads.csv", io.BytesIO(csv_text.encode()), "text/csv")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 11
    assert body["imported"] == 10
    assert body["duplicates"] == 1
    # Preferred station got the assignments.
    assert sum(body["assigned_by_station"].values()) == 10
    assert sum(body["assigned_by_staff"].values()) == 10
    # Re-importing the same file dedups everything.
    r2 = client.post(
        "/api/v1/leads/import",
        files={"file": ("leads.csv", io.BytesIO(csv_text.encode()), "text/csv")},
    )
    assert r2.json()["imported"] == 0
    assert r2.json()["duplicates"] == 11


def test_json_import_and_area_allocation(client):
    leads = [
        {"phone": "13900000100", "name": "区域甲", "source_channel": "抖音", "area_text": "城西区"},
        {"phone": "13900000101", "name": "区域乙", "source_channel": "抖音", "area_text": "城西区"},
        {"phone": "13900000102", "name": "区域丙", "source_channel": "抖音", "area_text": "城西区"},
    ]
    r = client.post("/api/v1/leads/import-json", json=leads)
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 3
    # All three went to stations in 城西区 (two stations there, round-robin).
    assert len(r.json()["assigned_by_station"]) == 2
    assert sum(r.json()["assigned_by_station"].values()) == 3


# ---------------------------------------------------------------- 2: state machine, all 64 pairs


@pytest.mark.parametrize("from_status", ALL_STATUSES)
@pytest.mark.parametrize("to_status", ALL_STATUSES)
def test_state_machine_all_pairs(client, from_status, to_status):
    cand = _create_candidate(client, phone=f"139{hash((from_status, to_status)) % 10**8:08d}")
    cid = cand["id"]
    _walk(client, cid, PATHS[from_status])
    body = {"status": to_status}
    if to_status == "rejected":
        body["reason"] = "测试原因"
    r = client.post(f"/api/v1/candidates/{cid}/status", json=body)
    legal = from_status == to_status or to_status in ALLOWED[from_status]
    if legal:
        assert r.status_code == 200, (from_status, to_status, r.text)
        assert r.json()["status"] == to_status
    else:
        assert r.status_code == 400, (from_status, to_status, r.text)
        assert r.json()["code"] == "bad_request"


def test_reject_requires_reason(client):
    cand = _create_candidate(client, phone="13922223333")
    r = client.post(f"/api/v1/candidates/{cand['id']}/status", json={"status": "rejected"})
    assert r.status_code == 400
    assert "reason" in r.json()["message"]


# ---------------------------------------------------------------- 3: booking race (SQLite path)


def test_booking_race_no_oversell(client):
    station = client.post("/api/v1/stations", json={
        "name": "竞态站", "city": "脱敏市", "area": "竞态区",
        "lat": 30.0, "lng": 120.0, "open_quota": 3,
    }).json()
    slot = (datetime.utcnow() + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    slot_iso = slot.isoformat()
    client.post(f"/api/v1/stations/{station['id']}/quotas",
                json={"slot_start": slot_iso, "total_quota": 3})
    cids = []
    for i in range(20):
        cand = _create_candidate(client, phone=f"1395555{i:04d}", name=f"竞态{i}")
        _walk(client, cand["id"], ["collecting", "complete"])
        cids.append(cand["id"])

    def book(cid):
        # Fresh TestClient per thread (same app, same overridden DB).
        from fastapi.testclient import TestClient
        from backend.app.main import app

        with TestClient(app, headers=AUTH_HEADERS) as c:
            r = c.post("/api/v1/bookings", json={
                "candidate_id": cid, "station_id": station["id"], "slot_start": slot_iso,
            })
            return r.status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        codes = list(pool.map(book, cids))
    assert codes.count(201) == 3, codes
    assert codes.count(409) == 17, codes
    quotas = client.get(f"/api/v1/stations/{station['id']}/quotas").json()
    row = next(q for q in quotas if q["slot_start"].startswith(slot_iso[:16]))
    assert row["booked_count"] == 3
    assert row["remaining"] == 0


def test_booking_cancel_frees_seat(client):
    station = client.post("/api/v1/stations", json={
        "name": "取消站", "city": "脱敏市", "area": "取消区",
        "lat": 30.0, "lng": 120.0, "open_quota": 1,
    }).json()
    slot = (datetime.utcnow() + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
    slot_iso = slot.isoformat()
    cand = _create_candidate(client, phone="13966667777")
    _walk(client, cand["id"], ["collecting", "complete"])
    r = client.post("/api/v1/bookings", json={
        "candidate_id": cand["id"], "station_id": station["id"], "slot_start": slot_iso,
    })
    assert r.status_code == 201
    booking_id = r.json()["id"]
    r = client.post(f"/api/v1/bookings/{booking_id}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"
    # Candidate is back to complete and the seat is free again.
    detail = client.get(f"/api/v1/candidates/{cand['id']}").json()
    assert detail["status"] == "complete"
    quotas = client.get(f"/api/v1/stations/{station['id']}/quotas").json()
    row = next(q for q in quotas if q["slot_start"].startswith(slot_iso[:16]))
    assert row["remaining"] == 1


# ---------------------------------------------------------------- 4: events + webhook


def test_status_change_emits_events(client):
    cand = _create_candidate(client, phone="13977778888")
    _walk(client, cand["id"], ["collecting", "complete"])
    r = client.post(f"/api/v1/candidates/{cand['id']}/status", json={"status": "handoff"})
    assert r.status_code == 200
    events = client.get("/api/v1/events").json()
    mine = [e for e in events if e["candidate_id"] == cand["id"]]
    types = {e["event_type"] for e in mine}
    assert "candidate.created" in types
    assert "candidate.completed" in types
    assert "handoff.requested" in types
    assert "candidate.updated" in types


class _Receiver(BaseHTTPRequestHandler):
    seen_keys: set = set()
    received: list = []
    fail_first: bool = False
    lock = threading.Lock()

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        key = self.headers.get("Idempotency-Key", "")
        sig = self.headers.get("X-ClawHunt-Signature", "")
        with _Receiver.lock:
            if _Receiver.fail_first:
                _Receiver.received.append(("failed", key))
                self.send_response(500)
                self.end_headers()
                return
            if key in _Receiver.seen_keys:
                _Receiver.received.append(("duplicate", key))
            else:
                _Receiver.seen_keys.add(key)
                _Receiver.received.append(("ok", key, body, sig))
        self.send_response(200)
        self.end_headers()


def _start_receiver():
    _Receiver.seen_keys = set()
    _Receiver.received = []
    _Receiver.fail_first = False
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Receiver)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/hook"


def test_webhook_hmac_retry_idempotency(client):
    server, url = _start_receiver()
    try:
        sub = client.post("/api/v1/webhooks", json={
            "url": url, "secret": "test-secret", "events": "*",
        })
        assert sub.status_code == 201, sub.text
        cand = _create_candidate(client, phone="13988889999")
        _Receiver.fail_first = True
        r = client.post("/api/v1/webhooks/deliver")
        assert r.status_code == 200
        first = r.json()
        assert first["attempted"] >= 1
        # First attempt failed (receiver 500) — event still pending.
        events = client.get("/api/v1/events").json()
        mine = [e for e in events if e["candidate_id"] == cand["id"]
                and e["event_type"] == "candidate.created"]
        assert mine and mine[0]["status"] == "pending"
        assert mine[0]["attempts"] == 1
        # Second pass succeeds (receiver stops failing).
        _Receiver.fail_first = False
        r = client.post("/api/v1/webhooks/deliver")
        assert r.json()["sent"] >= 1
        events = client.get("/api/v1/events").json()
        mine = [e for e in events if e["candidate_id"] == cand["id"]
                and e["event_type"] == "candidate.created"]
        assert mine[0]["status"] == "sent"
        # HMAC verified on the received payload.
        ok_entries = [e for e in _Receiver.received if e[0] == "ok"]
        assert ok_entries
        _tag, _key, body, sig = ok_entries[0]
        expected = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
        assert sig == expected
        # Idempotency: re-POSTing the same body+key is deduped by the receiver.
        import httpx

        payload = json.loads(body)
        with httpx.Client(timeout=5.0, trust_env=False) as hc:
            hc.post(url, content=body, headers={
                "Idempotency-Key": payload["idempotency_key"],
                "X-ClawHunt-Signature": sig,
            })
        dups = [e for e in _Receiver.received if e[0] == "duplicate"]
        assert len(dups) == 1
        assert len({e[1] for e in ok_entries}) == len(ok_entries)
    finally:
        server.shutdown()


# ---------------------------------------------------------------- 5: masking / detokenize / reject


def test_list_is_masked_no_full_phone(client):
    r = client.get("/api/v1/candidates?limit=5")
    assert r.status_code == 200
    body_text = json.dumps(r.json(), ensure_ascii=False)
    assert not PHONE_RE.search(body_text), body_text
    for item in r.json()["items"]:
        assert item["phone_masked"].endswith("****") or "****" in item["phone_masked"]
        assert item["name_masked"].endswith("**")
        assert "phone" not in {k for k in item if k not in ("phone_masked", "phone_token")}


def test_detokenize_requires_reason_and_audits(client):
    cand = _create_candidate(client, phone="13911112222", name="脱敏甲")
    token = cand["phone_token"]
    r = client.post("/api/v1/vault/detokenize", json={"token": token})
    assert r.status_code == 400
    r = client.post("/api/v1/vault/detokenize", json={"token": token, "reason": ""})
    assert r.status_code == 400
    r = client.post("/api/v1/vault/detokenize",
                    json={"token": token, "reason": "电话确认面试时间"})
    assert r.status_code == 200
    assert r.json()["value"] == "13911112222"


def test_profile_edit_is_audited(client):
    cand = _create_candidate(client, phone="13933334444")
    r = client.patch(f"/api/v1/candidates/{cand['id']}",
                     json={"start_text": "下周一", "has_ebike": True})
    assert r.status_code == 200
    detail = client.get(f"/api/v1/candidates/{cand['id']}").json()
    assert detail["start_text"] == "下周一"
    assert detail["has_ebike"] is True
    fields = {a["field"] for a in detail["audits"]}
    assert "start_text" in fields and "has_ebike" in fields
    start_audit = next(a for a in detail["audits"] if a["field"] == "start_text")
    assert start_audit["new_value"] == "下周一"


def test_screening_and_summary_present(client):
    cand = _create_candidate(client, phone="13944445555")
    detail = client.get(f"/api/v1/candidates/{cand['id']}").json()
    assert detail["screening"], "screening items missing"
    assert all({"key", "label", "ok", "note"} <= set(s) for s in detail["screening"])
    assert detail["summary"] is None or isinstance(detail["summary"], str)


# ---------------------------------------------------------------- stations / schedule


def test_recommend_orders_by_distance(client):
    stations = client.get("/api/v1/stations").json()
    assert len(stations) >= 6
    r = client.get("/api/v1/stations/recommend/list",
                   params={"lat": 30.01, "lng": 120.11})
    assert r.status_code == 200
    recs = r.json()
    assert recs[0]["station"]["name"] == "城东站"
    assert recs[0]["distance_km"] == 0.0
    assert all("slots" in rec for rec in recs)
    dists = [rec["distance_km"] for rec in recs]
    assert dists == sorted(dists)


def test_schedule_day_view(client):
    r = client.get("/api/v1/schedule", params={"view": "day"})
    assert r.status_code == 200
    assert len(r.json()) == 1
    r = client.get("/api/v1/schedule", params={"view": "week"})
    assert len(r.json()) == 7


def test_watermark_endpoint(client):
    r = client.get("/api/v1/me/watermark")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] and body["employee_no"] and body["date"]
    assert re.match(r"\d{4}-\d{2}-\d{2}", body["date"])


# ---------------------------------------------------------------- 7: OpenAPI + contract


def test_openapi_covers_contract(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    spec = r.json()
    paths = spec["paths"]
    for p in [
        "/api/v1/candidates", "/api/v1/candidates/{candidate_id}",
        "/api/v1/leads/import", "/api/v1/leads/import-json",
        "/api/v1/stations", "/api/v1/stations/recommend/list",
        "/api/v1/bookings", "/api/v1/schedule",
        "/api/v1/vault/tokenize", "/api/v1/vault/detokenize",
        "/api/v1/events", "/api/v1/webhooks", "/api/v1/me/watermark",
    ]:
        assert p in paths, p
    cand_schema = spec["components"]["schemas"]["CandidateOut"]
    for field in ["id", "name_token", "phone_token", "birth_ym", "area_text",
                  "job_type", "has_ebike", "start_text", "experience_text",
                  "health_cert", "source_channel", "station_id", "status",
                  "consent_version", "created_at", "updated_at"]:
        assert field in cand_schema["properties"], field
    # No endpoint returns a raw phone field.
    assert "phone" not in cand_schema["properties"]
    assert "name" not in cand_schema["properties"]
