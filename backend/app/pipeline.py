"""Turns an uploaded recording into named speakers and transcript segments."""
from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import audio, config, db, intros, localstt, sarvam, titles, voice

log = logging.getLogger("whosaid.pipeline")


def set_stage(rec_id: int, stage: str, status: str = "processing", error: str | None = None) -> None:
    db.execute("UPDATE recordings SET stage = ?, status = ?, error = ? WHERE id = ?", stage, status, error, rec_id)


def process(rec_id: int, demo_lines: list[dict] | None = None) -> dict[str, int]:
    """Runs synchronously (call from a background thread). Returns demo-letter -> speaker id map."""
    rec = db.row("SELECT * FROM recordings WHERE id = ?", rec_id)
    path = Path(rec["audio_path"])
    try:
        clear_partial(rec_id)  # a run cut short by a restart may have left some rows behind
        set_stage(rec_id, "Listening for different voices")
        t0 = time.monotonic()
        samples = audio.load(path)
        d = voice.diarize(samples)
        t_voices = time.monotonic()
        db.execute("UPDATE recordings SET snr_db = ?, noisy = ? WHERE id = ?", d.snr_db, int(d.noisy), rec_id)
        if not d.turns:
            set_stage(rec_id, "", "error", "I couldn't hear anyone speaking. Come a little closer and try again.")
            return {}

        set_stage(rec_id, "Matching voices you've registered")
        saved = db.people_with_prints()
        matches = voice.match_speakers(d.centroids, saved)
        t_names = time.monotonic()
        names = {p["id"]: p["name"] for p in db.rows("SELECT id, name FROM people")}

        order = sorted(d.centroids, key=lambda c: min(t.start for t in d.turns if t.cluster == c))
        speaker_ids: dict[int, int] = {}
        unknown_n = 0
        for color, c in enumerate(order):
            m = matches[c]
            if m.status == "known":
                label, person, suggested = names[m.person_id], m.person_id, None
            elif m.status == "maybe":
                unknown_n += 1
                label, person, suggested = f"{names[m.person_id]}?", None, m.person_id
            else:
                unknown_n += 1
                label, person, suggested = f"Speaker {unknown_n}", None, None
            clip = d.best_clip[c]
            speaker_ids[c] = db.execute(
                "INSERT INTO speakers (recording_id, label, person_id, suggested_person_id, match_score, status,"
                " voiceprint, clip_start, clip_end, speech_seconds, color) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                rec_id, label, person, suggested, m.score, m.status, db.to_json(d.centroids[c]),
                clip[0], clip[1], round(d.speech_seconds.get(c, 0), 2), color,
            )

        seg_rows = []
        turns = sorted(d.turns, key=lambda t: t.start)
        placed = _place_lines(turns, demo_lines) if demo_lines is not None else None
        for k, t in enumerate(turns):
            text, lang, translation = "", None, None
            if placed is not None:
                text, lang, translation = placed[k]
            ov = [[speaker_ids[c], a, b] for a, b, c in t.overlaps if c in speaker_ids]
            seg_id = db.execute(
                "INSERT INTO segments (recording_id, speaker_id, start, end, text, language, translation, confidence,"
                " overlaps) VALUES (?,?,?,?,?,?,?,?,?)",
                rec_id, speaker_ids[t.cluster], round(t.start, 2), round(t.end, 2), text, lang, translation,
                t.confidence, json.dumps(ov) if ov else None,
            )
            seg_rows.append((seg_id, t.start, t.end))

        words = "demo" if demo_lines is not None else "none"
        t_words = time.monotonic()
        stt_failed, stt_down = 0, ""   # stt_down: why Sarvam was given up on (see _transcribe_all)
        if demo_lines is None and config.sarvam_enabled():
            set_stage(rec_id, "Writing down what everyone said")
            stt_failed, stt_down = _transcribe_all(path, seg_rows)
            if not stt_down:
                fix_stray_languages(path, rec_id)
            words = "sarvam"

        # Last fallback: no key, or Sarvam was given up on (no internet, a sign-in page in the way, the key
        # turned down, nothing but timeouts), so the words are written on this computer.
        # Never for demos (they have their words). fix_stray_languages is not run after it: it asks Sarvam.
        # Not in a noisy room: there the model is too wrong to show, and its confidence doesn't catch it (12 Dec,
        # simulated hall: 17 of 95 lines passed the confidence check, about 63% of their characters wrong).
        local = None
        if demo_lines is None and (not config.sarvam_enabled() or stt_down) and localstt.available():
            if d.noisy:
                local = {"lines": 0, "unsure": 0, "language": None, "seconds": 0.0, "skipped": "noisy"}
            else:
                set_stage(rec_id, "Writing the words on this computer")
                t_local = time.monotonic()
                local = _transcribe_local(samples, rec_id, only_failed=config.sarvam_enabled())
                local["seconds"] = round(time.monotonic() - t_local, 2)
                if local["lines"] and not db.row("SELECT 1 FROM segments WHERE recording_id = ? AND text != ''"
                                                 " AND stt_offline = 0", rec_id):
                    words = "local"   # every word on the page came from this computer
        # Sarvam was given up on and wrote nothing (and neither did this computer: a noisy room, another
        # language, the local models off): then nobody wrote the words, and the panel must not credit Sarvam.
        if words == "sarvam" and stt_down and not db.row(
                "SELECT 1 FROM segments WHERE recording_id = ? AND text != ''", rec_id):
            words = "none"

        # What was done, for the "How this was worked out" panel on the conversation page.
        now = time.monotonic()
        diag = {**d.info, "voices": len(order), "lines": len(seg_rows),
                "saved_voices": sum(1 for _, prints in saved if prints),
                "words": words, "stt_model": config.SARVAM_STT_MODEL if words == "sarvam" else None,
                "stt_unreachable": bool(stt_down), "stt_down": stt_down or None,
                "audio_seconds": round(len(samples) / audio.SR, 1), "threads": config.VOICE_THREADS,
                "seconds": {"voices": round(t_voices - t0, 2), "names": round(t_names - t_voices, 3),
                            "words": round(now - t_words, 2), "total": round(now - t0, 2)}}
        if local is not None:
            # local_skipped: "noisy" = not tried, the room was too noisy; "language" = it sounded like neither
            # Hindi, Telugu nor English, so nothing was written. local_english: lines written in English;
            # local_unsure_language: lines left empty because they leaned English but not clearly.
            diag.update({"local_lines": local["lines"], "local_unsure": local["unsure"],
                         "local_language": local["language"], "local_model": local.get("model"),
                         "local_skipped": local.get("skipped"), "local_english": local.get("english", 0),
                         "local_unsure_language": local.get("unsure_language", 0),
                         "local_scores": local.get("scores") or None})
            diag["seconds"]["local"] = local["seconds"]   # already inside seconds.words
        # Voices that said their own name ("My name is Ravi") are named, before the title and the summary read the
        # transcript (app/intros.py). Never for a demo: its naming steps are shown as they are.
        if demo_lines is None:
            try:
                set_stage(rec_id, "Listening for names people gave")
                found = intros.apply(rec_id)
                diag.update({k: v for k, v in found.items() if k != "intros_seconds"})
                diag["seconds"]["intros"] = found.get("intros_seconds", 0)
            except Exception:
                log.exception("names from the conversation failed")
        # A title that says what it was about, in place of "Conversation, 13 Dec" or a file name (app/titles.py).
        # Never for a demo. A failure here must not fail the recording.
        if demo_lines is None:
            try:
                set_stage(rec_id, "Giving it a title")
                t_title = time.monotonic()
                diag.update(titles.apply(rec_id) or {})
                diag["seconds"]["title"] = round(time.monotonic() - t_title, 2)
            except Exception:
                log.exception("suggesting a title failed")
        db.execute("UPDATE recordings SET diag = ? WHERE id = ?", json.dumps(diag), rec_id)

        set_stage(rec_id, "", "ready")
        # After it is ready (nobody waits for this): one short line about each person named in it, kept for the
        # next time they are met ("Tell me who this is", app/whois.py). Never for a demo.
        if demo_lines is None:
            try:
                from . import whois
                whois.refresh(rec_id)
            except Exception:
                log.exception("gists failed")
        return _letter_map(d, speaker_ids, demo_lines) if demo_lines else {}
    except Exception as e:  # surface any failure to the UI instead of hanging
        log.exception("processing failed")
        set_stage(rec_id, "", "error", f"Processing failed: {e}")
        return {}


