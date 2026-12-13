"""SQLite storage. Voiceprints are stored as JSON float lists on the person row."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager

import numpy as np

from . import config

DB_PATH = config.DATA_DIR / "whosaid.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS people (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  voiceprints TEXT NOT NULL DEFAULT '[]',
  consent_at REAL,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS recordings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  created_at REAL NOT NULL,
  duration REAL NOT NULL DEFAULT 0,
  audio_path TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'processing',  -- processing | ready | error
  stage TEXT NOT NULL DEFAULT '',
  error TEXT,
  is_demo INTEGER NOT NULL DEFAULT 0,
  insights TEXT,
  snr_db REAL,                    -- estimated signal-to-noise of the room (dB); NULL = not measured
  noisy INTEGER                   -- 1 = below NOISY_SNR_DB, names are less reliable
);
CREATE TABLE IF NOT EXISTS speakers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  label TEXT NOT NULL,            -- "Speaker 1" until named
  person_id INTEGER REFERENCES people(id) ON DELETE SET NULL,
  suggested_person_id INTEGER REFERENCES people(id) ON DELETE SET NULL,
  match_score REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL,           -- known | maybe | unknown | named | skipped
  voiceprint TEXT NOT NULL,
  clip_start REAL NOT NULL,
  clip_end REAL NOT NULL,
  speech_seconds REAL NOT NULL DEFAULT 0,
  color INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS segments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  speaker_id INTEGER REFERENCES speakers(id) ON DELETE SET NULL,
  start REAL NOT NULL,
  end REAL NOT NULL,
  text TEXT NOT NULL DEFAULT '',
  language TEXT,
  translation TEXT,
  confidence REAL NOT NULL DEFAULT 1,
  overlaps TEXT,                  -- JSON [[speaker_id, start, end], ...]: others talking at the same time
  original_text TEXT,             -- set when a person edits the line (NULL = never edited)
  original_translation TEXT,
  stt_failed INTEGER NOT NULL DEFAULT 0  -- 1 = speech-to-text failed after retries (can be tried again)
);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
  owner_speaker_id INTEGER REFERENCES speakers(id) ON DELETE SET NULL,
  owner TEXT NOT NULL DEFAULT '',  -- as the summary wrote it, e.g. "[S12]" (shown when the speaker is gone)
  text TEXT NOT NULL,
  due TEXT NOT NULL DEFAULT '',
  done INTEGER NOT NULL DEFAULT 0,
  done_at REAL,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS tasks_recording ON tasks(recording_id);
"""

# Columns added later, on new and old databases alike: (table, column, definition). init() adds any missing.
LATER_COLUMNS = [
    ("people", "is_owner", "INTEGER NOT NULL DEFAULT 0"),  # the main user ("you"); at most one person
    ("tasks", "to_speaker_id", "INTEGER REFERENCES speakers(id) ON DELETE SET NULL"),  # promised to (one speaker)
    ("tasks", "due_date", "TEXT NOT NULL DEFAULT ''"),      # YYYY-MM-DD, only when the words name a clear day
    ("tasks", "due_time", "TEXT NOT NULL DEFAULT ''"),      # HH:MM (24 h, local), only when a time was said
    ("tasks", "repeats", "TEXT NOT NULL DEFAULT ''"),       # daily | weekly, only when the end is clear too
    ("tasks", "repeat_until", "TEXT NOT NULL DEFAULT ''"),  # YYYY-MM-DD, last day of a repeating promise
    ("tasks", "line_id", "INTEGER"),                        # the transcript line it was promised in
    ("tasks", "calendar_event_id", "TEXT"),                 # reserved for calendar sync (after the finale)
    # How the recording was worked out (JSON): counts, settings and timings from voice.diarize and the pipeline
    ("recordings", "diag", "TEXT"),
    # 1 = this line's translation was made on this computer (app/localmt.py); done again when a key is there
    ("segments", "translation_offline", "INTEGER NOT NULL DEFAULT 0"),
    # 1 = this line's words were written on this computer (app/localstt.py); sent to Sarvam again when it can be
    # reached. Ignored (shown as 0) once a person has edited the line, so undoing the edit brings the flag back.
    ("segments", "stt_offline", "INTEGER NOT NULL DEFAULT 0"),
    # The visit report for a clinic or hospital conversation (JSON, app/report.py); NULL until someone asks for one
    ("recordings", "report", "TEXT"),
    # The line in which this voice gave its own name ("My name is Ravi"), when that is how it was named
    # (app/intros.py); NULL for every other voice
    ("speakers", "intro_line_id", "INTEGER"),
    # One short line about the person from their last conversation, for "Tell me who this is" (app/whois.py; JSON)
    ("people", "gist", "TEXT"),
]

