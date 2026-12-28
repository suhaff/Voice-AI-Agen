-- Mock data only. Running this file wipes and recreates the "repair" schema.
DROP SCHEMA IF EXISTS repair CASCADE;
CREATE SCHEMA repair;

CREATE TABLE repair.technicians (
    id    TEXT PRIMARY KEY,
    name  TEXT NOT NULL
);

CREATE TABLE repair.customers (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    phone        TEXT NOT NULL,
    do_not_call  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE repair.visits (
    id             TEXT PRIMARY KEY,
    customer_id    TEXT NOT NULL REFERENCES repair.customers (id),
    appliance      TEXT NOT NULL,
    visit_date     DATE NOT NULL,
    booked_slot    TEXT NOT NULL,          -- the original booking, never changed
    slot           TEXT,                   -- the slot held now, NULL once given up
    technician_id  TEXT REFERENCES repair.technicians (id),
    status         TEXT NOT NULL DEFAULT 'pending',
    problem        TEXT,
    landmark       TEXT,
    CHECK (slot IN ('09-11', '11-13', '14-16', '16-18')),
    CHECK ((slot IS NULL) = (technician_id IS NULL)),
    UNIQUE (technician_id, visit_date, slot)   -- no double booking while calls are running
);

CREATE TABLE repair.waiting_list (
    id               TEXT PRIMARY KEY,
    customer_id      TEXT NOT NULL REFERENCES repair.customers (id),
    appliance        TEXT NOT NULL,
    preferred_slots  TEXT[] NOT NULL,      -- best choice first
    waiting_since    DATE NOT NULL
);

CREATE TABLE repair.call_responses (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visit_id    TEXT NOT NULL REFERENCES repair.visits (id),
    response    TEXT NOT NULL,             -- confirm, cancel, no_answer, wrong_key:7 ...
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE repair.schedule (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visit_date     DATE NOT NULL,
    slot           TEXT NOT NULL CHECK (slot IN ('09-11', '11-13', '14-16', '16-18')),
    technician_id  TEXT NOT NULL REFERENCES repair.technicians (id),
    visit_id       TEXT UNIQUE REFERENCES repair.visits (id),
    waiting_id     TEXT UNIQUE REFERENCES repair.waiting_list (id),
    reason         TEXT NOT NULL,
    CHECK (num_nonnulls(visit_id, waiting_id) = 1),   -- exactly one kind of customer
    UNIQUE (technician_id, visit_date, slot)          -- no double booking in the final plan
);
