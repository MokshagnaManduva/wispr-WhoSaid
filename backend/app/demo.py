"""Demo mode: bundled conversations that work with no API keys.

Every voice in the demos is a real person's; nothing is synthesised (13 Dec 2026: the scripted clinic visit
made with `say` voices was replaced).

- "clinic": two minutes of a real GP and a role-playing patient talking through a headache (PriMock57 by
  Babylon Health, CC BY 4.0; built by scripts/make_demo.py), with the doctor's voice registered beforehand
  from another part of the same consultation, a ready-made summary and a visit report.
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

from . import audio, calendar, config, db, pipeline, voice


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
        m = _meta()
        out.append({"id": "clinic", "title": m["title"].removesuffix(" (demo)"), "subtitle": m["subtitle"],
                    "language": m["language"], "people": m["people"], "duration": m["duration"],
                    "source": m["source"], "real": True})
    for path in sorted(SAMPLES.glob("*.json")):
        m = json.loads(path.read_text())
        out.append({k: m[k] for k in ("id", "title", "subtitle", "language", "people", "duration", "source")}
                   | {"real": True})
    return out


def ensure_registered_people() -> None:
    """Pre-register the demo's known voice (the doctor) once, flagged as demo data."""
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
    """The title a loaded copy carries: the conversation's own name, with no "(demo)" after it (13 Dec: asked
    for; the list should read like a list of conversations). Copies are still told apart by `is_demo`."""
    return (_meta() if demo_id == "clinic" else _sample(demo_id))["title"].removesuffix(" (demo)")


def drop_demo_suffix() -> None:
    """Copies loaded before 13 Dec have " (demo)" at the end of their title: take it off, once, on startup, so
    they are still found by title (existing, main.fresh_demo, has_report)."""
    db.execute("UPDATE recordings SET title = substr(title, 1, length(title) - 7)"
               " WHERE is_demo = 1 AND title LIKE '% (demo)'")


title_of = _title   # the title a loaded copy of this demo carries (main.fresh_demo finds the demo by it)


def existing(demo_id: str) -> int | None:
    """The copy of this demo that's already open (so tapping a demo again doesn't make a duplicate)."""
    row = db.row("SELECT id FROM recordings WHERE is_demo = 1 AND title = ? AND status != 'error'"
                 " ORDER BY id DESC LIMIT 1", _title(demo_id))
    return row["id"] if row else None


def create_recording(demo_id: str = "clinic") -> int:
    if demo_id == "clinic":
        meta, src = _meta(), config.DEMO_DIR / "conversation.wav"
        ensure_registered_people()
    else:
        meta = _sample(demo_id)
        src = SAMPLES / meta["audio"]
    title = _title(demo_id)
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

    tags = {k: f"[S{v}]" for k, v in letters.items()}
    ins = _insights(meta["insights"], tags, rec_id)
    ins["source"] = "demo"
    db.execute("UPDATE recordings SET insights = ? WHERE id = ?", json.dumps(ins, ensure_ascii=False), rec_id)
    db.sync_tasks(rec_id, ins)


def _insights(bundled: dict, tags: dict[str, str], rec_id: int) -> dict:
    """The bundled summary for one loaded copy: letter tags ([A]) become speaker tags ([S12]), and promise dates
    are worked out from the day it was loaded (`due_weekday` / `due_offset_days`; tasks without one get none).
    `line_at` (seconds) picks the transcript line each promise was made in."""
    def tag(text: str) -> str:
        return re.sub(r"\[([A-Z])\]", lambda m: tags.get(m.group(1), m.group(0)), text)

    ins = json.loads(tag(json.dumps(bundled, ensure_ascii=False)))
    rec = db.row("SELECT created_at FROM recordings WHERE id = ?", rec_id)
    segs = db.rows("SELECT id, start, end FROM segments WHERE recording_id = ?", rec_id)
    tasks = []
    for t in ins.get("tasks", []):
        t = calendar.resolve_demo_due(t, rec["created_at"])
        at = t.pop("line_at", None)
        if isinstance(at, (int, float)) and segs:
            inside = [s for s in segs if s["start"] <= at <= s["end"]]
            best = inside[0] if inside else min(segs, key=lambda s: abs((s["start"] + s["end"]) / 2 - at))
            t["line_id"] = best["id"]
        tasks.append(t)
    ins["tasks"] = tasks
    return ins


