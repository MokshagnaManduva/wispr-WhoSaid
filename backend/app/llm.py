"""Text understanding: Claude when ANTHROPIC_API_KEY is set, otherwise Sarvam's LLM.

Claude reads text only, so speech-to-text always stays with Sarvam (sarvam.transcribe).
Every Claude call asks for JSON matching a schema (structured outputs), so replies always parse.
"""
from __future__ import annotations

import json
import threading

import anthropic

from . import config, sarvam

NO_KEY = "key not set: add ANTHROPIC_API_KEY or SARVAM_API_KEY to .env to enable this"

LANGUAGE_NAMES = {
    "en-IN": "English", "hi-IN": "Hindi", "te-IN": "Telugu", "ta-IN": "Tamil", "kn-IN": "Kannada",
    "ml-IN": "Malayalam", "mr-IN": "Marathi", "bn-IN": "Bengali", "gu-IN": "Gujarati", "pa-IN": "Punjabi",
    "od-IN": "Odia",
}


class ClaudeError(RuntimeError):
    pass


_client: anthropic.Anthropic | None = None
_lock = threading.Lock()


def _claude() -> anthropic.Anthropic:
    global _client
    with _lock:
        if _client is None:
            _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=60.0, max_retries=2)
    return _client


def provider() -> str | None:
    if config.claude_enabled():
        return "claude"
    if config.sarvam_enabled():
        return "sarvam"
    return None


def _claude_json(system: str, user: str, schema: dict, effort: str) -> dict:
    try:
        resp = _claude().messages.create(
            model=config.ANTHROPIC_MODEL,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
    except anthropic.AuthenticationError:
        raise ClaudeError("the Anthropic key was rejected; check ANTHROPIC_API_KEY in .env") from None
    except anthropic.RateLimitError:
        raise ClaudeError("too many requests; try again in a minute") from None
    except anthropic.APIStatusError as e:
        raise ClaudeError(f"{e.status_code}: {e.message}") from None
    except anthropic.APIConnectionError:
        raise ClaudeError("couldn't reach the Anthropic API; check the internet connection") from None
    if resp.stop_reason == "refusal":
        raise ClaudeError("Claude declined to answer this one")
    if resp.stop_reason == "max_tokens":
        raise ClaudeError("the reply was too long; try a shorter conversation")
    text = next((b.text for b in resp.content if b.type == "text"), "")
    return json.loads(text)


def chat_json(system: str, user: str, schema: dict, effort: str = "low", sarvam_max_tokens: int = 2000) -> dict:
    """A JSON reply from whichever LLM is configured."""
    if config.claude_enabled():
        return _claude_json(system, user, schema, effort)
    if config.sarvam_enabled():
        return sarvam.chat_json(system, user, max_tokens=sarvam_max_tokens)
    raise sarvam.KeyNotSet(NO_KEY)


# ---- translation ----------------------------------------------------------

TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {"lines": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
        "required": ["id", "text"], "additionalProperties": False}}},
    "required": ["lines"], "additionalProperties": False,
}


def translate_lines(lines: list[dict], target: str) -> dict[int, str]:
    """Translate transcript lines ({id, text}) with Claude, in batches. Returns {id: translation}."""
    lang = LANGUAGE_NAMES.get(target, target)
    system = (f"Translate each line of a spoken Indian conversation into simple, natural {lang}. "
              "Lines often mix Hindi, Telugu, Tamil and English. Keep people's names and numbers exactly. "
              "Translate every line; return each one with its id.")
    out: dict[int, str] = {}
    for i in range(0, len(lines), 60):
        batch = lines[i:i + 60]
        user = "\n".join(f"{ln['id']}: {ln['text']}" for ln in batch)
        res = _claude_json(system, user, TRANSLATE_SCHEMA, effort="low")
        valid = {ln["id"] for ln in batch}
        out.update({r["id"]: r["text"] for r in res.get("lines", []) if r.get("id") in valid})
    return out


# ---- voice commands -------------------------------------------------------

INTENTS = ["start", "stop", "demo", "addPerson", "people", "settings", "home", "name", "unknown"]

UNDERSTAND_SCHEMA = {
    "type": "object",
    "properties": {"intent": {"type": "string", "enum": INTENTS}, "name": {"type": "string"}},
    "required": ["intent", "name"], "additionalProperties": False,
}

UNDERSTAND_SYSTEM = """You understand short voice commands spoken to WhoSaid, an app that records a conversation and labels every line with who said it. People speak Indian English, Hindi, Telugu, Tamil, Kannada and other Indian languages, often mixed, in any script. Speech recognition may have misheard a word or two.
Pick the single intent that matches:
- start: start recording a conversation
- stop: stop the recording
- demo: open the sample conversation
- addPerson: register or save a new person's voice
- people: open the list of saved voices
- settings: open settings or change the app's language
- home: go back to the home screen
- name: the user is telling you a person's name ("This is Ramesh", "ye Ramesh hai", "idi Ramesh", "uska naam Priya hai")
- unknown: anything else
For "name", put the person's name in "name" in Latin letters with normal capitalisation, keeping titles like "Dr" (e.g. "Ramesh", "Dr Rao", "Lakshmi aunty" -> "Lakshmi"). Otherwise leave "name" empty."""


def understand(text: str, expect: str = "command") -> dict:
    hint = ("The app just asked \"Who is this?\" or \"What's their name?\", so a reply that is only a name "
            "means intent \"name\".\n" if expect == "name" else "")
    res = _claude_json(UNDERSTAND_SYSTEM, f"{hint}User said: {text}", UNDERSTAND_SCHEMA, effort="low")
    if res.get("intent") not in INTENTS:
        res["intent"] = "unknown"
    res["name"] = (res.get("name") or "").strip()[:60]
    return res
