DROP TABLE IF EXISTS call_responses, schedule, waiting_list, visits, technicians, customers CASCADE;

CREATE TABLE customers (
  customer_id  TEXT PRIMARY KEY,
  name         TEXT NOT NULL,
  phone        TEXT NOT NULL,
  do_not_call  BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE technicians (
  technician_id TEXT PRIMARY KEY,
  name          TEXT NOT NULL
);
CREATE TABLE visits (
  visit_id    TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customers,
  appliance   TEXT NOT NULL,
  visit_date  DATE NOT NULL,
  slot        TEXT NOT NULL CHECK (slot IN ('S1','S2','S3','S4')),
  status      TEXT NOT NULL DEFAULT 'booked'
);
CREATE TABLE waiting_list (
  waiting_id  TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customers,
  appliance   TEXT NOT NULL,
  pref_slot   TEXT,
  priority    INT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'waiting'
);
CREATE TABLE call_responses (
  id          SERIAL PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customers,
  attempt     INT NOT NULL,
  outcome     TEXT NOT NULL,   -- confirm, cancel, reschedule, wrong_key, no_answer, opt_out
  key_pressed TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE schedule (
  schedule_id   SERIAL PRIMARY KEY,
  visit_id      TEXT NOT NULL REFERENCES visits,
  technician_id TEXT NOT NULL REFERENCES technicians,
  visit_date    DATE NOT NULL,
  slot          TEXT NOT NULL CHECK (slot IN ('S1','S2','S3','S4')),
  status        TEXT NOT NULL,  -- booked, confirmed, on_hold, cancelled
  reason        TEXT
);
-- The database itself blocks double booking: one live row per technician, date and slot.
CREATE UNIQUE INDEX one_booking_per_technician_slot
  ON schedule (technician_id, visit_date, slot) WHERE status <> 'cancelled';
-- A visit can have only one live booking.
CREATE UNIQUE INDEX one_live_booking_per_visit
  ON schedule (visit_id) WHERE status <> 'cancelled';
