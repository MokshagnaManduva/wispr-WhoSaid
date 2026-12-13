"""Minimal Sarvam AI client (https://docs.sarvam.ai). Every call raises KeyNotSet without a key."""
from __future__ import annotations

import base64
import json
import random
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from . import config


class KeyNotSet(RuntimeError):
    def __init__(self, msg: str = "key not set: add SARVAM_API_KEY to .env to enable this"):
        super().__init__(msg)


class SarvamError(RuntimeError):
    """`status` is the HTTP status of Sarvam's reply, or None when there was no reply (timeout, dropped)."""

    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


class SarvamUnreachable(SarvamError):
    """No way through to Sarvam: no internet, DNS, refused, or a Wi-Fi sign-in page answering in its place.
    Unlike a slow or failed reply, the next request will fail the same way, so callers stop asking instead
    of waiting on every line."""


class SarvamRefused(SarvamError):
    """Sarvam answered, and turned the key down: unknown key (403) or no credit left (402). Asking again
    changes nothing until the key or the balance is fixed."""


# Seconds to wait for a connection to open. The default would be the whole request timeout (60 s and more):
# on Wi-Fi that is joined but passes no traffic, every line would wait that long before giving up.
CONNECT_TIMEOUT = 5.0
# After a failed connection, the quick calls (spoken replies, translation, summaries, commands) fail at once
# for this long instead of each waiting CONNECT_TIMEOUT. Any reply from Sarvam ends it early.
DOWN_SECONDS = 10.0
# A spoken reply is made in 1 to 2.5 s. Past this it is not coming: the reply is shown as text instead (it was
# 90 s, and the app sat in "speaking" for a minute and a half when the service stalled).
TTS_TIMEOUT = 15.0
# After a call timed out, the background check may look again this soon.
PROBE_AFTER_TIMEOUT = 20.0
REFUSED_CODES = {"insufficient_quota_error", "invalid_api_key_error", "seat_budget_exhausted_error"}
_down_until = 0.0


def _timeout(total: float) -> httpx.Timeout:
    return httpx.Timeout(total, connect=CONNECT_TIMEOUT)


def _mark_down() -> None:
    global _down_until
    _down_until = time.monotonic() + DOWN_SECONDS
    _note("unreachable")


def _mark_up() -> None:
    global _down_until
    _down_until = 0.0


# What the last call to Sarvam showed, for the note on Home and in Settings (GET /api/status): "ok", "refused"
# (the key was turned down: unknown key, or no credit left), "unreachable", or "unknown" before any call.
_last = {"state": "unknown", "why": ""}


def _note(state: str, why: str = "") -> None:
    _last.update(state=state, why=why)


def state() -> tuple[str, str]:
    """(state, a plain sentence about it; empty when there is nothing to say)."""
    if not config.sarvam_enabled():
        return "unknown", ""
    st, why = _last["state"], _last["why"]
    if st == "refused":
        if "quota" in why or "credit" in why.lower():
            return st, ("Sarvam says this key has no credit left, so WhoSaid is running on this computer. Voices, names, "
                        "words (English, Hindi, Telugu), English and summaries still work; spoken replies and full "
                        "answers are paused until credit is added (dashboard.sarvam.ai, Billing).")
        return st, ("Sarvam did not accept this key, so WhoSaid is running on this computer. Check SARVAM_API_KEY; "
                    "voices, names, words (English, Hindi, Telugu), English and summaries still work meanwhile.")
    if st == "unreachable":
        return st, ("Sarvam can't be reached right now (no internet?), so WhoSaid is running on this computer. "
                    "Voices, names, words (English, Hindi, Telugu), English and summaries still work.")
    return st, ""


def _fail_fast() -> None:
    if time.monotonic() < _down_until:
        raise SarvamUnreachable("no answer from Sarvam a moment ago; not asking again yet")


def _no_answer(e: httpx.TransportError) -> SarvamError:
    """The error for a request that got no reply. A connection that never opened means Sarvam can't be reached."""
    if isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout)):
        _mark_down()
        return SarvamUnreachable(f"no answer from Sarvam ({type(e).__name__})")
    if isinstance(e, httpx.TimeoutException):
        # The connection opened and nothing came back (Wi-Fi that is joined but dead, a stalled service). The
        # quick calls then fail at once for a while, spoken commands are heard on this computer, and the
        # background check is allowed to look again soon instead of in two minutes.
        global _probed_at
        _mark_down()
        _probed_at = min(_probed_at, time.monotonic() - PROBE_EVERY + PROBE_AFTER_TIMEOUT)
        return SarvamUnreachable(f"no answer from Sarvam ({type(e).__name__})")
    return SarvamError(f"no answer from Sarvam ({type(e).__name__})")


