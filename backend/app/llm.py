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


def _claude_json(system: str, user: str, schema: dict, effort: str, timeout: float | None = None) -> dict:
    try:
        client = _claude().with_options(timeout=timeout, max_retries=0) if timeout else _claude()
        resp = client.messages.create(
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
    try:
        return json.loads(text)
    except ValueError:   # a reply that is not JSON is a failure like any other: the caller goes on to its next choice
        raise ClaudeError("Claude's reply was not valid JSON") from None


def chat_json(system: str, user: str, schema: dict, effort: str = "low", sarvam_max_tokens: int = 2000,
              timeout: float | None = None) -> dict:
    """A JSON reply from whichever LLM is configured. `timeout`: seconds to wait for one reply (a service that
    takes the connection and never answers must not hold the fallback back for two minutes)."""
    if config.claude_enabled():
        return _claude_json(system, user, schema, effort, timeout)
    if config.sarvam_enabled():
        return sarvam.chat_json(system, user, max_tokens=sarvam_max_tokens, timeout=timeout or 120)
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

def understand(body: dict) -> dict:
    """What a spoken utterance means: rules first, then the model, with the screen and names as context.
    The work is in nlu.py; kept here so callers of llm.understand still find it."""
    from . import nlu
    return nlu.understand(body)
