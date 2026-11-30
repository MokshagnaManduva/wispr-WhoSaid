"""Summaries, decisions, tasks and voice Q&A over a named transcript.

Speakers are referred to by tags like [S12] (12 = speaker id) everywhere in generated
text, so renaming a speaker later never requires regenerating anything: the UI swaps
each tag for the speaker's current name.
"""
from __future__ import annotations

import json
import math
import re

from . import config, db, llm

STOPWORDS = set("""
a an the is are was were be to of in on at for and or but what when where who whom which why how
did do does say said tell me about please that this it there their they he she his her i you we
kya kab kahan kaun kaise kitna kitni kitne ne ki ka ke ko se hai tha thi the bola boli bole bataya
mein main hum tum aap ye yeh wo woh aur bhi to toh na nahi haan
""".split())


def transcript_lines(rec_id: int) -> list[dict]:
    return db.rows(
        "SELECT s.id, s.start, s.end, s.text, s.translation, s.speaker_id, sp.label"
        " FROM segments s LEFT JOIN speakers sp ON sp.id = s.speaker_id"
        " WHERE s.recording_id = ? ORDER BY s.start", rec_id)


def _fmt(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def _prompt_transcript(lines: list[dict]) -> str:
    out = []
    for ln in lines:
        if ln["text"]:
            extra = f" (English: {ln['translation']})" if ln.get("translation") else ""
            out.append(f"#{ln['id']} [S{ln['speaker_id']}] {_fmt(ln['start'])}: {ln['text']}{extra}")
    return "\n".join(out)


def _speaker_key(rec_id: int) -> str:
    sps = db.rows("SELECT id, label FROM speakers WHERE recording_id = ?", rec_id)
    return "\n".join(f"[S{s['id']}] = {s['label']}" for s in sps)


SUMMARY_SYSTEM = """You turn an in-person Indian conversation transcript (often mixing Hindi, Telugu, Tamil, English, etc.) into a short record of who said what.
Always refer to people ONLY by their tag, e.g. [S12]. Never invent facts; use only what is in the transcript.
Reply with JSON only:
{"overview": "one or two sentences",
 "people": [{"speaker": "[S12]", "points": ["what this person said or asked, 1-3 short points"]}],
 "decisions": ["decision, naming who decided with tags"],
 "tasks": [{"owner": "[S12]", "task": "what they agreed to do", "due": "when, or empty string"}]}
Write in simple English."""

ASK_SYSTEM = """You answer a question about a recorded conversation using ONLY the transcript.
Refer to people only by their tags like [S12]. Answer in the same language and script the question is asked in, in one or two short spoken-style sentences.
If the transcript does not contain the answer, say so plainly and set "found" to false.
Reply with JSON only: {"answer": "...", "found": true, "line_ids": [ids of the transcript lines (#id) that support the answer]}"""


_STR_LIST = {"type": "array", "items": {"type": "string"}}
SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "overview": {"type": "string"},
        "people": {"type": "array", "items": {
            "type": "object", "properties": {"speaker": {"type": "string"}, "points": _STR_LIST},
            "required": ["speaker", "points"], "additionalProperties": False}},
        "decisions": _STR_LIST,
        "tasks": {"type": "array", "items": {
            "type": "object",
            "properties": {"owner": {"type": "string"}, "task": {"type": "string"}, "due": {"type": "string"}},
            "required": ["owner", "task", "due"], "additionalProperties": False}},
    },
    "required": ["overview", "people", "decisions", "tasks"], "additionalProperties": False,
}
ASK_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}, "found": {"type": "boolean"},
                   "line_ids": {"type": "array", "items": {"type": "integer"}}},
    "required": ["answer", "found", "line_ids"], "additionalProperties": False,
}


def generate(rec_id: int) -> dict:
    lines = transcript_lines(rec_id)
    if not any(ln["text"] for ln in lines):
        return {"error": "Nothing to summarise yet: the transcript is empty."}
    user = f"Speakers:\n{_speaker_key(rec_id)}\n\nTranscript:\n{_prompt_transcript(lines)}"
    result = llm.chat_json(SUMMARY_SYSTEM, user, SUMMARY_SCHEMA, effort="medium")
    result["source"] = llm.provider()
    db.execute("UPDATE recordings SET insights = ? WHERE id = ?", json.dumps(result), rec_id)
    return result


def ask(rec_id: int, question: str) -> dict:
    lines = transcript_lines(rec_id)
    if config.llm_enabled() and any(ln["text"] for ln in lines):
        user = (f"Speakers:\n{_speaker_key(rec_id)}\n\nTranscript:\n{_prompt_transcript(lines)}"
                f"\n\nQuestion: {question}")
        res = llm.chat_json(ASK_SYSTEM, user, ASK_SCHEMA, effort="low", sarvam_max_tokens=800)
        valid = {ln["id"] for ln in lines}
        ids = [int(i) for i in res.get("line_ids", []) if str(i).lstrip("#").isdigit() and int(str(i).lstrip("#")) in valid]
        return {"answer": res.get("answer", ""), "found": bool(res.get("found", ids)), "line_ids": ids,
                "source": llm.provider()}
    return keyword_answer(rec_id, question, lines)


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[\wऀ-෿]+", (text or "").lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 1}


def keyword_answer(rec_id: int, question: str, lines: list[dict]) -> dict:
    """Works without any key: finds the lines that best match the question's words,
    preferring lines spoken by anyone the question names."""
    q = _tokens(question)
    speakers = db.rows("SELECT id, label FROM speakers WHERE recording_id = ?", rec_id)
    named = {s["id"] for s in speakers if _tokens(s["label"].rstrip("?")) & q}
    q -= set().union(*(_tokens(s["label"]) for s in speakers)) if speakers else set()
    q -= {"ji", "sahab", "doctor", "dr"} if named else set()
    bags = [_tokens(ln["text"]) | _tokens(ln.get("translation") or "") for ln in lines]
    # Rarer words count more: "test" in 2 of 9 lines beats "sugar" in 4 of 9.
    idf = {w: math.log((1 + len(lines)) / (1 + sum(w in b for b in bags))) + 1 for w in q}
    scored = []
    for ln, words in zip(lines, bags):
        hits = sum(idf[w] for w in q & words) + sum(0.5 * idf[w] for w in q for x in words
                                                     if len(w) > 3 and w != x and (w in x or x in w))
        if named and ln["speaker_id"] in named:
            hits += 1.5
        if hits:
            scored.append((hits, ln))
    scored.sort(key=lambda x: (-x[0], x[1]["start"]))
    top = [ln for h, ln in scored[:2] if h >= 1 and h >= scored[0][0] * 0.75]
    if not top:
        return {"answer": "I couldn't find that in this conversation.", "found": False, "line_ids": [],
                "source": "keywords"}
    parts = [f"[S{ln['speaker_id']}] said: “{ln.get('translation') or ln['text']}”" for ln in top]
    return {"answer": " ".join(parts), "found": True, "line_ids": [ln["id"] for ln in top], "source": "keywords"}
