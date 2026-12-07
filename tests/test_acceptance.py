import asyncio
import csv
import io
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from scripts.generate_100k import generate


ALICE = {"X-Admin": "alice@east.test"}
BOB = {"X-Admin": "bob@west.test"}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as session:
        yield session


def issue(client, key="same-operation", course=11, actor=ALICE):
    return client.post("/api/courses/bulk-issue", json={"course_id": course},
                       headers={**actor, "Idempotency-Key": key})


def counts(client, actor):
    return (client.get("/api/certificates", headers=actor).json()["total"],
            len(client.get("/api/audit", headers=actor).json()))


def test_A1_tenant_isolation(client):
    for own, other, own_serial, other_serial, foreign_course in [
        (ALICE, BOB, "EAST-DEMO", "WEST-DEMO", 21),
        (BOB, ALICE, "WEST-DEMO", "EAST-DEMO", 11),
    ]:
        own_cert = client.get("/api/certificates", headers=own).json()["items"]
        other_cert = client.get("/api/certificates", headers=other).json()["items"][0]
        assert [row["serial"] for row in own_cert] == [own_serial]
        assert client.get(f"/api/certificates/{other_cert['id']}", headers=own).status_code == 404
        assert client.post(f"/api/certificates/{other_cert['id']}/revoke", headers=own).status_code == 404
        export = client.get("/api/certificates/export", headers=own)
        assert own_serial in export.text and other_serial not in export.text
        before = (counts(client, own), counts(client, other))
        assert issue(client, course=foreign_course, actor=own).status_code == 404
        assert (counts(client, own), counts(client, other)) == before


def test_A2_idempotency_sequential_and_concurrent(client, tmp_path):
    barrier = Barrier(4, timeout=10)

    def concurrent_issue(_):
        barrier.wait()
        response = issue(client)
        assert response.status_code == 200, response.text
        return response.json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(concurrent_issue, range(4)))
    assert all(result == results[0] for result in results)
    assert issue(client).json() == results[0]
    assert counts(client, ALICE) == (2, 2)
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as fresh_app:
        assert issue(fresh_app).json() == results[0]
        assert counts(fresh_app, ALICE) == (2, 2)


def test_A3_conflict_preserves_original(client):
    original = issue(client).json()
    before = counts(client, ALICE)
    assert issue(client, course=12).status_code == 409
    assert issue(client).json() == original
    assert counts(client, ALICE) == before


def test_A4_exact_learner_outcomes_and_alternate_key(client):
    response = issue(client)
    assert response.status_code == 200
    outcomes = {row["learner"]: row for row in response.json()["outcomes"]}
    assert outcomes["Alex Lee"]["status"] == "issued"
    assert outcomes["Jamie Park"]["status"] == "skipped"
    assert outcomes["Jamie Park"]["reason"] == "Incomplete enrollment"
    assert outcomes["Morgan Reed"]["status"] == "skipped"
    assert outcomes["Morgan Reed"]["reason"] == "Already certified"
    assert all(row["status"] == "skipped" for row in issue(client, key="different").json()["outcomes"])
    assert counts(client, ALICE) == (2, 2)


def test_A5_local_date_and_sort(client):
    for actor, display in [(ALICE, "2026-01-11 00:30"), (BOB, "2026-01-10 21:30")]:
        seed = client.get("/api/certificates", headers=actor).json()["items"][0]
        assert seed["issued_at"] == "2026-01-10T13:30:00Z"
        assert seed["issued_local"] == display
        detail = client.get(f"/api/certificates/{seed['id']}", headers=actor).json()
        assert detail["issued_local"] == display
        csv_text = client.get("/api/certificates/export", headers=actor).text
        assert list(csv.DictReader(io.StringIO(csv_text)))[0]["issue_date"] == display[:10]
    assert issue(client).status_code == 200
    for direction in ("asc", "desc"):
        rows = client.get(f"/api/certificates?sort=date&direction={direction}", headers=ALICE).json()["items"]
        dates = [row["local_date"] for row in rows]
        assert dates == sorted(dates, reverse=direction == "desc")


def test_A6_streaming_search_sort_and_concurrent_list(tmp_path):
    path = tmp_path / "scale.sqlite3"
    generate(path)
    app = create_app(path)
    with TestClient(app) as client:
        assert client.get("/api/certificates", headers=ALICE).json()["total"] == 100_001
        first = asyncio.run(export_with_overlapping_list(app, client))
        start = time.monotonic()
        second = client.get("/api/certificates/export?q=LOAD-&sort=learner&direction=desc", headers=ALICE)
        elapsed = time.monotonic() - start
        print(f"A6 repeat: {elapsed:.3f} s")
        assert elapsed < 60 and second.status_code == 200
    assert first == second.content
    rows = list(csv.DictReader(io.StringIO(first.decode())))
    expected = sorted(range(1, 100_001), key=lambda number: (-(number % 50), number))
    assert [row["serial_number"] for row in rows] == [f"LOAD-{number:06}" for number in expected]
    assert {row["issue_date"] for row in rows} == {"2026-01-11"}


async def export_with_overlapping_list(app, client):
    body = bytearray()
    list_checks = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(event):
        if event["type"] == "http.response.start":
            assert event["status"] == 200
        if event["type"] == "http.response.body":
            body.extend(event.get("body", b""))
            if len(body) and not list_checks:
                # Keep the first export open until an independent API list has finished.
                result = await asyncio.to_thread(client.get, "/api/certificates?limit=5", headers=ALICE)
                list_checks.append((result.status_code, len(result.json()["items"])))

    start = time.monotonic()
    async with asyncio.timeout(60):
        await app({
            "type": "http", "http_version": "1.1", "asgi": {"version": "3.0", "spec_version": "2.4"},
            "method": "GET", "scheme": "http", "path": "/api/certificates/export",
            "query_string": b"q=LOAD-&sort=learner&direction=desc",
            "headers": [(b"x-admin", b"alice@east.test")], "root_path": "",
        }, receive, send)
    print(f"A6 first with overlapping list: {time.monotonic() - start:.3f} s")
    assert list_checks == [(200, 5)]
    return bytes(body)


def test_A7_revocation_has_one_audit_even_under_retries(client):
    item = client.get("/api/certificates", headers=ALICE).json()["items"][0]
    url = f"/api/certificates/{item['id']}/revoke"
    first = client.post(url, headers=ALICE)
    assert first.status_code == 200 and first.json()["status"] == "REVOKED"
    assert client.post(url, headers=ALICE).json() == first.json()
    events = client.get("/api/audit", headers=ALICE).json()
    assert [event["action"] for event in events if event["serial"] == item["serial"]] == ["revoked", "issued"]
