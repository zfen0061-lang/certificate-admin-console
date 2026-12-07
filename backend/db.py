import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import URL, create_engine, event


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_TIME = "2026-01-10T13:30:00Z"


def open_database(path):
    engine = create_engine(
        URL.create("sqlite", database=str(path)), connect_args={"timeout": 30}
    )

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


@contextmanager
def write_transaction(engine):
    # Acquire the SQLite writer lock before any reads that inform a mutation.
    with engine.connect() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        yield conn
        conn.commit()


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def local_time(timestamp, zone):
    return datetime.fromisoformat(timestamp).astimezone(ZoneInfo(zone))


def initialize(engine):
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL").scalar()
        conn.connection.driver_connection.executescript(
            Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        )
    with write_transaction(engine) as conn:
        for tenant, name, zone, email in (
            (1, "East", "Australia/Sydney", "alice@east.test"),
            (2, "West", "Australia/Perth", "bob@west.test"),
        ):
            conn.exec_driver_sql("INSERT OR IGNORE INTO tenant VALUES (?, ?, ?)", (tenant, name, zone))
            conn.exec_driver_sql("INSERT OR IGNORE INTO admin VALUES (?, ?)", (email, tenant))
            conn.exec_driver_sql(
                "INSERT OR IGNORE INTO course VALUES (?, ?, ?)",
                [(tenant, tenant * 10 + 1, "Safety 101"), (tenant, tenant * 10 + 2, "First Aid")],
            )
            conn.exec_driver_sql(
                "INSERT OR IGNORE INTO learner VALUES (?, ?, ?)",
                [(tenant, 1, "Alex Lee"), (tenant, 2, "Jamie Park"), (tenant, 3, "Morgan Reed")],
            )
            conn.exec_driver_sql(
                "INSERT OR IGNORE INTO enrollment VALUES (?, ?, ?, ?)",
                [(tenant, tenant * 10 + 1, 1, 1), (tenant, tenant * 10 + 1, 2, 0),
                 (tenant, tenant * 10 + 1, 3, 1), (tenant, tenant * 10 + 2, 1, 1)],
            )
            result = conn.exec_driver_sql(
                """INSERT INTO certificate(tenant_id, course_id, learner_id, serial, issued_at, local_date)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(tenant_id, course_id, learner_id) DO NOTHING""",
                (tenant, tenant * 10 + 1, 3, f"{name.upper()}-DEMO", FIXTURE_TIME,
                 local_time(FIXTURE_TIME, zone).date().isoformat()),
            )
            if result.rowcount:
                audit(conn, tenant, result.lastrowid, email, "issued", FIXTURE_TIME)


def audit(conn, tenant, certificate, actor, action, timestamp):
    conn.exec_driver_sql(
        """INSERT INTO audit_log(tenant_id, certificate_id, actor, action, occurred_at)
           VALUES (?, ?, ?, ?, ?)""",
        (tenant, certificate, actor, action, timestamp),
    )


def database_path():
    return Path(os.environ.get("CERT_DB", ROOT / "demo.sqlite3"))
