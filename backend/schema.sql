CREATE TABLE IF NOT EXISTS tenant (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, timezone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS admin (
    email TEXT PRIMARY KEY, tenant_id INTEGER NOT NULL REFERENCES tenant(id)
);
CREATE TABLE IF NOT EXISTS course (
    tenant_id INTEGER NOT NULL REFERENCES tenant(id), id INTEGER NOT NULL, title TEXT NOT NULL,
    PRIMARY KEY (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS learner (
    tenant_id INTEGER NOT NULL REFERENCES tenant(id), id INTEGER NOT NULL, name TEXT NOT NULL,
    PRIMARY KEY (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS enrollment (
    tenant_id INTEGER NOT NULL, course_id INTEGER NOT NULL, learner_id INTEGER NOT NULL,
    completed INTEGER NOT NULL CHECK (completed IN (0, 1)),
    PRIMARY KEY (tenant_id, course_id, learner_id),
    FOREIGN KEY (tenant_id, course_id) REFERENCES course(tenant_id, id),
    FOREIGN KEY (tenant_id, learner_id) REFERENCES learner(tenant_id, id)
);
CREATE TABLE IF NOT EXISTS certificate (
    id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, course_id INTEGER NOT NULL,
    learner_id INTEGER NOT NULL, serial TEXT NOT NULL UNIQUE,
    issued_at TEXT NOT NULL, local_date TEXT NOT NULL, revoked_at TEXT,
    UNIQUE (tenant_id, course_id, learner_id), UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, course_id, learner_id)
        REFERENCES enrollment(tenant_id, course_id, learner_id)
);
CREATE INDEX IF NOT EXISTS certificate_date ON certificate(tenant_id, local_date, id);
CREATE INDEX IF NOT EXISTS certificate_serial ON certificate(tenant_id, serial, id);
CREATE INDEX IF NOT EXISTS learner_name ON learner(tenant_id, name, id);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL, certificate_id INTEGER NOT NULL,
    actor TEXT NOT NULL REFERENCES admin(email), action TEXT NOT NULL,
    occurred_at TEXT NOT NULL, UNIQUE (tenant_id, certificate_id, action),
    CHECK (action IN ('issued', 'revoked')),
    FOREIGN KEY (tenant_id, certificate_id) REFERENCES certificate(tenant_id, id)
);
CREATE INDEX IF NOT EXISTS audit_tenant ON audit_log(tenant_id, id);
CREATE TABLE IF NOT EXISTS idempotency_record (
    tenant_id INTEGER NOT NULL REFERENCES tenant(id),
    actor TEXT NOT NULL REFERENCES admin(email), key TEXT NOT NULL,
    payload_hash TEXT NOT NULL, response TEXT NOT NULL,
    PRIMARY KEY (tenant_id, actor, key)
);
