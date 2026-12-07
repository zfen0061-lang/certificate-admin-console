import argparse
from pathlib import Path

from backend.db import FIXTURE_TIME, ROOT, database_path, initialize, open_database, write_transaction


def generate(path):
    path = path.resolve()
    if path in {(ROOT / "demo.sqlite3").resolve(), database_path().resolve()}:
        raise ValueError("Choose a separate database for the scale fixture.")
    path.touch(exist_ok=False)
    engine = open_database(path)
    try:
        initialize(engine)
        with write_transaction(engine) as conn:
            for start in range(1, 100_001, 1000):
                numbers = range(start, start + 1000)
                conn.exec_driver_sql(
                    "INSERT INTO learner VALUES (1, ?, ?)",
                    [(number + 100, f"Scale Learner {number % 50:02}") for number in numbers],
                )
                conn.exec_driver_sql(
                    "INSERT INTO enrollment VALUES (1, 11, ?, 1)",
                    [(number + 100,) for number in numbers],
                )
                conn.exec_driver_sql(
                    """INSERT INTO certificate(tenant_id, course_id, learner_id, serial, issued_at, local_date)
                       VALUES (1, 11, ?, ?, ?, '2026-01-11')""",
                    [(number + 100, f"LOAD-{number:06}", FIXTURE_TIME) for number in numbers],
                )
            conn.exec_driver_sql(
                """INSERT INTO audit_log(tenant_id, certificate_id, actor, action, occurred_at)
                   SELECT tenant_id, id, 'alice@east.test', 'issued', issued_at
                   FROM certificate WHERE tenant_id=1 AND course_id=11 AND learner_id>100"""
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create an isolated database with 100,000 scale certificates.")
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    generate(args.database)
    print(f"Generated 100,000 East certificates in {args.database}")