def _headers() -> dict:
    if not config.sarvam_enabled():
        raise KeyNotSet()
    return {"api-subscription-key": config.SARVAM_API_KEY}


def _check(r: httpx.Response) -> dict:
    try:
        body = r.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        if r.status_code >= 500:
            raise SarvamError(f"HTTP {r.status_code}: {r.text[:200]}", r.status_code)
        # Sarvam always answers in JSON. A web page here is something in between answering in its place,
        # usually a Wi-Fi sign-in page: the internet is not really there yet.
        _mark_down()
        raise SarvamUnreachable("the reply didn't come from Sarvam (is a Wi-Fi sign-in page in the way?)")
    _mark_up()
    if r.status_code >= 400:
        err = body.get("error")
        err = err if isinstance(err, dict) else {}
        code = err.get("code", r.status_code)
        msg = f"{code}: {err.get('message', r.text[:200])}"
        if r.status_code in (401, 402) or code in REFUSED_CODES:
            _note("refused", msg)
            raise SarvamRefused(msg, r.status_code)
        raise SarvamError(msg, r.status_code)
    _note("ok")
    return body


# ---- retries: short outages and rate limits are retried quietly ----

TRIES = 3            # attempts in all, then the error is raised
BACKOFF = 1.0        # seconds before the 2nd try; doubles each time (plus a little jitter)
MAX_WAIT = 30.0      # never wait longer than this, whatever Retry-After says
RETRY_STATUS = {429, 500, 502, 503, 504}
_transport: httpx.BaseTransport | None = None  # tests put an httpx.MockTransport here
_sleep = time.sleep


PROBE_EVERY = 120.0   # seconds between checks while Sarvam's state is unknown or bad
_probed_at = 0.0


def probe_soon() -> None:
    """Ask Sarvam one tiny thing in the background when nothing is known about it yet, or the last call was
    refused or got no connection, and it hasn't been asked for PROBE_EVERY seconds. So the note on Home is
    right from the start, and goes away within two minutes of credit being added."""
    global _probed_at
    if not config.sarvam_enabled() or _last["state"] == "ok" or time.monotonic() - _probed_at < PROBE_EVERY:
        return
    _probed_at = time.monotonic()

    def run() -> None:
        try:
            with httpx.Client(transport=_transport) as client:
                r = client.post(f"{config.SARVAM_BASE_URL}/v1/chat/completions", headers=_headers(),
                                json={"model": config.SARVAM_LLM_MODEL, "max_tokens": 1,
                                      "messages": [{"role": "user", "content": "ok"}]}, timeout=_timeout(15))
            _check(r)
        except httpx.TransportError as e:
            _no_answer(e)
        except Exception:  # noqa: BLE001 - a check must never raise; _check has already noted what it saw
            pass

    threading.Thread(target=run, daemon=True).start()


def _retry_after(r: httpx.Response) -> float | None:
    """Retry-After in seconds (a number or an HTTP date), if the server sent one."""
    value = (r.headers.get("retry-after") or "").strip()
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            return max(0.0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError):
            return None


def _post_with_retry(url: str, tries: int = TRIES, **kwargs) -> httpx.Response:
    """POST, retrying on 429, 5xx, timeouts and dropped connections with exponential backoff.
    Other errors (400, 402, 403…) are returned at once: trying again wouldn't change them. A request that
    got no reply at all is tried twice at most: a third wait on a dead or crawling connection only delays
    the fallback."""
    for attempt in range(1, tries + 1):
        try:
            with httpx.Client(transport=_transport) as client:
                r = client.post(url, **kwargs)
        except httpx.TransportError:  # timeouts, refused or dropped connections
            if attempt >= min(tries, 2):
                raise
            wait = BACKOFF * 2 ** (attempt - 1)
        else:
            if r.status_code not in RETRY_STATUS or attempt == tries or _refused(r):
                return r
            wait = _retry_after(r)
            if wait is None:
                wait = BACKOFF * 2 ** (attempt - 1)
        _sleep(min(MAX_WAIT, wait) + random.uniform(0, 0.25))
    raise AssertionError("unreachable")


def _refused(r: httpx.Response) -> bool:
    """A 429 that waiting won't clear (the seat's budget is used up)."""
    try:
        return r.json()["error"]["code"] in REFUSED_CODES
    except (ValueError, KeyError, TypeError):
        return False


STT_TIMEOUT = 25.0   # a clip of at most 30 s comes back in 1 to 3 s; past this the connection is crawling