def clear_partial(rec_id: int) -> None:
    """Remove speakers, lines and promises from an earlier, unfinished run of this recording."""
    with db.conn() as c:
        c.execute("DELETE FROM segments WHERE recording_id = ?", (rec_id,))
        c.execute("DELETE FROM tasks WHERE recording_id = ?", (rec_id,))
        c.execute("DELETE FROM speakers WHERE recording_id = ?", (rec_id,))
        c.execute("UPDATE recordings SET insights = NULL, report = NULL WHERE id = ?", (rec_id,))


STT_GIVE_UP_FIRST = 3   # this many lines got no usable reply and none worked yet: Sarvam is not answering today
STT_GIVE_UP_ROW = 6     # or this many in a row after some worked; also this many refused clips and none worked


def _transcribe_all(path: Path, seg_rows: list[tuple[int, float, float]]) -> tuple[int, str]:
    """Speech to text for each (segment id, start, end), 4 at a time. sarvam.transcribe already retries
    rate limits, server errors and timeouts; a line that still fails is saved empty with stt_failed = 1,
    so it can be tried again later.

    Once it is clear Sarvam won't write this recording, the remaining lines are marked failed without asking,
    so the conversation is ready in seconds instead of after every line has timed out, and the words can be
    written on this computer instead. That is decided when:
    - "unreachable": no connection (no internet, or a Wi-Fi sign-in page answering in Sarvam's place);
    - "refused": Sarvam turned the key down (unknown key, or no credit left);
    - "failing": the first STT_GIVE_UP_FIRST lines all got no usable reply (timeouts on a crawling
      connection, rate limits, server errors), or STT_GIVE_UP_ROW in a row did later. A reply that says one
      clip is bad (400, 422) counts for less, since the next clip may be fine: only when the first
      STT_GIVE_UP_ROW lines are all turned away like that (a retired model name, say) is Sarvam given up on.
    Returns (how many lines failed, why Sarvam was given up on or "")."""
    lock = threading.Lock()
    state = {"down": "", "ok": 0, "row": 0, "bad": 0}

    # A line whose words were written on this computer keeps them when Sarvam fails: rough words the model was
    # sure of are better than none. Only Sarvam's own answer replaces them (and clears the flag).
    failed_sql = "UPDATE segments SET text = '', stt_failed = 1 WHERE id = ? AND stt_offline = 0"

    def note_failure(e: Exception) -> None:
        with lock:
            if state["down"]:
                return
            status = getattr(e, "status", None)
            if isinstance(e, sarvam.SarvamUnreachable):
                state["down"] = "unreachable"
            elif isinstance(e, sarvam.SarvamRefused):
                state["down"] = "refused"
            elif isinstance(e, sarvam.SarvamError) and (status is None or status in sarvam.RETRY_STATUS):
                state["row"] += 1
                if (state["ok"] == 0 and state["row"] >= STT_GIVE_UP_FIRST) or state["row"] >= STT_GIVE_UP_ROW:
                    state["down"] = "failing"
            elif isinstance(e, sarvam.SarvamError):
                state["bad"] += 1
                if state["ok"] == 0 and state["bad"] >= STT_GIVE_UP_ROW:
                    state["down"] = "failing"
            if state["down"]:
                log.warning("Sarvam won't write this recording (%s: %s): the remaining lines are left for"
                            " 'Try again'", state["down"], e)

    def work(item) -> bool:
        seg_id, start, end = item
        if state["down"]:
            db.execute(failed_sql, seg_id)
            return False
        try:
            text, lang = sarvam.transcribe(audio.clip_wav(path, start, end, pad=0.05))
            db.execute("UPDATE segments SET text = ?, language = ?, stt_failed = 0, stt_offline = 0 WHERE id = ?",
                       text, lang, seg_id)
            with lock:
                state["ok"] += 1
                state["row"] = 0
            return True
        except Exception as e:  # one bad clip must not sink the whole recording
            if not state["down"]:
                log.warning("STT failed for segment %s: %s", seg_id, e)
            note_failure(e)
            db.execute(failed_sql, seg_id)
            return False

    with ThreadPoolExecutor(max_workers=4) as pool:  # Sarvam PAYG allows 60 requests/min
        failed = sum(not ok for ok in pool.map(work, seg_rows))
    # A short recording never reaches the counts above. If Sarvam wrote not one of its lines, that is
    # "failing" too, whatever the errors were.
    if not state["down"] and seg_rows and failed == len(seg_rows):
        state["down"] = "failing"
        log.warning("Sarvam wrote none of the %d lines: left for 'Try again'", failed)
    return failed, state["down"]


