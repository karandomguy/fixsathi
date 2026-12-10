-- FixSathi database contract. Owner: Karan (announce every change).
-- Bodke's Feature D owns the seed data and the action functions on top of these tables.
-- Karan's Features B and C own `chunks` and `turns`.

CREATE EXTENSION IF NOT EXISTS vector;

-- ---------------------------------------------------------- mock systems (D)
CREATE TABLE IF NOT EXISTS job_cards (
    job_id          TEXT PRIMARY KEY,
    technician      TEXT NOT NULL,
    customer_area   TEXT NOT NULL,
    appliance       TEXT NOT NULL,          -- e.g. '1.5 ton inverter split AC'
    brand           TEXT NOT NULL,
    complaint       TEXT NOT NULL,
    diagnosis       TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'parts_ordered', 'escalated', 'closed')),
    notes           TEXT NOT NULL DEFAULT '',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS parts_stock (
    part_code       TEXT NOT NULL,
    part_name       TEXT NOT NULL,
    warehouse       TEXT NOT NULL,
    area            TEXT NOT NULL,          -- used for "nearest" lookup
    distance_hint_km REAL NOT NULL DEFAULT 0,
    quantity        INTEGER NOT NULL CHECK (quantity >= 0),
    PRIMARY KEY (part_code, warehouse)
);

CREATE TABLE IF NOT EXISTS parts_requests (
    request_id      TEXT PRIMARY KEY,
    job_id          TEXT NOT NULL REFERENCES job_cards(job_id),
    part_code       TEXT NOT NULL,
    quantity        INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    status          TEXT NOT NULL DEFAULT 'raised',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS escalations (
    escalation_id   TEXT PRIMARY KEY,
    job_id          TEXT NOT NULL REFERENCES job_cards(job_id),
    technician      TEXT NOT NULL,
    reason          TEXT NOT NULL
                    CHECK (reason IN ('no_grounded_source', 'asked_twice', 'unclear_audio', 'technician_request')),
    summary         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'accepted')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    accepted_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS audit_log (
    id              BIGSERIAL PRIMARY KEY,
    session_id      TEXT NOT NULL,
    job_id          TEXT,
    tool            TEXT NOT NULL,
    params          JSONB NOT NULL,
    result          JSONB NOT NULL,
    confirmed_by_voice BOOLEAN NOT NULL,     -- true only after a spoken yes
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------- knowledge (B)
-- 768 dimensions: set to the output size of the embedding model you pick, then
-- tell Bodke; nobody else depends on this number.
CREATE TABLE IF NOT EXISTS chunks (
    id              BIGSERIAL PRIMARY KEY,
    source_type     TEXT NOT NULL CHECK (source_type IN ('manual', 'bulletin', 'ticket')),
    title           TEXT NOT NULL,
    section         TEXT NOT NULL,
    text            TEXT NOT NULL,
    embedding       vector(768) NOT NULL
);

-- ---------------------------------------------------------- latency (C)
CREATE TABLE IF NOT EXISTS turns (
    id              BIGSERIAL PRIMARY KEY,
    session_id      TEXT NOT NULL,
    turn_id         INTEGER NOT NULL,
    first_audio_ms  INTEGER NOT NULL,
    tools           JSONB NOT NULL DEFAULT '[]',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
