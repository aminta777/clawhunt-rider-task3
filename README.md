# 骑手招聘 Agent 化信息收集平台 · 任务 3/5 MVP — 招聘工作台与业务服务

Runnable MVP slice for ClawHunt problem 1806 (task 3/5 of 5, $600 escrow-funded).
It proves the shared contract end-to-end: synthetic leads in → dedup +
assignment → candidates with a strict status machine → quota-safe bookings
→ outbox events + HMAC webhooks → React workbench. It is **not** the full
2–3 week system; see [Full-delivery plan](#full-delivery-plan-2-3-weeks)
for what remains.

> **Data notice:** everything here is synthetic. Phones are generated
> `138xxxxxxxx` numbers, names are common synthetic names. No real names,
> phone numbers, or personal info exist in this repo, its database, or
> its tests. Real values never leave the (mock) vault: list/detail
> responses carry only masked values (`138****8000`, `王**`) plus tokens.

## Quick start (Docker — one command)

```bash
docker compose up --build        # api :8000, web :8080, postgres :5432, redis :6379
docker compose --profile seed run --rm seed   # first run only: 100 synthetic leads
```

- Workbench: <http://localhost:8080>
- API docs (OpenAPI): <http://localhost:8000/docs>
- Staff token for the demo: `demo-staff-token`
  (`Authorization: Bearer demo-staff-token`)

> **Docker status on the build VM:** `docker compose up` was **not** run
> here — this VM's sandbox blocks container init (same `runc create`
> EPERM as the task 4/5 MVP). `docker compose config` parses OK, the
> images are the same pinned versions verified locally, and the Postgres
> path itself was verified live on PostgreSQL 16 (see Verification
> records). **First run on a normal Docker host is still untested.**

## Quick start (local, no Docker)

```bash
# 1. Seed the demo database (SQLite, deterministic seed 42)
python3 scripts/generate_leads.py            # writes ./data/app.db (85 leads, 30 candidates)

# 2. Backend
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt
DATABASE_URL='sqlite:////home/hatch/workspace/clawhunt-task3-mvp/data/app.db' \
  backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend

# 3. Frontend (new terminal)
cd web && npm install && npm run dev       # or: npm run build && npm run preview
```

## Stack & reused open-source components

