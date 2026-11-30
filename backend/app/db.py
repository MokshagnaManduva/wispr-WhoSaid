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
  insights TEXT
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
  confidence REAL NOT NULL DEFAULT 1
);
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


def add_voiceprint(person_id: int, vp: np.ndarray, keep: int = 5) -> None:
    """Each person keeps up to `keep` voiceprints (enrolment + confirmed recordings)."""
    p = row("SELECT voiceprints FROM people WHERE id = ?", person_id)
    prints = [v for v in json.loads(p["voiceprints"]) if len(v) == len(vp)] if p else []
    prints.append([round(float(x), 6) for x in vp])
    execute("UPDATE people SET voiceprints = ? WHERE id = ?", json.dumps(prints[-keep:]), person_id)


def public_person(p: dict) -> dict:
    return {
        "id": p["id"], "name": p["name"], "is_demo": bool(p["is_demo"]),
        "consent_at": p["consent_at"], "created_at": p["created_at"],
        "samples": sum(len(v) == _current_dim() for v in json.loads(p["voiceprints"])),
    }
