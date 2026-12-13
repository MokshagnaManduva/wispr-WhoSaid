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

The recap is one short line (see gist): written by the language model once, when the person's conversation is
worked out, and kept on the person, so nothing has to be waited for when they give their name. With no model it
is the first point of the summary, or the start of their longest line.
"""
from __future__ import annotations

import json
import re

import numpy as np

from . import calendar, config, db, intros, memory, nlu, share, voice

MAX_CHARS = 160   # a few seconds spoken: the gist, said while the other person is still talking

# The gist of a person, written once by the language model when their conversation is worked out (and kept on the
# person), so that it is ready the moment they give their name. 13 Dec: the first recap read out two long lines of
# theirs word for word, which is far too much to listen to in the middle of a conversation.
GIST_TIMEOUT = 6.0
GIST_SYSTEM = """You help someone who meets many people in a day remember one of them. You get that person's own lines from the last conversation with them, and anything they promised.
Write ONE spoken reminder of at most 14 words: who they are (their role or what they work on, only if the lines say it) and the single thing that matters most from what they said or promised. It is heard in the middle of a conversation, so shorter is better.
Plain words, no quotes, no "they discussed" or "the conversation was about". Do not say the person's name: it is spoken just before your line. Never write "you" or "your": speak about the people in the lines. Use only what is in the lines.
Reply with JSON only: {"gist": "..."}
Examples:
{"gist": "School superintendent. Wants faster school internet from the cable company."}
{"gist": "Built the payments page. Promised it ready by Friday."}"""
GIST_SCHEMA = {"type": "object", "properties": {"gist": {"type": "string"}}, "required": ["gist"],
               "additionalProperties": False}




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


def _last(person_id: int) -> dict | None:
    """The person's most recent conversation: {sid, rec_id, created_at, insights}."""
    return db.row("SELECT sp.id AS sid, r.id AS rec_id, r.created_at, r.insights FROM speakers sp"
                  " JOIN recordings r ON r.id = sp.recording_id WHERE sp.person_id = ? AND r.status = 'ready'"
                  " ORDER BY r.created_at DESC LIMIT 1", person_id)


def _promise_line(person_id: int, name: str) -> str:
    t = next(iter(memory.tasks(done=False, person_id=person_id)), None)
    if not t:
        return ""
    return share._promise(name, share._fill(t["text"], share._labels(t["recording_id"])), t["due"] or "").rstrip(".") + "."


def _plain_gist(person_id: int, name: str, last: dict) -> str:
    """With no language model: the first point the summary gives for them, or the start of their longest line."""
    ins = json.loads(last["insights"]) if last["insights"] else None
    if ins and not ins.get("error"):
        labels = share._labels(last["rec_id"])
        for person in ins.get("people") or []:
            if person.get("speaker") == f"[S{last['sid']}]" and person.get("points"):
                return share._fill(person["points"][0], labels).rstrip(". ") + "."
    own = db.row("SELECT text, translation FROM segments WHERE speaker_id = ? AND text != ''"
                 " ORDER BY (end - start) DESC LIMIT 1", last["sid"])
    words = ((own["translation"] or own["text"]) if own else "").split()
    return (" ".join(words[:16]) + ("…" if len(words) > 16 else "")) if words else ""


def gist(person_id: int, wait: bool = True) -> str:
    """One short line about a person, from their last conversation. Kept on the person until they have a newer
    conversation or a different open promise. `wait` False: only what is already kept ('' if nothing)."""
    p = db.row("SELECT id, name, gist FROM people WHERE id = ?", person_id)
    last = _last(person_id) if p else None
    if not last:
        return ""
    promise = _promise_line(person_id, p["name"])
    kept = json.loads(p["gist"]) if p.get("gist") else None
    if kept and kept.get("rec_id") == last["rec_id"] and kept.get("promise") == promise and kept.get("text"):
        return kept["text"]
    if not wait:
        return ""
    text, by = "", "rules"
    if config.llm_enabled():
        lines = db.rows("SELECT text, translation FROM segments WHERE speaker_id = ? AND text != '' ORDER BY start",
                        last["sid"])
        said = "\n".join(f"- {ln['translation'] or ln['text']}" for ln in lines)[:3500]
        try:
            from . import llm
            r = llm.chat_json(GIST_SYSTEM, f"Their lines:\n{said}\n\nPromised: {promise or 'nothing'}", GIST_SCHEMA,
                              effort="low", sarvam_max_tokens=200, timeout=GIST_TIMEOUT)
            text = " ".join(str((r or {}).get("gist") or "").split())
            by = llm.provider() or "rules"
        except Exception as e:  # noqa: BLE001 - no internet, no credit: the plain line below
            intros.log.warning("gist for person %s: the model could not be asked (%s)", person_id, e)
    if not text or len(text) > MAX_CHARS:
        text, by = _plain_gist(person_id, p["name"], last), "rules"
        if promise and len(text) + len(promise) < MAX_CHARS:
            text = f"{text} {promise}".strip()
    if text:
        db.execute("UPDATE people SET gist = ? WHERE id = ?",
                   json.dumps({"text": text, "rec_id": last["rec_id"], "promise": promise, "by": by}, ensure_ascii=False),
                   person_id)
    return text


def refresh(rec_id: int) -> int:
    """Write the gist of everyone named in a recording that has just been worked out, so it is there before they
    are met again. Returns how many were written."""
    done = 0
    for sp in db.rows("SELECT DISTINCT person_id FROM speakers WHERE recording_id = ? AND person_id IS NOT NULL", rec_id):
        try:
            done += bool(gist(sp["person_id"]))
        except Exception:  # noqa: BLE001 - one person's gist must not fail the recording
            intros.log.exception("gist for person %s failed", sp["person_id"])
    return done


def brief(person_id: int) -> str | None:
    """What is said about a person when they give their name: the name and one short line. None when there is no
    earlier conversation with them."""
    p = db.row("SELECT id, name FROM people WHERE id = ?", person_id)
    if not p or not _last(person_id):
        return None
    line = gist(person_id)
    return f"{p['name']}. {line}".strip()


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