def has_report(rec: dict) -> bool:
    """Is this a loaded copy of the clinic demo, which carries a visit report?"""
    return bool(rec.get("is_demo")) and available() and rec.get("title") == _title("clinic") and "report" in _meta()


def report(rec_id: int) -> dict | None:
    """The clinic demo's bundled visit report for one loaded copy, in the shape a model would reply with
    (report.check reads it like any other), or None for every other recording. Letters become this copy's
    speaker tags by time: each bundled line is matched to the voice that speaks most of it, so names, merges
    and edits made since don't matter. `line_at` (seconds) picks each item's line."""
    rec = db.row("SELECT title, is_demo FROM recordings WHERE id = ?", rec_id)
    if not rec or not has_report(rec):
        return None
    meta = _meta()
    segs = db.rows("SELECT id, speaker_id, start, end FROM segments WHERE recording_id = ? AND speaker_id IS NOT NULL",
                   rec_id)
    if not segs:
        return None
    votes: dict[str, dict[int, float]] = {}
    for ln in meta["lines"]:
        for s in segs:
            both = min(ln["end"], s["end"]) - max(ln["start"], s["start"])
            if both > 0:
                votes.setdefault(ln["who"], {})[s["speaker_id"]] = votes.get(ln["who"], {}).get(s["speaker_id"], 0) + both
    tags = {who: f"[S{max(v, key=v.get)}]" for who, v in votes.items()}
    out = json.loads(re.sub(r"\[([A-Z])\]", lambda m: tags.get(m.group(1), m.group(0)),
                            json.dumps(meta["report"], ensure_ascii=False)))

    def place(item: dict) -> dict:
        at = item.pop("line_at", None)
        if isinstance(at, (int, float)):
            inside = [s for s in segs if s["start"] <= at <= s["end"]]
            item["line_id"] = (inside[0] if inside else min(segs, key=lambda s: abs((s["start"] + s["end"]) / 2 - at)))["id"]
        return item

    for key, value in out.items():
        if isinstance(value, list) and key != "people":
            out[key] = [place(dict(i)) for i in value]
    return out


def upgrade_saved() -> None:
    """Clinic demos loaded before promises had dates: give their bundled promises dates and source lines
    (only while the summary is still the bundled one, so a regenerated summary is never overwritten)."""
    if not available():
        return
    meta = _meta()
    for r in db.rows("SELECT id, insights FROM recordings WHERE is_demo = 1 AND title = ? AND status = 'ready'"
                     " AND insights IS NOT NULL", _title("clinic")):
        if db.row("SELECT 1 FROM tasks WHERE recording_id = ? AND (due_date != '' OR line_id IS NOT NULL)", r["id"]):
            continue
        saved = json.loads(r["insights"])
        if saved.get("source") != "demo":
            continue
        # Which speaker each letter became: the bundled "people" list and the saved one are in the same order.
        tags = {}
        for b, s in zip(meta["insights"].get("people", []), saved.get("people", [])):
            m = re.fullmatch(r"\[([A-Z])\]", b.get("speaker", ""))
            if m and re.fullmatch(r"\[S\d+\]", s.get("speaker", "")):
                tags[m.group(1)] = s["speaker"]
        ins = _insights(meta["insights"], tags, r["id"])
        if [t["task"] for t in ins["tasks"]] != [t.get("task") for t in saved.get("tasks", [])]:
            continue
        saved["tasks"] = ins["tasks"]
        db.execute("UPDATE recordings SET insights = ? WHERE id = ?", json.dumps(saved, ensure_ascii=False), r["id"])
        db.sync_tasks(r["id"], saved)