def _transcribe_local(samples, rec_id: int, only_failed: bool = False) -> dict:
    """Words written on this computer (app/localstt.py) for every line that still has none. Lines the model is
    sure of are saved with stt_offline = 1, so Sarvam redoes them once it can be reached; unsure lines stay
    empty with stt_failed = 1, as if Sarvam had failed on them, so "Try again" still covers them.
    `only_failed`: after Sarvam was tried, only the lines it failed on; a line it heard no words in stays empty.
    Returns {lines, unsure, language, model, skipped, english, unsure_language, scores} for the "How this was
    worked out" panel (see localstt.transcribe_turns)."""
    rows = db.rows("SELECT id, start, end FROM segments WHERE recording_id = ? AND text = ''"
                   " AND original_text IS NULL" + (" AND stt_failed = 1" if only_failed else "")
                   + " ORDER BY start", rec_id)
    out = {"lines": 0, "unsure": 0, "language": None}
    if not rows:
        return out
    try:
        res = localstt.transcribe_turns(samples, [(r["start"], r["end"]) for r in rows])
    except Exception:  # the voices and names are still worth having without words
        log.exception("offline speech-to-text failed for recording %s", rec_id)
        out["unsure"] = len(rows)
        return out
    out.update({k: res[k] for k in ("language", "model", "skipped", "english", "unsure_language", "scores")})
    if res["skipped"]:   # sounded like another language: the lines are left as they were, as in a noisy room
        log.info("recording %s: no words written on this computer, it sounded like another language %s",
                 rec_id, res["scores"])
        return out
    with db.conn() as c:
        for r, (text, lang, _conf) in zip(rows, res["lines"]):
            if text:
                c.execute("UPDATE segments SET text = ?, language = ?, stt_failed = 0, stt_offline = 1 WHERE id = ?",
                          (text, lang, r["id"]))
                out["lines"] += 1
            else:
                c.execute("UPDATE segments SET text = '', stt_failed = 1 WHERE id = ?", (r["id"],))
                out["unsure"] += 1
    log.info("recording %s: %d lines written on this computer (%s), %d left out as unsure",
             rec_id, out["lines"], out["language"], out["unsure"])
    return out


