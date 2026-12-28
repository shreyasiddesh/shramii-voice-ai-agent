"""Calling agent: plays the menu, handles wrong key and no answer, saves every response."""
from app import config, db_pg, guards

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
REPLIES = {
    "1": ("confirm", "Thank you. Your visit is noted. I have a few quick questions."),
    "2": ("cancel", "Your visit is cancelled. Thank you for telling us."),
    "3": ("reschedule", "Sure, let us find a new time."),
}


def run(phone, customer):
    """Return the call outcome: confirm, cancel, reschedule, wrong_key or no_answer."""
    cid = customer["customer_id"]
    wrong = missed = attempt = 0
    phone.say(cid, f"Hello {customer['name']}, this is your appliance repair service. {MENU}")
    while True:
        attempt += 1
        key = phone.press_key(cid)
        if key is None:
            missed += 1
            db_pg.save_response(cid, attempt, "no_answer")
            if missed >= config.MAX_NO_ANSWER:
                return "no_answer"
            phone.say(cid, f"(Calling again) {MENU}")
        elif key in REPLIES:
            outcome, message = REPLIES[key]
            db_pg.save_response(cid, attempt, outcome, key)
            phone.say(cid, message)
            return outcome
        else:
            wrong += 1
            db_pg.save_response(cid, attempt, "wrong_key", key)
            if wrong >= config.MAX_WRONG_KEYS:
                phone.say(cid, "Sorry, I could not understand. A team member will call you.")
                return "wrong_key"
            phone.say(cid, f"Sorry, {key} is not an option. {MENU}")
