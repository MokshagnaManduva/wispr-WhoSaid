"""WhoSaid API + static frontend, served on one port."""
from __future__ import annotations

import json
import logging
import mimetypes
import re
from urllib.parse import quote
import threading
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import audio, calendar, config, db, demo, guard, insights, intros, llm, localmt, localstt, memory, pipeline, report, sarvam, share, voice, whois
from .guard import rate_limit

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("whosaid")

# No interactive API docs on a public server.
app = FastAPI(title="WhoSaid", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(guard.GuardMiddleware)
MAX_RECORDING_SECONDS = config.MAX_RECORDING_MINUTES * 60


@app.on_event("startup")
def startup() -> None:
    db.init()
    db.backfill()
    threading.Thread(target=voice._get_extractor, daemon=True).start()  # warm the model
    resume_interrupted()
    demo.drop_demo_suffix()  # "(demo)" is no longer part of a loaded demo's title
    demo.upgrade_saved()  # clinic demos loaded before promises had dates


def resume_interrupted() -> None:
    """A restart stops any recording that was still being processed. Its audio is still on disk, so start it
    again (process() first clears the rows the cut-short run left). Demos are marked failed instead: opening
    one again makes a fresh copy in seconds. A re-transcription cut short just loses its stage note."""
    db.execute("UPDATE recordings SET stage = '' WHERE status = 'ready' AND stage != ''")
    for rec in db.rows("SELECT id, audio_path, is_demo FROM recordings WHERE status = 'processing' ORDER BY id"):
        if rec["is_demo"] or not Path(rec["audio_path"]).is_file():
            db.execute("UPDATE recordings SET status = 'error', stage = '',"
                       " error = 'Interrupted by a restart. Please record again.' WHERE id = ?", rec["id"])
            continue
        log.info("resuming recording %s after a restart", rec["id"])
        pipeline.set_stage(rec["id"], "Starting again after a restart")
        _start_processing(rec["id"], pipeline.process, rec["id"])


@app.middleware("http")
async def remember_base_url(request: Request, call_next):
    """Calendar events link back to the clip on the address the app was opened on (or PUBLIC_URL)."""
    calendar.set_base_url(str(request.base_url))
    return await call_next(request)


@app.exception_handler(sarvam.KeyNotSet)
def key_not_set(_: Request, exc: sarvam.KeyNotSet):
    return JSONResponse(status_code=503, content={"detail": str(exc), "key_not_set": True})


@app.exception_handler(sarvam.SarvamError)
def sarvam_error(_: Request, exc: sarvam.SarvamError):
    if isinstance(exc, sarvam.SarvamUnreachable):
        detail = "This needs the internet, and Sarvam can't be reached right now. Check the connection and try again."
    elif isinstance(exc, sarvam.SarvamRefused):
        detail = "Sarvam turned the key down (a wrong key, or no credit left). Check SARVAM_API_KEY and its balance."
    else:
        detail = f"Sarvam AI error: {exc}"
    return JSONResponse(status_code=502, content={"detail": detail})


@app.exception_handler(llm.ClaudeError)
def claude_error(_: Request, exc: llm.ClaudeError):
    return JSONResponse(status_code=502, content={"detail": f"Claude error: {exc}"})


# ---- helpers --------------------------------------------------------------

async def _save_upload(upload: UploadFile, prefix: str) -> Path:
    """Save an untrusted upload under a random name, with type and size checks, then convert it."""
    ext = Path(upload.filename or "").suffix.lower() or ".webm"
    if ext not in guard.ALLOWED_EXTENSIONS:
        raise HTTPException(400, "That file type isn't supported. Use an audio file (MP3, M4A, WAV, OGG, OPUS, a "
                                 "WhatsApp voice note) or a video (MP4, MOV, MKV, AVI, WEBM).")
    # A video: only its sound is wanted. ffmpeg takes the first sound track out below and the video is deleted.
    video = ext in guard.VIDEO_EXTENSIONS or (upload.content_type or "").startswith("video/")
    limit_mb = config.MAX_VIDEO_MB if video else config.MAX_UPLOAD_MB
    tmp = config.DATA_DIR / "audio" / f"{prefix}-{uuid.uuid4().hex[:10]}{ext}"
    size = 0
    try:
        with tmp.open("wb") as f:
            while chunk := await upload.read(1 << 20):
                size += len(chunk)
                if size > limit_mb * 1024 * 1024:
                    raise HTTPException(413, f"That {'video' if video else 'file'} is too big. The limit is {limit_mb} MB.")
                f.write(chunk)
        if size < 1000:
            raise HTTPException(400, "That recording is empty. Check that the microphone is allowed.")
        wav = tmp.with_name(tmp.stem + "-16k.wav")
        try:
            audio.to_wav16k(tmp, wav, max_seconds=MAX_RECORDING_SECONDS)
        except Exception:
            log.info("rejected upload %s (%d bytes)", ext, size)
            wav.unlink(missing_ok=True)
            if video:
                raise HTTPException(400, "Couldn't find any sound in that video. Check that it was recorded with "
                                         "sound, or send the audio on its own.") from None
            raise HTTPException(400, "Couldn't read that file as audio. Try an MP3, M4A, WAV or OGG file.") from None
        if video:
            log.info("video upload %s (%.1f MB): sound track taken out", ext, size / 1e6)
        return wav
    finally:
        tmp.unlink(missing_ok=True)


def _start_processing(rec_id: int, fn, *args) -> None:
    """Background processing through the shared queue, so a burst of uploads can't overload the server."""
    def on_wait():
        pipeline.set_stage(rec_id, "Waiting for other recordings to finish")
    threading.Thread(target=guard.run_queued, args=(on_wait, fn, *args), daemon=True).start()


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
    # "ramesh kumar" -> "Ramesh Kumar" (typed names; spoken ones arrive capitalised already)
    return " ".join(w[0].upper() + w[1:] if "a" <= w[0] <= "z" else w for w in name.split(" "))


def _find_person(name: str) -> dict | None:
    return db.row("SELECT * FROM people WHERE lower(name) = lower(?)", name)


def _next_speaker_label(rec_id: int, c=None) -> str:
    """The next free "Speaker N" in a recording. Pass `c` (an open connection) inside a transaction."""
    sql = "SELECT label FROM speakers WHERE recording_id = ?"
    found = c.execute(sql, (rec_id,)).fetchall() if c is not None else db.rows(sql, rec_id)
    labels = [s["label"] for s in found]
    nums = [int(m.group(1)) for lb in labels if (m := re.fullmatch(r"Speaker (\d+)", lb))]
    return f"Speaker {max(nums, default=0) + 1}"


# ---- status ---------------------------------------------------------------

@app.get("/api/status")
def status():
    # What the last call to Sarvam showed ("ok", "refused": no credit or a wrong key, "unreachable", "unknown"),
    # with a sentence for the note on Home and in Settings. Checked in the background when not known to be ok.
    sarvam.probe_soon()
    sarvam_state, sarvam_note = sarvam.state()
    return {"sarvam": config.sarvam_enabled(), "claude": config.claude_enabled(), "llm": config.llm_enabled(),
            "sarvam_state": sarvam_state, "sarvam_note": sarvam_note,
            "demo": demo.available(), "offline_translate": localmt.available(),
            # speech-to-text on this computer (app/localstt.py) and the languages it has models for
            "offline_stt": localstt.available(),
            "offline_stt_languages": localstt.languages() if localstt.available() else [],
            "limits": {"upload_mb": config.MAX_UPLOAD_MB, "video_mb": config.MAX_VIDEO_MB,
                       "minutes": config.MAX_RECORDING_MINUTES},
            "thresholds": {"auto": config.AUTO_MATCH, "maybe": config.MAYBE_MATCH,
                           "noisy_snr_db": config.NOISY_SNR_DB, "enrol_min_snr_db": config.ENROL_MIN_SNR_DB}}


# ---- people (registered voices) -------------------------------------------

@app.get("/api/people")
def list_people():
    return memory.list_people()


@app.get("/api/people/{pid}")
def get_person(pid: int):
    """One person across every conversation: talk time, conversations, recent lines, promises."""
    p = memory.person(pid)
    if not p:
        raise HTTPException(404, "Person not found")
    return p


def _read_words(text: str) -> list[str]:
    import unicodedata
    t = unicodedata.normalize("NFC", (text or "").lower())
    t = "".join(ch if (ch.isalnum() or unicodedata.category(ch).startswith("M")) else " " for ch in t)
    return [w for w in t.split() if len(w) >= 2]


def _same_word(a: str, b: str) -> bool:
    """The same word as speech-to-text may write it: equal, a shared start of four letters (endings differ in Hindi
    and Telugu), or one letter off in a long word."""
    if a == b:
        return True
    if min(len(a), len(b)) >= 4 and a[:4] == b[:4]:
        return True
    return min(len(a), len(b)) >= 5 and abs(len(a) - len(b)) <= 1 and nlu_edit_distance(a, b) <= 1


def nlu_edit_distance(a: str, b: str) -> int:
    from .nlu import edit_distance
    return edit_distance(a, b)


def _sentences_read(samples, wav_bytes: bytes, expected: str, language: str) -> tuple[bool | None, float]:
    """Did this clip have the sentences on the screen read aloud? (True / False / None when it can't be checked,
    share of their words that were heard). Sarvam writes the words when it is answering; otherwise the model on
    this computer, for the three languages it knows. A language neither can write is not checked."""
    want = _read_words(expected)
    if len(want) < 6:
        return None, 0.0
    texts: list[str] = []
    checked = False
    if config.sarvam_enabled() and sarvam.state()[0] not in ("refused", "unreachable"):
        try:
            text, _ = sarvam.transcribe(wav_bytes, language or "unknown", tries=1)
            texts.append(text)
            checked = True          # Sarvam answered: no words means nothing was read
        except sarvam.SarvamError:
            pass
    base = (language or "").split("-")[0].lower()
    if not checked and localstt.available() and base in localstt.languages():
        try:
            h = localstt.hear_short(samples[: 20 * audio.SR], language)
            texts += [h.get("text") or "", h.get("english") or "", *(h.get("alternatives") or [])]
            # the small models write nothing when they are unsure (a loud hall): that is not proof of silence
            checked = any(t.strip() for t in texts)
        except Exception:  # noqa: BLE001 - a check that can't run must not block a registration
            log.exception("could not check the sentences read for a registration")
    if not checked:
        return None, 0.0
    best = 0.0
    for t in texts:
        got = _read_words(t)
        if got:
            best = max(best, sum(any(_same_word(w, g) for g in got) for w in want) / len(want))
    return best >= config.ENROL_MIN_WORDS_READ, best


@app.post("/api/people", dependencies=[Depends(rate_limit("enrol", per_ip=20, total=200))])
async def register_person(name: str = Form(...), consent: str = Form(...), audio_file: UploadFile = File(...),
                          expected: str = Form(""), language: str = Form("")):
    """Register a voice. Requires the person's spoken consent ("I agree") captured by the app. `expected` is the
    text the app showed to be read aloud and `language` its language: when given, the clip must contain it."""
    if consent.lower() not in ("true", "yes", "1"):
        raise HTTPException(400, "A voice profile needs the person's consent.")
    name = _clean_name(name)
    wav = await _save_upload(audio_file, "enrol")
    try:
        samples = audio.load(wav)
        # Refuse only clearly unusable audio: the threshold sits below every simulated-hall clip, because
        # registering in the room itself is the best way to be recognised there (docs/benchmark.md).
        # Under 2 s of detected speech is refused too: snr_estimate then reports 99 dB, and the voiceprint would be
        # made from the whole clip, noise and all (white noise at -3 dB got through that way).
        regions = voice.speech_regions(samples)
        snr = voice.snr_estimate(samples, regions)
        spoken = sum(e - s for s, e in regions)
        if spoken < config.ENROL_MIN_SPEECH_SECONDS:
            return JSONResponse(status_code=422, content={
                "detail": "I couldn't hear you read the sentences. Read them aloud, close to the microphone, "
                          "and try again.", "code": "not_read", "speech_seconds": round(spoken, 1)})
        if snr < config.ENROL_MIN_SNR_DB:
            return JSONResponse(status_code=422, content={
                "detail": "Too noisy to remember this voice. Move closer and try again.",
                "code": "too_noisy", "snr_db": round(snr, 1)})
        # The room's own talk can pass both checks above. The sentences on the screen can't be read by accident.
        read, share_read = await run_in_threadpool(_sentences_read, samples, wav.read_bytes(), expected, language)
        if read is False:
            log.info("registration refused: %.0f%% of the sentences' words heard", 100 * share_read)
            return JSONResponse(status_code=422, content={
                "detail": "I couldn't hear you read the sentences. Read them aloud, close to the microphone, "
                          "and try again.", "code": "not_read", "words_read": round(share_read, 2)})
        vp = voice.enrolment_voiceprint(samples)
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        wav.unlink(missing_ok=True)  # keep only the voiceprint, never the enrolment audio
    existing = _find_person(name)
    # The same voice under a second name would be named by whichever print scores higher on the day. If this
    # voice already names somebody else (a match the app would act on by itself), say so instead of saving it.
    names = {p["id"]: p["name"] for p in db.rows("SELECT id, name FROM people")}
    scores = [(max(float(vp @ p) for p in prints), pid) for pid, prints in db.people_with_prints()
              if prints and not (existing and pid == existing["id"])]
    if scores and max(scores)[0] >= config.AUTO_MATCH:
        score, other = max(scores)
        return JSONResponse(status_code=409, content={
            "detail": f"This voice is already saved as {names.get(other, 'someone else')}. If that name is wrong, fix it "
                      f"on their page; to save the voice under a new name, delete {names.get(other, 'them')} first.",
            "code": "voice_taken", "existing_id": other, "score": round(score, 2)})
    if existing:
        db.add_voiceprint(existing["id"], vp, registration=True)
        db.execute("UPDATE people SET consent_at = ? WHERE id = ?", db.now(), existing["id"])
        pid = existing["id"]
    else:
        pid = db.execute("INSERT INTO people (name, voiceprints, consent_at, created_at) VALUES (?,?,?,?)",
                         name, json.dumps([[round(float(x), 6) for x in vp]]), db.now(), db.now())
    return db.public_person(db.row("SELECT * FROM people WHERE id = ?", pid))


class PersonPatch(BaseModel):
    name: str


@app.patch("/api/people/{pid}", dependencies=[Depends(rate_limit("rename", per_ip=120, total=1200))])
def rename_person(pid: int, body: PersonPatch):
    """Fix a misheard or misspelt name everywhere: the person and every voice linked to them.
    Summaries refer to speakers by [S<id>] tags, so they show the new name at once."""
    if not db.row("SELECT id FROM people WHERE id = ?", pid):
        raise HTTPException(404, "Person not found")
    name = _clean_name(body.name)
    other = _find_person(name)
    if other and other["id"] != pid:
        # Two people can't share a name (naming links by name). Joining them is a merge, not a rename.
        return JSONResponse(status_code=409, content={
            "detail": f"There is already someone called {other['name']}. If they are the same person, they need "
                      f"merging; otherwise pick a different name.", "existing_id": other["id"]})
    with db.conn() as c:
        c.execute("UPDATE people SET name = ? WHERE id = ?", (name, pid))
        c.execute("UPDATE speakers SET label = ? WHERE person_id = ?", (name, pid))
        c.execute("UPDATE speakers SET label = ? WHERE suggested_person_id = ? AND status = 'maybe'", (f"{name}?", pid))
    return {"ok": True, "name": name}


@app.delete("/api/people/{pid}")
def delete_person(pid: int, keep_names: bool = False):
    """Erase a person: their saved voiceprints, and the voiceprint of every voice linked to them in old
    conversations. By default those voices also lose the name and go back to "Speaker N" (status unknown);
    with keep_names the name stays on those conversations as plain text, linked to nobody."""
    if not db.row("SELECT id FROM people WHERE id = ?", pid):
        raise HTTPException(404, "Person not found")
    changed = 0
    with db.conn() as c:  # one transaction: all of it, or none of it
        linked = c.execute("SELECT id, recording_id, status FROM speakers WHERE person_id = ?"
                           " OR (suggested_person_id = ? AND status = 'maybe') ORDER BY recording_id, color",
                           (pid, pid)).fetchall()
        for sp in linked:
            if keep_names and sp["status"] != "maybe":
                c.execute("UPDATE speakers SET person_id = NULL, voiceprint = '[]',"
                          " status = CASE WHEN status = 'known' THEN 'named' ELSE status END WHERE id = ?", (sp["id"],))
            else:
                c.execute("UPDATE speakers SET label = ?, person_id = NULL, suggested_person_id = NULL, match_score = 0,"
                          " status = 'unknown', voiceprint = '[]' WHERE id = ?",
                          (_next_speaker_label(sp["recording_id"], c), sp["id"]))
            changed += 1
        c.execute("DELETE FROM people WHERE id = ?", (pid,))
    return {"ok": True, "voices": changed}


# ---- recordings -----------------------------------------------------------

@app.get("/api/recordings")
def list_recordings():
    recs = db.rows("SELECT id, title, created_at, duration, status, is_demo FROM recordings ORDER BY created_at DESC")
    for r in recs:
        sp = db.rows("SELECT label, color FROM speakers WHERE recording_id = ? ORDER BY color", r["id"])
        r["speakers"] = [s["label"] for s in sp]
        r["colors"] = [s["color"] for s in sp]
    return recs


@app.post("/api/recordings", dependencies=[Depends(rate_limit("upload", per_ip=20, total=200))])
async def upload_recording(audio_file: UploadFile = File(...), title: str = Form("")):
    if guard.queue_full():
        raise HTTPException(503, "WhoSaid is busy with other recordings. Please try again in a few minutes.")
    wav = await _save_upload(audio_file, "rec")
    dur = audio.duration(wav)
    if dur > MAX_RECORDING_SECONDS:
        wav.unlink(missing_ok=True)
        raise HTTPException(400, f"Recordings can be up to {config.MAX_RECORDING_MINUTES:g} minutes long.")
    if dur < 1:
        wav.unlink(missing_ok=True)
        raise HTTPException(400, "That recording is too short.")
    rec_id = db.execute(
        "INSERT INTO recordings (title, created_at, duration, audio_path, status, stage) VALUES (?,?,?,?,?,?)",
        title.strip()[:120] or "Conversation", db.now(), dur, str(wav), "processing", "Starting")
    _start_processing(rec_id, pipeline.process, rec_id)
    return {"id": rec_id}


class DemoBody(BaseModel):
    id: str = "clinic"


@app.get("/api/demos")
def list_demos():
    return demo.catalogue()


@app.post("/api/recordings/demo", dependencies=[Depends(rate_limit("demo", per_ip=30, total=300))])
def load_demo(body: DemoBody | None = None):
    demo_id = (body.id if body else "clinic") or "clinic"
    if not demo.exists(demo_id):
        raise HTTPException(404, "That demo isn't available")
    if (already := demo.existing(demo_id)) is not None:
        return {"id": already}
    if guard.queue_full():
        raise HTTPException(503, "WhoSaid is busy with other recordings. Please try again in a few minutes.")
    rec_id = demo.create_recording(demo_id)
    _start_processing(rec_id, demo.process, rec_id, demo_id)
    return {"id": rec_id}


@app.post("/api/recordings/{rec_id}/fresh", dependencies=[Depends(rate_limit("demo", per_ip=30, total=300))])
def fresh_demo(rec_id: int):
    """Start a demo again as it first opened: the copy with everyone's names, merges and edits is deleted
    and a new one is made. People saved from it stay."""
    rec = _recording_or_404(rec_id)
    demo_id = next((d["id"] for d in demo.catalogue() if demo.title_of(d["id"]) == rec["title"]), None)
    if not rec["is_demo"] or demo_id is None:
        raise HTTPException(400, "Only a demo can be started again.")
    if guard.queue_full():
        raise HTTPException(503, "WhoSaid is busy with other recordings. Please try again in a few minutes.")
    delete_recording(rec_id)
    new_id = demo.create_recording(demo_id)
    _start_processing(new_id, demo.process, new_id, demo_id)
    return {"id": new_id}


@app.get("/api/recordings/{rec_id}")
def get_recording(rec_id: int):
    rec = _recording_or_404(rec_id)
    rec.pop("audio_path")
    rec["insights"] = json.loads(rec["insights"]) if rec["insights"] else None
    rec["diag"] = json.loads(rec["diag"]) if rec.get("diag") else None  # how it was worked out (NULL on older ones)
    rec["noisy"] = bool(rec.get("noisy"))  # snr_db / noisy: how noisy the room was (NULL before this was measured)
    # intro_line_id: the line in which this voice said its own name, when that is how it was named (app/intros.py)
    speakers = db.rows("SELECT id, label, person_id, suggested_person_id, match_score, status, clip_start, clip_end,"
                       " speech_seconds, color, intro_line_id FROM speakers WHERE recording_id = ? ORDER BY color", rec_id)
    saved_voice = {p["id"] for p in db.rows("SELECT id FROM people WHERE voiceprints != '[]'")}
    for s in speakers:
        s["voice_saved"] = s["person_id"] in saved_voice
        if s["suggested_person_id"]:
            p = db.row("SELECT name FROM people WHERE id = ?", s["suggested_person_id"])
            s["suggested_name"] = p["name"] if p else None
    rec["speakers"] = speakers
    rec["segments"] = db.rows("SELECT id, speaker_id, start, end, text, language, translation, confidence, overlaps,"
                              " original_text, stt_failed, translation_offline, stt_offline FROM segments"
                              " WHERE recording_id = ? ORDER BY start", rec_id)
    for seg in rec["segments"]:
        seg["overlaps"] = json.loads(seg["overlaps"]) if seg["overlaps"] else []
        seg["edited"] = seg.pop("original_text") is not None
        seg["stt_failed"] = bool(seg["stt_failed"])
        # Words written on this computer (rougher; Sarvam redoes them). An edited line's words are the user's.
        seg["stt_offline"] = bool(seg["stt_offline"] and seg["text"] and not seg["edited"])
        seg["translation_offline"] = bool(seg["translation_offline"] and seg["translation"])
    rec["tasks"] = memory.tasks(rec_id=rec_id)
    rec["sarvam"] = config.sarvam_enabled()
    # The visit report (app/report.py): there only once someone asked for it. `report_offer`: "suggest" when the
    # words read like a clinic or hospital visit (the page offers it in a card), "quiet" when a report could be
    # written but nothing suggests one (one small line), None when it can't be (no words; no model and not the
    # clinic demo).
    rec["report"] = json.loads(rec["report"]) if rec.get("report") else None
    can_write = any(seg["text"] for seg in rec["segments"]) and (config.llm_enabled() or demo.has_report(rec))
    rec["report_offer"] = None if not can_write else "suggest" if report.looks_clinical(rec["segments"]) else "quiet"
    return rec


@app.delete("/api/recordings/{rec_id}")
def delete_recording(rec_id: int):
    rec = _recording_or_404(rec_id)
    Path(rec["audio_path"]).unlink(missing_ok=True)
    Path(rec["audio_path"]).with_suffix(".peaks.json").unlink(missing_ok=True)
    db.execute("DELETE FROM recordings WHERE id = ?", rec_id)
    return {"ok": True}


@app.get("/api/recordings/{rec_id}/audio")
def recording_audio(rec_id: int):
    return FileResponse(_recording_or_404(rec_id)["audio_path"], media_type="audio/wav")


class RecordingPatch(BaseModel):
    title: str


@app.patch("/api/recordings/{rec_id}")
def rename_recording(rec_id: int, body: RecordingPatch):
    _recording_or_404(rec_id)
    title = re.sub(r"\s+", " ", body.title or "").strip()
    if not title or len(title) > 120:
        raise HTTPException(400, "Please give a title (up to 120 characters).")
    db.execute("UPDATE recordings SET title = ? WHERE id = ?", title, rec_id)
    # The title is the person's own now: the page no longer says it was suggested (app/titles.py).
    row = db.row("SELECT diag FROM recordings WHERE id = ?", rec_id)
    try:
        diag = json.loads(row["diag"]) if row and row["diag"] else None
    except ValueError:
        diag = None
    if isinstance(diag, dict) and diag.pop("title_by", None):
        db.execute("UPDATE recordings SET diag = ? WHERE id = ?", json.dumps(diag), rec_id)
    return {"ok": True, "title": title}


PEAK_BUCKETS = 600


@app.get("/api/recordings/{rec_id}/peaks")
def recording_peaks(rec_id: int):
    """A light waveform for the player: the loudest sample in each of ~600 slices, 0..1.
    Cached next to the audio file, since the audio never changes after upload."""
    path = Path(_recording_or_404(rec_id)["audio_path"])
    cache = path.with_suffix(".peaks.json")
    if cache.exists() and cache.stat().st_mtime >= path.stat().st_mtime:
        return json.loads(cache.read_text())
    out = {"peaks": audio.peaks(path, PEAK_BUCKETS), "duration": audio.duration(path)}
    cache.write_text(json.dumps(out))
    return out


@app.get("/api/recordings/{rec_id}/clip")
def recording_clip(rec_id: int, start: float, end: float, format: str = "wav"):
    """A cut of the original audio. format=mp3 is for sending a clip as proof (falls back to WAV without ffmpeg)."""
    rec = _recording_or_404(rec_id)
    if end <= start or end - start > 120:
        raise HTTPException(400, "Bad clip range")
    if format == "mp3":
        mp3 = audio.clip_mp3(Path(rec["audio_path"]), start, end)
        if mp3:
            return Response(mp3, media_type="audio/mpeg")
    return Response(audio.clip_wav(Path(rec["audio_path"]), start, end), media_type="audio/wav")


@app.post("/api/recordings/{rec_id}/transcribe", dependencies=[Depends(rate_limit("transcribe", per_ip=10, total=100))])
def transcribe_recording(rec_id: int):
    """'Try again' for lines whose speech-to-text failed, or 'Transcribe now' for a recording made before a
    Sarvam key was set. Runs in the background through the processing queue; the page polls `stage`."""
    rec = _recording_or_404(rec_id)
    if rec["is_demo"]:
        raise HTTPException(400, "Demo conversations come with their words already.")
    if rec["status"] != "ready":
        raise HTTPException(409, "This conversation is still being processed.")
    if not config.sarvam_enabled():
        raise sarvam.KeyNotSet()
    n = len(pipeline.missing_lines(rec_id))
    if not n:
        return {"queued": 0}
    if guard.queue_full():
        raise HTTPException(503, "WhoSaid is busy with other recordings. Please try again in a few minutes.")
    if not pipeline.claim_transcription(rec_id):
        return {"queued": n, "already": True}
    def on_wait():
        db.execute("UPDATE recordings SET stage = ? WHERE id = ?", "Waiting for other recordings to finish", rec_id)
    db.execute("UPDATE recordings SET stage = ? WHERE id = ?", "Writing down the missing lines", rec_id)
    threading.Thread(target=guard.run_queued, args=(on_wait, pipeline.transcribe_missing, rec_id), daemon=True).start()
    return {"queued": n}


# ---- naming speakers ------------------------------------------------------

class NameBody(BaseModel):
    name: str
    save_voice: bool = False


@app.post("/api/speakers/{sid}/name")
def name_speaker(sid: int, body: NameBody):
    """'This is Ramesh': relabel every line of this voice. `save_voice` is the person's spoken "I agree"
    (or the ticked "Remember this voice" box); without it nothing biometric is stored."""
    sp = _speaker_or_404(sid)
    name = _clean_name(body.name)
    # Every name is a person, so they can be followed across conversations. The voice itself is only
    # saved with consent; without it, the person just has a name.
    person = db.row("SELECT * FROM people WHERE id = ?", db.person_for_name(name))
    vp = db.vec(sp["voiceprint"])
    saved = body.save_voice and vp.size > 0  # a voice erased with its person can't be saved again
    # A person who already has a saved voice keeps it as it is when this voice doesn't sound like theirs
    # (another Priya, or a slip of the tongue): the lines get the name, the saved voice is not touched.
    differs = False
    if saved:
        theirs = [p for pid, prints in db.people_with_prints() if pid == person["id"] for p in prints]
        if theirs and max(float(vp @ p) for p in theirs) < config.SAME_NAME_MIN_MATCH:
            saved, differs = False, True
    if saved:
        db.add_voiceprint(person["id"], vp)
        db.execute("UPDATE people SET consent_at = ? WHERE id = ?", db.now(), person["id"])
    db.execute("UPDATE speakers SET label = ?, person_id = ?, suggested_person_id = NULL, status = 'named'"
               " WHERE id = ?", name, person["id"], sid)
    return {"ok": True, "label": name, "saved": saved, "voice_differs": differs}


class SpeakerPatch(BaseModel):
    label: str


@app.patch("/api/speakers/{sid}", dependencies=[Depends(rate_limit("rename", per_ip=120, total=1200))])
def fix_speaker_label(sid: int, body: SpeakerPatch):
    """Fix the spelling of a name on a voice that isn't linked to a person (its name was kept when the person
    was deleted). Voices linked to a person are renamed with PATCH /api/people/{id}, everywhere at once."""
    sp = _speaker_or_404(sid)
    if sp["person_id"]:
        return JSONResponse(status_code=409, content={"detail": "This voice belongs to a person: rename the person.",
                                                      "person_id": sp["person_id"]})
    if sp["status"] not in ("named", "known"):
        raise HTTPException(400, "Name this voice first.")
    label = _clean_name(body.label)
    db.execute("UPDATE speakers SET label = ? WHERE id = ?", label, sid)
    return {"ok": True, "label": label}


class ConfirmBody(BaseModel):
    yes: bool


@app.post("/api/speakers/{sid}/confirm")
def confirm_speaker(sid: int, body: ConfirmBody):
    """Resolve a weak match ("Priya?"). Yes: name it and learn from it. No: treat as a new speaker.
    Learning adds this voice to Priya's prints only because she already agreed to have her voice saved
    (a "maybe" can only come from saved prints); a person without consent on record gets no print."""
    sp = _speaker_or_404(sid)
    person = db.row("SELECT * FROM people WHERE id = ?", sp["suggested_person_id"]) if sp["suggested_person_id"] else None
    if body.yes and person:
        vp = db.vec(sp["voiceprint"])
        if person["consent_at"] and vp.size > 0:
            db.add_voiceprint(person["id"], vp)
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


@app.post("/api/speakers/{sid}/unname")
def unname_speaker(sid: int):
    """'That isn't Ravi': take a name off a voice (for one the app took from the conversation and got wrong). The
    voice goes back to "Speaker N", new and unnamed; the person stays in People."""
    sp = _speaker_or_404(sid)
    db.execute("UPDATE speakers SET label = ?, person_id = NULL, suggested_person_id = NULL, status = 'unknown',"
               " intro_line_id = NULL WHERE id = ?", _next_speaker_label(sp["recording_id"]), sid)
    return {"ok": True}


class WhoIsBody(BaseModel):
    text: str = ""
    prev: str = ""
    voices: list[int] = []   # people whose saved voice was heard in the last while (POST /api/whois/voice)


@app.post("/api/whois", dependencies=[Depends(rate_limit("understand", per_ip=200, total=2000))])
def who_is(body: WhoIsBody):
    """While recording, with "Tell me who this is" on: a caption in which someone gives their name. Replies
    {name, person_id, brief}; `brief` is a short spoken recap of that person, only for someone already known
    from an earlier conversation (app/whois.py). Rules only, so it is called for every finished caption."""
    return whois.whois(body.text, body.prev, body.voices[:8])


@app.post("/api/whois/voice", dependencies=[Depends(rate_limit("understand", per_ip=200, total=2000))])
async def who_is_voice(audio_file: UploadFile = File(...)):
    """While recording, with "Tell me who this is" on: the last few seconds of sound, checked against the saved
    voices. Replies {people: [{person_id, name, score}]}: sure matches only, never the main user. Nothing is
    stored; the clip is deleted at once."""
    wav = await _save_upload(audio_file, "who")
    try:
        samples = await run_in_threadpool(audio.load, wav)
        return {"people": await run_in_threadpool(whois.heard_voices, samples)}
    finally:
        wav.unlink(missing_ok=True)


class MergeBody(BaseModel):
    into: int


@app.post("/api/speakers/{sid}/merge")
def merge_speakers(sid: int, body: MergeBody):
    """'Speaker 2 and Speaker 5 are the same person.'"""
    a, b = _speaker_or_404(sid), _speaker_or_404(body.into)
    if a["recording_id"] != b["recording_id"] or a["id"] == b["id"]:
        raise HTTPException(400, "Those speakers can't be merged")
    db.execute("UPDATE segments SET speaker_id = ? WHERE speaker_id = ?", b["id"], a["id"])
    # Overlap notes that pointed at the merged speaker now point at the one it joined; drop self-overlaps.
    for seg in db.rows("SELECT id, speaker_id, overlaps FROM segments WHERE recording_id = ? AND overlaps IS NOT NULL",
                       a["recording_id"]):
        ov = [[b["id"] if o[0] == a["id"] else o[0], o[1], o[2]] for o in json.loads(seg["overlaps"])]
        ov = [o for o in ov if o[0] != seg["speaker_id"]]
        db.execute("UPDATE segments SET overlaps = ? WHERE id = ?", json.dumps(ov) if ov else None, seg["id"])
    db.execute("UPDATE tasks SET owner_speaker_id = ? WHERE owner_speaker_id = ?", b["id"], a["id"])
    db.execute("UPDATE tasks SET to_speaker_id = CASE WHEN owner_speaker_id = ? THEN NULL ELSE ? END"
               " WHERE to_speaker_id = ?", b["id"], b["id"], a["id"])
    db.execute("UPDATE speakers SET speech_seconds = speech_seconds + ? WHERE id = ?", a["speech_seconds"], b["id"])
    db.execute("DELETE FROM speakers WHERE id = ?", a["id"])
    report.retag(a["recording_id"], a["id"], b["id"])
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


class SegmentPatch(BaseModel):
    text: str | None = None
    revert: bool = False


@app.patch("/api/segments/{seg_id}")
def edit_segment(seg_id: int, body: SegmentPatch):
    """Fix the words of one line. The first edit stores the original text and translation;
    `revert` puts them back. The translation is cleared on edit because it no longer matches.
    `stt_offline` is left in the row on purpose: an edited line counts as the user's words (the API shows it as
    false and Sarvam never redoes it), and undoing the edit brings back the offline words with their flag."""
    seg = db.row("SELECT * FROM segments WHERE id = ?", seg_id)
    if not seg:
        raise HTTPException(404, "Line not found")
    if body.revert:
        if seg["original_text"] is not None:
            db.execute("UPDATE segments SET text = original_text, translation = original_translation,"
                       " original_text = NULL, original_translation = NULL WHERE id = ?", seg_id)
        return {"ok": True}
    text = re.sub(r"\s+", " ", body.text or "").strip()
    if len(text) > 2000:
        raise HTTPException(400, "That line is too long (2000 characters at most).")
    if text == seg["text"]:
        return {"ok": True}
    if seg["original_text"] is None:
        db.execute("UPDATE segments SET original_text = text, original_translation = translation WHERE id = ?", seg_id)
    db.execute("UPDATE segments SET text = ?, translation = NULL WHERE id = ?", text, seg_id)
    return {"ok": True}


# ---- memory across conversations --------------------------------------------

@app.get("/api/search")
def search(q: str = "", person: int | None = None):
    """Every line, in every conversation, that has the words (Hindi, Telugu and English alike)."""
    if len(q) > 200:
        raise HTTPException(400, "That search is too long.")
    return memory.search(q, person)


@app.get("/api/tasks")
def list_tasks(done: bool | None = None, person: int | None = None, mine: bool = False):
    return memory.tasks(done=done, person_id=person, mine=mine)


# ---- the main user and their calendar (keyless: Google links and .ics files) ----------

class MeBody(BaseModel):
    person_id: int | None = None


@app.get("/api/me")
def get_me():
    """Who "you" are (or a suggestion to ask about), so promises by and to you can go to your calendar."""
    return memory.me()


@app.put("/api/me")
def set_me(body: MeBody):
    """Mark one person as the main user (clears any other), or clear it with person_id null."""
    if body.person_id is not None and not db.row("SELECT id FROM people WHERE id = ?", body.person_id):
        raise HTTPException(404, "Person not found")
    memory.set_owner(body.person_id)
    return memory.me()


def _ics_response(text: str, name: str) -> Response:
    return Response(text, media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@app.get("/api/tasks/ics")
def my_tasks_ics():
    """One .ics with every open promise made by or to you that has a clear date."""
    if not memory.owner_id():
        raise HTTPException(409, "Tell WhoSaid who you are first (Settings, or This is me on your page).")
    events = calendar.events_for(memory.tasks(done=False, mine=True, dated=True))
    if not events:
        raise HTTPException(404, "None of your promises has a clear date yet.")
    return _ics_response(calendar.ics(events), "whosaid-my-promises.ics")


@app.get("/api/tasks/{task_id}/ics")
def task_ics(task_id: int):
    """One promise as a one-event .ics (iPhone and iPad open it in Calendar). Only promises with a clear date."""
    row = db.row("SELECT recording_id FROM tasks WHERE id = ?", task_id)
    t = next((t for t in memory.tasks(rec_id=row["recording_id"]) if t["id"] == task_id), None) if row else None
    if not t:
        raise HTTPException(404, "Promise not found")
    events = calendar.events_for([t])
    if not events:
        raise HTTPException(404, "This promise has no clear date, so it stays in your Promises list.")
    return _ics_response(calendar.ics(events), f"whosaid-promise-{task_id}.ics")


class TaskPatch(BaseModel):
    done: bool


@app.patch("/api/tasks/{task_id}")
def update_task(task_id: int, body: TaskPatch):
    if not memory.set_task(task_id, body.done):
        raise HTTPException(404, "Promise not found")
    return {"ok": True}


class AskAllBody(BaseModel):
    question: str
    person_id: int | None = None


@app.post("/api/ask", dependencies=[Depends(rate_limit("llm", per_ip=60, total=600))])
def ask_everything(body: AskAllBody):
    """A question about all conversations (or one person's): search finds the lines, the LLM answers from them."""
    q = (body.question or "").strip()
    if not q or len(q) > 500:
        raise HTTPException(400, "Please ask a question (up to 500 characters).")
    return memory.ask(q, body.person_id)


# ---- understanding --------------------------------------------------------

@app.post("/api/recordings/{rec_id}/insights", dependencies=[Depends(rate_limit("llm", per_ip=60, total=600))])
def make_insights(rec_id: int):
    _recording_or_404(rec_id)
    return insights.generate(rec_id)


class ReportBody(BaseModel):
    ai: bool = False   # the clinic demo carries a report; true asks a model to write it instead


@app.post("/api/recordings/{rec_id}/report", dependencies=[Depends(rate_limit("llm", per_ip=60, total=600))])
def make_report(rec_id: int, body: ReportBody | None = None):
    """Write the visit report for a clinic or hospital conversation (app/report.py). Only ever on request: no
    other part of the app reads or writes it. Replies with the report, or {error} when there is nothing to show."""
    _recording_or_404(rec_id)
    return report.generate(rec_id, ai=bool(body and body.ai))


class AskBody(BaseModel):
    question: str


@app.post("/api/recordings/{rec_id}/ask", dependencies=[Depends(rate_limit("llm", per_ip=60, total=600))])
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


@app.post("/api/recordings/{rec_id}/translate", dependencies=[Depends(rate_limit("translate", per_ip=20, total=200))])
def translate(rec_id: int, body: TranslateBody):
    """Translate the lines that have no translation yet. Order: Claude, then Sarvam, then (English only) the
    model on this computer, which also takes over when a service can't be reached. Lines done on this computer
    are flagged, and done again by a service the next time one is available."""
    _recording_or_404(rec_id)
    online = config.llm_enabled()
    segs = db.rows("SELECT id, text, language, translation FROM segments WHERE recording_id = ? AND text != ''"
                   " AND (translation IS NULL OR translation = ''" + (" OR translation_offline = 1" if online else "")
                   + ")", rec_id)
    done: set[int] = set()
    failure: Exception | None = None

    def save(seg_id: int, out: str, offline: int = 0) -> None:
        if out and out.strip():
            db.execute("UPDATE segments SET translation = ?, translation_offline = ? WHERE id = ?",
                       out.strip(), offline, seg_id)
            done.add(seg_id)

    if segs and config.claude_enabled():  # one request per 60 lines
        try:
            for sid, out in llm.translate_lines(segs, body.target).items():
                save(sid, out)
        except llm.ClaudeError as e:
            failure = e
    if config.sarvam_enabled():
        for s in segs:
            if s["id"] in done:
                continue
            try:
                save(s["id"], sarvam.translate(s["text"], s["language"] or "auto", body.target))
            except sarvam.SarvamError as e:  # stop at the first failure: the rest would fail the same way
                failure = e
                break
    by_service = len(done)
    # Lines no service translated, and that have no translation at all: the model on this computer.
    left = [s for s in segs if s["id"] not in done and not s["translation"]]
    if left and body.target.lower().startswith("en") and localmt.available():
        try:
            for sid, out in localmt.translate_lines(left).items():
                save(sid, out, offline=1)
        except Exception:  # noqa: BLE001 - a fallback must never be the thing that fails the request
            log.exception("offline translation failed for recording %s", rec_id)
    # An error only when lines still have no translation at all and nothing could be done about any of them.
    if not done and any(not s["translation"] for s in segs):
        if failure:
            raise failure
        if not online:
            raise sarvam.KeyNotSet(llm.NO_KEY)
    return {"translated": len(done), "offline": len(done) - by_service,
            "left": sum(1 for s in left if s["id"] not in done)}


class SpeakBody(BaseModel):
    text: str
    lang: str = "en-IN"
    speed: float = 1.0   # times the app's usual pace (SARVAM_TTS_PACE): the "Tell me who this is" recap asks for 1.07
    voice: str = ""      # the voice picked in Settings (GET /api/voices); anything else is ignored


@app.post("/api/tts", dependencies=[Depends(rate_limit("tts", per_ip=400, total=4000))])
def tts(body: SpeakBody):
    """A reply or prompt spoken by Sarvam (MP3, cached). 503 without a Sarvam key: the app then stays text-only."""
    text = re.sub(r"\s+", " ", body.text or "").strip()
    if not text:
        raise HTTPException(400, "Nothing to say")
    if len(text) > 800:
        raise HTTPException(400, "Too long to speak (800 characters at most)")
    if not config.sarvam_enabled():
        raise sarvam.KeyNotSet()
    # Sarvam speaks at 0.5 to 2.0 times the model's own pace; the app's usual 1.2 times 1.07 is 1.28.
    pace = round(min(2.0, max(0.5, config.SARVAM_TTS_PACE * (body.speed or 1.0))), 2)
    return FileResponse(share.speech(text, body.lang, pace, body.voice), media_type="audio/mpeg",
                        headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/voices")
def voices():
    """The voices that can be picked in Settings, per language: {"en-IN": [{id, name, style}], ...}. The first
    of each list is the one used when nothing is picked."""
    return {lang: [{"id": i, "name": n, "style": s} for i, n, s in vs] for lang, vs in config.TTS_CHOICES.items()}


@app.get("/api/recordings/{rec_id}/minutes.md")
def minutes(rec_id: int, download: bool = True, tz: int | None = None):
    rec = _recording_or_404(rec_id)
    md = share.minutes_markdown(rec_id, tz)
    headers = {"Content-Disposition": f'attachment; filename="{share.file_slug(rec["title"])}-minutes.md"'} if download else {}
    return Response(md, media_type="text/markdown; charset=utf-8", headers=headers)


@app.get("/api/recordings/{rec_id}/transcript.txt")
def transcript_file(rec_id: int, view: str = "original", download: bool = True, tz: int | None = None):
    """The named transcript as a text file. view: original | english | both."""
    rec = _recording_or_404(rec_id)
    view = view if view in ("original", "english", "both") else "original"
    text = share.transcript_text(rec_id, view, tz)
    suffix = {"original": "", "english": "-english", "both": "-with-english"}[view]
    headers = {"Content-Disposition": f'attachment; filename="{share.file_slug(rec["title"])}-transcript{suffix}.txt"'} \
        if download else {}
    return Response(text, media_type="text/plain; charset=utf-8", headers=headers)


class RecapBody(BaseModel):
    lang: str = "en-IN"
    tz: int | None = None  # the browser's getTimezoneOffset()


@app.post("/api/recordings/{rec_id}/audio-summary", dependencies=[Depends(rate_limit("tts", per_ip=400, total=4000))])
def audio_summary(rec_id: int, body: RecapBody):
    """A short spoken recap (who was there, what was decided, who promised what) to send as a voice note."""
    rec = _recording_or_404(rec_id)
    if rec["status"] != "ready":
        raise HTTPException(409, "This conversation is still being processed")
    if not config.sarvam_enabled():
        raise sarvam.KeyNotSet()
    path, text = share.recap_audio(rec_id, body.lang, body.tz)
    name = f"{share.file_slug(rec['title'])}-summary.mp3"
    return FileResponse(path, media_type="audio/mpeg", filename=name,
                        headers={"X-Recap-Text": quote(text[:1500])})


class UnderstandBody(BaseModel):
    text: str = ""
    english: str = ""                  # an English rendering from speech-to-text, if it gave one
    alternatives: list[str] = []       # other transcripts of the same clip
    screen: str = ""                   # home | record | processing | name | results | people | person | search | tasks | settings | welcome
    expect: str = "any"                # any | name | yesno | consent | question ("command" from old callers = any)
    asked: str = ""                    # the app's last question, in words
    lang: str = ""                     # the UI language, e.g. "en-IN"
    speakers: list[str] = []           # voices on the open conversation
    people: list[str] = []             # saved people
    # false = the rules alone, no language model: sent by the always-on microphone for what it overhears. (Until
    # 13 Dec this field was missing here, so the flag was dropped and, with a key, every overheard sentence the
    # rules could not decide went to the model.)
    model: bool | None = None


@app.post("/api/understand", dependencies=[Depends(rate_limit("understand", per_ip=200, total=2000))])
def understand(body: UnderstandBody):
    """One meaning for anything heard: intent plus its slots (nlu.py). Plain answers and short commands are
    decided by rules at once; the rest by the language model with the screen and names as context. With no
    key, or when the model fails or is slow (NLU_TIMEOUT), the rules' answer comes back (`source: "rules"`),
    "unknown" when they can't tell. Old callers ({text, expect: command|name}) get the intents they know."""
    return llm.understand(body.model_dump(exclude_unset=True))


@app.post("/api/stt", dependencies=[Depends(rate_limit("stt", per_ip=120, total=1200))])
async def stt(audio_file: UploadFile = File(...), language: str = Form("unknown"), hint: str = Form("")):
    """A short spoken command or question. `language` is the UI language ("hi-IN"...) or "unknown": a hint, not a
    rule. `hint` says what the app just asked ("name", "yesno", "command", "question"); kept for the logs for now.
    Sarvam (sarvam.hear_short): code-mixed words plus an English rendering, in parallel, one try each; a language
    guess it can't trust gives way to the English. With no key, or when Sarvam fails (no internet, no credit), the
    models on this computer hear it (localstt.hear_short; Hindi, Telugu, English) and `offline` says so.
    Returns {text, language, offline, english, alternatives}. An unsure hearing is no text, never a guess."""
    if not config.sarvam_enabled() and not localstt.available():
        raise sarvam.KeyNotSet()
    wav = await _save_upload(audio_file, "cmd")
    try:
        # Sarvam known to be refusing the key or out of reach: don't spend this clip finding that out again (a
        # round trip, or a 5 s connect timeout on dead Wi-Fi). The background check notices when it is back.
        sarvam_down = sarvam.state()[0] in ("refused", "unreachable") and localstt.available()
        if sarvam_down:
            sarvam.probe_soon()
        if config.sarvam_enabled() and not sarvam_down:
            try:
                h = await run_in_threadpool(sarvam.hear_short, wav.read_bytes(), language)
                log.info("stt %s/%s: %s", language, hint or "-",   # no words in the log
                         {k: v for k, v in h["detail"].items() if k != "heard"})
                return {"text": h["text"], "language": h["language"], "offline": False,
                        "english": h["english"], "alternatives": h["alternatives"]}
            except sarvam.SarvamError:
                if not localstt.available():
                    raise
        samples = audio.load(wav)
        h = await run_in_threadpool(localstt.hear_short, samples, language)
        return {"text": h["text"], "language": h["language"], "offline": True,
                "english": h["english"], "alternatives": h["alternatives"]}
    finally:
        wav.unlink(missing_ok=True)


# ---- frontend -------------------------------------------------------------

if (config.STATIC_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=config.STATIC_DIR / "assets"), name="assets")


mimetypes.add_type("application/manifest+json", ".webmanifest")  # sent with nosniff, so the type must be right


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    target = config.STATIC_DIR / path
    if path and target.is_file() and config.STATIC_DIR in target.resolve().parents:
        # The service worker must be re-checked on every visit, or a rebuild could be missed.
        return FileResponse(target, headers={"Cache-Control": "no-cache"} if path == "sw.js" else None)
    index = config.STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return HTMLResponse("<h1>WhoSaid API is running</h1><p>The web app hasn't been built. "
                        "Run <code>docker compose up --build</code>.</p>")