| Layer | Component | License |
|---|---|---|
| API | FastAPI 0.169, Uvicorn 0.58 | MIT / BSD |
| ORM / DB driver | SQLAlchemy 2.1, pg8000 1.31 (Postgres), SQLite (dev/tests) | MIT / BSD-3-Clause / public domain |
| Database | PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`) | PostgreSQL |
| Cache | Redis 7.2 (`redis:7.2-alpine`) | BSD-3-Clause |
| Frontend | React 18, Vite 5, Ant Design 5 | MIT |
| Web server | nginx:alpine | BSD-2-Clause |
| File parsing | openpyxl 3.1 (Excel import), python-multipart (CSV upload) | MIT |
| Tests | pytest 9.2, httpx 0.29 | MIT / BSD |

No GPL/AGPL dependencies anywhere. No psycopg (LGPL) — Postgres is reached
via pg8000. Vector search (pgvector) is provisioned for the full delivery;
the MVP does not use vector columns yet.

## API (all under `/api/v1`, JSON)

Staff auth: `Authorization: Bearer <STAFF_TOKEN>` (env `STAFF_TOKEN`,
demo default `demo-staff-token`). Every error returns
`{"code": "<snake_case>", "message": "..."}` — codes: `unauthorized` (401),
`bad_request` (400), `not_found` (404), `conflict` (409, slot full),
`internal` (500).

| Endpoint | Returns |
|---|---|
| `GET /health` (no auth) | `{"status": "ok"}` |
| `POST /api/v1/leads/import` (CSV/XLSX file) | `{total, imported, duplicates, assigned_by_station, assigned_by_staff}` |
| `POST /api/v1/leads/import-json` | same summary for a JSON lead list |
| `GET /api/v1/leads` | lead rows (masked phones/names only) |
| `GET /api/v1/candidates?status=&source_channel=&station_id=&q=` | masked candidate list + total |
| `POST /api/v1/candidates` | creates a candidate (status `new`), emits `candidate.created` |
| `GET /api/v1/candidates/{id}` | detail: masked profile, screening, summary, edit audit trail |
| `PATCH /api/v1/candidates/{id}` | edits AI-filing fields; every change is audited |
| `POST /api/v1/candidates/{id}/status` | state-machine transition; illegal ones are refused (400); `rejected` requires a reason |
| `POST /api/v1/candidates/{id}/confirm-interview` | books the interview (quota-checked) and moves the candidate to `booked` |
| `GET /api/v1/stations` / `POST /api/v1/stations` | station list / create |
| `GET /api/v1/stations/{id}/quotas` / `POST …/quotas` | per-slot quota rows / set a slot quota |
| `GET /api/v1/stations/recommend/list?lat=&lng=&date=` | stations by distance, then remaining quota, with bookable slots |
| `POST /api/v1/bookings` | quota-safe booking (409 when the slot is full) |
| `POST /api/v1/bookings/{id}/cancel` | cancels and frees the seat; candidate returns to `complete` |
| `POST /api/v1/bookings/{id}/reschedule` | cancel + re-book in one call |
| `GET /api/v1/schedule?view=day\|week&date=&station_id=` | interview schedule, day/week views |
| `POST /api/v1/vault/tokenize` / `POST /api/v1/vault/detokenize` | **mock vault**; detokenize requires a `reason` and writes an audit record |
| `GET /api/v1/events` | outbox rows (type, candidate, status, attempts, idempotency key) |
| `POST /api/v1/webhooks` / `GET /api/v1/webhooks` | subscribe / list webhook receivers (HMAC secret per subscription) |
| `POST /api/v1/webhooks/deliver` | one delivery pass over pending outbox rows |
| `GET /api/v1/me/watermark` | `{name, employee_no, date}` for the page watermark |

Status machine (`new → collecting → complete → booked → interviewed →
hired`, plus `rejected` / `handoff` from any non-terminal state,
`handoff → collecting|complete|rejected`): every other pair is refused
with 400. Booking cancellation moves `booked → complete` through the
booking service, not the generic status endpoint.

## Workbench

React + Ant Design, three tabs:

- **我的候选人** — table (masked phone/name, source, intended station,
  status, intent score) with status / channel / station / text filters;
  CSV/Excel lead import with a dedup summary; detail drawer with editable
  AI-filing fields (every edit audited), eligibility pre-screening
  (✓ / !), conversation summary, and the three actions — confirm
  interview / handoff / mark unsuitable (reason required). The full phone
  is shown only after a reason is entered, via the vault mock, in a modal
  that clears on close and never caches the number.
- **面试日程** — day / week views of bookings, with cancel (frees the seat).
- **站点与名额** — station list, per-slot quota rows, create station /
  set slot quota.
- **个人水印** — a tiled overlay (`姓名 · 工号 · 日期`, from
  `GET /api/v1/me/watermark`) across every page.

## Synthetic data

```bash
python3 scripts/generate_leads.py [--count 100] [--db DATABASE_URL] [--seed 42]
python3 scripts/generate_leads.py --csv data/leads.csv   # only write the CSV
```

Deterministic (`random.seed(42)`): re-runs reproduce the same dataset.
Default run: **100 lead rows (85 unique phones + 15 duplicates)** →
**85 leads**, **30 candidates** across all 8 statuses, **12 bookings**,
6 stations in 4 areas, 3 staff. Assignment: preferred station first,
then same-area round-robin, then global round-robin; assignees round-robin
across staff (29/28/28 in the default run).

## Tests — one command, all green

```bash
python -m pytest tests -q        # uses the repo-root .venv (pytest + httpx)
```

83 contract tests on a fresh temp SQLite DB seeded by the generator:
health + 401 on every endpoint + exact `{code, message}` shape; import
100 → 85 with allocation rules; **state machine, all 8×8 = 64 pairs**
(legal pass, illegal refused, reject-without-reason refused); booking
race (20 concurrent, quota 3 → exactly 3 succeed); cancel frees the
seat; every status change emits its event; webhook HMAC signature
verified, 500 → retry → sent, duplicate delivery deduped by idempotency
key; list masking (no full phone anywhere, regex scan); detokenize
without a reason refused, with a reason succeeds; profile edits audited;
recommendation ordered by distance; schedule day/week; watermark endpoint;
OpenAPI coverage (all endpoints + all contract candidate fields, no raw
`phone`/`name` field in the schema).

## Concurrency — booking race

```bash
# against a running API (Postgres):
python3 scripts/booking_race.py --base-url http://127.0.0.1:8000
```

50 concurrent bookings race for the last 5 seats of one (station, slot).
Postgres: the quota row is locked (`SELECT ... FOR UPDATE`) for the whole
check-and-increment. SQLite (dev/tests): a process-wide lock around the
booking transaction. Verified result on live PostgreSQL 16: **5 × 201,
45 × 409, quota row 5/5, exactly 5 bookings — no oversell.**

## What is mocked (per the shared contract)

- **Task 1 extraction + summary** — candidate `summary` and `screening`
  are mock values generated by the seed script; the shape matches the
  contract, the content is not a real model call.
- **Task 5 vault + permissions** — staff auth is a Bearer-token stub
  (`demo-staff-token`); the vault is an in-memory token→value mock
  persisted best-effort to `data/vault-mock.json` (synthetic tokens only,
  git-ignored) so a seeded DB stays detokenizable after a restart. Real
  vault, roles, and audit replace this module in full delivery.
- **Task 5 identity** — the watermark serves demo values (`张伟 ·
  GH-10086`) from env `STAFF_NAME` / `STAFF_NO`.
- **Redis** — service is provisioned in compose but the MVP API does not
  call it yet (caching / rate-limiting come with the full delivery).
- **Agent sessions (task 1)** — `POST /api/v1/agent/sessions` is **not**
  in this MVP slice; it belongs to task 1 and is full-delivery
  integration work.
- **Excel import** — implemented via openpyxl (first sheet, header row);
  covered by code, not by a dedicated test yet.

## Verification records (run on the build VM, 2026-12-27)

| Check | Command | Result |
|---|---|---|
| Generator (SQLite) | `python scripts/generate_leads.py` | 100 rows → **85 imported, 15 duplicates**; 30 candidates, 12 bookings; by station 14/16/17/11/15/12; by staff 29/28/28 |
| Generator (Postgres 16) | same, `--db postgresql+pg8000://…/clawhunt_race` | identical counts (85/15/30/12), same allocation split |
| Contract tests | `python -m pytest tests -q` | **83 passed** in ~19s (warnings only: FastAPI `on_event` + TestClient deprecations, `datetime.utcnow`) |
| Booking race (Postgres 16) | `uvicorn` on a fresh PG16 DB + `python scripts/booking_race.py` | **50 concurrent, quota 5 → 5 × 201, 45 × 409**; DB check: quota row `total 5 / booked 5`, exactly 5 `booked` rows — no oversell |
| Booking race (SQLite, in pytest) | `pytest tests/test_api.py::test_booking_race_no_oversell` | 20 concurrent, quota 3 → 3 × 201, 17 × 409 |
| Webhook (in pytest) | local receiver, fail-first-then-200 | HMAC-SHA256 signature verified byte-for-byte; first pass failed → still `pending` (attempts 1); second pass `sent`; duplicate re-POST deduped by idempotency key |
| Masking / detokenize (live API) | `curl` list + detokenize | list shows `刘**` / `138****8885`, no full phone in any list body; detokenize without reason → 400; with reason → `13891178885` (cross-process, via the mock-vault file) |
| OpenAPI | `curl /openapi.json` | **22 paths**; contract candidate fields present; no raw `phone`/`name` field |
| Frontend build | `npm run build` | exit 0, 23.07s (1 chunk-size warning, antd bundle) |
| Frontend serve | `vite preview` + `curl` | index 200, bundle 200 (via `localhost:4173`; `127.0.0.1` is not bound by vite preview on this VM) |
| `docker compose config` | `docker compose config -q` | exit 0; images pinned (`pgvector/pgvector:pg16`, `redis:7.2-alpine`) |
| `docker compose up` | `docker compose up --build` | **Not executed on this VM.** Sandbox blocks container init (EPERM in `runc create`, same as task 4/5). **First run on a normal Docker host is still untested.** |
| Watermark (criterion 6) | overlay implemented + `/me/watermark` verified + real-browser screenshots (`web/scripts/screenshots.mjs`, Chromium 1.66.1) | **Screenshots in `docs/screenshots/`** — `1806-watermark.png` (1440×900 viewport) + `1806-watermark-detail.png` (clipped region over the table). Overlay renders 24 tiled spans 「张伟 · GH-10086 · 2026-12-27」 (from live `GET /api/v1/me/watermark`), `rgba(0,0,0,0.07)`, 15px semibold, rotated −18°, fixed full-viewport, z-index 2000, pointer-events none. The text is **deliberately faint by design** — readable across the page and clearly legible in the detail crop, subtle at a glance in the full view. See [Screenshots](#screenshots-criterion-6). |

## Screenshots (criterion 6)

Real Chromium 1.66.1 screenshots (1440×900, deviceScaleFactor 2), taken
2026-12-27 with `web/scripts/screenshots.mjs` against the seeded API +
`vite preview` (API on 127.0.0.1:8000 with the seeded SQLite DB, frontend
on 127.0.0.1:4173). The script also asserts the overlay in the DOM before
shooting: 24 tiled spans, all reading 「张伟 · GH-10086 · 2026-12-27」,
from the live `GET /api/v1/me/watermark` response
(`{"name": "张伟", "employee_no": "GH-10086", "date": "2026-12-27"}`).

| File | Proves |
|---|---|
| `docs/screenshots/1806-watermark.png` | Full workbench (candidates tab, 30 masked candidates) with the watermark tiled diagonally across the whole page — visible over the header, the filters and the table |
| `docs/screenshots/1806-watermark-detail.png` | Same render, clipped to the table area at native resolution: the watermark text 「张伟 · GH-10086 · 2026-12-27」 is clearly legible across the rows |

Honest note: the watermark is `rgba(0, 0, 0, 0.07)` — deliberately faint,
as a watermark should be. In the full-page shot it reads as a subtle
diagonal texture; zoom in (or see the detail crop) and every tile is
legible. Nothing was darkened or enhanced for the screenshots.

## Repo layout

```
docker-compose.yml            api + postgres:16/pgvector + redis:7.2 + web (+ seed profile)
.env.example
backend/                      FastAPI app (app/main.py, routers/, services/, models.py, vault.py)
  requirements.txt            pinned, license-checked
  Dockerfile                  python:3.12-slim (repo-root build context)
web/                          Vite + React + Ant Design workbench
  src/App.jsx, src/api.js, src/components/
  scripts/screenshots.mjs    criterion-6 screenshot script (2 shots)
  Dockerfile                  node:20-alpine build -> nginx:alpine
docs/screenshots/              real-browser screenshots, see Screenshots above
scripts/generate_leads.py     synthetic lead generator (100 rows, 15 duplicates)
scripts/booking_race.py       50-way booking race (criterion 3)
tests/                        pytest contract tests (conftest.py, test_api.py)
requirements-dev.txt          pytest + httpx
data/                         generated locally (app.db, vault-mock.json) — not committed
```

## Full-delivery plan (2–3 weeks)

- **Week 1 — Integration + hardening.** Replace the vault mock with the
  task-5 vault (tokenize/detokenize, real permissions, real audit log);
  replace the Bearer stub with task-5 auth/roles; integrate task-1 agent
  sessions (`/api/v1/agent/sessions`) so the summary/screening come from
  real extraction; Redis caching for station recommendation + schedule;
  first `docker compose up` run on a normal Docker host.
- **Week 2 — Workbench depth + evidence.** Excel-import dedicated test;
  batch operations (bulk assign, bulk status); interview reminder hooks;
  export of the candidate list with watermark + export audit; watermark
  screenshot taken in a real browser (done 2026-12-27, see Screenshots);
  load test on the booking endpoint
  (race at 200-way concurrency on Postgres).
- **Week 3 — Acceptance evidence.** Re-run acceptance criteria 0–7 from
  the task (import 100 → dedup count; all-64-pairs state-machine test;
  50-way race on Postgres; event + webhook use-case with a real receiver;
  masking/detokenize/reject-reason use-cases; watermark screenshot;
  one-command green tests + verification records). Docs, handover, bid
  package (repo + README + OpenAPI + verification records).

## Acceptance criteria 0–7 (task 1806)

- **0) 成果优先** — MVP 已交付：可运行仓库 + README + `docker compose up`
  一键启动（compose 本身在本机未跑通，见上；本地启动与测试已验证）。
