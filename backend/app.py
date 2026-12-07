import csv
import hashlib
import io
import json
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, PositiveInt
from sqlalchemy.exc import IntegrityError

from .db import ROOT, audit, database_path, initialize, local_time, open_database, utc_now, write_transaction


SOURCES = """
FROM certificate c
JOIN learner l ON (l.tenant_id, l.id) = (c.tenant_id, c.learner_id)
JOIN course co ON (co.tenant_id, co.id) = (c.tenant_id, c.course_id)
WHERE c.tenant_id = ?
"""
COLUMNS = """SELECT c.id, c.serial, l.name AS learner, co.title AS course,
c.issued_at, c.local_date, c.revoked_at """
SORT_COLUMNS = {"date": "c.local_date", "learner": "l.name COLLATE NOCASE",
                "serial": "c.serial", "course": "co.title COLLATE NOCASE"}
Sort = Literal["date", "learner", "serial", "course"]
Direction = Literal["asc", "desc"]


class IssueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_id: PositiveInt


def search_clause(q, tenant):
    if not q.strip():
        return SOURCES, (tenant,)
    escaped = q.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_")
    pattern = f"%{escaped}%"
    return SOURCES + " AND (l.name LIKE ? ESCAPE '!' OR c.serial LIKE ? ESCAPE '!')", (
        tenant, pattern, pattern,
    )


def ordering(sort, direction):
    return f" ORDER BY {SORT_COLUMNS[sort]} {direction.upper()}, c.id ASC"


def certificate_view(row, zone):
    item = dict(row)
    item["issued_local"] = local_time(item["issued_at"], zone).strftime("%Y-%m-%d %H:%M")
    item["status"] = "REVOKED" if item["revoked_at"] else "ACTIVE"
    return item


