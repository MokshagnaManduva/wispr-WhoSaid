"""WhoSaid API + static frontend, served on one port."""
from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import audio, config, db, demo, insights, llm, pipeline, sarvam, voice

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("whosaid")

app = FastAPI(title="WhoSaid", version="0.1.0")
MAX_RECORDING_SECONDS = 30 * 60


@app.on_event("startup")
def startup() -> None:
    db.init()
    # Anything left "processing" by a restart will never finish: mark it.
    db.execute("UPDATE recordings SET status = 'error', error = 'Interrupted by a restart. Please record again.'"
               " WHERE status = 'processing'")
    threading.Thread(target=voice._get_extractor, daemon=True).start()  # warm the model


@app.exception_handler(sarvam.KeyNotSet)
def key_not_set(_: Request, exc: sarvam.KeyNotSet):
    return JSONResponse(status_code=503, content={"detail": str(exc), "key_not_set": True})


@app.exception_handler(sarvam.SarvamError)
def sarvam_error(_: Request, exc: sarvam.SarvamError):
    return JSONResponse(status_code=502, content={"detail": f"Sarvam AI error: {exc}"})


@app.exception_handler(llm.ClaudeError)
def claude_error(_: Request, exc: llm.ClaudeError):
    return JSONResponse(status_code=502, content={"detail": f"Claude error: {exc}"})


# ---- helpers --------------------------------------------------------------

async def _save_upload(upload: UploadFile, prefix: str) -> Path:
    raw = await upload.read()
    if len(raw) < 1000:
        raise HTTPException(400, "That recording is empty. Check that the microphone is allowed.")
    ext = Path(upload.filename or "a.webm").suffix or ".webm"
    tmp = config.DATA_DIR / "audio" / f"{prefix}-{uuid.uuid4().hex[:10]}{ext}"
    tmp.write_bytes(raw)
    wav = tmp.with_suffix(".wav") if ext != ".wav" else tmp.with_name(tmp.stem + "-16k.wav")
    try:
        audio.to_wav16k(tmp, wav)
    except Exception as e:
        raise HTTPException(400, f"Couldn't read that audio ({e}).")
    finally:
        tmp.unlink(missing_ok=True)
    return wav


def _recording_or_404(rec_id: int) -> dict:
    rec = db.row("SELECT * FROM recordings WHERE id = ?", rec_id)
    if not rec:
        raise HTTPException(404, "Recording not found")
    return rec


def _speaker_or_404(sid: int) -> dict:
    sp = db.row("SELECT * FROM speakers WHERE id = ?", sid)
    if not sp:
        raise HTTPException(404, "Speaker not found")
    return sp


def _clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name or "").strip(" .,!?\"'")
    if not name or len(name) > 60:
        raise HTTPException(400, "Please give a name (up to 60 characters).")
    return name[0].upper() + name[1:]


def _find_person(name: str) -> dict | None:
    return db.row("SELECT * FROM people WHERE lower(name) = lower(?)", name)


def _next_speaker_label(rec_id: int) -> str:
    labels = [s["label"] for s in db.rows("SELECT label FROM speakers WHERE recording_id = ?", rec_id)]
    nums = [int(m.group(1)) for lb in labels if (m := re.fullmatch(r"Speaker (\d+)", lb))]
    return f"Speaker {max(nums, default=0) + 1}"


# ---- status ---------------------------------------------------------------

@app.get("/api/status")
def status():
    return {"sarvam": config.sarvam_enabled(), "claude": config.claude_enabled(), "llm": config.llm_enabled(),
            "demo": demo.available(),
            "thresholds": {"auto": config.AUTO_MATCH, "maybe": config.MAYBE_MATCH}}


# ---- people (registered voices) -------------------------------------------

@app.get("/api/people")
def list_people():
    return [db.public_person(p) for p in db.rows("SELECT * FROM people ORDER BY is_demo, name")]


