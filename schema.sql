CREATE TABLE IF NOT EXISTS demo_runs (
    run_id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS customers (
    run_id uuid NOT NULL REFERENCES demo_runs(run_id),
    customer_id text NOT NULL,
    opted_out boolean NOT NULL DEFAULT false,
    PRIMARY KEY (run_id, customer_id)
);
CREATE TABLE IF NOT EXISTS technicians (
    run_id uuid NOT NULL REFERENCES demo_runs(run_id),
    technician_id text NOT NULL,
    PRIMARY KEY (run_id, technician_id)
);
CREATE TABLE IF NOT EXISTS slots (
    run_id uuid NOT NULL REFERENCES demo_runs(run_id),
    slot_id text NOT NULL,
    technician_id text NOT NULL,
    visit_date date NOT NULL,
    start_time time NOT NULL,
    PRIMARY KEY (run_id, slot_id),
    UNIQUE (run_id, technician_id, visit_date, start_time),
    FOREIGN KEY (run_id, technician_id) REFERENCES technicians(run_id, technician_id)
);
CREATE TABLE IF NOT EXISTS visits (
    run_id uuid NOT NULL,
    customer_id text NOT NULL,
    slot_id text,
    status text NOT NULL CHECK (status IN ('pending','confirmed','cancelled','human_review','waitlisted')),
    reason text NOT NULL,
    PRIMARY KEY (run_id, customer_id),
    UNIQUE (run_id, slot_id), -- nullable slot_id permits many unbooked/cancelled visits
    FOREIGN KEY (run_id, customer_id) REFERENCES customers(run_id, customer_id),
    FOREIGN KEY (run_id, slot_id) REFERENCES slots(run_id, slot_id),
    CHECK ((status IN ('pending','confirmed','human_review')) OR slot_id IS NULL),
    CHECK (status <> 'confirmed' OR slot_id IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS waiting_list (
    run_id uuid NOT NULL,
    customer_id text NOT NULL,
    position int NOT NULL CHECK(position > 0),
    PRIMARY KEY (run_id, customer_id),
    UNIQUE (run_id, position),
    FOREIGN KEY (run_id, customer_id) REFERENCES customers(run_id, customer_id)
);
CREATE TABLE IF NOT EXISTS call_responses (
    run_id uuid NOT NULL,
    event_id text NOT NULL,
    customer_id text NOT NULL,
    keypad_choice text,
    outcome text NOT NULL,
    reason text NOT NULL,
    request_hash text,
    result jsonb,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(run_id, event_id),
    FOREIGN KEY (run_id, customer_id) REFERENCES customers(run_id, customer_id)
);
-- Allow revision from starter draft in an existing local demo database.
ALTER TABLE call_responses ADD COLUMN IF NOT EXISTS request_hash text;
ALTER TABLE call_responses ADD COLUMN IF NOT EXISTS result jsonb;
CREATE TABLE IF NOT EXISTS conversation_outbox (
    run_id uuid NOT NULL,
    event_id text NOT NULL,
    payload jsonb NOT NULL,
    delivered boolean NOT NULL DEFAULT false,
    PRIMARY KEY (run_id,event_id),
    FOREIGN KEY(run_id,event_id) REFERENCES call_responses(run_id,event_id)
);
CREATE OR REPLACE VIEW final_schedule AS
SELECT v.run_id, s.technician_id, s.visit_date, s.start_time, v.customer_id, v.status, v.reason
FROM visits v JOIN slots s ON v.run_id=s.run_id AND v.slot_id=s.slot_id;
