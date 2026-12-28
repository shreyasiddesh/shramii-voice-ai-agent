import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# Tests are deterministic and use their own Mongo database.
os.environ["LLM_PROVIDER"] = os.getenv("TEST_LLM_PROVIDER", "rules")
os.environ.setdefault("MONGO_DB", "voice_test")
os.environ["LANGSMITH_TRACING"] = "false"