- **1) 导入 100 条合成线索去重 + 分配** — MVP 已证明：100 行 → 85 条，
  重复 15 条；按站点/区域/轮询分配生效（生成器 + 测试，
  `test_seed_summary` / `test_csv_import_dedup_and_allocation`）。
- **2) 状态机全部状态对** — MVP 已证明：8×8 = 64 对参数化单测，
  合法通过、非法 400 拒绝（`test_state_machine_all_pairs`）。
- **3) 并发 50 抢 5 个名额** — MVP 已证明：真实 PostgreSQL 16 上
  5 × 201 / 45 × 409，不超卖；压测脚本随仓
  （`scripts/booking_race.py`）。
- **4) 事件 + Webhook** — MVP 已证明：每次状态变更写 outbox；
  HMAC-SHA256 签名逐字节验签、失败重试（500 → pending → sent）、
  幂等键去重（`test_webhook_hmac_retry_idempotency`）。
- **5) 掩码 / 保险箱 / 标记不合适** — MVP 已证明：列表默认掩码
  （正则扫描无完整手机号）；查看完整号码须填理由 + 保险箱 mock 调用
  + 审计记录；标记不合适不填理由 400 拒绝。
- **6) 页面水印** — MVP 已实现叠加层（`姓名 · 工号 · 日期`，接口已验），
  **真实浏览器截图已补**（见 [Screenshots](#screenshots-criterion-6)）：
  1440×900 视口下 24 块平铺水印全屏覆盖，文字「张伟 · GH-10086 ·
  2026-12-27」来自实时接口；颜色 `rgba(0,0,0,0.07)`，设计上就是淡的——
  全屏看低调、细看可读，局部裁剪图里清晰可读。
- **7) OpenAPI + 契约测试 + 一条命令全绿** — MVP 已证明：22 个路径的
  OpenAPI，83 个测试一条命令全绿，验证记录见上表。
