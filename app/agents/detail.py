"""Detail agent: asks three questions, answers customer questions, returns structured JSON."""
from datetime import timedelta

from app import config, db_pg, guards, llm, rag

QUESTIONS = [
    ("problem", "What problem is the appliance having?"),
    ("landmark", "Please tell me a landmark near your address."),
    ("time", "Which time do you prefer: 9 to 11, 11 to 1, 2 to 4, or 4 to 6?"),
]
SAFETY = ("Please switch off the appliance, unplug it only if it is safe, and do not use it. "
          "A team member will call you right away.")


def _interrupting(reply):
    """Replies that end the questions at once. Returns a flag or None."""
    if guards.is_opt_out(reply):
        return "opt_out"
    if guards.is_urgent(reply):
        return "urgent"
    if guards.is_not_home(reply):
        return "not_home"
    return None


def _ask(phone, cid, question, result):
    """Ask one question. Customer questions are answered from the FAQ, then we ask again."""
    phone.say(cid, question)
    for _ in range(3):
        reply = phone.listen(cid)
        if _interrupting(reply) or not guards.is_question(reply):
            return reply
        answered, text = rag.answer(reply)
        if not answered:
            result["open_questions"].append(reply)
        phone.say(cid, f"{text} {question}")
    return ""


def _day(details):
    offset = 1 if details.preferred_day == "day_after" else 0
    return config.tomorrow() + timedelta(days=offset)


def run(phone, customer, visit, outcome):
    cid = customer["customer_id"]
    result = {"flags": [], "open_questions": [], "details": None, "new_date": None, "new_slot": None}
    answers = {}
    for field, question in QUESTIONS:
        reply = _ask(phone, cid, question, result)
        flag = _interrupting(reply)
        if flag:
            result["flags"].append(flag)
            answers[field] = reply
            phone.say(cid, {
                "opt_out": "Understood. We will not call you again.",
                "urgent": SAFETY,
                "not_home": "Understood, we will not send the technician yet. A team member will arrange a new time.",
            }[flag])
            if flag == "urgent":
                answers.setdefault("problem", reply)
            result["details"] = {"problem": answers.get("problem"), "landmark": answers.get("landmark")}
            return result
        answers[field] = reply

    try:
        details = llm.extraction_chain().invoke({k: answers.get(k, "") for k, _ in QUESTIONS})
    except Exception as exc:  # model down or invalid JSON: never guess, hand to a human
        result["flags"].append("extraction_failed")
        result["error"] = f"{type(exc).__name__}: {exc}"[:200]
        phone.say(cid, "Thank you. A team member will call you to confirm the details.")
        return result

    # Very short or single-word answers usually mean the speech was not understood.
    if any(not v or len(v.split()) < 2 for v in (details.problem, details.landmark)):
        result["flags"].append("unclear_details")

    slot, day = details.preferred_slot, _day(details)
    # Only silence keeps the old time. An answer we could not understand is checked again.
    keeps_time = outcome == "confirm" and not answers.get("time", "").strip()

    # A vague or missing time gets exactly one follow-up question.
    if not keeps_time and (details.time_certainty != "clear" or not slot):
        guess = slot or (visit["slot"] if outcome == "confirm" else "S3")
        phone.say(cid, f"Shall I book {config.SLOTS[guess]}? Please say yes or no.")
        answer = phone.listen(cid).strip().lower()
        flag = _interrupting(answer)
        if flag:
            result["flags"].append(flag)
            phone.say(cid, SAFETY if flag == "urgent" else "Understood. A team member will follow up.")
        elif answer.startswith(("yes", "haan", "han ", "ha ji", "हाँ", "हां", "ji haan", "ok")):
            slot, details.preferred_slot, details.time_certainty = guess, guess, "clear"
        else:
            result["flags"].append("unclear_time")
            phone.say(cid, "No problem. A team member will call you to fix the time.")

    # Tell the customer straight away when the slot they want is full.
    moving = slot and not result["flags"] and (slot != visit["slot"] or day != visit["visit_date"])
    if moving and not db_pg.free_technician(day, slot):
        free = db_pg.open_slots(day)
        offer = ", or ".join(config.SLOTS[s] for s in free) or "no other time"
        phone.say(cid, f"Sorry, {config.SLOTS[slot]} is full. Available: {offer}. Which one?")
        reply = phone.listen(cid)
        choice, certainty = llm.parse_time(reply)
        if _interrupting(reply):
            result["flags"].append(_interrupting(reply))
        elif choice in free and certainty == "clear":
            slot = details.preferred_slot = choice
        else:
            result["flags"].append("slot_full")
            phone.say(cid, "A team member will call you to find a time.")

    result["details"] = details.model_dump()
    if slot and not keeps_time and not result["flags"]:
        result["new_slot"], result["new_date"] = slot, day.isoformat()
        phone.say(cid, f"Noted: {day.strftime('%d %B')}, {config.SLOTS[slot]}. Thank you.")
    elif not result["flags"]:
        phone.say(cid, "Thank you. Your visit time stays the same.")
    return result
