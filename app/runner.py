"""Shared helpers for the scripts and tests."""
import uuid

from app import db_mongo, db_pg, graph, telephony


def reset():
    db_pg.seed()
    db_mongo.reset()


def run(visit_ids, scripts, echo=True, interactive=False, name="voice_day_run", run_id=None):
    phone = telephony.SimulatedPhone(scripts, echo=echo, interactive=interactive)
    app = graph.build(phone)
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 200, "run_name": name}
    if run_id:
        cfg["run_id"] = run_id
    state = app.invoke({"queue": list(visit_ids), "results": []}, cfg)
    return app, cfg, state, phone
