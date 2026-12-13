"""Speech to text on this computer: no key, no internet. The last fallback, used only when Sarvam can't write the
words (no key, or no internet).

Models (`models/stt/<lang>/`, see backend/get_stt_models.py), run with onnx-asr on onnxruntime, all CTC with the same
loader:
- Hindi and Telugu: AI4Bharat IndicConformer (large), one int8 ONNX file per language (OpenVoiceOS export, MIT).
- English: NVIDIA parakeet-tdt_ctc-110m, CTC branch, int8 (sherpa-onnx export, CC-BY-4.0). It writes punctuation and
  capitals, and writes nothing at all on silence or plain noise.
They are much rougher than Sarvam (12 Dec trials: about 1 character in 6 wrong for Hindi and Telugu in a quiet room;
English 13% of words wrong on read Indian English, 23% on Indian lecture speech), so:
- every line gets a confidence (the mean log-probability of its tokens) and a line below LOCAL_STT_MIN_CONF
  (English: LOCAL_STT_EN_MIN_CONF) is left without words, exactly like a line Sarvam failed on: a wrong word shown
  confidently is worse than none;
- the lines it writes are flagged `stt_offline` and are sent to Sarvam again once it can be reached.

No model detects the language, and the Indic models write English as Hindi or Telugu letters with high confidence
("సో ద డెర్ దఫర్డ్ ఇజ్ ఫాయడే"). So the language is decided from the models' own confidence, on the conversation's three
longest turns (the first 12 s of each), every model loaded and freed in turn:
1. English, if the English model scores at least LOCAL_STT_EN_MIN_CONF and is not clearly less sure than the best
   Indic model (12 Dec: 31 of 31 English conversations, 0 of 25 Hindi/Telugu ones, code-mixed included). Every line
   then goes to the English model only, so Hindi or Telugu letters never stand for English.
2. Otherwise Hindi or Telugu, whichever is surer (right on 65 of 65 turns of 2 s or more), unless even the better one
   scores below LOCAL_STT_LANG_FLOOR: then it sounds like another language and nothing is written.
3. In a Hindi or Telugu conversation each line is also heard by the English model: a line the English model is sure
   of and about as sure as the Indic one is written in English (someone speaking English in a Hindi meeting); a line
   that leans English but not clearly is left empty. Code-mixed Hinglish or Tenglish lines stay with the Indic model,
   English words in the Indian script, the way that model was trained.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import numpy as np

from . import audio, config

log = logging.getLogger("whosaid.localstt")

MODEL_DIR = config.MODELS_DIR / "stt"
FILES = ("model.int8.onnx", "vocab.txt", "config.json")
MODEL_NAME = "IndicConformer"
EN_MODEL_NAME = "Parakeet CTC 110M"
EN = "en"
SR = 16000
# Longer turns are cut at a quiet point: past ~20 s in one piece the model drops the first half of the turn.
MAX_PIECE_S = 12.0
MIN_PIECE = SR // 10      # pieces under 0.1 s are skipped (nothing to read in them)
PROBE_TURNS = 3           # turns used to pick the conversation's language

_lock = threading.RLock()   # one job at a time: the model is loaded for the job and freed after it
_importable: bool | None = None


def languages() -> list[str]:
    """Language codes ("en", "hi", "te") whose model files are all present under MODELS_DIR/stt/<lang>/."""
    if not MODEL_DIR.is_dir():
        return []
    return sorted(d.name for d in MODEL_DIR.iterdir() if d.is_dir() and all((d / f).exists() for f in FILES))


def available() -> bool:
    """True when LOCAL_STT is on, at least one language's model is there and onnx-asr imports."""
    global _importable
    if not config.LOCAL_STT or not languages():
        return False
    if _importable is None:
        try:
            import onnx_asr  # noqa: F401
            import onnxruntime  # noqa: F401
            _importable = True
        except Exception:  # noqa: BLE001 - a missing or broken wheel just means no offline speech-to-text
            log.warning("offline speech-to-text is off: onnx-asr or onnxruntime can't be imported")
            _importable = False
    return _importable


