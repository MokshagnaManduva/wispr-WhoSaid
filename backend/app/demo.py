"""Demo mode: a bundled three-person clinic conversation that works with no API keys.

Voice separation and matching run for real on the bundled audio. Only the words are
pre-supplied (as if they came from speech-to-text), so the demo never spends credits.
"""
from __future__ import annotations

import json
import re
import shutil
import uuid

from . import audio, config, db, pipeline, voice


def available() -> bool:
    return (config.DEMO_DIR / "demo.json").exists()


def _meta() -> dict:
    return json.loads((config.DEMO_DIR / "demo.json").read_text())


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


def create_recording() -> int:
    meta = _meta()
    ensure_registered_people()
    dst = config.DATA_DIR / "audio" / f"demo-{uuid.uuid4().hex[:8]}.wav"
    shutil.copy(config.DEMO_DIR / "conversation.wav", dst)
    return db.execute(
        "INSERT INTO recordings (title, created_at, duration, audio_path, status, stage, is_demo)"
        " VALUES (?,?,?,?,?,?,1)",
        meta["title"], db.now(), audio.duration(dst), str(dst), "processing", "Starting")


def process(rec_id: int) -> None:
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
