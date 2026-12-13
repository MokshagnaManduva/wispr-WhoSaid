"""Short spoken commands and questions (/api/stt): how usable is the text that comes back?

Runs inside the image on a folder of short clips with a manifest.json: [{file, text, language, kind, voice, source,
accept, name}] (16 kHz mono WAV; `accept` = other spellings that count as right, `name` = forms of a name that must
survive). For each clip it prints what was said and what came back, then a summary per group (English, Hindi, Telugu,
code-mixed, names, fillers, other Indian languages; real and synthetic clips apart): clips with usable text, clips in
the wrong script (letters that are neither Latin nor the spoken language's own), empty answers, median time.

Usable: not empty (fillers may be empty), no wrong-script letters, within 40% character error (50% for real speech)
of the text or one of its accepted spellings, and every name kept.

Three ways to run it:
  --offline    the models on this computer (localstt.hear_short), no key, nothing spent. The models stay warm
               between clips as in the app (the first clip pays the loading); --cold loads them for every clip.
  --selftest   the Sarvam path's choices against a fake Sarvam (no key, no network): wrong-script answers, untrusted
               language guesses, a mode Sarvam turns down, no credit.
  (default)    Sarvam, as /api/stt calls it (sarvam.hear_short). SPENDS CREDIT: two calls per clip. Every reply is
               cached in --cache, so a rerun is free; without --budget SECONDS nothing new is sent (it says how
               much audio a run would send). Stops at the first HTTP 402.

  --hint true|unknown|en-IN|hi-IN...   the UI language sent with each clip ("true": the clip's own language)

    docker run --rm -v "$PWD/backend/app:/app/app:ro" -v "$PWD/scripts:/app/scripts:ro" -v CORPUS:/c:ro \\
        -v SCRATCH:/w whosaid:latest python /app/scripts/stt_short_test.py /c --offline
    docker run --rm --env-file .env ... whosaid:latest python /app/scripts/stt_short_test.py /c --cache /w/c.json \\
        --budget 120
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import time
import unicodedata
import wave
from pathlib import Path

import httpx

here = Path(__file__).resolve().parent
sys.path.insert(0, next((str(c) for c in (here.parent / "backend", here.parent, Path("/app"))
                         if (c / "app" / "main.py").exists()), "/app"))

NATIVE = {"en": "LATIN", "hi": "DEVANAGARI", "mr": "DEVANAGARI", "te": "TELUGU", "ta": "TAMIL", "kn": "KANNADA",
          "bn": "BENGALI", "gu": "GUJARATI", "ml": "MALAYALAM", "od": "ORIYA", "pa": "GURMUKHI"}


# ---- scoring ----

def scripts(text):
    return {unicodedata.name(ch, "?").split()[0] for ch in text or "" if ch.isalpha()}


def wrong_script(text, lang):
    return bool(scripts(text) - {"LATIN", NATIVE.get(lang[:2], "LATIN")})


def words(text):
    text = re.sub(r"\([^)]*\)|<[^>]*>|\[[^\]]*\]", "", text or "")
    text = unicodedata.normalize("NFC", text).lower().replace("-", " ")
    return "".join(ch for ch in text if unicodedata.category(ch)[0] in "LMN" or ch == " ").split()


def lev(r, h):
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)]


def cer(ref, hyp):
    r, h = "".join(words(ref)), "".join(words(hyp))
    return (0.0 if not h else 1.0) if not r else lev(r, h) / len(r)


def has_name(text, forms):
    from difflib import SequenceMatcher
    ws = words(text)
    joined = "".join(ws)
    for f in forms:
        f = "".join(words(f))
        if f in joined or any(len(w) >= 3 and SequenceMatcher(None, f, w).ratio() >= 0.8 for w in ws):
            return True
    return False


def judge(m, text):
    text = (text or "").strip()
    ws = wrong_script(text, m["language"])
    c = min(cer(r, text) for r in [m["text"], *(m.get("accept") or [])])
    name_ok = not m.get("name") or has_name(text, m["name"])
    limit = 0.5 if m.get("source") == "real" else 0.4
    if m["kind"] == "filler":
        usable = not ws and (not text or c <= 0.5)
    else:
        usable = bool(text) and not ws and c <= limit and name_ok
    return {"usable": usable, "wrong_script": ws, "empty": not text, "cer": round(c, 2), "name_ok": name_ok}


def group(m):
    if m["kind"] == "filler":
        return "fillers"
    if m.get("name") and m["kind"] in ("name", "correction"):
        return "names"
    if m["kind"] == "codemix" or m["file"].startswith(("hien", "teen", "hi_q_mix", "te_q_mix", "hi_q_test", "hi_cmd")):
        return "code-mixed"
    return {"en": "English", "hi": "Hindi", "te": "Telugu"}.get(m["language"][:2], "other Indian")


# ---- Sarvam with a reply cache ----

class CachingTransport(httpx.BaseTransport):
    """Wraps the real transport: a /speech-to-text reply already seen for the same audio, mode and language comes
    from the cache file. New requests are counted against the budget; HTTP 402 stops everything."""

    def __init__(self, path: Path, budget_s: float):
        self.path, self.budget = path, budget_s
        self.cache = json.loads(path.read_text()) if path.exists() else {}
        self.real = httpx.HTTPTransport()
        self.spent = 0.0
        self.out_of_credit = False

    @staticmethod
    def key(request) -> tuple[str, float]:
        body = request.read()
        boundary = request.headers["content-type"].split("boundary=")[-1].encode()
        field = lambda n: (re.search(rb'name="%s"\r\n\r\n([^\r]*)' % n, body) or [b"", b""])[1].decode()  # noqa: E731
        audio = re.search(rb'name="file"[^\r]*\r\n[^\r]*\r\n\r\n(.*?)\r\n--' + re.escape(boundary), body, re.S)
        data = audio.group(1) if audio else body
        seconds = max(0.0, (len(data) - 44) / 32000)   # 16 kHz, 16-bit mono WAV
        return hashlib.sha1(data).hexdigest()[:16] + f"|{field(b'mode')}|{field(b'language_code')}", seconds

    def handle_request(self, request):
        k, seconds = self.key(request)
        if k in self.cache:
            c = self.cache[k]
            return httpx.Response(200, json=c["body"], headers={"x-cached-ms": str(c["ms"])})
        if self.out_of_credit or self.spent + seconds > self.budget:
            return httpx.Response(402, json={"error": {"code": "insufficient_quota_error",
                                                            "message": "test budget used up (nothing sent)"}})
        t = time.monotonic()
        r = self.real.handle_request(request)
        r.read()
        self.spent += seconds
        if r.status_code == 402:
            self.out_of_credit = True
            print("!! HTTP 402 from Sarvam: no credit left. Nothing more will be sent.", flush=True)
        elif r.status_code == 200:
            self.cache[k] = {"body": r.json(), "ms": round((time.monotonic() - t) * 1000)}
            self.path.write_text(json.dumps(self.cache, ensure_ascii=False))
        return r

    def close(self):
        pass   # httpx closes the transport after each client; the real one is kept for the next request


def cost(corpus: Path, man: list[dict], hint_of, cache: dict) -> float:
    from app import config
    total = 0.0
    for m in man:
        data = (corpus / m["file"]).read_bytes()
        h = hashlib.sha1(data).hexdigest()[:16]
        hint = hint_of(m)
        main = hint if hint != "unknown" and not hint.startswith("en") else "unknown"
        calls = [f"{h}|{config.STT_SHORT_MODE}|{main}"] + ([f"{h}|translate|unknown"] if config.STT_SHORT_ENGLISH else [])
        total += sum(wav_seconds(corpus / m["file"]) for k in calls if k not in cache)
    return total


def wav_seconds(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


# ---- the fake-Sarvam self-test ----

def selftest() -> bool:
    os.environ.setdefault("SARVAM_API_KEY", "sk_test_not_a_real_key")
    from app import config, sarvam
    config.SARVAM_API_KEY = config.SARVAM_API_KEY or "sk_test_not_a_real_key"
    seen = []
    reply = {}

    def handler(request):
        body = request.read()
        field = lambda n: re.search(rb'name="%s"\r\n\r\n([^\r]*)' % n, body).group(1).decode()  # noqa: E731
        mode, lang = field(b"mode"), field(b"language_code")
        seen.append((mode, lang))
        status, js = reply.get(mode, reply.get("*", (200, {"transcript": "", "language_code": None})))
        return httpx.Response(status, json=js)

    sarvam._transport = httpx.MockTransport(handler)
    ok_all = True

    def case(name, hint, replies, want_text, want_lang=None, want_calls=None, raises=None, alt=None):
        nonlocal ok_all
        reply.clear()
        reply.update(replies)
        seen.clear()
        sarvam._mark_up()
        try:
            got = sarvam.hear_short(b"RIFF" + b"\0" * 2000, hint)
            err = None
        except Exception as e:  # noqa: BLE001
            got, err = {}, e
        ok = (isinstance(err, raises) if raises else err is None and got["text"] == want_text and
              (want_lang is None or got["language"] == want_lang) and (alt is None or alt in got["alternatives"]))
        if want_calls is not None:
            ok &= sorted(seen) == sorted(want_calls)
        ok_all &= ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}  ({got if not err else type(err).__name__}; calls {seen})")

    telugu_english = (200, {"transcript": "దస్ వుడ్ బీ మోక్షగ్న", "language_code": "te-IN", "language_probability": 0.6})
    english = (200, {"transcript": "That would be Mokshagna.", "language_code": "en-IN"})
    case("English UI: English said, answer in Telugu letters -> the English one",
         "en-IN", {"codemix": telugu_english, "translate": english}, "That would be Mokshagna.", "en-IN",
         [("codemix", "unknown"), ("translate", "unknown")], alt="దస్ వుడ్ బీ మోక్షగ్న")
    case("English UI: codemix keeps English in Latin -> used as is",
         "en-IN", {"codemix": (200, {"transcript": "That would be Mokshagna", "language_code": "te-IN"}),
                   "translate": english}, "That would be Mokshagna", "te-IN")
    case("no hint: Bengali clip guessed as Odia (not trusted) -> the English one",
         "unknown", {"codemix": (200, {"transcript": "ଠିକ୍ ଅଛି", "language_code": "od-IN"}),
                     "translate": (200, {"transcript": "Okay then.", "language_code": "en-IN"})}, "Okay then.", "en-IN")
    case("Hindi UI: asked with hi-IN, Devanagari kept, English alongside",
         "hi-IN", {"codemix": (200, {"transcript": "ये रमेश है", "language_code": "hi-IN"}),
                   "translate": (200, {"transcript": "This is Ramesh.", "language_code": "hi-IN"})},
         "ये रमेश है", "hi-IN", [("codemix", "hi-IN"), ("translate", "unknown")], alt="This is Ramesh.")
    case("Telugu UI: answer in Devanagari (wrong script) -> the English one",
         "te-IN", {"codemix": (200, {"transcript": "ये रमेश है", "language_code": None}),
                   "translate": (200, {"transcript": "This is Ramesh.", "language_code": None})}, "This is Ramesh.")
    case("nothing heard -> empty, even if the English call made something up",
         "unknown", {"codemix": (200, {"transcript": "", "language_code": None}),
                     "translate": (200, {"transcript": "Yes.", "language_code": "en-IN"})}, "")
    case("main call fails (500), English one works -> English",
         "unknown", {"codemix": (500, {"error": {"code": "internal_server_error", "message": "boom"}}),
                     "translate": english}, "That would be Mokshagna.", "en-IN")
    case("no credit on both calls -> SarvamRefused (the endpoint hears it on this computer)",
         "unknown", {"*": (402, {"error": {"code": "insufficient_quota_error", "message": "No credits"}})},
         "", raises=sarvam.SarvamRefused)
    case("codemix turned down (400) -> asked again with transcribe",
         "hi-IN", {"codemix": (400, {"error": {"code": "invalid_request_error", "message": "bad mode"}}),
                   "transcribe": (200, {"transcript": "हाँ", "language_code": "hi-IN"}),
                   "translate": (200, {"transcript": "Yes.", "language_code": "hi-IN"})}, "हाँ", "hi-IN",
         [("codemix", "hi-IN"), ("transcribe", "hi-IN"), ("translate", "unknown")])
    case("... and from then on transcribe straight away",
         "hi-IN", {"transcribe": (200, {"transcript": "नहीं", "language_code": "hi-IN"}),
                   "translate": (200, {"transcript": "No.", "language_code": "hi-IN"})}, "नहीं", "hi-IN",
         [("transcribe", "hi-IN"), ("translate", "unknown")])
    sarvam._short_mode_ok = True
    print("ALL PASS" if ok_all else "SOME FAILED")
    return ok_all


# ---- main ----

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus", nargs="?")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--hint", default="true")
    ap.add_argument("--cache", default="/tmp/stt_short_cache.json")
    ap.add_argument("--budget", type=float, default=0.0, help="seconds of new audio that may be sent to Sarvam")
    ap.add_argument("--only", default="", help="comma-separated substrings of file names")
    ap.add_argument("--json", default="", help="write per-clip results here")
    ap.add_argument("--cold", action="store_true", help="--offline: load and free the models for every clip")
    a = ap.parse_args()
    if a.selftest:
        return 0 if selftest() else 1
    if not a.corpus:
        ap.error("corpus folder needed")
    corpus = Path(a.corpus)
    man = json.loads((corpus / "manifest.json").read_text())
    if a.only:
        man = [m for m in man if any(o in m["file"] for o in a.only.split(","))]
    hint_of = (lambda m: m["language"]) if a.hint == "true" else (lambda m: a.hint)

    if a.offline:
        os.environ["SARVAM_API_KEY"] = ""
    from app import audio, config, localstt, sarvam
    if a.offline:
        config.SARVAM_API_KEY = ""
        if not localstt.available():
            print("no offline models in this image")
            return 1
        def hear(m):
            h = localstt.hear_short(audio.load(corpus / m["file"]), hint_of(m))
            return h["text"], h["language"], h["alternatives"]
        if a.cold:
            config.LOCAL_STT_WARM_SECONDS = 0
    else:
        if not config.sarvam_enabled():
            print("no SARVAM_API_KEY: use --offline or --selftest")
            return 1
        tr = CachingTransport(Path(a.cache), a.budget)
        new_s = cost(corpus, man, hint_of, tr.cache)
        print(f"{len(man)} clips; {new_s:.1f} s of audio not in the cache; budget {a.budget:.0f} s")
        if new_s > a.budget:
            print("(clips past the budget come back as 402 and are counted as not heard)")
        sarvam._transport = tr
        def hear(m):
            h = sarvam.hear_short((corpus / m["file"]).read_bytes(), hint_of(m))
            return h["text"], h["language"], h["alternatives"]

    rows = []
    for m in man:
        t = time.monotonic()
        try:
            text, lang, alts = hear(m)
        except Exception as e:  # noqa: BLE001 - a failed clip is shown, not hidden
            text, lang, alts = "", f"error: {type(e).__name__}", []
        ms = (time.monotonic() - t) * 1000
        j = judge(m, text)
        rows.append({**m, "got": text, "got_lang": lang, "alternatives": alts, "ms": round(ms), **j})
        flag = "ok " if j["usable"] else ("WS " if j["wrong_script"] else "-- ")
        print(f"{flag} {m['file'][:30]:30} [{hint_of(m)}] said {m['text'][:34]!r:38} got {lang} {text[:44]!r} "
              f"{ms:.0f}ms", flush=True)

    print("\nwrong text = some text, but not usable (wrong words, wrong script or a lost name); empty = 'say it again'")
    print("source     group         usable  wrong script  wrong text  empty  median ms")
    for src in ("synthetic", "real"):
        for g in ("English", "Hindi", "Telugu", "code-mixed", "names", "fillers", "other Indian"):
            rs = [r for r in rows if r.get("source", "synthetic") == src and group(r) == g]
            if rs:
                print(f"{src:10} {g:13} {sum(r['usable'] for r in rs):3}/{len(rs):<3} {sum(r['wrong_script'] for r in rs):8}"
                      f"      {sum(not r['usable'] and not r['empty'] for r in rs):6}  {sum(r['empty'] for r in rs):9}"
                      f"  {statistics.median(r['ms'] for r in rs):8.0f}")
    print(f"ALL        {'':13} {sum(r['usable'] for r in rows):3}/{len(rows):<3} "
          f"{sum(r['wrong_script'] for r in rows):8}      {sum(not r['usable'] and not r['empty'] for r in rows):6}  "
          f"{sum(r['empty'] for r in rows):9}  "
          f"{statistics.median(r['ms'] for r in rows):8.0f}")
    if not a.offline:
        print(f"new audio sent to Sarvam: {tr.spent:.1f} s{' (stopped: HTTP 402)' if tr.out_of_credit else ''}")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