@app.post("/api/people")
async def register_person(name: str = Form(...), consent: str = Form(...), audio_file: UploadFile = File(...)):
    """Register a voice. Requires the person's spoken consent ("I agree") captured by the app."""
    if consent.lower() not in ("true", "yes", "1"):
        raise HTTPException(400, "A voice profile needs the person's consent.")
    name = _clean_name(name)
    wav = await _save_upload(audio_file, "enrol")
    try:
        vp = voice.enrolment_voiceprint(audio.load(wav))
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        wav.unlink(missing_ok=True)  # keep only the voiceprint, never the enrolment audio
    existing = _find_person(name)
    if existing:
        db.add_voiceprint(existing["id"], vp)
        db.execute("UPDATE people SET consent_at = ? WHERE id = ?", db.now(), existing["id"])
        pid = existing["id"]
    else:
        pid = db.execute("INSERT INTO people (name, voiceprints, consent_at, created_at) VALUES (?,?,?,?)",
                         name, json.dumps([[round(float(x), 6) for x in vp]]), db.now(), db.now())
    return db.public_person(db.row("SELECT * FROM people WHERE id = ?", pid))


@app.delete("/api/people/{pid}")
def delete_person(pid: int):
    db.execute("UPDATE speakers SET status = 'unknown' WHERE person_id = ? AND status = 'known'", pid)
    db.execute("DELETE FROM people WHERE id = ?", pid)
    return {"ok": True}


# ---- recordings -----------------------------------------------------------

@app.get("/api/recordings")
def list_recordings():
    recs = db.rows("SELECT id, title, created_at, duration, status, is_demo FROM recordings ORDER BY created_at DESC")
    for r in recs:
        sp = db.rows("SELECT label, color FROM speakers WHERE recording_id = ? ORDER BY color", r["id"])
        r["speakers"] = [s["label"] for s in sp]
        r["colors"] = [s["color"] for s in sp]
    return recs


@app.post("/api/recordings")
async def upload_recording(audio_file: UploadFile = File(...), title: str = Form("")):
    wav = await _save_upload(audio_file, "rec")
    dur = audio.duration(wav)
    if dur > MAX_RECORDING_SECONDS:
        wav.unlink(missing_ok=True)
        raise HTTPException(400, "Recordings can be up to 30 minutes long.")
    rec_id = db.execute(
        "INSERT INTO recordings (title, created_at, duration, audio_path, status, stage) VALUES (?,?,?,?,?,?)",
        title.strip() or "Conversation", db.now(), dur, str(wav), "processing", "Starting")
    threading.Thread(target=pipeline.process, args=(rec_id,), daemon=True).start()
    return {"id": rec_id}


@app.post("/api/recordings/demo")
def load_demo():
    if not demo.available():
        raise HTTPException(404, "Demo files are missing")
    rec_id = demo.create_recording()
    threading.Thread(target=demo.process, args=(rec_id,), daemon=True).start()
    return {"id": rec_id}


@app.get("/api/recordings/{rec_id}")
def get_recording(rec_id: int):
    rec = _recording_or_404(rec_id)
    rec.pop("audio_path")
    rec["insights"] = json.loads(rec["insights"]) if rec["insights"] else None
    speakers = db.rows("SELECT id, label, person_id, suggested_person_id, match_score, status, clip_start, clip_end,"
                       " speech_seconds, color FROM speakers WHERE recording_id = ? ORDER BY color", rec_id)
    for s in speakers:
        if s["suggested_person_id"]:
            p = db.row("SELECT name FROM people WHERE id = ?", s["suggested_person_id"])
            s["suggested_name"] = p["name"] if p else None
    rec["speakers"] = speakers
    rec["segments"] = db.rows("SELECT id, speaker_id, start, end, text, language, translation, confidence"
                              " FROM segments WHERE recording_id = ? ORDER BY start", rec_id)
    rec["sarvam"] = config.sarvam_enabled()
    return rec


