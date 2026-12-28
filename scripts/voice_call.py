"""One spoken call with real speech recognition.

  python scripts/voice_call.py V01                     customer voice is synthesized
  python scripts/voice_call.py V01 a.wav b.wav c.wav   your own recorded replies
Audio is written to outputs/audio/. Run scripts/download_models.sh first.
"""
import sys
import uuid

import _path  # noqa: F401

from app import config, graph, runner, speech, telephony

visit = sys.argv[1] if len(sys.argv) > 1 else "V01"
cid = "C" + visit[1:]
runner.reset()
phone = speech.VoicePhone(telephony.mock_scripts(), config.ROOT / "outputs" / "audio" / visit,
                          recordings=sys.argv[2:])
cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 100}
state = graph.build(phone).invoke({"queue": [visit], "results": []}, cfg)
print("\nExtracted:", state["results"][0].get("details"))
print("Decision :", state["decisions"][0]["action"], "-", state["decisions"][0]["reason"])
