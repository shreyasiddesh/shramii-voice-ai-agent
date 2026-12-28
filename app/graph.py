"""LangGraph: the three agents as one graph with state, conditional routing and human handoff.

next_visit -> calling_agent -> (detail_agent | record) -> record -> next_visit ...
          -> decision_agent -> human_handoff (pauses) -> END
"""
from typing import Optional, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app import config, db_mongo, db_pg, guards
from app.agents import calling, decision, detail


class DayState(TypedDict, total=False):
    queue: list          # visit ids still to call
    current: Optional[dict]
    results: list        # one dict per called customer
    decisions: list
    human_cases: list
    human_actions: dict


def build(phone, checkpointer=None):
    def next_visit(state):
        queue = list(state.get("queue", []))
        if not queue:
            return {"current": None}
        row = db_pg.query(
            "SELECT v.visit_id, v.customer_id, v.appliance, v.slot, c.name, c.do_not_call "
            "FROM visits v JOIN customers c USING (customer_id) WHERE v.visit_id=%s", queue.pop(0))[0]
        return {"queue": queue, "current": row}

    def calling_agent(state):
        cur = dict(state["current"])
        if cur["do_not_call"]:
            cur.update(outcome="opt_out", flags=["opt_out"])
        else:
            cur["outcome"] = calling.run(phone, cur)
        return {"current": cur}

    def detail_agent(state):
        cur = dict(state["current"])
        visit = db_pg.query("SELECT visit_date, slot FROM visits WHERE visit_id=%s", cur["visit_id"])[0]
        cur.update(detail.run(phone, cur, visit, cur["outcome"]))
        return {"current": cur}

    def record(state):
        cur = state["current"]
        cid = cur["customer_id"]
        turns = phone.transcript.get(cid, [])
        if "opt_out" in cur.get("flags", []) or any(
                t["speaker"] == "customer" and guards.is_opt_out(t["text"]) for t in turns):
            db_pg.query("UPDATE customers SET do_not_call=TRUE WHERE customer_id=%s", cid)
        db_mongo.save("transcripts", {"customer_id": cid, "visit_id": cur["visit_id"],
                                      "type": "confirmation_call", "turns": turns})
        if cur.get("details") or cur.get("error"):
            db_mongo.save("extractions", {
                "customer_id": cid, "visit_id": cur["visit_id"], "model": config.LLM_PROVIDER,
                "data": cur.get("details"), "flags": cur.get("flags", []),
                "open_questions": cur.get("open_questions", []), "error": cur.get("error")})
        kept = {k: v for k, v in cur.items() if k not in ("name", "do_not_call")}
        return {"results": state.get("results", []) + [kept], "current": None}

    def decision_agent(state):
        decisions = []
        for r in state.get("results", []):
            decisions += [decision.decide(r), *decision.question_cases(r)]
        decisions += decision.fill_from_waiting_list(phone)
        return {"decisions": decisions, "human_cases": [d for d in decisions if d["sent_to_human"]]}

    def human_handoff(state):
        cases = sorted(state["human_cases"], key=lambda c: c["priority"] != "urgent")
        # Execution pauses here until a person resumes the graph with their choices.
        actions = interrupt({"cases": cases, "how": "reply {visit_id: 'keep' | 'confirm' | 'release'}"})
        extra = []
        for visit_id, action in (actions or {}).items():
            case = next((c for c in cases if c["visit_id"] == visit_id and c["action"] == "on_hold"), None)
            if not case or action == "keep":
                continue
            status = "confirmed" if action == "confirm" else "cancelled"
            db_pg.set_booking(visit_id, status, f"Human reviewer chose to {action}")
            db_mongo.save("decision_logs", {"customer_id": case["customer_id"], "visit_id": visit_id,
                                            "action": f"human_{action}", "sent_to_human": False,
                                            "reason": "Decision taken by human reviewer"})
        if "release" in (actions or {}).values():
            extra = decision.fill_from_waiting_list(phone)
        return {"human_actions": actions or {}, "decisions": state["decisions"] + extra}

    g = StateGraph(DayState)
    for name, fn in [("next_visit", next_visit), ("calling_agent", calling_agent),
                     ("detail_agent", detail_agent), ("record", record),
                     ("decision_agent", decision_agent), ("human_handoff", human_handoff)]:
        g.add_node(name, fn)
    g.add_edge(START, "next_visit")
    g.add_conditional_edges("next_visit", lambda s: "calling_agent" if s["current"] else "decision_agent",
                            ["calling_agent", "decision_agent"])
    g.add_conditional_edges(
        "calling_agent",
        lambda s: "detail_agent" if s["current"]["outcome"] in ("confirm", "reschedule") else "record",
        ["detail_agent", "record"])
    g.add_edge("detail_agent", "record")
    g.add_edge("record", "next_visit")
    g.add_conditional_edges("decision_agent", lambda s: "human_handoff" if s["human_cases"] else END,
                            ["human_handoff", END])
    g.add_edge("human_handoff", END)
    return g.compile(checkpointer=checkpointer or InMemorySaver())
