"""Decision agent: fixed, auditable rules that build tomorrow's schedule.

No model is used here on purpose: scheduling must be repeatable and explainable.
"""
from datetime import date

from app import config, db_mongo, db_pg

# (flag or outcome, reason). First match wins, so the order is the priority.
HUMAN_RULES = [
    ("urgent", "Safety risk reported (burning, smoke, spark or gas): a person must call now"),
    ("opt_out", "Customer asked not to be called again: confirm by message, never by phone"),
    ("not_home", "Said they will not be home: technician is not sent until a new time is agreed"),
    ("wrong_key", "Three invalid key presses: phone menu is not working for this customer"),
    ("no_answer", "No answer after two attempts: visit is unconfirmed"),
    ("extraction_failed", "Details could not be read by the model: verify by phone"),
    ("unclear_time", "Preferred time is still vague after one follow-up"),
    ("slot_full", "Requested slot is full and no other time was chosen"),
    ("unclear_details", "Problem or landmark is missing"),
]


def _log(cid, visit_id, action, reason, human, priority="normal"):
    entry = {"customer_id": cid, "visit_id": visit_id, "action": action, "reason": reason,
             "sent_to_human": human, "priority": priority}
    db_mongo.save("decision_logs", dict(entry))
    return entry


def decide(result):
    """Decide one visit. `result` comes from the calling and detail agents."""
    cid, visit_id, outcome = result["customer_id"], result["visit_id"], result["outcome"]
    signals = set(result.get("flags", [])) | {outcome}

    if outcome == "cancel":
        db_pg.set_booking(visit_id, "cancelled", "Customer pressed 2")
        return _log(cid, visit_id, "cancelled", "Customer cancelled, so the slot is freed", False)

    for signal, reason in HUMAN_RULES:
        if signal in signals:
            db_pg.set_booking(visit_id, "on_hold", reason)
            return _log(cid, visit_id, "on_hold", reason, True,
                        "urgent" if signal == "urgent" else "normal")

    if result.get("new_slot"):
        day, slot = date.fromisoformat(result["new_date"]), result["new_slot"]
        current = db_pg.query("SELECT visit_date, slot FROM visits WHERE visit_id=%s", visit_id)[0]
        if (current["visit_date"], current["slot"]) != (day, slot):
            reason = f"Moved to {config.SLOTS[slot]} on {day:%d %b} at customer request"
            if not db_pg.move_booking(visit_id, day, slot, reason):
                reason = "Requested slot filled up before booking"
                db_pg.set_booking(visit_id, "on_hold", reason)
                return _log(cid, visit_id, "on_hold", reason, True)
            db_pg.query("UPDATE visits SET status='confirmed' WHERE visit_id=%s", visit_id)
            entry = _log(cid, visit_id, "rescheduled", reason, False)
        else:
            reason = "Customer chose the time already booked"
            db_pg.set_booking(visit_id, "confirmed", reason)
            entry = _log(cid, visit_id, "confirmed", reason, False)
    else:
        reason = "Customer confirmed and gave the visit details"
        db_pg.set_booking(visit_id, "confirmed", reason)
        entry = _log(cid, visit_id, "confirmed", reason, False)

    return entry


def question_cases(result):
    """A question the FAQ could not answer goes to a human; the booking itself is unaffected."""
    return [_log(result["customer_id"], result["visit_id"], "answer_question",
                 f"Question not in the FAQ: {q}", True) for q in result.get("open_questions", [])[:1]]


def fill_from_waiting_list(phone):
    """Offer each free slot for tomorrow to waiting customers, best preference match first."""
    day, log = config.tomorrow(), []
    tried = set()
    while True:
        free = db_pg.open_slots(day)
        waiting = db_pg.query(
            "SELECT w.*, c.name FROM waiting_list w JOIN customers c USING (customer_id) "
            "WHERE w.status='waiting' AND NOT c.do_not_call ORDER BY w.priority")
        # A customer with a slot preference is only offered that slot.
        offer = next(((w, s) for w in waiting for s in free
                      if (w["waiting_id"], s) not in tried and w["pref_slot"] in (None, s)), None)
        if not offer:
            return log
        person, slot = offer
        tried.add((person["waiting_id"], slot))
        cid = person["customer_id"]
        phone.say(cid, f"Hello {person['name']}, a repair slot opened tomorrow, {config.SLOTS[slot]}. "
                       "Press 1 to accept or 2 to decline.")
        key = phone.press_key(cid)
        outcome = {"1": "confirm", "2": "cancel", None: "no_answer"}.get(key, "wrong_key")
        db_pg.save_response(cid, 1, outcome, key)
        db_mongo.save("transcripts", {"customer_id": cid, "type": "waiting_list_offer",
                                      "turns": phone.transcript.get(cid, [])})
        if outcome != "confirm":
            tried.update((person["waiting_id"], s) for s in config.SLOTS)
            log.append(_log(cid, None, "offer_not_accepted",
                            f"Waiting-list offer ended as {outcome}; trying the next customer", False))
            continue
        visit_id = "V-" + person["waiting_id"]
        db_pg.query("INSERT INTO visits VALUES (%s,%s,%s,%s,%s,'confirmed')",
                    visit_id, cid, person["appliance"], day, slot)
        reason = f"Filled a free slot from waiting list (priority {person['priority']})"
        if db_pg.book(visit_id, day, slot, "confirmed", reason):
            db_pg.query("UPDATE waiting_list SET status='booked' WHERE waiting_id=%s", person["waiting_id"])
            phone.say(cid, "Your visit is booked. Thank you.")
            log.append(_log(cid, visit_id, "filled_from_waiting_list", reason, False))