STRAY_MAX_SECONDS = 3.0   # only short lines are second-guessed
STRAY_MIN_SHARE = 0.15    # a language with at least this share of the speech belongs to the conversation
STRAY_MIN_LINES = 5       # fewer lines than this is too little to know the conversation's languages


def fix_stray_languages(path: Path, rec_id: int) -> int:
    """Each turn is recognised alone with the language auto-detected, and on a short turn ("theek hai", "hmm")
    the guess is often a neighbouring language, so the words come out in the wrong script (Bengali written as
    Odia, Kannada as Marathi: 24 of 205 lines in the 11 Dec six-language test, nearly all under 2 s).
    The conversation as a whole knows better: a short line in a language that holds under 15% of the speech is
    heard again with the language of that speaker's nearest line in one of the conversation's languages.
    Lines a person has edited, and lines heard as English, are left alone. Returns how many lines changed."""
    # Words written on this computer are left out: their language was picked for the whole conversation, and
    # a line re-heard here would get Sarvam's words while still flagged as written offline.
    rows = db.rows("SELECT id, speaker_id, start, end, text, language FROM segments WHERE recording_id = ?"
                   " AND original_text IS NULL AND text != '' AND language IS NOT NULL AND stt_offline = 0"
                   " ORDER BY start", rec_id)
    if len(rows) < STRAY_MIN_LINES:
        return 0
    share: dict[str, float] = {}
    for r in rows:
        share[r["language"]] = share.get(r["language"], 0.0) + (r["end"] - r["start"])
    total = sum(share.values()) or 1.0
    top = max(share, key=share.get)
    home = {lang for lang, secs in share.items() if secs / total >= STRAY_MIN_SHARE} | {top}
    anchors = [r for r in rows if r["language"] in home]
    # English is left alone: "Okay" and "As it is" really are English in a mixed conversation, and forcing
    # them into another language changed the words ("Okay" came back as the Kannada for "yes").
    strays = [r for r in rows if r["language"] not in home and r["language"] != "en-IN"
              and r["end"] - r["start"] <= STRAY_MAX_SECONDS]

    def work(r) -> bool:
        mid = (r["start"] + r["end"]) / 2
        same = [a for a in anchors if a["speaker_id"] == r["speaker_id"]] or anchors
        hint = min(same, key=lambda a: abs((a["start"] + a["end"]) / 2 - mid))["language"]
        try:
            text, lang = sarvam.transcribe(audio.clip_wav(path, r["start"], r["end"], pad=0.05), hint, tries=1)
        except Exception as e:  # the first hearing stays
            log.info("second hearing failed for segment %s: %s", r["id"], e)
            return False
        if not text:
            return False
        db.execute("UPDATE segments SET text = ?, language = ? WHERE id = ?", text, lang or hint, r["id"])
        return True

    if not strays:
        return 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        changed = sum(pool.map(work, strays))
    log.info("recording %s: %d of %d short lines heard again in the conversation's language", rec_id, changed, len(strays))
    return changed


