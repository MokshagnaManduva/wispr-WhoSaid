"""Smoke test for the demo paths: one command, about a minute, PASS or FAIL per check.

Runs the real app in-process (FastAPI TestClient) with no keys and a throwaway DATA_DIR, so it never
touches your data or spends credits. Checks: /api/status, every demo's voice count, the doctor auto-named,
naming a voice, a keyword answer, minutes.md, the summary put together on this computer, offline translation (skipped when the image has no
translation model), offline speech-to-text on a real Hindi upload and on real Indian-accented English
(scripts/fixtures/english_cv.wav; each skipped when the image has no model for it), and a short WAV upload
processed end to end.

    docker compose run --rm -v ./scripts:/app/scripts whosaid python /app/scripts/smoke.py   # production image
    docker run --rm -v "$PWD/backend:/app/backend:ro" -v "$PWD/scripts:/app/scripts:ro" whosaid-dev \
        python /app/scripts/smoke.py                                                       # dev image
    python scripts/smoke.py                                                                # local venv

Voice counts are pinned on purpose: a deliberate threshold or model change will change them, so update
EXPECTED_VOICES in the same commit (and say why in docs/ARCHITECTURE.md).
"""
from __future__ import annotations

import io
import logging
import os
import re
import sys
import tempfile
import time
from pathlib import Path

# Voices found at the current thresholds; each equals the number of people in the demo's transcript.
EXPECTED_VOICES = {"clinic": 2, "hindi_001": 3, "hindi_093": 2, "telugu_024": 4}
REGISTERED = "The doctor"        # pre-registered in the doctor visit demo; must be auto-named
QUESTION = "How many tablets can she take?"
UPLOAD_SLICE = (61.0, 73.0)      # seconds of the demo audio sent as an upload (the doctor speaks here)
UPLOAD_TIMEOUT = 120             # seconds to wait for the uploaded recording to be processed
STT_SLICE = (3.0, 23.0)          # seconds of samples/hindi_093.wav uploaded for the offline speech-to-text check


def find_backend() -> Path:
    """The folder holding app/main.py: repo/backend, /app/backend (dev image) or /app (production image)."""
    here = Path(__file__).resolve().parent
    for cand in (here.parent / "backend", here.parent, Path.cwd() / "backend", Path.cwd(), Path("/app")):
        if (cand / "app" / "main.py").exists():
            return cand
    sys.exit("smoke: can't find the backend (a folder containing app/main.py)")


# Keys off and a fresh data folder, set BEFORE any app module reads its config.
for key in ("SARVAM_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ[key] = ""
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="whosaid-smoke-")
os.environ.setdefault("RATE_LIMIT_SCALE", "0")
sys.path.insert(0, str(find_backend()))

from fastapi.testclient import TestClient  # noqa: E402

from app import audio, config, demo, main  # noqa: E402

logging.getLogger().setLevel(logging.WARNING)  # keep the output to one line per check

results: list[bool] = []
T0 = time.monotonic()


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)
    return bool(ok)


def run(name: str, fn) -> None:
    """A check that crashes is a FAIL, and the remaining checks still run."""
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        check(name, False, f"{type(e).__name__}: {e}")


