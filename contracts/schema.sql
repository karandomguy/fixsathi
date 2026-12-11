-- FixSathi database contract (v2). Owner: Karan (announce every change).
-- Bodke's Feature D owns the seed data and the action functions on these tables.
-- Karan owns `chunks` (B), `turns` (C) and `sessions` (A).

CREATE EXTENSION IF NOT EXISTS vector;

-- ---------------------------------------------------------- mock systems (D)
CREATE TABLE IF NOT EXISTS job_cards (
    job_id          TEXT PRIMARY KEY,
    technician      TEXT NOT NULL,
    customer_area   TEXT NOT NULL,
    appliance       TEXT NOT NULL,          -- e.g. '1.5 ton split AC (fixed speed)'
    model           TEXT NOT NULL DEFAULT '',
    unit_type       TEXT NOT NULL DEFAULT 'fixed_speed' CHECK (unit_type IN ('fixed_speed', 'inverter')),
    refrigerant     TEXT NOT NULL,          -- 'R32' | 'R290' | 'R410A' | 'R22'
    brand           TEXT NOT NULL,
    complaint       TEXT NOT NULL,
    error_code      TEXT NOT NULL DEFAULT '',
    diagnosis       TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open', 'parts_ordered', 'escalated', 'closed')),
    notes           TEXT NOT NULL DEFAULT '',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS parts_stock (
    part_code       TEXT NOT NULL,
    part_name       TEXT NOT NULL,
    location_type   TEXT NOT NULL CHECK (location_type IN ('van', 'warehouse')),
    location        TEXT NOT NULL,          -- 'Van: Ravi' or a warehouse name
    technician      TEXT,                   -- set for vans
    area            TEXT NOT NULL,
    distance_hint_km REAL NOT NULL DEFAULT 0,
    quantity        INTEGER NOT NULL CHECK (quantity >= 0),
    PRIMARY KEY (part_code, location)
);

CREATE TABLE IF NOT EXISTS parts_requests (
    request_id      TEXT PRIMARY KEY,
    job_id          TEXT NOT NULL REFERENCES job_cards(job_id),
    part_code       TEXT NOT NULL,
    quantity        INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    source_location TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'raised',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS test_results (
    result_id       TEXT PRIMARY KEY,
    job_id          TEXT NOT NULL REFERENCES job_cards(job_id),
    test            TEXT NOT NULL,          -- e.g. 'fan_capacitor'
    value           REAL NOT NULL,
    unit            TEXT NOT NULL,
    rated_value     REAL NOT NULL CHECK (rated_value > 0),
    verdict         TEXT NOT NULL CHECK (verdict IN ('PASS', 'FAIL')),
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
    confirmed_by_voice BOOLEAN NOT NULL,     -- true only after the read-back gate heard yes
    confirming_transcript TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------- agent state (A)
-- Per-session state lives here, not in memory, so a reconnect to another Cloud Run
-- instance keeps the pending action, the safety flag and the turn counter.
CREATE TABLE IF NOT EXISTS sessions (
    session_id      TEXT PRIMARY KEY,
    job_id          TEXT NOT NULL REFERENCES job_cards(job_id),
    resume_handle   TEXT,
    safety_sent     BOOLEAN NOT NULL DEFAULT false,
    pending_action  JSONB,                   -- the one held gated call, or NULL
    unclear_count   INTEGER NOT NULL DEFAULT 0,
    turn_counter    INTEGER NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------- knowledge (B)
-- 768 dimensions: set to the embedding model's output size; nobody else depends on it.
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
    start_source    TEXT NOT NULL CHECK (start_source IN ('gemini_vad', 'energy')),
    had_tool_call   BOOLEAN NOT NULL DEFAULT false,
    tools           JSONB NOT NULL DEFAULT '[]',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Chat history of a job, shown on the technician's phone and kept across reconnects.
-- One row per final line. Tests, part orders and escalations come from their own tables;
-- GET /jobs/{job_id}/timeline merges all of them in time order.
CREATE TABLE IF NOT EXISTS messages (
    id              BIGSERIAL PRIMARY KEY,
    job_id          TEXT NOT NULL REFERENCES job_cards(job_id) ON DELETE CASCADE,
    session_id      TEXT NOT NULL,
    speaker         TEXT NOT NULL CHECK (speaker IN ('technician', 'agent')),
    text            TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS messages_job ON messages (job_id, id);
