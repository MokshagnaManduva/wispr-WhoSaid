"""Turns an uploaded recording into named speakers and transcript segments."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import audio, config, db, sarvam, voice

log = logging.getLogger("whosaid.pipeline")


def set_stage(rec_id: int, stage: str, status: str = "processing", error: str | None = None) -> None:
    db.execute("UPDATE recordings SET stage = ?, status = ?, error = ? WHERE id = ?", stage, status, error, rec_id)


def process(rec_id: int, demo_lines: list[dict] | None = None) -> dict[str, int]:
    """Runs synchronously (call from a background thread). Returns demo-letter -> speaker id map."""
    rec = db.row("SELECT * FROM recordings WHERE id = ?", rec_id)
    path = Path(rec["audio_path"])
    try:
        set_stage(rec_id, "Listening for different voices")
        samples = audio.load(path)
        d = voice.diarize(samples)
        if not d.turns:
            set_stage(rec_id, "", "error", "I couldn't hear anyone speaking. Move the phone closer and try again.")
            return {}

        set_stage(rec_id, "Matching voices you've registered")
        matches = voice.match_speakers(d.centroids, db.people_with_prints())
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
        for t in d.turns:
            text, lang, translation = "", None, None
            if demo_lines is not None:
                line = _best_line(t.start, t.end, demo_lines)
                if line:
                    text, lang, translation = line["text"], line.get("language"), line.get("translation")
            seg_id = db.execute(
                "INSERT INTO segments (recording_id, speaker_id, start, end, text, language, translation, confidence)"
                " VALUES (?,?,?,?,?,?,?,?)",
                rec_id, speaker_ids[t.cluster], round(t.start, 2), round(t.end, 2), text, lang, translation,
                t.confidence,
            )
            seg_rows.append((seg_id, t))

        if demo_lines is None and config.sarvam_enabled():
            set_stage(rec_id, "Writing down what everyone said")
            _transcribe_all(path, seg_rows)

        set_stage(rec_id, "", "ready")
        return _letter_map(d, speaker_ids, demo_lines) if demo_lines else {}
    except Exception as e:  # surface any failure to the UI instead of hanging
        log.exception("processing failed")
        set_stage(rec_id, "", "error", f"Processing failed: {e}")
        return {}


def _transcribe_all(path: Path, seg_rows: list) -> None:
    def work(item):
        seg_id, t = item
        try:
            text, lang = sarvam.transcribe(audio.clip_wav(path, t.start, t.end, pad=0.05))
            db.execute("UPDATE segments SET text = ?, language = ? WHERE id = ?", text, lang, seg_id)
        except Exception as e:  # one bad clip must not sink the whole recording
            log.warning("STT failed for segment %s: %s", seg_id, e)
            db.execute("UPDATE segments SET text = '' WHERE id = ?", seg_id)

    with ThreadPoolExecutor(max_workers=4) as pool:  # Sarvam PAYG allows 60 requests/min
        list(pool.map(work, seg_rows))


def _overlap(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _best_line(start: float, end: float, lines: list[dict]) -> dict | None:
    """The transcript text for one detected turn, from a demo's human transcript. Each overlapping line gives
    the share of its words that falls inside the turn (by time), so a long line that spans several turns is
    split between them instead of repeated in each."""
    def share(text: str | None, ln: dict) -> str:
        words = (text or "").split()
        if not words:
            return ""
        span = max(0.01, ln["end"] - ln["start"])
        a = (max(start, ln["start"]) - ln["start"]) / span
        b = (min(end, ln["end"]) - ln["start"]) / span
        i, j = round(a * len(words)), round(b * len(words))
        return " ".join(words[i:max(j, i + 1) if b - a > 0.15 else j])

    parts = [(ln, share(ln["text"], ln), share(ln.get("translation"), ln))
             for ln in lines if _overlap(start, end, ln["start"], ln["end"]) > 0]
    parts = [p for p in parts if p[1]]
    if not parts:
        return None
    first = max(parts, key=lambda p: len(p[1]))[0]
    return {**first, "text": " ".join(p[1] for p in parts),
            "translation": " ".join(p[2] for p in parts if p[2]) or None}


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
