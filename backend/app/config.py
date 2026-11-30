"""All settings come from environment variables; every one is optional."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = Path(os.getenv("MODELS_DIR", BASE_DIR / "models"))
DEMO_DIR = Path(os.getenv("DEMO_DIR", BASE_DIR / "demo"))
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
STATIC_DIR = Path(os.getenv("STATIC_DIR", BASE_DIR / "static"))

# Sarvam AI powers transcription, translation and the LLM. Without a key, voice
# separation, naming and the demo still work; text features show "key not set".
SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "").strip()
SARVAM_BASE_URL = os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v4")
SARVAM_LLM_MODEL = os.getenv("SARVAM_LLM_MODEL", "sarvam-105b")
SARVAM_TRANSLATE_MODEL = os.getenv("SARVAM_TRANSLATE_MODEL", "mayura:v1")

# Anthropic Claude (optional). When set, Claude handles the text work: summaries, answers,
# translation and understanding voice commands. Claude can't hear audio, so speech-to-text
# for recordings still needs Sarvam.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")


def _f(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


# Voice matching thresholds (cosine similarity between voiceprints).
AUTO_MATCH = _f("AUTO_MATCH", 0.75)        # >= this: named automatically
MAYBE_MATCH = _f("MAYBE_MATCH", 0.65)      # >= this: shown as "Priya?" to confirm
CLUSTER_THRESHOLD = _f("CLUSTER_THRESHOLD", 0.40)  # windows above this are the same voice
MIN_SPEAKER_SECONDS = _f("MIN_SPEAKER_SECONDS", 1.0)  # less speech never makes a new speaker

# Guards for a public deployment (see app/guard.py).
MAX_UPLOAD_MB = int(_f("MAX_UPLOAD_MB", 50))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_RECORDING_MINUTES = _f("MAX_RECORDING_MINUTES", 30)
RATE_LIMIT_SCALE = _f("RATE_LIMIT_SCALE", 1.0)        # 0 turns rate limits off, 2 doubles them
MAX_PARALLEL_JOBS = max(1, int(_f("MAX_PARALLEL_JOBS", 2)))
# CPU threads for the voice models. On a tiny free server (0.1 CPU) use 1.
VOICE_THREADS = max(1, int(_f("VOICE_THREADS", 4)))
MAX_QUEUED_JOBS = max(1, int(_f("MAX_QUEUED_JOBS", 10)))
# Behind a proxy (Hugging Face Spaces, Render, nginx) set to 1 so limits apply per visitor, not per proxy.
TRUST_PROXY_HEADERS = os.getenv("TRUST_PROXY_HEADERS", "0").strip().lower() in ("1", "true", "yes")

DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "audio").mkdir(exist_ok=True)


def sarvam_enabled() -> bool:
    return bool(SARVAM_API_KEY) and not SARVAM_API_KEY.startswith("your_")


def claude_enabled() -> bool:
    return bool(ANTHROPIC_API_KEY) and not ANTHROPIC_API_KEY.startswith("your_")


def llm_enabled() -> bool:
    """Summaries, answers and translation work with either key."""
    return claude_enabled() or sarvam_enabled()
