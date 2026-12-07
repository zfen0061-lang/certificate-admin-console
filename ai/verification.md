# Verification

The documented verification command completed with 7 passing tests in 3.19 seconds in the project environment on Windows (Python 3.13.16, pytest 9.2.0).

| Scenario | Observed |
| --- | --- |
| A1 | Both roles were scoped to their own tenant. Denied bulk operations and revocations left certificate and audit counts unchanged. |
| A2 | Four simultaneous callers, a later retry, and a replay through a fresh app instance received identical outcomes. Only one new certificate and issuance audit were observed. |
| A3 | The changed course returned 409 and the original replay remained intact. |
| A4 | Eligible, incomplete, and already-certified learners produced the required outcomes. |
| A5 | East displayed 2026-01-11 00:30 and West displayed 2026-01-10 21:30. List, detail and CSV checks passed. |
| A6 | The first 100,000-row export took 0.407 s with an overlapping successful list request. The repeat took 0.284 s. Both CSVs matched byte for byte and matched the expected order. |
| A7 | Repeating revocation returned the original revoked state with one revocation audit. |

Runtime reported one Starlette TestClient deprecation warning for its current httpx adapter.

## Startup and interface

The documented startup script installed dependencies, ran the TypeScript and Vite production build, and started Uvicorn on port 8194 using a separate smoke-test database. Independent HTTP connections to the loopback port timed out in the verification environment. The locally launched headless browser also exited during startup.

A DOM smoke test evaluated the compiled assets served by the real ASGI application. It passed administrator switching, issuance outcomes, learner filtering, certificate detail, confirmed revocation, filtered CSV download, audit display, empty results, and an injected API error. This verified UI behavior through a DOM harness. Interactive browser rendering and visual layout remain unverified.

## Final delivery recheck

On 2026-12-08 Asia/Shanghai, the documented verification command passed all seven scenarios in 3.44 seconds on Python 3.13.16 and pytest 9.2.0. The run emitted one Starlette TestClient warning. A6 took 0.470 s with the overlapping list and 0.298 s on repeat. The measured path was local ASGI.

The documented scale-data command was run separately. SQLite contained exactly 100,000 generated East certificates and one West demo certificate, with zero foreign-key violations. The default demo database was unaffected.

## Public-delivery recheck

The documented verification command passed all seven scenarios in 3.21 seconds. A6 took 0.390 s with an overlapping list request and 0.276 s on repeat. The run emitted one Starlette TestClient warning. The measured path was local ASGI. End-to-end browser and HTTP download verification remains open.
