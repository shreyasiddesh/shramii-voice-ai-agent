"""MongoDB: nested, variable-shaped records (transcripts, extracted JSON, decision logs)."""
from datetime import datetime, timezone

from pymongo import MongoClient

from app import config

_db = None


def db():
    global _db
    if _db is None:
        _db = MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=3000)[config.MONGO_DB]
    return _db


def reset():
    for name in ("transcripts", "extractions", "decision_logs"):
        db()[name].drop()


def save(collection, document):
    db()[collection].insert_one({**document, "created_at": datetime.now(timezone.utc)})


def human_cases():
    """The demo query: every case sent to a human."""
    return list(db().decision_logs.find({"sent_to_human": True}, {"_id": 0, "created_at": 0})
                .sort("customer_id", 1))
