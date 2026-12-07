# Certificate Admin Console

A multi-tenant training certificate administration console built with React, TypeScript and Vite. FastAPI serves the compiled console and the API. SQLAlchemy Core manages a persistent SQLite database.

## Quick start

From the repository root, with Python 3.11+ and Node.js 22.12+ available:

```sh
python scripts/start.py
```

This creates the local Python environment, installs the declared dependencies, builds the interface, seeds East and West, and starts the app at http://127.0.0.1:8000. Add `--port 8194` to select a different port. API documentation is at `/docs`.

Choose an administrator in the console or send the corresponding demo header with each API request.

| Tenant | Header | Time zone | Safety 101 ID |
| --- | --- | --- | --- |
| East | `X-Admin: alice@east.test` | Australia/Sydney | 11 |
| West | `X-Admin: bob@west.test` | Australia/Perth | 21 |

Each tenant has an eligible Alex Lee, an incomplete Jamie Park, and an already certified Morgan Reed. The demo certificates use the required UTC fixture instant.

## Verify A1–A7

Run after startup has installed dependencies. Tests create temporary databases.

```powershell
.venv\Scripts\python.exe -m scripts.verify
```

On macOS or Linux, use `.venv/bin/python -m scripts.verify`.

| Check | Reproduction |
| --- | --- |
| A1 | Get the East certificate ID as Alice. As Bob, query the list, export, request the East detail, and POST bulk issuance with course 11. Confirm West-only results, 404 for the foreign operations, and unchanged certificate and audit counts. The test also reverses the roles. |
| A2 | Send four concurrent Alice bulk issuance requests with course 11 and the same key, then retry sequentially. Compare the complete responses and check that only one new certificate and issuance audit exist. |
| A3 | Reuse Alice's key with course 12. Expect HTTP 409. Retry the original course 11 request and compare it with the original response. |
| A4 | Issue course 11 on fresh demo data. Alex receives a certificate, Jamie is skipped for incomplete enrollment, and Morgan is skipped as already certified. |
| A5 | Compare list and detail timestamps for both demo certificates with UTC `2026-01-10T13:30:00Z`. East shows `2026-01-11 00:30` and West shows `2026-01-10 21:30`. Confirm date sorting and the tenant-local dates in CSV. |
| A6 | Generate the scale fixture and export twice with `q=LOAD-&sort=learner&direction=desc`. During the first export, request the list. The test holds the first stream open until that list request completes, compares both CSVs byte for byte, verifies all 100,000 rows and the precise order, and enforces the 60-second limit. |
| A7 | Revoke an active certificate twice with the same tenant. Confirm the same revoked state and exactly one revocation audit event. |

Bulk issue is `POST /api/courses/bulk-issue`, with the administrator header, an `Idempotency-Key` header and JSON such as `{"course_id":11}`. Detail and revocation use `GET /api/certificates/{id}` and `POST /api/certificates/{id}/revoke`. Audit events are at `GET /api/audit`. List and export share `q`, `sort`, and `direction`.

## Generate the 100,000-row fixture

```powershell
.venv\Scripts\python.exe -m scripts.generate_100k scale.sqlite3
$env:CERT_DB = 'scale.sqlite3'
python scripts/start.py --port 8194
```

On macOS or Linux, use `.venv/bin/python -m scripts.generate_100k scale.sqlite3` followed by `CERT_DB=scale.sqlite3 python scripts/start.py --port 8194`. The generator requires a new file and leaves the default database untouched. To seed an existing application database explicitly, run `python -m scripts.seed_demo` with the installed environment.

## Data and concurrency

- Composite foreign keys bind courses, learners, enrollments and certificates to the tenant. The server resolves the tenant from the seeded administrator.
- A database-backed key scoped to the tenant and administrator stores the normalized request hash and original operation response. `BEGIN IMMEDIATE` serializes SQLite writers before mutations read their preconditions. Unique constraints enforce one certificate per enrollment and one audit row per action and certificate.
- UTC timestamps are stored as ISO 8601 text. The tenant-local date, derived through `zoneinfo`, is indexed and used for date ordering. List and export use the same allowed sort fields and certificate ID as the stable second key. CSV uses 1,000-row batches on a separate connection under WAL.
- SQLite serializes writes. Audit history in the UI shows the latest 100 events for the selected tenant. Name and serial substring searches can scan the tenant's rows. Export timings in the evidence are local measurements.

## Known limitations

The production build and startup were exercised locally. The compiled UI completed a DOM smoke test against the real ASGI application. Interactive browser rendering and end-to-end HTTP download have yet to be verified. The performance numbers measure local ASGI export. SQLite serializes writers, and the demo actor selector uses the assessment's header-based identity.

## Submission evidence

See [verification](ai/verification.md), [session index](ai/session-index.csv), [decision log](ai/decision-log.md), and [completeness declaration](ai/completeness.md). The candidate authored the independent responses in `written-answers.md`. The review package records the browser and AI export limitations.