def _stt(wav: bytes, language: str, mode: str = "transcribe", tries: int = TRIES,
         total: float | None = None) -> dict:
    """One /speech-to-text call. Returns Sarvam's reply (transcript, language_code, language_probability)."""
    try:
        r = _post_with_retry(
            f"{config.SARVAM_BASE_URL}/speech-to-text",
            tries=tries,
            headers=_headers(),
            files={"file": ("clip.wav", wav, "audio/wav")},
            data={"model": config.SARVAM_STT_MODEL, "mode": mode, "language_code": language},
            timeout=_timeout(STT_TIMEOUT if total is None else total),   # read at call time: tests change it
        )
    except httpx.TransportError as e:
        raise _no_answer(e) from None
    return _check(r)


def transcribe(wav: bytes, language: str = "unknown", tries: int = TRIES) -> tuple[str, str | None]:
    """Speech to text for a clip of at most 30 s. Returns (transcript, language_code).
    Always really asks, even just after a failed connection: the recording pipeline has its own breaker."""
    body = _stt(wav, language, tries=tries)
    return (body.get("transcript") or "").strip(), body.get("language_code")


# ---- short clips: spoken commands and questions (/api/stt) ----

# The letters each language is written in. Text in a language may also hold Latin letters (English words).
SCRIPT = {"en": "LATIN", "hi": "DEVANAGARI", "mr": "DEVANAGARI", "ne": "DEVANAGARI", "kok": "DEVANAGARI",
          "mai": "DEVANAGARI", "doi": "DEVANAGARI", "sa": "DEVANAGARI", "te": "TELUGU", "ta": "TAMIL",
          "kn": "KANNADA", "bn": "BENGALI", "as": "BENGALI", "gu": "GUJARATI", "ml": "MALAYALAM", "od": "ORIYA",
          "or": "ORIYA", "pa": "GURMUKHI", "ur": "ARABIC", "ks": "ARABIC", "sd": "ARABIC"}
_short_mode_ok = True   # False once Sarvam turns STT_SHORT_MODE down (400/422): plain "transcribe" from then on


def scripts_in(text: str) -> set[str]:
    """The scripts of the letters in text ("LATIN", "TELUGU"...). Digits, marks and punctuation don't count."""
    return {unicodedata.name(ch, "?").split()[0] for ch in text or "" if ch.isalpha()}


def script_ok(text: str, language: str | None) -> bool:
    """True when every letter is Latin or in the language's own script. English written in Telugu letters, or a
    Kannada word in Telugu letters, is not."""
    own = SCRIPT.get((language or "").split("-")[0].lower())
    return own is not None and scripts_in(text) <= {"LATIN", own}


def _short_call(wav: bytes, language: str, mode: str) -> dict:
    global _short_mode_ok
    if mode == config.STT_SHORT_MODE and not _short_mode_ok:
        mode = "transcribe"
    try:
        return _stt(wav, language, mode, tries=1, total=config.STT_SHORT_TIMEOUT)
    except SarvamError as e:
        if mode != config.STT_SHORT_MODE or mode == "transcribe" or e.status not in (400, 422):
            raise
        # The mode (or its pairing with this language) was turned down: never ask for it again in this process.
        _short_mode_ok = False
        return _stt(wav, language, "transcribe", tries=1, total=config.STT_SHORT_TIMEOUT)


def hear_short(wav: bytes, hint: str = "unknown") -> dict:
    """Words for a short spoken command or question, in a form the app can use.

    hint is the UI language ("hi-IN"...) or "unknown". Two calls in parallel:
    - main: STT_SHORT_MODE ("codemix": English words in Latin letters, Indian words in their own script), with the
      UI language when it is an Indian one (Sarvam's advice: give the language when known; on short clips the guess
      is often a neighbour, Odia for Bengali), else with "unknown";
    - english: mode "translate", always English (when STT_SHORT_ENGLISH is on).
    The main text is used when its letters fit its language and, when guessed, that language is English, the UI
    language or one of STT_SHORT_LANGS. Otherwise the English one is used. With an English UI, an answer in Indian
    letters also gives way to the English one: the user reads English.
    Returns {text, language, english, alternatives, detail}. Raises SarvamError when the main call fails and there
    is no English one to stand in (the caller then hears it on this computer)."""
    _headers()   # KeyNotSet before any thread starts
    _fail_fast()   # Sarvam didn't answer a moment ago: go straight to the models on this computer
    hint = hint if hint and hint != "unknown" else "unknown"
    base = hint.split("-")[0].lower()
    fixed = hint != "unknown" and base != "en"
    main_lang = hint if fixed else "unknown"
    with ThreadPoolExecutor(2) as ex:
        main_f = ex.submit(_short_call, wav, main_lang, config.STT_SHORT_MODE)
        en_f = ex.submit(_short_call, wav, "unknown", "translate") if config.STT_SHORT_ENGLISH else None
        main_err = en_err = None
        try:
            main = main_f.result()
        except SarvamError as e:
            main, main_err = None, e
        try:
            en = en_f.result() if en_f else None
        except SarvamError as e:
            en, en_err = None, e
    if main is None and en is None:
        raise main_err or en_err
    english = ((en or {}).get("transcript") or "").strip()
    detail = {"mode": config.STT_SHORT_MODE if _short_mode_ok else "transcribe", "asked": main_lang}
    if main is not None:
        text = (main.get("transcript") or "").strip()
        lang = hint if fixed else main.get("language_code")
        detail.update(heard=text, detected=main.get("language_code"), probability=main.get("language_probability"))
        trusted = {"en-IN", *config.STT_SHORT_LANGS} | ({hint} if hint != "unknown" else set())
        ok = bool(text) and script_ok(text, lang) and (fixed or lang in trusted)
        if ok and base == "en" and english and scripts_in(text) - {"LATIN"}:
            ok = False   # English UI: the user reads English
        if not text:   # nothing heard is nothing heard, whatever the English call made of it
            return {"text": "", "language": lang, "english": "", "alternatives": [], "detail": detail}
        if ok:
            alts = [english] if english and english.lower() != text.lower() else []
            return {"text": text, "language": lang, "english": english or (text if lang == "en-IN" else ""),
                    "alternatives": alts, "detail": detail}
        detail["used"] = "english"
        alts = [text]
    else:
        detail.update(main_error=str(main_err)[:200], used="english")
        alts = []
    return {"text": english, "language": "en-IN" if english else None, "english": english,
            "alternatives": alts, "detail": detail}


