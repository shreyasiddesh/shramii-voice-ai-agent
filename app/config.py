"""Settings, slot names and small helpers shared by the agents."""
import os
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


load_env()

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "rules")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://voice:voice@localhost:5432/voice")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "voice")

SLOTS = {"S1": "9 to 11 am", "S2": "11 am to 1 pm", "S3": "2 to 4 pm", "S4": "4 to 6 pm"}
MAX_WRONG_KEYS = 3      # menu is played at most three times
MAX_NO_ANSWER = 2       # one call plus one retry


def tomorrow() -> date:
    return date.today() + timedelta(days=1)
