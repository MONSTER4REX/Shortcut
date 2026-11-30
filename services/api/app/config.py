"""Environment-based configuration. Every key is optional: the app must start with none set."""
import os


def _get(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


DATABASE_URL = _get("DATABASE_URL") or "sqlite:///./shortcut_dev.db"
WISPR_API_KEY = _get("WISPR_API_KEY")
WISPR_API_BASE = _get("WISPR_API_BASE") or "https://platform-api.wisprflow.ai/api/v1/dash"
SARVAM_API_KEY = _get("SARVAM_API_KEY")
ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")
LLM_MODEL = _get("LLM_MODEL")
SEED_DEMO_DATA = (_get("SEED_DEMO_DATA") or "true").lower() == "true"