def translate(text: str, source: str, target: str) -> str:
    if not text.strip():
        return ""
    if source == target:
        return text
    headers = _headers()
    _fail_fast()
    try:
        with httpx.Client(transport=_transport) as client:
            r = client.post(
                f"{config.SARVAM_BASE_URL}/translate",
                headers=headers,
                json={"input": text[:1000], "source_language_code": source or "auto",
                      "target_language_code": target, "model": config.SARVAM_TRANSLATE_MODEL},
                timeout=_timeout(20),
            )
    except httpx.TransportError as e:  # no internet, timeout: the caller falls back to the model on this computer
        raise _no_answer(e) from None
    return _check(r).get("translated_text", "")


def tts(text: str, language_code: str, pace: float = 1.0, model: str | None = None,
        speaker: str | None = None) -> bytes:
    """Text to speech with Bulbul. Returns MP3 bytes (the API sends base64 in `audios`)."""
    headers = _headers()
    _fail_fast()
    try:
        with httpx.Client(transport=_transport) as client:
            r = client.post(
                f"{config.SARVAM_BASE_URL}/text-to-speech",
                headers=headers,
                json={"text": text[:2500], "language_code": language_code, "model": model or config.SARVAM_TTS_MODEL,
                      "speaker": speaker or config.SARVAM_TTS_SPEAKER or config.TTS_FALLBACK_SPEAKER,
                      "pace": pace, "output_audio_codec": "mp3"},
                timeout=_timeout(TTS_TIMEOUT),
            )
    except httpx.TransportError as e:  # the app then shows the reply as text
        raise _no_answer(e) from None
    audio = "".join(_check(r).get("audios") or [])
    if not audio:
        raise SarvamError("no audio in the reply")
    return base64.b64decode(audio)


def chat_json(system: str, user: str, max_tokens: int = 2000, timeout: float = 120, effort: str = "low") -> dict:
    """Ask the LLM for a JSON object. Tolerates code fences and stray text around the JSON."""
    headers = _headers()
    for attempt in (1, 2):   # the model now and then sends broken JSON; asking again usually fixes it
        _fail_fast()
        try:
            r = _chat_post(headers, system, user, max_tokens, timeout, effort)
        except httpx.TransportError as e:
            raise _no_answer(e) from None
        try:
            content = _check(r)["choices"][0]["message"].get("content") or ""
            out = json.loads(re.search(r"\{.*\}", content, re.S).group(0))
            if isinstance(out, dict):
                return out
        except (AttributeError, KeyError, IndexError, TypeError, ValueError):
            pass
    raise SarvamError("the language model's reply was not valid JSON")


def _chat_post(headers: dict, system: str, user: str, max_tokens: int, timeout: float,
               effort: str = "low") -> httpx.Response:
    with httpx.Client(transport=_transport) as client:
        return client.post(
            f"{config.SARVAM_BASE_URL}/v1/chat/completions",
            headers=headers,
            json={
                "model": config.SARVAM_LLM_MODEL,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": 0.2,
                "max_tokens": max_tokens,
                "reasoning_effort": effort,
                "response_format": {"type": "json_object"},
            },
            timeout=_timeout(timeout),
        )