def create_app(path: Path | None = None):
    engine = open_database(path or database_path())

    @asynccontextmanager
    async def lifespan(_):
        initialize(engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Certificate Admin Console", lifespan=lifespan)

    def actor(x_admin: Annotated[str | None, Header()] = None):
        with engine.connect() as conn:
            row = conn.exec_driver_sql(
                """SELECT a.email, a.tenant_id, t.timezone FROM admin a
                   JOIN tenant t ON t.id = a.tenant_id WHERE a.email = ?""",
                ((x_admin or "").strip().lower(),),
            ).mappings().first()
        if row is None:
            raise HTTPException(401, "Select a valid demo administrator")
        return row

    Actor = Annotated[dict, Depends(actor)]

    def get_certificate(conn, tenant, certificate_id):
        row = conn.exec_driver_sql(
            COLUMNS + SOURCES + " AND c.id = ?", (tenant, certificate_id)
        ).mappings().first()
        if row is None:
            raise HTTPException(404, "Certificate not found")
        return row

    @app.get("/api/courses")
    def courses(admin: Actor):
        with engine.connect() as conn:
            return [dict(row) for row in conn.exec_driver_sql(
                "SELECT id, title FROM course WHERE tenant_id = ? ORDER BY title, id",
                (admin["tenant_id"],),
            ).mappings()]

    @app.get("/api/certificates")
    def certificates(
        admin: Actor, q: Annotated[str, Query(max_length=200)] = "",
        sort: Sort = "date", direction: Direction = "desc",
        page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        source, params = search_clause(q, admin["tenant_id"])
        with engine.connect() as conn:
            conn.exec_driver_sql("BEGIN")
            total = conn.exec_driver_sql("SELECT count(*) " + source, params).scalar_one()
            rows = conn.exec_driver_sql(
                COLUMNS + source + ordering(sort, direction) + " LIMIT ? OFFSET ?",
                (*params, limit, (page - 1) * limit),
            ).mappings()
            return {"items": [certificate_view(row, admin["timezone"]) for row in rows],
                    "total": total, "page": page, "limit": limit}

    @app.get("/api/certificates/export")
    def export(admin: Actor, q: Annotated[str, Query(max_length=200)] = "",
               sort: Sort = "date", direction: Direction = "desc"):
        source, params = search_clause(q, admin["tenant_id"])

        def stream():
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer)
            with engine.connect() as conn:
                rows = conn.exec_driver_sql(
                    "SELECT l.name, co.title, c.serial, c.local_date " + source + ordering(sort, direction),
                    params,
                )
                writer.writerow(("learner_name", "course_title", "serial_number", "issue_date"))
                yield buffer.getvalue()
                for batch in rows.partitions(1000):
                    buffer.seek(0)
                    buffer.truncate()
                    writer.writerows(batch)
                    yield buffer.getvalue()

        return StreamingResponse(stream(), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="certificates.csv"'})

    @app.get("/api/certificates/{certificate_id}")
    def detail(certificate_id: int, admin: Actor):
        with engine.connect() as conn:
            return certificate_view(get_certificate(conn, admin["tenant_id"], certificate_id),
                                    admin["timezone"])

    @app.post("/api/courses/bulk-issue")
    def issue(body: IssueRequest, admin: Actor,
              idempotency_key: Annotated[str, Header(min_length=1, max_length=128)]):
        tenant, actor_email = admin["tenant_id"], admin["email"]
        if not idempotency_key.strip():
            raise HTTPException(422, "Idempotency-Key cannot be blank")
        digest = hashlib.sha256(
            json.dumps(body.model_dump(), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        with write_transaction(engine) as conn:
            existing = conn.exec_driver_sql(
                """SELECT payload_hash, response FROM idempotency_record
                   WHERE tenant_id=? AND actor=? AND key=?""",
                (tenant, actor_email, idempotency_key),
            ).mappings().first()
            if existing:
                if existing["payload_hash"] != digest:
                    raise HTTPException(409, "Idempotency-Key already used for another request")
                return json.loads(existing["response"])
            if not conn.exec_driver_sql(
                "SELECT 1 FROM course WHERE tenant_id=? AND id=?", (tenant, body.course_id)
            ).first():
                raise HTTPException(404, "Course not found")

            enrollments = conn.exec_driver_sql(
                """SELECT e.learner_id, l.name, e.completed, c.id AS certificate_id
                   FROM enrollment e
                   JOIN learner l ON (l.tenant_id, l.id) = (e.tenant_id, e.learner_id)
                   LEFT JOIN certificate c ON (c.tenant_id, c.course_id, c.learner_id) =
                                              (e.tenant_id, e.course_id, e.learner_id)
                   WHERE e.tenant_id=? AND e.course_id=? ORDER BY e.learner_id""",
                (tenant, body.course_id),
            ).mappings().all()
            timestamp = utc_now()
            local_date = local_time(timestamp, admin["timezone"]).date().isoformat()
            outcomes = []
            for row in enrollments:
                outcome = {"learner_id": row["learner_id"], "learner": row["name"]}
                if not row["completed"]:
                    outcome.update(status="skipped", reason="Incomplete enrollment")
                elif row["certificate_id"] is not None:
                    outcome.update(status="skipped", reason="Already certified")
                else:
                    try:
                        with conn.begin_nested():
                            result = conn.exec_driver_sql(
                                """INSERT INTO certificate(tenant_id, course_id, learner_id, serial,
                                   issued_at, local_date) VALUES (?, ?, ?, ?, ?, ?)""",
                                (tenant, body.course_id, row["learner_id"], uuid4().hex,
                                 timestamp, local_date),
                            )
                            audit(conn, tenant, result.lastrowid, actor_email, "issued", timestamp)
                        outcome.update(status="issued", certificate_id=result.lastrowid)
                    except IntegrityError as exc:
                        if not isinstance(exc.orig, sqlite3.IntegrityError):
                            raise
                        outcome.update(status="failed", reason="Certificate could not be saved")
                outcomes.append(outcome)
            response = {"operation_id": uuid4().hex, "course_id": body.course_id, "outcomes": outcomes}
            conn.exec_driver_sql(
                "INSERT INTO idempotency_record VALUES (?, ?, ?, ?, ?)",
                (tenant, actor_email, idempotency_key, digest, json.dumps(response)),
            )
            return response

    @app.post("/api/certificates/{certificate_id}/revoke")
    def revoke(certificate_id: int, admin: Actor):
        tenant = admin["tenant_id"]
        with write_transaction(engine) as conn:
            row = get_certificate(conn, tenant, certificate_id)
            if row["revoked_at"] is None:
                timestamp = utc_now()
                conn.exec_driver_sql(
                    "UPDATE certificate SET revoked_at=? WHERE tenant_id=? AND id=?",
                    (timestamp, tenant, certificate_id),
                )
                audit(conn, tenant, certificate_id, admin["email"], "revoked", timestamp)
                row = get_certificate(conn, tenant, certificate_id)
            return certificate_view(row, admin["timezone"])

    @app.get("/api/audit")
    def audit_events(admin: Actor):
        with engine.connect() as conn:
            return [dict(row) for row in conn.exec_driver_sql(
                """SELECT a.id, a.actor, a.action, a.occurred_at, c.serial
                   FROM audit_log a JOIN certificate c
                   ON (c.tenant_id, c.id) = (a.tenant_id, a.certificate_id)
                   WHERE a.tenant_id=? ORDER BY a.id DESC LIMIT 100""",
                (admin["tenant_id"],),
            ).mappings()]

    frontend = ROOT / "frontend" / "dist"
    if frontend.is_dir():
        app.mount("/", StaticFiles(directory=frontend, html=True))
    return app


app = create_app()
