"""Create one successful and one failed LangSmith trace and print their public links.

Needs LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env.
The failed run points the model at a closed port, a realistic outage.
"""
import uuid

import _path  # noqa: F401

from app import config, runner
from langchain_core.tracers.langchain import wait_for_all_tracers
from tests.cases import CASES

import os

if os.getenv("LANGSMITH_TRACING", "").lower() != "true" or not os.getenv("LANGSMITH_API_KEY"):
    raise SystemExit("Set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env first.")

from langsmith import Client

client = Client()
good = {"keys": ["1"], "replies": ["The washing machine is not draining water",
                                   "Near the SBI ATM on 2nd Cross", "9 to 11 in the morning"]}
ids = {}
for label, provider, url in [("successful", config.LLM_PROVIDER, config.OLLAMA_BASE_URL),
                             ("failed", "ollama", "http://localhost:9")]:
    config.LLM_PROVIDER, config.OLLAMA_BASE_URL = provider, url
    runner.reset()
    ids[label] = uuid.uuid4()
    _, _, state, _ = runner.run(["V01"], {"C01": good}, echo=False,
                                name=f"voice_{label}_run", run_id=ids[label])
    action = state["decisions"][0]
    print(f"{label}: {action['action']} - {action['reason']}")

wait_for_all_tracers()
for label, run_id in ids.items():
    print(f"{label} trace: {client.share_run(run_id)}")