def _load(lang: str):
    import onnx_asr
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = config.VOICE_THREADS
    so.inter_op_num_threads = 1
    return onnx_asr.load_model("nemo-conformer-ctc", path=str(MODEL_DIR / lang), quantization="int8",
                               sess_options=so).with_timestamps()   # with_timestamps: gives token log-probs


def split_quiet(x: np.ndarray, max_s: float = MAX_PIECE_S) -> list[np.ndarray]:
    """Pieces of at most max_s seconds, each too-long piece cut at its quietest moment (0.3 s of 20 ms frames,
    smoothed) inside its middle 40%, so a cut falls between words and not across one."""
    if len(x) <= max_s * SR:
        return [x]
    frame = SR // 50
    n = len(x) // frame
    e = np.sqrt((x[: n * frame].reshape(n, frame) ** 2).mean(axis=1))
    e = np.convolve(e, np.ones(15) / 15, mode="same")
    lo, hi = int(n * 0.3), int(n * 0.7)
    cut = (lo + int(np.argmin(e[lo:hi]))) * frame
    return split_quiet(x[:cut], max_s) + split_quiet(x[cut:], max_s)


def _recognize(model, samples: np.ndarray) -> tuple[str, float | None]:
    """(words, confidence) for one turn. Confidence = mean log-probability of every token the model wrote,
    None when it wrote nothing."""
    texts, lps = [], []
    for piece in split_quiet(np.ascontiguousarray(samples, dtype=np.float32)):
        if len(piece) < MIN_PIECE:
            continue
        r = model.recognize(piece, sample_rate=SR)
        if r.text.strip():
            texts.append(r.text.strip())
            lps += list(r.logprobs or [])
    return " ".join(texts), (float(np.mean(lps)) if lps else None)


def _sure(conf: float | None) -> float:
    return -99.0 if conf is None else conf   # nothing heard counts as very unsure


def _hear_all(lang: str, pieces: list[np.ndarray]) -> list[tuple[str, float | None]]:
    """(words, confidence) for every piece with one language's model, loaded for this and freed after."""
    model = _load(lang)
    out = [_recognize(model, p) for p in pieces]
    del model
    return out


def pick_language(turns: list[np.ndarray]) -> tuple[str | None, dict[str, float]]:
    """The conversation's language: "en", "hi", "te", or None when it sounds like none of them (see the module
    docstring). Scored on the three longest turns (the first 12 s of each); each model is loaded, used and freed in
    turn, so only one is in memory at a time. Also returns each language's score (mean confidence on those turns)."""
    langs = languages()
    probe = [t[: int(MAX_PIECE_S * SR)] for t in sorted(turns, key=len, reverse=True)[:PROBE_TURNS]]
    scores = {}
    with _lock:
        for lang in langs:
            scores[lang] = round(float(np.mean([_sure(c) for _, c in _hear_all(lang, probe)])), 3)
            log.info("language check: %s scored %.2f", lang, scores[lang])
    indic = {k: v for k, v in scores.items() if k != EN}
    best = max(indic, key=indic.get) if indic else None
    best_score = indic[best] if best else -99.0
    en = scores.get(EN)
    if en is not None and en >= config.LOCAL_STT_EN_MIN_CONF and en > best_score - config.LOCAL_STT_EN_MARGIN:
        return EN, scores
    if best and best_score >= config.LOCAL_STT_LANG_FLOOR:
        return best, scores
    return None, scores


