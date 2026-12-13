"""Who is this? Said into the earphones of someone who meets many people.

While a conversation is being recorded, the person recording asks "what's your name again?" and hears "Moshe".
If a Moshe is already among the people, with earlier conversations, the app says who that is and what was
talked about ("Moshe. You last spoke on Sunday 13 December. Moshe said the backend was ready. Moshe will send
the report by Monday."). Only when the person has switched it on (frontend/src/whisper.js): it speaks during a
conversation, which is for earphones.

It goes by the NAME that was said first: a person who gives their name is that person even on a day their voice
doesn't match. The voice helps as well (13 Dec, later): while the recording runs, the last few seconds of sound
are checked against the saved voices every few seconds (heard_voices). It still speaks only when a name is
asked for or given, but then it can answer at the question itself, before the reply ("What's your name?" and
it already says "This sounds like Moshe…"), and it still knows who it is when the name in the captions comes out
wrong or is one it has never been told. Only a saved voice that matches surely counts (the same bar as naming a
voice after a recording); a weaker match says nothing. It is only ever a private reminder, and it speaks only
about people already known.

The recap is put together from what is stored (the last conversation's summary, or that person's own longest
lines when there is none, and their open promises): no model is asked, so it answers at once and offline.
"""
from __future__ import annotations

import json
import re

import numpy as np

from . import calendar, config, db, intros, memory, nlu, share, voice

MAX_CHARS = 420   # about 25 seconds spoken: a reminder, not a report


def said_name(text: str, prev: str, known: list[str]) -> str:
    """The name someone gives for themselves in the caption that just ended (`prev`: the one before it).
    Captions are one stream with no voices and often no punctuation, so each sentence is read as if a different
    person said it; and after a name question, a known person's name anywhere in the reply is taken."""
    pieces = [(p, False) for p in re.split(r"(?<=[.?!।])\s+", prev or "") if p.strip()]
    pieces += [(p, True) for p in re.split(r"(?<=[.?!।])\s+", text or "") if p.strip()]
    lines = [{"id": i + 1, "speaker_id": i + 1, "start": i * 2.0, "end": i * 2.0 + 1.0, "text": p, "translation": None}
             for i, (p, _) in enumerate(pieces)]
    newest = {ln["id"] for ln, (_, new) in zip(lines, pieces) if new}
    for f in intros.find(lines, known):
        if f["line_id"] in newest:
            return f["name"]
    # "what's your name again moshe": question and answer in one unpunctuated caption, or the answer in the next
    asked = any(intros._is_ask(ln) for ln in lines)
    if asked and known:
        firsts = {nlu.phon(k.split()[-1 if k.split()[0] in ("Dr", "Mr", "Mrs", "Ms") else 0]): k for k in known}
        for w in nlu.norm(text).split():
            if len(w) >= 3 and w not in intros.STOP and w not in nlu.COMMON_EN and nlu.phon(w) in firsts:
                return firsts[nlu.phon(w)]
    return ""