# ---- "Try again" / "Transcribe now" on a finished recording ----

_running: set[int] = set()
_running_lock = threading.Lock()


def missing_lines(rec_id: int) -> list[dict]:
    """Lines with no words yet: failed ones, and lines of recordings made before a key was set. With a Sarvam
    key, also lines whose words were written on this computer, so Sarvam's better words replace them.
    Lines a person has edited are left alone."""
    offline = " OR stt_offline = 1" if config.sarvam_enabled() else ""
    return db.rows("SELECT id, start, end FROM segments WHERE recording_id = ? AND original_text IS NULL"
                   f" AND (stt_failed = 1 OR text = ''{offline}) ORDER BY start", rec_id)


def claim_transcription(rec_id: int) -> bool:
    """Only one re-transcription per recording at a time."""
    with _running_lock:
        if rec_id in _running:
            return False
        _running.add(rec_id)
        return True


def transcribe_missing(rec_id: int) -> None:
    """Runs in a background thread (after claim_transcription). The recording stays "ready" while its
    stage says what is happening, so the conversation page stays open and fills in as lines arrive."""
    try:
        rec = db.row("SELECT audio_path FROM recordings WHERE id = ?", rec_id)
        lines = missing_lines(rec_id) if rec else []
        if lines:
            db.execute("UPDATE recordings SET stage = ? WHERE id = ?", "Writing down the missing lines", rec_id)
            failed, down = _transcribe_all(Path(rec["audio_path"]), [(x["id"], x["start"], x["end"]) for x in lines])
            if not down:
                fix_stray_languages(Path(rec["audio_path"]), rec_id)
                _note_sarvam_words(rec_id)
            _note_stt_down(rec_id, down)
            log.info("re-transcribed recording %s: %d lines, %d failed", rec_id, len(lines), failed)
            if not db.row("SELECT is_demo FROM recordings WHERE id = ?", rec_id)["is_demo"]:
                intros.note(rec_id, intros.apply(rec_id))   # the new words may hold someone's name
    except Exception:
        log.exception("re-transcription failed")
    finally:
        db.execute("UPDATE recordings SET stage = '' WHERE id = ? AND status = 'ready'", rec_id)
        with _running_lock:
            _running.discard(rec_id)


def _note_stt_down(rec_id: int, down: str) -> None:
    """Keep the reason Sarvam was given up on current after "Try again", so the page says why lines are
    still missing (or stops saying so once Sarvam has answered)."""
    r = db.row("SELECT diag FROM recordings WHERE id = ?", rec_id)
    diag = json.loads(r["diag"]) if r and r["diag"] else None
    if diag is not None and (diag.get("stt_down") or None) != (down or None):
        diag.update({"stt_unreachable": bool(down), "stt_down": down or None})
        db.execute("UPDATE recordings SET diag = ? WHERE id = ?", json.dumps(diag), rec_id)