def transcribe_turns(samples_or_path, turns: list[tuple[float, float]]) -> dict:
    """Words for each (start, end) turn of one recording.
    Returns {"lines": [(text, language code like "hi-IN", confidence) per turn], "language": the conversation's
    ("hi-IN", "te-IN", "en-IN" or None), "skipped": "language" when it sounded like none of them (every line empty),
    "english": lines written in English, "unsure_language": lines left empty because they leaned English but not
    clearly, "scores": each language's score, "model": what wrote the words}.
    A line's text is "" when the model heard nothing or is unsure: those lines must stay without words."""
    samples = audio.load(Path(samples_or_path)) if isinstance(samples_or_path, (str, Path)) else samples_or_path
    pieces = [samples[max(0, int(a * SR)): int(b * SR)] for a, b in turns]
    out = {"lines": [], "language": None, "skipped": None, "english": 0, "unsure_language": 0, "scores": {},
           "model": None}
    if not pieces:
        return out
    with _lock:
        drop_warm()   # the short-clip models would add to this job's: free them first
        lang, out["scores"] = pick_language(pieces)
        if lang is None:
            out.update(skipped="language", lines=[("", None, None) for _ in pieces])
        elif lang == EN:
            for text, conf in _hear_all(EN, pieces):
                ok = bool(text) and conf is not None and conf >= config.LOCAL_STT_EN_MIN_CONF
                out["lines"].append((text if ok else "", "en-IN", conf))
                out["english"] += ok
            out.update(language="en-IN", model=EN_MODEL_NAME)
        else:
            heard = _hear_all(lang, pieces)
            english = _hear_all(EN, pieces) if EN in languages() else [("", None)] * len(pieces)
            for (text, conf), (en_text, en_conf) in zip(heard, english):
                leans_english = en_text and _sure(en_conf) > _sure(conf) - config.LOCAL_STT_EN_MARGIN
                if leans_english and en_conf >= config.LOCAL_STT_EN_MIN_CONF:
                    out["lines"].append((en_text, "en-IN", en_conf))
                    out["english"] += 1
                elif leans_english:
                    out["lines"].append(("", f"{lang}-IN", conf))
                    out["unsure_language"] += 1
                elif text and conf is not None and conf >= config.LOCAL_STT_MIN_CONF:
                    out["lines"].append((text, f"{lang}-IN", conf))
                else:
                    out["lines"].append(("", f"{lang}-IN", conf))
            out.update(language=f"{lang}-IN",
                       model=MODEL_NAME + (f" + {EN_MODEL_NAME}" if out["english"] else ""))
        _give_back_memory()   # each model is ~520 MB while loaded; loading takes under half a second
    return out


# Models kept in memory after a spoken command, so the next one (they come in runs: name, yes, I agree) is heard in
# about 0.2 s instead of about 1 s. 12 Dec, in the image: English + Hindi + Telugu loaded = 760 MB for the process;
# loading each takes about 0.26 s, hearing a 2 s clip 0.04-0.10 s once loaded. Freed LOCAL_STT_WARM_SECONDS after the
# last command, and at once when a recording needs the models (transcribe_turns), so the two never add up.
_warm: dict[str, object] = {}
_warm_until = 0.0
_reaper: threading.Timer | None = None


def _short_model(lang: str):
    """The model for a short clip: the warm one, or loaded now (and kept when LOCAL_STT_WARM_SECONDS > 0)."""
    if lang in _warm:
        return _warm[lang]
    model = _load(lang)
    if config.LOCAL_STT_WARM_SECONDS > 0:
        _warm[lang] = model
    return model


def _keep_warm() -> None:
    global _warm_until, _reaper
    if not _warm:
        return
    _warm_until = time.monotonic() + config.LOCAL_STT_WARM_SECONDS
    if _reaper is None:
        _reaper = threading.Timer(config.LOCAL_STT_WARM_SECONDS + 1, _reap)
        _reaper.daemon = True
        _reaper.start()


def _reap() -> None:
    global _reaper
    with _lock:
        _reaper = None
        left = _warm_until - time.monotonic()
        if left > 0 and _warm:   # used again since: look again later
            _reaper = threading.Timer(left + 1, _reap)
            _reaper.daemon = True
            _reaper.start()
            return
        drop_warm()


