"""Run the whole day: 10 calls, schedule, waiting list, human handoff.

  python scripts/run_day.py                 scripted customers
  python scripts/run_day.py --interactive   you play the customer for visit V01
"""
import sys

import _path  # noqa: F401
from langgraph.types import Command

from app import config, db_pg, runner, telephony
from scripts.show_db import print_schedule

runner.reset()
interactive = "--interactive" in sys.argv
ids = ["V01"] if interactive else [f"V{i:02d}" for i in range(1, 11)]
print(f"Model provider: {config.LLM_PROVIDER}\n")
app, cfg, state, phone = runner.run(ids, telephony.mock_scripts(), interactive=interactive)

print("\n=== Decisions ===")
for d in state["decisions"]:
    flag = "HUMAN" if d["sent_to_human"] else "auto "
    print(f"{flag} {d['customer_id']} {d['action']:25} {d['reason']}")

if "__interrupt__" in state:
    cases = state["__interrupt__"][0].value["cases"]
    print(f"\n=== Graph paused for a human: {len(cases)} cases ===")
    for c in cases:
        print(f"  [{c['priority']:6}] {c['customer_id']} {c['visit_id']}: {c['reason']}")
    # Demo reviewer: C06 is unavailable, so release that slot to the waiting list.
    actions = {} if interactive else {"V06": "release"}
    print(f"\nHuman reviewer replies: {actions}")
    state = app.invoke(Command(resume=actions), cfg)

print("\n=== Tomorrow's schedule ===")
print_schedule(db_pg.tomorrows_schedule())