# Full-text search over every line and its translation. Vowel signs (Unicode category M) count as part of a
# word, so Hindi, Telugu and other Indic words aren't cut at every matra. Triggers keep it in step.
FTS = """
CREATE VIRTUAL TABLE segments_fts USING fts5(
  text, translation, content='segments', content_rowid='id',
  tokenize="unicode61 remove_diacritics 0 categories 'L* N* Co M*'"
);
CREATE TRIGGER segments_ai AFTER INSERT ON segments BEGIN
  INSERT INTO segments_fts(rowid, text, translation) VALUES (new.id, new.text, coalesce(new.translation, ''));
END;
CREATE TRIGGER segments_ad AFTER DELETE ON segments BEGIN
  INSERT INTO segments_fts(segments_fts, rowid, text, translation) VALUES ('delete', old.id, old.text, coalesce(old.translation, ''));
END;
CREATE TRIGGER segments_au AFTER UPDATE OF text, translation ON segments BEGIN
  INSERT INTO segments_fts(segments_fts, rowid, text, translation) VALUES ('delete', old.id, old.text, coalesce(old.translation, ''));
  INSERT INTO segments_fts(rowid, text, translation) VALUES (new.id, new.text, coalesce(new.translation, ''));
END;
INSERT INTO segments_fts(segments_fts) VALUES ('rebuild');
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init() -> None:
    with conn() as c:
        c.execute("PRAGMA journal_mode = WAL")
        c.executescript(SCHEMA)
        cols = {r[1] for r in c.execute("PRAGMA table_info(segments)")}
        if "overlaps" not in cols:  # databases made before overlap detection
            c.execute("ALTER TABLE segments ADD COLUMN overlaps TEXT")
        # Edited lines keep the words as first transcribed, so an edit can be undone.
        for col in ("original_text", "original_translation"):
            if col not in cols:
                c.execute(f"ALTER TABLE segments ADD COLUMN {col} TEXT")
        if "stt_failed" not in cols:  # lines whose speech-to-text failed, so they can be tried again
            c.execute("ALTER TABLE segments ADD COLUMN stt_failed INTEGER NOT NULL DEFAULT 0")
        for table, col, definition in LATER_COLUMNS:  # the main user, and promise dates for the calendar
            if col not in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")
        # How noisy the room was (from voice.diarize), so the conversation page can say names are less reliable.
        rec_cols = {r[1] for r in c.execute("PRAGMA table_info(recordings)")}
        for col, kind in (("snr_db", "REAL"), ("noisy", "INTEGER")):
            if col not in rec_cols:
                c.execute(f"ALTER TABLE recordings ADD COLUMN {col} {kind}")
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name = 'segments_fts'").fetchone():
            c.executescript(FTS)  # also indexes every existing line


def now() -> float:
    return time.time()


def to_json(vec: np.ndarray) -> str:
    return json.dumps([round(float(x), 6) for x in vec])


def vec(text: str) -> np.ndarray:
    return np.array(json.loads(text), dtype=np.float32)


def rows(sql: str, *args) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def row(sql: str, *args) -> dict | None:
    r = rows(sql, *args)
    return r[0] if r else None


def execute(sql: str, *args) -> int:
    with conn() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


# ---- people -------------------------------------------------------------

def _current_dim() -> int:
    from . import voice
    return voice.dim()


def people_with_prints() -> list[tuple[int, list[np.ndarray]]]:
    """Saved voiceprints, skipping any made by a different voiceprint model."""
    d = _current_dim()
    out = []
    for p in rows("SELECT id, voiceprints FROM people"):
        prints = [np.array(v, dtype=np.float32) for v in json.loads(p["voiceprints"]) if len(v) == d]
        out.append((p["id"], prints))
    return out


def add_voiceprint(person_id: int, vp: np.ndarray, keep: int = 5, registration: bool = False) -> None:
    """Each person keeps up to `keep` voiceprints. The first in the list is their registration print (or, for
    someone never registered, the first voice they agreed to save) and is never rotated out; the rest are the
    newest prints from confirmed recordings. Registering again puts the new print first; the old one joins the
    rest and rotates out like them. Why (11 Dec benchmark, scripts/bench/results/exp_enrol.md): once five noisy confirmations
    pushed the registration print out, clean-room naming fell from 85% to 74%, and one wrong confirmation named
    the wrong person in 33 of 38 trials without the registration print against 21 with it."""
    p = row("SELECT voiceprints FROM people WHERE id = ?", person_id)
    prints = [v for v in json.loads(p["voiceprints"]) if len(v) == len(vp)] if p else []
    new = [round(float(x), 6) for x in vp]
    prints = [new] + prints if registration else prints + [new]
    if len(prints) > keep:
        prints = prints[:1] + prints[1:][-(keep - 1):]
    execute("UPDATE people SET voiceprints = ? WHERE id = ?", json.dumps(prints), person_id)


def sync_tasks(rec_id: int, insights: dict | None) -> None:
    """Store a summary's tasks as rows that can be ticked off. Regenerating a summary keeps the ticks of
    tasks whose wording didn't change."""
    import re
    from . import calendar
    tasks = (insights or {}).get("tasks") or []
    with conn() as c:
        done = {r["text"].strip().lower(): (r["done"], r["done_at"])
                for r in c.execute("SELECT text, done, done_at FROM tasks WHERE recording_id = ?", (rec_id,))}
        c.execute("DELETE FROM tasks WHERE recording_id = ?", (rec_id,))
        speakers = {r[0] for r in c.execute("SELECT id FROM speakers WHERE recording_id = ?", (rec_id,))}
        lines = {r[0] for r in c.execute("SELECT id FROM segments WHERE recording_id = ?", (rec_id,))}
        rec = c.execute("SELECT created_at FROM recordings WHERE id = ?", (rec_id,)).fetchone()

        def sid(tag: str | None) -> int | None:
            m = re.search(r"\[S(\d+)\]", tag or "")
            return int(m.group(1)) if m and int(m.group(1)) in speakers else None

        for t in tasks:
            text = (t.get("task") or "").strip()
            if not text:
                continue
            owner_sid, to_sid = sid(t.get("owner")), sid(t.get("to"))
            if to_sid == owner_sid:
                to_sid = None
            # Dates are checked again here: a misread date would put a wrong event in a real calendar.
            when = calendar.clean_due(t, rec["created_at"] if rec else now())
            line_id = str(t.get("line_id") or "").strip().lstrip("#")  # the Sarvam path may write "#45"
            line_id = int(line_id) if line_id.isdigit() and int(line_id) in lines else None
            was_done, done_at = done.get(text.lower(), (0, None))
            c.execute("INSERT INTO tasks (recording_id, owner_speaker_id, owner, text, due, done, done_at, created_at,"
                      " to_speaker_id, due_date, due_time, repeats, repeat_until, line_id)"
                      " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (rec_id, owner_sid, t.get("owner") or "", text, t.get("due") or "", was_done, done_at, now(),
                       to_sid, when["due_date"], when["due_time"], when["repeats"], when["repeat_until"], line_id))