@app.delete("/api/recordings/{rec_id}")
def delete_recording(rec_id: int):
    rec = _recording_or_404(rec_id)
    Path(rec["audio_path"]).unlink(missing_ok=True)
    db.execute("DELETE FROM recordings WHERE id = ?", rec_id)
    return {"ok": True}


@app.get("/api/recordings/{rec_id}/audio")
def recording_audio(rec_id: int):
    return FileResponse(_recording_or_404(rec_id)["audio_path"], media_type="audio/wav")


@app.get("/api/recordings/{rec_id}/clip")
def recording_clip(rec_id: int, start: float, end: float):
    rec = _recording_or_404(rec_id)
    if end <= start or end - start > 120:
        raise HTTPException(400, "Bad clip range")
    return Response(audio.clip_wav(Path(rec["audio_path"]), start, end), media_type="audio/wav")


# ---- naming speakers ------------------------------------------------------

class NameBody(BaseModel):
    name: str
    save_voice: bool = False


@app.post("/api/speakers/{sid}/name")
def name_speaker(sid: int, body: NameBody):
    """'This is Ramesh': relabel every line of this voice; optionally save the voice (with consent)."""
    sp = _speaker_or_404(sid)
    name = _clean_name(body.name)
    person = _find_person(name)
    if body.save_voice:
        if not person:
            pid = db.execute("INSERT INTO people (name, voiceprints, consent_at, created_at) VALUES (?,?,?,?)",
                             name, "[]", db.now(), db.now())
            person = db.row("SELECT * FROM people WHERE id = ?", pid)
        db.add_voiceprint(person["id"], db.vec(sp["voiceprint"]))
        db.execute("UPDATE people SET consent_at = ? WHERE id = ?", db.now(), person["id"])
    db.execute("UPDATE speakers SET label = ?, person_id = ?, suggested_person_id = NULL, status = 'named'"
               " WHERE id = ?", name, person["id"] if person else None, sid)
    return {"ok": True, "label": name, "saved": body.save_voice}


class ConfirmBody(BaseModel):
    yes: bool


@app.post("/api/speakers/{sid}/confirm")
def confirm_speaker(sid: int, body: ConfirmBody):
    """Resolve a weak match ("Priya?"). Yes: name it and learn from it. No: treat as a new speaker."""
    sp = _speaker_or_404(sid)
    person = db.row("SELECT * FROM people WHERE id = ?", sp["suggested_person_id"]) if sp["suggested_person_id"] else None
    if body.yes and person:
        db.add_voiceprint(person["id"], db.vec(sp["voiceprint"]))
        db.execute("UPDATE speakers SET label = ?, person_id = ?, suggested_person_id = NULL, status = 'known'"
                   " WHERE id = ?", person["name"], person["id"], sid)
        return {"ok": True, "label": person["name"]}
    label = _next_speaker_label(sp["recording_id"])
    db.execute("UPDATE speakers SET label = ?, suggested_person_id = NULL, status = 'unknown' WHERE id = ?", label, sid)
    return {"ok": True, "label": label}


@app.post("/api/speakers/{sid}/skip")
def skip_speaker(sid: int):
    _speaker_or_404(sid)
    db.execute("UPDATE speakers SET status = 'skipped' WHERE id = ?", sid)
    return {"ok": True}


class MergeBody(BaseModel):
    into: int


@app.post("/api/speakers/{sid}/merge")
def merge_speakers(sid: int, body: MergeBody):
    """'Speaker 2 and Speaker 5 are the same person.'"""
    a, b = _speaker_or_404(sid), _speaker_or_404(body.into)
    if a["recording_id"] != b["recording_id"] or a["id"] == b["id"]:
        raise HTTPException(400, "Those speakers can't be merged")
    db.execute("UPDATE segments SET speaker_id = ? WHERE speaker_id = ?", b["id"], a["id"])
    db.execute("UPDATE speakers SET speech_seconds = speech_seconds + ? WHERE id = ?", a["speech_seconds"], b["id"])
    db.execute("DELETE FROM speakers WHERE id = ?", a["id"])
    return {"ok": True}


