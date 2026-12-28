"""Deterministic safety checks. These run before any model, so a model can never miss them."""
import re

OPT_OUT = [r"do not call", r"don'?t call", r"stop calling", r"never call", r"remove my number",
           r"call mat (karo|kijiye|karna)", r"phone mat (karo|kijiye)", r"कॉल मत", r"फ़?ोन मत"]
URGENT = [r"burn(ing|t)? smell", r"smell(s|ing)? (of |like )?burn", r"\bsmoke\b", r"\bsmoking\b", r"\bfire\b",
          r"\bsparks?\b", r"sparking", r"electric shock", r"gas leak", r"jal(ne)? ki (smell|badbu|boo)", r"dhu(a|w)a",
          r"जलने की", r"जली हुई", r"धुआ", r"धुआँ", r"धुआं", r"चिंगारी", r"करंट"]
NOT_HOME = [r"(will|shall) not be (at )?home", r"won'?t be (at )?home", r"not (be )?available", r"not at home",
            r"out of (town|station)", r"ghar (par|pe)? ?nahi", r"घर (पर |पे )?नहीं"]
QUESTION = [r"\?", r"how much", r"what (is|are|time)", r"\bdo you\b", r"\bcan i\b", r"kitna", r"kitne",
            r"कितना", r"कितने", r"क्या .*(है|हैं)"]


def _match(patterns, text):
    t = text.lower().replace("\u093c", "")   # ignore the Hindi nukta
    return any(re.search(p.replace("\u093c", ""), t) for p in patterns)


def is_opt_out(text):
    return _match(OPT_OUT, text)


def is_urgent(text):
    return _match(URGENT, text)


def is_not_home(text):
    return _match(NOT_HOME, text)


def is_question(text):
    return _match(QUESTION, text)