def brief(person_id: int) -> str | None:
    """A short spoken recap of one person, or None when there is no earlier conversation with them."""
    p = db.row("SELECT id, name FROM people WHERE id = ?", person_id)
    seen = db.rows("SELECT sp.id AS sid, r.id AS rec_id, r.title, r.created_at, r.insights FROM speakers sp"
                   " JOIN recordings r ON r.id = sp.recording_id WHERE sp.person_id = ? AND r.status = 'ready'"
                   " ORDER BY r.created_at DESC", person_id) if p else []
    if not seen:
        return None
    name, last = p["name"], seen[0]
    d = calendar.local(last["created_at"])
    out = [f"{name}.", f"You last spoke on {d.strftime('%A')} {d.day} {d.strftime('%B')}"
                       + (f", and {len(seen)} times in all." if len(seen) > 1 else ".")]
    said: list[str] = []
    ins = json.loads(last["insights"]) if last["insights"] else None
    if ins and not ins.get("error"):
        labels = share._labels(last["rec_id"])
        for person in ins.get("people") or []:
            if person.get("speaker") == f"[S{last['sid']}]":
                said = [share._fill(pt, labels).rstrip(". ") for pt in (person.get("points") or [])[:2]]
    if said:
        out.append(f"{name}: " + ". ".join(said) + ".")
    else:
        own = db.rows("SELECT text, translation FROM segments WHERE speaker_id = ? AND text != ''"
                      " ORDER BY (end - start) DESC LIMIT 2", last["sid"])
        words = [(ln["translation"] or ln["text"]).strip()[:140] for ln in own]
        if words:
            out.append(f"{name} said: " + " ".join(f"“{w}”" for w in words))
    for t in memory.tasks(done=False, person_id=person_id)[:2]:
        labels = share._labels(t["recording_id"])
        out.append(share._promise(name, share._fill(t["text"], labels), t["due"] or "").rstrip(".") + ".")
    text = " ".join(out)
    return text if len(text) <= MAX_CHARS else text[:MAX_CHARS].rsplit(" ", 1)[0] + "…"


MIN_VOICE_SECONDS = 2.0   # less sound than this is not checked for voices


def heard_voices(samples: np.ndarray) -> list[dict]:
    """The saved voices in a few seconds of sound: [{person_id, name, score}], surest first. Only sure matches
    (AUTO_MATCH, as when a recording is worked out), and never the main user's own voice."""
    if len(samples) < MIN_VOICE_SECONDS * 16000:
        return []
    saved = [(pid, prints) for pid, prints in db.people_with_prints() if prints]
    if not saved:
        return []
    d = voice.diarize(samples)
    if not d.centroids:
        return []
    names = {p["id"]: p for p in db.rows("SELECT id, name, is_owner FROM people")}
    out = []
    for m in voice.match_speakers(d.centroids, saved).values():
        p = names.get(m.person_id)
        if m.status == "known" and p and not p["is_owner"]:
            out.append({"person_id": p["id"], "name": p["name"], "score": m.score})
    return sorted(out, key=lambda x: -x["score"])


def whois(text: str, prev: str = "", voices: list[int] | None = None) -> dict:
    """{name, person_id, brief, by} for the caption that just ended. `voices`: the people whose saved voice was
    heard in the last while (heard_voices), surest first. `brief` is None unless it is someone already known
    from an earlier conversation (never the main user: nobody needs telling who they are). `by` says how they
    were known: "name" (they said it), "name and voice", or "voice" (a name was asked for or given, the captions
    did not give one the app knows, and a saved voice was heard)."""
    people = db.rows("SELECT p.id, p.name, p.is_owner FROM people p WHERE EXISTS (SELECT 1 FROM speakers sp JOIN"
                     " recordings r ON r.id = sp.recording_id WHERE sp.person_id = p.id AND r.status = 'ready')")
    people = [p for p in people if not p["is_owner"]]
    by_id = {p["id"]: p for p in people}
    voices = [v for v in (voices or []) if v in by_id]
    text, prev = (text or "")[:400], (prev or "")[:400]
    name = said_name(text, prev, [p["name"] for p in people])
    who = next((p for p in people if p["name"].lower() == name.lower()), None) if name else None
    if who:
        return {"name": who["name"], "person_id": who["id"], "brief": brief(who["id"]),
                "by": "name and voice" if who["id"] in voices else "name"}
    # No name the app knows. If a name was asked for (now, or just before this reply) or given, the voice says who.
    line = lambda t: {"text": t, "translation": None}   # noqa: E731
    asked = intros._is_ask(line(text)) or (bool(prev.strip()) and intros._is_ask(line(prev)))
    if voices and (asked or name):
        p = by_id[voices[0]]
        recap = brief(p["id"])
        if recap:
            recap = f"This sounds like {p['name']}." + recap[len(p["name"]) + 1:]
        return {"name": p["name"], "person_id": p["id"], "brief": recap, "by": "voice"}
    return {"name": name or None, "person_id": None, "brief": None, "by": None}