class ReassignBody(BaseModel):
    speaker_id: int


@app.post("/api/segments/{seg_id}/speaker")
def reassign_segment(seg_id: int, body: ReassignBody):
    """'This isn't Ramesh': move one line to another speaker."""
    seg = db.row("SELECT * FROM segments WHERE id = ?", seg_id)
    sp = _speaker_or_404(body.speaker_id)
    if not seg or seg["recording_id"] != sp["recording_id"]:
        raise HTTPException(400, "Can't move that line")
    db.execute("UPDATE segments SET speaker_id = ? WHERE id = ?", sp["id"], seg_id)
    return {"ok": True}


# ---- understanding --------------------------------------------------------

@app.post("/api/recordings/{rec_id}/insights")
def make_insights(rec_id: int):
    _recording_or_404(rec_id)
    return insights.generate(rec_id)


class AskBody(BaseModel):
    question: str


@app.post("/api/recordings/{rec_id}/ask")
def ask(rec_id: int, body: AskBody):
    _recording_or_404(rec_id)
    if not body.question.strip():
        raise HTTPException(400, "Ask a question")
    res = insights.ask(rec_id, body.question.strip())
    segs = {s["id"]: s for s in db.rows("SELECT id, start, end FROM segments WHERE recording_id = ?", rec_id)}
    lines = [segs[i] for i in res["line_ids"] if i in segs]
    if lines:  # proof clip = the most relevant line
        res["clip"] = {"start": lines[0]["start"], "end": lines[0]["end"]}
    return res


class TranslateBody(BaseModel):
    target: str = "en-IN"


@app.post("/api/recordings/{rec_id}/translate")
def translate(rec_id: int, body: TranslateBody):
    _recording_or_404(rec_id)
    segs = db.rows("SELECT id, text, language FROM segments WHERE recording_id = ? AND text != ''"
                   " AND (translation IS NULL OR translation = '')", rec_id)
    if config.claude_enabled():  # one request per 60 lines
        for sid, out in llm.translate_lines(segs, body.target).items():
            db.execute("UPDATE segments SET translation = ? WHERE id = ?", out, sid)
        return {"translated": len(segs)}
    if not config.sarvam_enabled():
        raise sarvam.KeyNotSet(llm.NO_KEY)
    for s in segs:
        out = sarvam.translate(s["text"], s["language"] or "auto", body.target)
        db.execute("UPDATE segments SET translation = ? WHERE id = ?", out, s["id"])
    return {"translated": len(segs)}


class UnderstandBody(BaseModel):
    text: str
    expect: str = "command"  # command | name


@app.post("/api/understand")
def understand(body: UnderstandBody):
    """Smarter voice commands with Claude: what the user wants, and any name they said.
    Without a key the app keeps using its built-in keyword rules."""
    if not config.claude_enabled():
        raise sarvam.KeyNotSet("key not set: add ANTHROPIC_API_KEY to .env to enable this")
    text = body.text.strip()[:300]
    if not text:
        return {"intent": "unknown", "name": ""}
    return llm.understand(text, body.expect)


@app.post("/api/stt")
async def stt(audio_file: UploadFile = File(...), language: str = Form("unknown")):
    """Short voice commands, for browsers without built-in speech recognition."""
    if not config.sarvam_enabled():
        raise sarvam.KeyNotSet()
    wav = await _save_upload(audio_file, "cmd")
    try:
        data = wav.read_bytes()
    finally:
        wav.unlink(missing_ok=True)
    text, lang = sarvam.transcribe(data, language)
    return {"text": text, "language": lang}


# ---- frontend -------------------------------------------------------------

if (config.STATIC_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=config.STATIC_DIR / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    target = config.STATIC_DIR / path
    if path and target.is_file() and config.STATIC_DIR in target.resolve().parents:
        return FileResponse(target)
    index = config.STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return HTMLResponse("<h1>WhoSaid API is running</h1><p>The web app hasn't been built. "
                        "Run <code>docker compose up --build</code>.</p>")
