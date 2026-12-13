"""Clip in, meaning out, with no key: how much is lost between hearing and understanding?

For each clip in a voice corpus (a folder with manifest.json and WAV files), compare what /api/understand makes of
the TRUE text in its context (the target) with what it makes of what /api/stt heard from the audio (text, english,
alternatives). Runs the real app in-process with no keys, so hearing is done by the models on this computer.

    docker run --rm -v "$PWD/backend/app:/app/app:ro" -v "$PWD/scripts:/app/scripts:ro" -v /path/to/corpus:/corpus:ro \
        whosaid:latest python /app/scripts/voice_e2e_test.py /corpus --lang en-IN

--lang is the UI language (en-IN, hi-IN, te-IN...). --hearings FILE keeps what was heard per clip and language, so
reruns after a change to understanding skip the hearing (the slow part). Skips (exit 0) when the corpus or the
speech models are not there.

manifest.json: a list of {file, text, language, kind, ...}; kind is one of name, yesno, consent, command,
correction, question, codemix, filler (the context the clip is understood in).
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

CTX = {"name": dict(screen="name", expect="name", asked="Who is this?"),
       "yesno": dict(screen="name", expect="yesno", asked="Ramesh, R-A-M-E-S-H. Correct?"),
       "consent": dict(screen="name", expect="consent",
                       asked="Save Ramesh's voice for next time? Ramesh, please say I agree."),
       "command": dict(screen="home", expect="any", asked=""),
       "correction": dict(screen="results", expect="any", asked=""),
       "question": dict(screen="results", expect="any", asked=""),
       "codemix": dict(screen="results", expect="any", asked=""),
       "filler": dict(screen="name", expect="consent",
                      asked="Save Ramesh's voice for next time? Ramesh, please say I agree.")}
PEOPLE = ["Mokshagna", "Dr Rao"]
SPEAKERS = ["Speaker 1", "Dr Rao", "Speaker 2"]


def find_backend() -> Path | None:
    here = Path(__file__).resolve().parent
    for p in (here.parent / "backend", Path("/app/backend"), Path("/app")):
        if (p / "app" / "nlu.py").exists():
            return p
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus", help="folder with manifest.json and the clips")
    ap.add_argument("--lang", default="en-IN", help="UI language sent with each clip")
    ap.add_argument("--hearings", default="", help="JSON file caching what /api/stt heard per clip")
    args = ap.parse_args()

    corpus = Path(args.corpus)
    if not (corpus / "manifest.json").exists():
        print(f"SKIP: no voice corpus at {corpus} (needs manifest.json and the clips)")
        return 0
    backend = find_backend()
    if not backend:
        print("SKIP: can't find the backend (app/nlu.py)")
        return 0
    os.environ["SARVAM_API_KEY"] = ""
    os.environ["ANTHROPIC_API_KEY"] = ""
    os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="e2e-"))
    os.environ.setdefault("RATE_LIMIT_SCALE", "0")
    sys.path.insert(0, str(backend))
    logging.getLogger().setLevel(logging.WARNING)
    from fastapi.testclient import TestClient
    from app import localstt, main as app_main

    cache_path = Path(args.hearings) if args.hearings else None
    cache = json.loads(cache_path.read_text()) if cache_path and cache_path.exists() else {}
    manifest = json.loads((corpus / "manifest.json").read_text())
    need_hearing = any(f"{x['file']}|{args.lang}" not in cache for x in manifest if x.get("kind") in CTX)
    if need_hearing and not localstt.available():
        print("SKIP: no speech-to-text models on this computer (backend/models/stt), and no cached hearings")
        return 0

    tot, ok, rows, times = collections.Counter(), collections.Counter(), [], []
    with TestClient(app_main.app) as c:
        for x in manifest:
            ctx = CTX.get(x.get("kind"))
            if not ctx:
                continue
            if x["kind"] == "correction" and x["text"].lower().startswith("no"):
                ctx = CTX["yesno"]
            base = dict(ctx, lang=args.lang, speakers=SPEAKERS, people=PEOPLE)
            want = c.post("/api/understand", json=dict(base, text=x["text"])).json()
            key = f"{x['file']}|{args.lang}"
            if key in cache:
                h = cache[key]
            else:
                t = time.monotonic()
                wav = (corpus / x["file"]).read_bytes()
                h = c.post("/api/stt", data={"language": args.lang, "hint": ctx["expect"]},
                           files={"audio_file": (x["file"], io.BytesIO(wav), "audio/wav")}).json()
                h["_s"] = round(time.monotonic() - t, 2)
                cache[key] = h
            times.append(h.get("_s", 0))
            got = c.post("/api/understand", json=dict(base, text=h.get("text", ""), english=h.get("english", ""),
                                                       alternatives=h.get("alternatives", []))).json()
            same = (got["intent"] == want["intent"]
                    and (got.get("name") or "").lower() == (want.get("name") or "").lower()
                    and got.get("a") == want.get("a") and got.get("b") == want.get("b"))
            grp = f"{x['kind']}/{x['language'][:2]}"
            tot[grp] += 1
            ok[grp] += same
            rows.append((same, grp, x["text"], h.get("text", ""), h.get("alternatives", []), want, got))
    if cache_path:
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1))

    for g in sorted(tot):
        print(f"{g:16} {ok[g]}/{tot[g]}")
    times.sort()
    print(f"ALL {sum(ok.values())}/{sum(tot.values())}  (UI language {args.lang}); "
          f"median hear time {times[len(times) // 2] if times else 0} s")
    print("--- misses:")
    for same, grp, text, heard, alts, want, got in rows:
        if not same:
            w = " ".join(str(want.get(k)) for k in ("intent", "name", "a", "b") if want.get(k))
            g = " ".join(str(got.get(k)) for k in ("intent", "name", "a", "b") if got.get(k))
            print(f"  [{grp}] said {text!r} | heard {heard!r} alts={alts} | want {w} | got {g}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
