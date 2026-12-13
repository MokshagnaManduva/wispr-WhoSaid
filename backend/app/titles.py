"""A suggested title for a conversation, once its words are written (13 Dec 2026).

A recording arrives called "Conversation, 13 Dec" or by its file name, and a list of those tells nobody which
is which. After processing, the conversation is given a short title that says what it was about ("Headache and
stronger painkillers"). The model writes it when there is one (one small call, 12 s at most); with no model, or
when it fails, the title is put together on this computer from the subject word said most ("About headache"). When neither can say
anything sensible (no words, a few seconds of "hello"), the title it arrived with is kept.

Never for the bundled demos (their titles are how a loaded copy is found), and never again once it has been
done: a title the person typed (PATCH /api/recordings/{id}) is theirs.
"""
from __future__ import annotations

import json
import logging
import re
from collections import Counter

from . import config, db, llm, localinsights

log = logging.getLogger("whosaid.titles")

TIMEOUT = 12
MAX_WORDS, MAX_CHARS = 8, 60

SYSTEM = """You give a conversation a short title for a list of recordings, like the subject line of an email.

- 3 to 7 words, in English, about what was discussed or decided: "Headache and stronger painkillers", "Rent and the water bill", "Planning Saturday's site visit".
- Say the subject, not that it is a conversation. No "Conversation about", "Discussion on", "Meeting".
- No speaker labels ("Speaker 1"), no date, no quotation marks, no full stop. A person's real name only if the talk is about that person.
- Use only what is in the transcript. If the words are too few or too unclear to tell what it was about, reply with an empty title.

Reply with JSON: {"title": "..."}"""

SCHEMA = {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"],
          "additionalProperties": False}

# Words that say nothing about the subject, on top of localinsights.STOP (which is for finding key lines).
DULL = set("""yeah yes okay ok hmm mm uh um right well like just really actually know think thing things going gonna
got get gets getting one two three four five also maybe kind sort mean said say says tell told want need good much
many very some any hello hi hey thanks thank please sir madam mam bro bhai haan nahi hai tha thi ho kya aur toh
matlab the and for last night today tomorrow yesterday morning evening take takes taking taken took time times day
days week weeks month months year years feel feels feeling felt help helps helped come comes coming came back make
makes made give gives given gave look looks looking something anything nothing everything little long start
started still even lot bit way work works worked let lets try trying sure fine great because about which their
there where have having been does doing your yours with that this from they them what when then than into over
only more most such kinda sorta usually currently apparently certainly definitely probably might may worth here
home people person someone anyone everyone stuff okay alright first second next other another same different
before after again always never sometimes often around through while going went gone keep keeps kept put use used
using see seen saw ask asked asking talk talked talking call called happen happens happened else""".split())


def _clean(title: str) -> str:
    t = re.sub(r"\s+", " ", str(title or "")).strip().strip("\"'“”‘’.").strip()
    t = re.sub(r"^(?:title|conversation about|discussion (?:about|on)|a conversation about)\s*[:\-]?\s*", "", t, flags=re.I)
    if not t or len(t) > MAX_CHARS or len(t.split()) > MAX_WORDS or re.search(r"\bspeaker \d", t, re.I):
        return ""
    return t[:1].upper() + t[1:]


def _lines(rec_id: int) -> list[dict]:
    return db.rows("SELECT s.text, s.translation, sp.label FROM segments s LEFT JOIN speakers sp ON sp.id = s.speaker_id"
                   " WHERE s.recording_id = ? AND s.text != '' ORDER BY s.start", rec_id)


def _by_model(lines: list[dict]) -> str:
    said, size = [], 0
    for ln in lines:
        row = f"{ln['label'] or 'Someone'}: {ln['text']}" + (f" (English: {ln['translation']})" if ln["translation"] else "")
        size += len(row)
        if size > 6000:          # the start of a conversation says what it is about; a title needs no more
            break
        said.append(row)
    reply = llm.chat_json(SYSTEM, "Transcript:\n" + "\n".join(said), SCHEMA, effort="low", sarvam_max_tokens=200,
                          timeout=TIMEOUT)
    return _clean(reply.get("title", "")) if isinstance(reply, dict) else ""


def _by_rules(lines: list[dict]) -> str:
    """With no model: "About headache", from the subject word said most, when the words are English (said so, or
    in the English beside the line) and it was said at least three times (twice in a short talk). One word only:
    a second one was as often an adjective as a subject ("About headache and stronger"). Otherwise nothing: a
    title made of a stray word would be worse than the date."""
    counts: Counter[str] = Counter()
    total = 0
    for ln in lines:
        text = ln["translation"] or ln["text"]
        for w in re.findall(r"[A-Za-z][A-Za-z'’-]{3,}", text):
            total += 1
            w = w.lower().strip("'’-")
            if w not in localinsights.STOP and w not in DULL and "'" not in w and "’" not in w:
                counts[w] += 1
    for w in list(counts):                     # plural and singular count as one word ("tablet", "tablets")
        if w.endswith("s") and w[:-1] in counts:
            counts[w[:-1]] += counts.pop(w)
    need = 2 if total < 120 else 3
    top = [w for w, n in counts.most_common(1) if n >= need]
    return f"About {top[0]}" if top else ""


def suggest(rec_id: int) -> tuple[str, str] | None:
    """(title, who wrote it: 'claude' | 'sarvam' | 'local') for a processed recording, or None to keep its title."""
    lines = _lines(rec_id)
    if sum(len(ln["text"].split()) for ln in lines) < 8:
        return None
    if config.llm_enabled():
        try:
            title = _by_model(lines)
            if title:
                return title, "claude" if config.claude_enabled() else "sarvam"
        except Exception as e:   # no internet, no credit, a slow reply: the rules below still give a title
            log.info("title by model failed: %s", str(e)[:120])
    title = _by_rules(lines)
    return (title, "local") if title else None


def apply(rec_id: int) -> dict | None:
    """Give a just-processed recording its suggested title. Returns what goes into the recording's diag."""
    rec = db.row("SELECT title, is_demo FROM recordings WHERE id = ?", rec_id)
    if not rec or rec["is_demo"]:
        return None
    found = suggest(rec_id)
    if not found:
        return None
    title, by = found
    db.execute("UPDATE recordings SET title = ? WHERE id = ?", title, rec_id)
    return {"title_by": by, "title_before": rec["title"]}