def _note_sarvam_words(rec_id: int) -> None:
    """After Sarvam has redone lines first written on this computer, the panel shouldn't still say every word
    came from this computer: `diag.words` becomes "sarvam" once any line has Sarvam's words."""
    r = db.row("SELECT diag FROM recordings WHERE id = ?", rec_id)
    diag = json.loads(r["diag"]) if r and r["diag"] else None
    if not diag or diag.get("words") != "local":
        return
    if db.row("SELECT 1 FROM segments WHERE recording_id = ? AND text != '' AND stt_offline = 0"
              " AND original_text IS NULL", rec_id):
        diag.update({"words": "sarvam", "stt_model": config.SARVAM_STT_MODEL})
        db.execute("UPDATE recordings SET diag = ? WHERE id = ?", json.dumps(diag), rec_id)


def _overlap(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _place_lines(turns: list, lines: list[dict]) -> list[tuple[str, str | None, str | None]]:
    """A demo's human transcript on the detected turns: (text, language, translation) for each turn.

    Every word of every line goes to exactly one turn, so none is lost and none is shown twice. A word's time
    is read off its place in the line; it goes to the turn that holds that moment, or the nearest one. Turns of
    the voice that speaks most of the line come first (within a second and a half), so a listener's "OK" said
    over a long sentence is not written into the speaker's line when the listener has a turn of their own
    there. (13 Dec: the earlier way gave each turn the share of a line inside its own time, which on real
    recordings dropped the words spoken in the trimmed edges of a turn: "Is it anything in particular you were
    hoping…" lost its first four words.)"""
    votes: dict[str, dict[int, float]] = {}
    for t in turns:
        for ln in lines:
            ov = _overlap(t.start, t.end, ln["start"], ln["end"])
            if ov > 0:
                votes.setdefault(ln["who"], {}).setdefault(t.cluster, 0.0)
                votes[ln["who"]][t.cluster] += ov
    voice_of = {who: max(v, key=v.get) for who, v in votes.items()}

    def away(t, at: float) -> float:
        return 0.0 if t.start <= at <= t.end else min(abs(at - t.start), abs(at - t.end))

    def home(ln: dict, at: float) -> int | None:
        if not turns:
            return None
        own = [k for k, t in enumerate(turns) if t.cluster == voice_of.get(ln["who"]) and away(t, at) <= 1.5]
        pool = own or range(len(turns))
        return min(pool, key=lambda k: (away(turns[k], at), abs((turns[k].start + turns[k].end) / 2 - at)))

    words: list[list[str]] = [[] for _ in turns]
    english: list[list[str]] = [[] for _ in turns]
    langs: list[dict[str, int]] = [{} for _ in turns]
    for ln in sorted(lines, key=lambda x: x["start"]):
        span = max(0.01, ln["end"] - ln["start"])
        for key, into in (("text", words), ("translation", english)):
            ws = (ln.get(key) or "").split()
            for i, w in enumerate(ws):
                k = home(ln, ln["start"] + (i + 0.5) / len(ws) * span)
                if k is None:
                    continue
                into[k].append(w)
                if key == "text" and ln.get("language"):
                    langs[k][ln["language"]] = langs[k].get(ln["language"], 0) + 1
    return [(" ".join(words[k]), max(langs[k], key=langs[k].get) if langs[k] else None, " ".join(english[k]) or None)
            for k in range(len(turns))]


def _letter_map(d: voice.Diarization, speaker_ids: dict[int, int], lines: list[dict]) -> dict[str, int]:
    """For the demo: which detected speaker is which scripted person (by time overlap)."""
    votes: dict[str, dict[int, float]] = {}
    for t in d.turns:
        for ln in lines:
            ov = _overlap(t.start, t.end, ln["start"], ln["end"])
            if ov > 0:
                votes.setdefault(ln["who"], {}).setdefault(speaker_ids[t.cluster], 0.0)
                votes[ln["who"]][speaker_ids[t.cluster]] += ov
    return {who: max(v, key=v.get) for who, v in votes.items()}
