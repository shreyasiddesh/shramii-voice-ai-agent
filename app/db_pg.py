"""PostgreSQL: structured records that need relations and constraints."""
import json
from datetime import date

import psycopg
from psycopg.rows import dict_row

from app import config

_conn = None


def conn():
    global _conn
    if _conn is None or _conn.closed:
        _conn = psycopg.connect(config.POSTGRES_URL, autocommit=True, row_factory=dict_row)
    return _conn


def query(sql, *args):
    cur = conn().execute(sql, args or None)
    return cur.fetchall() if cur.description else []


def seed():
    data = json.loads((config.ROOT / "data" / "mock.json").read_text(encoding="utf-8"))
    conn().execute((config.ROOT / "data" / "schema.sql").read_text())
    day = config.tomorrow()
    for t in data["technicians"]:
        query("INSERT INTO technicians VALUES (%s,%s)", t["id"], t["name"])
    for c in data["customers"]:
        query("INSERT INTO customers (customer_id,name,phone) VALUES (%s,%s,%s)",
              c["id"], c["name"], c["phone"])
    for v in data["visits"]:
        query("INSERT INTO visits (visit_id,customer_id,appliance,visit_date,slot) VALUES (%s,%s,%s,%s,%s)",
              v["id"], v["customer"], v["appliance"], day, v["slot"])
        query("INSERT INTO schedule (visit_id,technician_id,visit_date,slot,status,reason) "
              "VALUES (%s,%s,%s,%s,'booked','Existing booking')",
              v["id"], v["technician"], day, v["slot"])
    for w in data["waiting_list"]:
        query("INSERT INTO waiting_list VALUES (%s,%s,%s,%s,%s)",
              w["id"], w["customer"], w["appliance"], w["pref_slot"], w["priority"])


def save_response(customer_id, attempt, outcome, key=None):
    query("INSERT INTO call_responses (customer_id,attempt,outcome,key_pressed) VALUES (%s,%s,%s,%s)",
          customer_id, attempt, outcome, key)


def free_technician(day: date, slot: str):
    rows = query(
        "SELECT technician_id FROM technicians t WHERE NOT EXISTS ("
        "  SELECT 1 FROM schedule s WHERE s.technician_id=t.technician_id"
        "  AND s.visit_date=%s AND s.slot=%s AND s.status<>'cancelled') ORDER BY technician_id LIMIT 1",
        day, slot)
    return rows[0]["technician_id"] if rows else None


def open_slots(day: date):
    return [s for s in config.SLOTS if free_technician(day, s)]


def book(visit_id, day, slot, status, reason) -> bool:
    """Book the first free technician. Returns False when the slot is full."""
    while True:
        tech = free_technician(day, slot)
        if tech is None:
            return False
        try:
            query("INSERT INTO schedule (visit_id,technician_id,visit_date,slot,status,reason) "
                  "VALUES (%s,%s,%s,%s,%s,%s)", visit_id, tech, day, slot, status, reason)
            return True
        except psycopg.errors.UniqueViolation as exc:
            # Another process took this technician first: try the next one.
            if exc.diag.constraint_name != "one_booking_per_technician_slot":
                raise


def move_booking(visit_id, day, slot, reason) -> bool:
    """Reschedule atomically: the old booking survives if the new slot cannot be taken."""
    with conn().transaction():
        old = query("UPDATE schedule SET status='cancelled' WHERE visit_id=%s AND status<>'cancelled' "
                    "RETURNING schedule_id, visit_date, slot, status", visit_id)
        if book(visit_id, day, slot, "confirmed", reason):
            query("UPDATE visits SET visit_date=%s, slot=%s WHERE visit_id=%s", day, slot, visit_id)
            return True
        raise psycopg.Rollback()
    return False


def set_booking(visit_id, status, reason):
    query("UPDATE schedule SET status=%s, reason=%s WHERE visit_id=%s AND status<>'cancelled'",
          status, reason, visit_id)
    query("UPDATE visits SET status=%s WHERE visit_id=%s", status, visit_id)


SCHEDULE_SQL = """
SELECT t.name AS technician, s.slot, c.name AS customer, v.appliance, s.status, s.reason
FROM schedule s
JOIN technicians t USING (technician_id)
JOIN visits v USING (visit_id)
JOIN customers c USING (customer_id)
WHERE s.visit_date = %s AND s.status <> 'cancelled'
ORDER BY t.name, s.slot;
"""


def tomorrows_schedule():
    return query(SCHEDULE_SQL, config.tomorrow())