def drop_warm() -> None:
    """Free the models kept for short clips."""
    with _lock:
        if _warm:
            _warm.clear()
            _give_back_memory()
            log.info("short-clip speech models freed")


def hear_short(samples: np.ndarray, hint: str = "unknown") -> dict:
    """Words for one short spoken command or question (/api/stt), when Sarvam can't be used.

    Not the whole-recording rule: on a 1-3 s clip the Indian models write English ("yes", "This is Ramesh") in their
    own letters with more confidence than the English model has, so English wins here on its own score:
    - English when the English model scores at least LOCAL_STT_EN_MIN_CONF, or at least LOCAL_STT_SHORT_EN_FAIR while
      no Indian model is sure (best below LOCAL_STT_SHORT_INDIC_SURE);
    - otherwise the surer Indian model's words, if it scores at least LOCAL_STT_MIN_CONF;
    - otherwise nothing ("say it again").
    hint is the UI language. "hi-IN" or "te-IN": only that Indian model is tried (a Hindi user gets Devanagari, never
    Telugu letters). Another Indian language (Tamil, Kannada...): no Indian model is tried, because these models write
    those languages in Telugu or Devanagari letters with high confidence; only clear English is written.
    English or "unknown": Hindi and Telugu are both tried.
    Returns {text, language, confidence, english (the English model's words when it scored at least
    LOCAL_STT_EN_MIN_CONF, or when they were taken), alternatives (every other model's words that scored at least
    LOCAL_STT_MIN_CONF, surest first: the understanding step can read English written in Indian letters), scores}."""
    have = languages()
    base = (hint or "unknown").split("-")[0].lower()
    indic = [lg for lg in have if lg != EN and (base in ("unknown", EN) or lg == base)]
    heard: dict[str, tuple[str, float | None]] = {}
    # A whole recording being written holds the same lock for as long as it takes (tens of seconds). A spoken
    # command must not wait behind it: give up after 2 s, and the browser's own words are used instead.
    if not _lock.acquire(timeout=2):
        return {"text": "", "language": None, "confidence": None, "english": "", "alternatives": [], "scores": {},
                "busy": True}
    try:
        for lang in ([EN] if EN in have else []) + indic:
            model = _short_model(lang)
            heard[lang] = _recognize(model, samples)
            del model
        if _warm:
            _keep_warm()
        else:
            _give_back_memory()
    finally:
        _lock.release()
    out = {"text": "", "language": None, "confidence": None, "english": "", "alternatives": [],
           "scores": {k: (round(c, 3) if c is not None else None) for k, (_, c) in heard.items()}}
    en_text, en_conf = heard.get(EN, ("", None))
    best = max(indic, key=lambda lg: _sure(heard[lg][1])) if indic else None
    best_conf = _sure(heard[best][1]) if best else -99.0
    if en_text and (_sure(en_conf) >= config.LOCAL_STT_EN_MIN_CONF or (
            _sure(en_conf) >= config.LOCAL_STT_SHORT_EN_FAIR and best_conf < config.LOCAL_STT_SHORT_INDIC_SURE)):
        out.update(text=en_text, language="en-IN", confidence=en_conf, english=en_text)
    elif best and heard[best][0] and best_conf >= config.LOCAL_STT_MIN_CONF:
        out.update(text=heard[best][0], language=f"{best}-IN", confidence=best_conf)
    if en_text and _sure(en_conf) >= config.LOCAL_STT_EN_MIN_CONF:
        out["english"] = en_text
    others = sorted(((c, t) for lg, (t, c) in heard.items()
                     if t and t != out["text"] and _sure(c) >= config.LOCAL_STT_MIN_CONF), reverse=True)
    out["alternatives"] = [t for _, t in others]
    return out


def _give_back_memory() -> None:
    """Freed model memory stays with the process unless the C allocator is asked to return it (measured in the
    image: 231 MB resident after a job without this, 93 MB with it). Linux with glibc only; elsewhere a no-op."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:  # noqa: BLE001 - not glibc (macOS, musl): nothing to do
        pass
