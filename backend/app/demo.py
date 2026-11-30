"""Demo mode: bundled conversations that work with no API keys.

- "clinic": a scripted three-person clinic visit (synthesised voices) with a pre-registered
  voice (Dr Rao) and a ready-made summary.
- samples/*.json: real Hindi and Telugu conversations from Indic DiarBench (Sarvam AI +
  AI4Bharat, CC BY 4.0) with their human-written transcripts.

Voice separation and matching run for real on the bundled audio. Only the words are
pre-supplied (as if they came from speech-to-text), so demos never spend credits.
"""
from __future__ import annotations

import json
import re
import shutil
import uuid

from . import audio, config, db, pipeline, voice


SAMPLES = config.DEMO_DIR / "samples"


def available() -> bool:
    return (config.DEMO_DIR / "demo.json").exists()


def _meta() -> dict:
    return json.loads((config.DEMO_DIR / "demo.json").read_text())


def _sample(demo_id: str) -> dict | None:
    if not re.fullmatch(r"[a-z]+_\d+", demo_id or ""):  # ids only, never paths
        return None
    path = SAMPLES / f"{demo_id}.json"
    return json.loads(path.read_text()) if path.exists() else None


def catalogue() -> list[dict]:
    out = []
    if available():
        out.append({"id": "clinic", "title": "Clinic visit", "subtitle": "A doctor, a patient and her son, in Hindi and "
                    "English. One voice is already registered.", "language": "hi-IN", "people": 3, "real": False})
    for path in sorted(SAMPLES.glob("*.json")):
        m = json.loads(path.read_text())
        out.append({k: m[k] for k in ("id", "title", "subtitle", "language", "people", "duration", "source")}
                   | {"real": True})
    return out


def ensure_registered_people() -> None:
    """Pre-register the demo's known voice (e.g. Dr Rao) once, flagged as demo data."""
    for reg in _meta().get("registered", []):
        existing = db.row("SELECT id, voiceprints FROM people WHERE name = ? AND is_demo = 1", reg["name"])
        if existing and any(len(v) == voice.dim() for v in json.loads(existing["voiceprints"])):
            continue
        samples = audio.load(config.DEMO_DIR / reg["audio"])
        vp = voice.enrolment_voiceprint(samples)
        if existing:  # made with an older voiceprint model: replace it
            db.execute("UPDATE people SET voiceprints = ? WHERE id = ?",
                       json.dumps([[round(float(x), 6) for x in vp]]), existing["id"])
            continue
        db.execute("INSERT INTO people (name, voiceprints, consent_at, is_demo, created_at) VALUES (?,?,?,?,?)",
                   reg["name"], json.dumps([[round(float(x), 6) for x in vp]]), db.now(), 1, db.now())


def exists(demo_id: str) -> bool:
    return (demo_id == "clinic" and available()) or _sample(demo_id) is not None


def _title(demo_id: str) -> str:
    return _meta()["title"] if demo_id == "clinic" else f"{_sample(demo_id)['title']} (demo)"


def existing(demo_id: str) -> int | None:
    """The copy of this demo that's already open (so tapping a demo again doesn't make a duplicate)."""
    row = db.row("SELECT id FROM recordings WHERE is_demo = 1 AND title = ? AND status != 'error'"
                 " ORDER BY id DESC LIMIT 1", _title(demo_id))
    return row["id"] if row else None


def create_recording(demo_id: str = "clinic") -> int:
    if demo_id == "clinic":
        meta, src = _meta(), config.DEMO_DIR / "conversation.wav"
        ensure_registered_people()
        title = meta["title"]
    else:
        meta = _sample(demo_id)
        src, title = SAMPLES / meta["audio"], f"{meta['title']} (demo)"
    dst = config.DATA_DIR / "audio" / f"demo-{uuid.uuid4().hex[:8]}.wav"
    shutil.copy(src, dst)
    return db.execute(
        "INSERT INTO recordings (title, created_at, duration, audio_path, status, stage, is_demo)"
        " VALUES (?,?,?,?,?,?,1)",
        title, db.now(), audio.duration(dst), str(dst), "processing", "Starting")


def process(rec_id: int, demo_id: str = "clinic") -> None:
    if demo_id != "clinic":
        pipeline.process(rec_id, demo_lines=_sample(demo_id)["lines"])
        return
    meta = _meta()
    letters = pipeline.process(rec_id, demo_lines=meta["lines"])
    if not letters:
        return

    def tag(text: str) -> str:
        return re.sub(r"\[([A-Z])\]", lambda m: f"[S{letters[m.group(1)]}]" if m.group(1) in letters else m.group(0),
                      text)

    ins = json.loads(tag(json.dumps(meta["insights"], ensure_ascii=False)))
    ins["source"] = "demo"
    db.execute("UPDATE recordings SET insights = ? WHERE id = ?", json.dumps(ins, ensure_ascii=False), rec_id)
