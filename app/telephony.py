"""Simulated phone line. Each customer has a scripted list of key presses and replies.

To use a real provider (Twilio, Exotel), implement the same three methods.
"""
import json

from app import config


class SimulatedPhone:
    def __init__(self, scripts, echo=True, interactive=False):
        self.scripts = {cid: {"keys": list(s.get("keys", [])), "replies": list(s.get("replies", []))}
                        for cid, s in scripts.items()}
        self.echo = echo
        self.interactive = interactive
        self.transcript = {}

    def _log(self, cid, who, text):
        self.transcript.setdefault(cid, []).append({"speaker": who, "text": text})
        if self.echo:
            print(f"   [{cid}] {who:8}: {text}")

    def say(self, cid, text):
        self._log(cid, "agent", text)

    def press_key(self, cid):
        """Return the key pressed, or None for no answer."""
        if self.interactive:
            key = input(f"   [{cid}] press a key (blank = no answer): ").strip() or None
        else:
            keys = self.scripts.get(cid, {}).get("keys") or []
            key = keys.pop(0) if keys else None
        self._log(cid, "customer", f"(pressed {key})" if key else "(no answer)")
        return key

    def listen(self, cid):
        """Return the next spoken or typed reply ('' means silence)."""
        if self.interactive:
            reply = input(f"   [{cid}] your reply: ").strip()
        else:
            replies = self.scripts.get(cid, {}).get("replies") or []
            reply = replies.pop(0) if replies else ""
        self._log(cid, "customer", reply or "(silence)")
        return reply


def mock_scripts():
    data = json.loads((config.ROOT / "data" / "mock.json").read_text(encoding="utf-8"))
    return data["scripts"]