def main_() -> int:
    print(f"WhoSaid smoke test  backend={config.BASE_DIR}  data={config.DATA_DIR}", flush=True)
    with TestClient(main.app) as client:  # `with` runs startup (creates the tables)
        state: dict = {}

        def status():
            s = client.get("/api/status").json()
            check("status: starts with no keys, demo available",
                  s["sarvam"] is False and s["claude"] is False and s["llm"] is False and s["demo"] is True,
                  f"sarvam={s['sarvam']} claude={s['claude']} demo={s['demo']}")
            ids = [d["id"] for d in client.get("/api/demos").json()]
            check("demos: catalogue lists every demo", set(EXPECTED_VOICES) <= set(ids), ", ".join(ids))
        run("status", status)

        for demo_id, want in EXPECTED_VOICES.items():
            def one(demo_id=demo_id, want=want):
                t = time.monotonic()
                rec_id = demo.create_recording(demo_id)
                demo.process(rec_id, demo_id)  # synchronously, the same function the API runs in a thread
                rec = client.get(f"/api/recordings/{rec_id}").json()
                labels = [s["label"] for s in rec["speakers"]]
                diag = rec.get("diag") or {}  # the numbers behind "How this was worked out"
                ok = (rec["status"] == "ready" and len(labels) == want and len(rec["segments"]) > 0
                      and diag.get("windows", 0) > 0 and diag.get("voices") == want and "seconds" in diag)
                check(f"demo {demo_id}: {want} voices", ok,
                      f"status={rec['status']} got {len(labels)}: {', '.join(labels)}; "
                      f"{len(rec['segments'])} lines; {time.monotonic() - t:.1f}s"
                      + (f"; error={rec['error']}" if rec.get("error") else ""))
                state[demo_id] = rec
            run(f"demo {demo_id}", one)

        def offline_translate():
            # No key: the English view is made by the model on this computer (app/localmt.py), and flagged.
            if not client.get("/api/status").json().get("offline_translate"):
                print("SKIP  offline translation: no model in this image (backend/get_translate_model.py)", flush=True)
                return
            rec_id = state["hindi_001"]["id"]
            t = time.monotonic()
            r = client.post(f"/api/recordings/{rec_id}/translate", json={"target": "en-IN"})
            segs = [s for s in client.get(f"/api/recordings/{rec_id}").json()["segments"] if s["text"]]
            done = [s for s in segs if s["translation"] and s["translation_offline"]]
            latin = [s for s in done if re.search(r"[A-Za-z]{2}", s["translation"])
                     and not re.search(r"[\u0900-\u0D7F]", s["translation"])]
            longest = max(done, key=lambda s: len(s["translation"]), default=None)
            check("offline translation (no key): Hindi demo into English",
                  r.status_code == 200 and len(done) == len(segs) and len(latin) == len(done),
                  f"HTTP {r.status_code} {r.text[:60]}; {len(done)}/{len(segs)} lines in {time.monotonic() - t:.1f}s; "
                  + (f"e.g. “{longest['translation'][:70]}”" if longest else "nothing translated"))
        run("offline translation", offline_translate)

        def offline_stt():
            # No key: a real Hindi upload gets its words from the model on this computer (app/localstt.py), flagged.
            st = client.get("/api/status").json()
            if not st.get("offline_stt"):
                print("SKIP  offline speech-to-text: no models in this image (backend/get_stt_models.py)", flush=True)
                return
            samples = audio.load(config.DEMO_DIR / "samples" / "hindi_093.wav")
            a, b = (int(x * audio.SR) for x in STT_SLICE)
            t = time.monotonic()
            r = client.post("/api/recordings", data={"title": "Smoke Hindi upload"},
                            files={"audio_file": ("hindi.wav", io.BytesIO(audio.to_bytes(samples[a:b])), "audio/wav")})
            if not check("offline speech-to-text: Hindi WAV accepted", r.status_code == 200,
                         f"HTTP {r.status_code} {r.text[:80]}"):
                return
            rec_id = r.json()["id"]
            rec = client.get(f"/api/recordings/{rec_id}").json()
            while rec["status"] == "processing" and time.monotonic() - t < UPLOAD_TIMEOUT:
                time.sleep(0.5)
                rec = client.get(f"/api/recordings/{rec_id}").json()
            segs = rec["segments"]
            worded = [s for s in segs if s["text"]]
            diag = rec.get("diag") or {}
            longest = max(worded, key=lambda s: len(s["text"]), default=None)
            check("offline speech-to-text (no key): 20 s of Hindi written on this computer",
                  rec["status"] == "ready" and len(worded) * 2 >= len(segs) > 0
                  and all(s["stt_offline"] and s["language"] == "hi-IN" for s in worded)
                  and diag.get("words") == "local",
                  f"status={rec['status']} in {time.monotonic() - t:.1f}s; {len(worded)}/{len(segs)} lines with words; "
                  f"words={diag.get('words')} language={diag.get('local_language')} "
                  f"unsure={diag.get('local_unsure')} local {diag.get('seconds', {}).get('local')}s; "
                  + (f"e.g. “{longest['text'][:60]}”" if longest else "no words"))
        run("offline speech-to-text", offline_stt)

        def offline_stt_english():
            # No key: English speech (real, Indian-accented: 4 Common Voice clips, CC0, in scripts/fixtures) is
            # written in English by the English model, never as Hindi or Telugu letters.
            st = client.get("/api/status").json()
            if not st.get("offline_stt") or "en" not in st.get("offline_stt_languages", []):
                print("SKIP  offline speech-to-text, English: no English model in this image "
                      "(backend/get_stt_models.py)", flush=True)
                return
            samples = audio.load(Path(__file__).resolve().parent / "fixtures" / "english_cv.wav")
            t = time.monotonic()
            r = client.post("/api/recordings", data={"title": "Smoke English upload"},
                            files={"audio_file": ("english.wav", io.BytesIO(audio.to_bytes(samples)), "audio/wav")})
            if not check("offline speech-to-text: English WAV accepted", r.status_code == 200,
                         f"HTTP {r.status_code} {r.text[:80]}"):
                return
            rec_id = r.json()["id"]
            rec = client.get(f"/api/recordings/{rec_id}").json()
            while rec["status"] == "processing" and time.monotonic() - t < UPLOAD_TIMEOUT:
                time.sleep(0.5)
                rec = client.get(f"/api/recordings/{rec_id}").json()
            segs = rec["segments"]
            worded = [s for s in segs if s["text"]]
            diag = rec.get("diag") or {}
            indic = [s for s in worded if re.search(r"[ऀ-ൿ]", s["text"])]
            longest = max(worded, key=lambda s: len(s["text"]), default=None)
            check("offline speech-to-text (no key): English written in English, not in Indian letters",
                  rec["status"] == "ready" and len(worded) * 2 >= len(segs) > 0 and not indic
                  and all(s["stt_offline"] and s["language"] == "en-IN" for s in worded)
                  and diag.get("local_language") == "en-IN",
                  f"status={rec['status']} in {time.monotonic() - t:.1f}s; {len(worded)}/{len(segs)} lines with words; "
                  f"language={diag.get('local_language')} scores={diag.get('local_scores')} "
                  f"{len(indic)} in Indian letters; " + (f"e.g. “{longest['text'][:60]}”" if longest else "no words"))
        run("offline speech-to-text, English", offline_stt_english)

        def registered():
            rec = state["clinic"]
            known = [s for s in rec["speakers"] if s["label"] == REGISTERED and s["status"] == "known"]
            check(f"clinic: {REGISTERED} auto-named", len(known) == 1,
                  f"match score {known[0]['match_score']:.2f}" if known else
                  "; ".join(f"{s['label']}={s['status']}" for s in rec["speakers"]))
        run("registered", registered)

        def name_voice():
            rec = state["clinic"]
            sp = next(s for s in rec["speakers"] if s["status"] in ("unknown", "maybe"))
            r = client.post(f"/api/speakers/{sp['id']}/name", json={"name": "ramesh", "save_voice": True})
            after = client.get(f"/api/recordings/{rec['id']}").json()
            renamed = next(s for s in after["speakers"] if s["id"] == sp["id"])
            people = [p["name"] for p in client.get("/api/people").json()]
            check("name a voice: 'This is Ramesh' relabels and saves the voice",
                  r.status_code == 200 and renamed["label"] == "Ramesh" and "Ramesh" in people,
                  f"{sp['label']} -> {renamed['label']}; people: {', '.join(people)}")
        run("name a voice", name_voice)

        def ask():
            rec_id = state["clinic"]["id"]
            r = client.post(f"/api/recordings/{rec_id}/ask", json={"question": QUESTION}).json()
            check(f"ask (keywords, no key): '{QUESTION}'",
                  r.get("source") == "keywords" and r.get("found") is True and "clip" in r,
                  r.get("answer", "")[:90])
        run("ask", ask)

        def minutes():
            rec_id = state["clinic"]["id"]
            r = client.get(f"/api/recordings/{rec_id}/minutes.md")
            ok = r.status_code == 200 and REGISTERED in r.text and "Ramesh" in r.text
            check("minutes.md names both people", ok, f"HTTP {r.status_code}, {len(r.text)} chars")
        run("minutes", minutes)

        def local_summary():
            # No key: the summary is put together on this computer (app/localinsights.py): both people of the
            # doctor visit quoted, and whatever promises the rules find tied to their lines. (Until 13 Dec the
            # scripted demo had "I will book the test for Saturday", checked here as a promise dated on a
            # Saturday; the real recording has no promise worded that plainly.)
            rec_id = state["clinic"]["id"]
            r = client.post(f"/api/recordings/{rec_id}/insights")
            ins = r.json() if r.status_code == 200 else {}
            tasks = client.get(f"/api/recordings/{rec_id}").json().get("tasks", [])
            quoted = [p for p in ins.get("people", []) if p.get("points")]
            check("summary on this computer (no key): both people quoted, promises tied to their lines",
                  ins.get("source") == "local" and len(quoted) == 2 and all(t.get("line_id") for t in tasks),
                  f"HTTP {r.status_code} source={ins.get('source')}; {len(quoted)} people quoted, {len(tasks)} promises")
        run("summary on this computer", local_summary)

        def upload():
            samples = audio.load(config.DEMO_DIR / "conversation.wav")
            a, b = (int(x * audio.SR) for x in UPLOAD_SLICE)
            wav = audio.to_bytes(samples[a:b])
            t = time.monotonic()
            r = client.post("/api/recordings", files={"audio_file": ("smoke.wav", io.BytesIO(wav), "audio/wav")},
                            data={"title": "Smoke upload"})
            if not check("upload: short WAV accepted", r.status_code == 200, f"HTTP {r.status_code} {r.text[:80]}"):
                return
            rec_id = r.json()["id"]
            rec = client.get(f"/api/recordings/{rec_id}").json()
            while rec["status"] == "processing" and time.monotonic() - t < UPLOAD_TIMEOUT:
                time.sleep(0.5)
                rec = client.get(f"/api/recordings/{rec_id}").json()
            labels = [s["label"] for s in rec["speakers"]]
            check("upload: processed to ready with at least one voice",
                  rec["status"] == "ready" and len(labels) >= 1,
                  f"status={rec['status']} in {time.monotonic() - t:.1f}s; voices: {', '.join(labels) or 'none'}"
                  + (f"; error={rec['error']}" if rec.get("error") else ""))
        run("upload", upload)

    failed = results.count(False)
    print(f"{'ALL PASS' if not failed else f'{failed} FAILED'}: {len(results) - failed}/{len(results)} checks"
          f" in {time.monotonic() - T0:.0f}s", flush=True)
    return 1 if failed or not results else 0


if __name__ == "__main__":
    sys.exit(main_())