def backfill() -> None:
    """One-off fixes for databases made by older versions (safe to run on every start)."""
    import json as _json
    # Tasks from summaries made before the tasks table existed.
    for r in rows("SELECT id, insights FROM recordings WHERE insights IS NOT NULL"
                  " AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.recording_id = recordings.id)"):
        ins = _json.loads(r["insights"])
        if ins.get("tasks"):
            sync_tasks(r["id"], ins)
    # Voices named before every name got a person: link them once, so a person can be followed across
    # conversations (only once: a person deleted later must stay deleted).
    with conn() as c:
        version = c.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        for sp in rows("SELECT id, label FROM speakers WHERE status = 'named' AND person_id IS NULL"):
            execute("UPDATE speakers SET person_id = ? WHERE id = ?", person_for_name(sp["label"]), sp["id"])
        execute("PRAGMA user_version = 1")


def person_for_name(name: str) -> int:
    """The person with this name (any case), created without a voice if there's none yet."""
    p = row("SELECT id FROM people WHERE lower(name) = lower(?)", name)
    if p:
        return p["id"]
    return execute("INSERT INTO people (name, voiceprints, consent_at, created_at) VALUES (?, '[]', NULL, ?)", name, now())


def public_person(p: dict) -> dict:
    return {
        "id": p["id"], "name": p["name"], "is_demo": bool(p["is_demo"]),
        "consent_at": p["consent_at"], "created_at": p["created_at"], "is_owner": bool(p.get("is_owner")),
        "samples": sum(len(v) == _current_dim() for v in json.loads(p["voiceprints"])),
        "voice_saved": any(len(v) == _current_dim() for v in json.loads(p["voiceprints"])),
    }
