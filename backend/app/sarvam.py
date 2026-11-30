"""Minimal Sarvam AI client (https://docs.sarvam.ai). Every call raises KeyNotSet without a key."""
from __future__ import annotations

import json
import re

import httpx

from . import config


class KeyNotSet(RuntimeError):
    def __init__(self, msg: str = "key not set: add SARVAM_API_KEY to .env to enable this"):
        super().__init__(msg)


class SarvamError(RuntimeError):
    pass


def _headers() -> dict:
    if not config.sarvam_enabled():
        raise KeyNotSet()
    return {"api-subscription-key": config.SARVAM_API_KEY}


def _check(r: httpx.Response) -> dict:
    if r.status_code >= 400:
        try:
            err = r.json().get("error", {})
            msg = f"{err.get('code', r.status_code)}: {err.get('message', r.text[:200])}"
        except ValueError:
            msg = f"HTTP {r.status_code}: {r.text[:200]}"
        raise SarvamError(msg)
    return r.json()


def transcribe(wav: bytes, language: str = "unknown") -> tuple[str, str | None]:
    """Speech to text for a clip of at most 30 s. Returns (transcript, language_code)."""
    r = httpx.post(
        f"{config.SARVAM_BASE_URL}/speech-to-text",
        headers=_headers(),
        files={"file": ("clip.wav", wav, "audio/wav")},
        data={"model": config.SARVAM_STT_MODEL, "mode": "transcribe", "language_code": language},
        timeout=60,
    )
    body = _check(r)
    return (body.get("transcript") or "").strip(), body.get("language_code")


def translate(text: str, source: str, target: str) -> str:
    if not text.strip():
        return ""
    if source == target:
        return text
    r = httpx.post(
        f"{config.SARVAM_BASE_URL}/translate",
        headers=_headers(),
        json={"input": text[:1000], "source_language_code": source or "auto",
              "target_language_code": target, "model": config.SARVAM_TRANSLATE_MODEL},
        timeout=60,
    )
    return _check(r).get("translated_text", "")


def chat_json(system: str, user: str, max_tokens: int = 2000) -> dict:
    """Ask the LLM for a JSON object. Tolerates code fences and stray text around the JSON."""
    r = httpx.post(
        f"{config.SARVAM_BASE_URL}/v1/chat/completions",
        headers=_headers(),
        json={
            "model": config.SARVAM_LLM_MODEL,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "reasoning_effort": "low",
            "response_format": {"type": "json_object"},
        },
        timeout=120,
    )
    content = _check(r)["choices"][0]["message"].get("content") or ""
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise SarvamError("LLM did not return JSON")
    return json.loads(match.group(0))
