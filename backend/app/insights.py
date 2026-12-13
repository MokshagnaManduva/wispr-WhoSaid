"""Summaries, decisions, tasks and voice Q&A over a named transcript.

Speakers are referred to by tags like [S12] (12 = speaker id) everywhere in generated
text, so renaming a speaker later never requires regenerating anything: the UI swaps
each tag for the speaker's current name.
"""
from __future__ import annotations

import json
import logging
import math
import re

from . import calendar, config, db, llm, localinsights

log = logging.getLogger("whosaid.insights")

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
 "tasks": [{"owner": "[S12]", "to": "[S7] or empty string", "task": "what they agreed to do", "due": "when, in their words, or empty string",
            "due_date": "YYYY-MM-DD or empty string", "due_time": "HH:MM or empty string", "repeat": "daily, weekly or empty string",
            "repeat_until": "YYYY-MM-DD or empty string", "line_id": 0}]}
Tasks are promises: things someone said they will do ("I'll book the test by Saturday"), or agreed to do when asked. "owner" is who will do it. "to" is the one speaker it was promised to or done for ("Dr Rao will call you on Monday": owner = Dr Rao's tag, to = the tag of the person who will be called); leave "to" empty if it is not one speaker. "line_id" is the #id of the transcript line where it was promised (0 if unsure).
Dates: the conversation was recorded on {recorded} and every date is worked out from that day. "due_date" is the day it is due, only when the words name a clear day ("Saturday" = the first Saturday after the recording day, "tomorrow", "in two weeks", "on the 15th"). If the timing is vague ("soon", "later", "next time") or missing, leave due_date empty: never guess. "due_time" only when a clock time is said ("at 5 pm" = "17:00", "subah 9 baje" = "09:00"); otherwise empty.
A repeating promise ("twice a day for 5 days") gets repeat = "daily" or "weekly", due_date = the first day and repeat_until = the last day, only when both the rhythm and the end are clear. If the end is not clear ("every day", "roz"), leave due_date, repeat and repeat_until all empty and keep the rhythm in "due".
Write in simple English. Always give all four keys, in this order: overview, people, decisions, tasks.
A complete example, from a different conversation that was recorded on Thursday 10 December 2026:
{"overview": "[S4] and [S5] settled the daily rate for painting two rooms and when the work starts.",
 "people": [{"speaker": "[S4]", "points": ["Offered 600 rupees a day for painting two rooms."]}, {"speaker": "[S5]", "points": ["Asked for 700, then accepted 650.", "Said he will start on Monday at 9 in the morning."]}],
 "decisions": ["[S4] and [S5] agreed on 650 rupees a day."],
 "tasks": [{"owner": "[S5]", "to": "[S4]", "task": "start painting the two rooms", "due": "Monday at 9 in the morning", "due_date": "2026-12-14", "due_time": "09:00", "repeat": "", "repeat_until": "", "line_id": 58}]}"""

ASK_SYSTEM = """You answer a question about a recorded conversation using ONLY the transcript.
Refer to people only by their tags like [S12]. Answer in the same language and script the question is asked in, in one or two short spoken-style sentences.
If the transcript does not contain the answer, say so plainly and set "found" to false.
Work in this order: first pick the transcript lines (#id) that answer the question, then copy their words into "quote", then write the answer from those words.
Reply with JSON only, with the keys in this order, like these three examples (from a different conversation):
{"line_ids": [41], "quote": "Monday ko chaabi main le aaunga", "answer": "[S3] said he will bring the keys on Monday.", "found": true}
{"line_ids": [44, 45], "quote": "किराया आठ हज़ार रहेगा", "answer": "[S7] ने कहा कि किराया आठ हज़ार रहेगा।", "found": true}
{"line_ids": [], "quote": "", "answer": "The conversation does not say that.", "found": false}
The second example was asked in Hindi, so it is answered in Hindi: always answer in the language and script of the question."""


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
            "properties": {"owner": {"type": "string"}, "to": {"type": "string"}, "task": {"type": "string"},
                           "due": {"type": "string"}, "due_date": {"type": "string"}, "due_time": {"type": "string"},
                           "repeat": {"type": "string", "enum": ["", "daily", "weekly"]},
                           "repeat_until": {"type": "string"}, "line_id": {"type": "integer"}},
            "required": ["owner", "to", "task", "due", "due_date", "due_time", "repeat", "repeat_until", "line_id"],
            "additionalProperties": False}},
    },
    "required": ["overview", "people", "decisions", "tasks"], "additionalProperties": False,
}
ASK_SCHEMA = {
    "type": "object",
    # Evidence before the answer: the lines, their words, and only then the answer written from them. With a
    # placeholder example ('"answer": "..."') Sarvam's model returned the dots themselves for 9 of 16 questions
    # (12 Dec); with worked examples in this order, 16 of 16 were answered.
    "properties": {"line_ids": {"type": "array", "items": {"type": "integer"}}, "quote": {"type": "string"},
                   "answer": {"type": "string"}, "found": {"type": "boolean"}},
    "required": ["line_ids", "quote", "answer", "found"], "additionalProperties": False,
}


def generate(rec_id: int) -> dict:
    lines = transcript_lines(rec_id)
    if not any(ln["text"] for ln in lines):
        return {"error": "Nothing to summarise yet: the transcript is empty."}
    result = None
    if config.llm_enabled():
        user = f"Speakers:\n{_speaker_key(rec_id)}\n\nTranscript:\n{_prompt_transcript(lines)}"
        rec = db.row("SELECT created_at FROM recordings WHERE id = ?", rec_id)
        # The recording's day and time zone, so "Saturday" or "in two weeks" becomes a real date.
        system = SUMMARY_SYSTEM.replace("{recorded}", calendar.context_line(rec["created_at"] if rec else db.now()))
        try:
            result = fix_tags(_summary_by_model(system, user), {ln["speaker_id"] for ln in lines})
            result["source"] = llm.provider()
            if not result["tasks"]:
                # The model listed no promises. The rules look too (a line that says "I will…" is one whoever
                # wrote the summary), so a promise is not lost because the model skipped that part.
                found = localinsights.promises(lines, calendar.local(rec["created_at"] if rec else db.now()).date())
                if found:
                    result["tasks"], result["tasks_by_rule"] = found, True
        except Exception as e:  # noqa: BLE001 - no internet, no credit, a reply that isn't a summary
            # A summary a model wrote earlier is better than the one below: keep it and report the failure.
            old = db.row("SELECT insights FROM recordings WHERE id = ?", rec_id)
            old = json.loads(old["insights"]) if old and old["insights"] else None
            if old and not old.get("error") and old.get("source") != "local":
                raise
            log.warning("summary by %s failed (%s): worked out on this computer instead", llm.provider(), e)
            result = None
    if result is None:
        # Last fallback (12 Dec): counts and people's own words, no language model (app/localinsights.py).
        result = localinsights.build(rec_id, lines)
    db.execute("UPDATE recordings SET insights = ? WHERE id = ?", json.dumps(result), rec_id)
    db.sync_tasks(rec_id, result)
    return result


def fix_tags(value, speaker_ids: set[int]):
    """The model sometimes writes a speaker's tag without its brackets ("S12 will book the test"), and the page
    only swaps "[S12]" for the name. Bare tags of this recording's speakers get their brackets back, in every
    string of a reply."""
    if isinstance(value, str):
        return re.sub(r"(?<![\[\w])S(\d+)(?![\]\w])",
                      lambda m: f"[S{m.group(1)}]" if int(m.group(1)) in speaker_ids else m.group(0), value)
    if isinstance(value, list):
        return [fix_tags(v, speaker_ids) for v in value]
    if isinstance(value, dict):
        return {k: fix_tags(v, speaker_ids) for k, v in value.items()}
    return value


# Seconds to wait for one reply from the language model. An answer normally takes under a second and a summary a
# few; a service that stalls must not hold the keyword answer or the rule-built summary back (it was 120 s).
ASK_TIMEOUT = 20.0
SUMMARY_TIMEOUT = 60.0


def _summary_by_model(system: str, user: str) -> dict:
    """The summary from the language model, asked a second time when the first reply is empty or leaves a part
    out (12 Dec, Sarvam's model on the clinic demo: 1 reply in 4 was {"overview": "", "people": [] …} and
    another stopped after "people"). A reply with an overview and people but no decisions or tasks is used
    after two tries; one with no overview is not a summary."""
    usable = None
    for _ in range(2):
        r = llm.chat_json(system, user, SUMMARY_SCHEMA, effort="medium", timeout=SUMMARY_TIMEOUT)
        if not isinstance(r, dict) or not has_words(r.get("overview")) or not r.get("people"):
            continue
        if "decisions" in r and "tasks" in r:
            return r
        usable = r
    if usable is None:
        raise ValueError("the reply had no summary in it")
    usable.setdefault("decisions", [])
    usable.setdefault("tasks", [])
    return usable


def ask(rec_id: int, question: str) -> dict:
    lines = transcript_lines(rec_id)
    if config.llm_enabled() and any(ln["text"] for ln in lines):
        user = (f"Speakers:\n{_speaker_key(rec_id)}\n\nTranscript:\n{_prompt_transcript(lines)}"
                f"\n\nQuestion: {question}\nAnswer in: {answer_language(question)}")
        try:
            res = ask_model(ASK_SYSTEM, user, 800)
            if not res.get("found"):
                return {"answer": "I couldn't find that in this conversation.", "found": False, "line_ids": [],
                        "source": llm.provider()}
            valid = {ln["id"] for ln in lines}
            ids = [int(str(i).lstrip("#")) for i in res.get("line_ids", [])
                   if str(i).lstrip("#").isdigit() and int(str(i).lstrip("#")) in valid]
            return {"answer": fix_tags(res["answer"], {ln["speaker_id"] for ln in lines}),
                    "found": bool(res.get("found", ids)), "line_ids": ids, "source": llm.provider()}
        except Exception as e:  # noqa: BLE001 - no internet, no credit, a broken reply: the lines themselves answer
            log.warning("answer by %s failed (%s): matched by keywords instead", llm.provider(), e)
            return {**keyword_answer(rec_id, question, lines), "fallback": True}
    return keyword_answer(rec_id, question, lines)


SCRIPTS = [(0x0900, 0x097F, "Devanagari"), (0x0C00, 0x0C7F, "Telugu"), (0x0B80, 0x0BFF, "Tamil"),
           (0x0C80, 0x0CFF, "Kannada"), (0x0980, 0x09FF, "Bengali"), (0x0A80, 0x0AFF, "Gujarati"),
           (0x0D00, 0x0D7F, "Malayalam"), (0x0A00, 0x0A7F, "Gurmukhi"), (0x0B00, 0x0B7F, "Odia")]


def answer_language(question: str) -> str:
    """What to tell the model about the language of its answer. Left to itself it often answers an English
    question in the transcript's language, so the script the question is written in is spelled out."""
    counts: dict[str, int] = {}
    for ch in question:
        for lo, hi, name in SCRIPTS:
            if lo <= ord(ch) <= hi:
                counts[name] = counts.get(name, 0) + 1
    if counts:
        script = max(counts, key=counts.get)
        return f"the language of the question, written in {script} script"
    return ("the language of the question, written in Latin letters: an English question gets an English answer, "
            "a question in Hindi or Telugu typed in Latin letters gets the same")


def ask_model(system: str, user: str, sarvam_max_tokens: int) -> dict:
    """One answer from the language model. Asked a second time when the first reply finds nothing or has no
    words in it: the fast model sometimes says "not found" for something that is plainly there, and a second
    look costs a third of a second. Raises when a reply claims an answer and gives none."""
    res: dict = {}
    for _ in range(2):
        res = llm.chat_json(system, user, ASK_SCHEMA, effort="low", sarvam_max_tokens=sarvam_max_tokens, timeout=ASK_TIMEOUT)
        if res.get("found") and has_words(res.get("answer")):
            # A question typed in Latin letters answered in an Indian script (the transcript's): ask once more,
            # in so many words. If that fails the first answer stands; it is right, only in the wrong script.
            if not _indic(user.rsplit("Question: ", 1)[-1].split("\nAnswer in:")[0]) and _indic(res["answer"]) > 0.3:
                again = llm.chat_json(system, user + "\nWrite the answer in Latin letters only, in English.",
                                      ASK_SCHEMA, effort="low", sarvam_max_tokens=sarvam_max_tokens, timeout=ASK_TIMEOUT)
                if again.get("found") and has_words(again.get("answer")) and _indic(again["answer"]) <= 0.3:
                    return again
            return res
    if res.get("found"):   # "..." or nothing, twice: not an answer
        raise ValueError(f"the reply had no answer in it: {str(res)[:120]}")
    return res


def _indic(text: str) -> float:
    """The share of a text's letters that are in an Indian script."""
    letters = [ch for ch in str(text or "") if ch.isalpha()]
    return sum(0x0900 <= ord(ch) <= 0x0D7F for ch in letters) / len(letters) if letters else 0.0


def has_words(text) -> bool:
    """A letter or a digit ("2" answers "how many tablets?"); dots, dashes or nothing do not."""
    return bool(re.search(r"[^\W_]", str(text or "")))


def _near(a: str, b: str) -> bool:
    """Two forms of one word (tablet / tablets, book / booked, walk / walking): the same first four letters
    or more, and at most three letters apart. Not "one" inside "onerror"."""
    if a == b or min(len(a), len(b)) < 4:
        return False
    same = 0
    for x, y in zip(a, b):
        if x != y:
            break
        same += 1
    return same >= 4 and same >= max(len(a), len(b)) - 3


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[\wऀ-෿]+", (text or "").lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 1}


# Words people (and the translator) use for the same thing: a question about "pills" is about the "tablets".
SAME_THINGS = [{"pill", "pills", "tablet", "tablets", "goli", "goliyan", "goliyaan", "golis"},
               {"medicine", "medicines", "medication", "dawa", "dawai", "dawaai", "mandu", "mandulu"},
               {"test", "tests", "checkup", "check-up"}, {"food", "diet", "khana", "eating", "eat"},
               {"money", "paise", "paisa", "rupees", "amount", "payment"}, {"deadline", "due", "last date"}]


PROMISE_WORDS = {"promise", "promised", "promises", "agree", "agreed", "commit", "committed", "task", "tasks",
                 "vaada", "vada", "वादा", "वादे", "మాట", "హామీ", "responsible", "supposed"}


def same_things(words: set[str]) -> set[str]:
    out = set(words)
    for group in SAME_THINGS:
        if group & words:
            out |= group
    return out


def in_english(question: str) -> str:
    """A question asked in an Indian script, in English, from the model on this computer ('' when it is not in
    one, or the model isn't there). A Telugu question about a Hindi and English conversation shares no words
    with its lines; its English does."""
    if _indic(question) < 0.3:
        return ""
    try:
        from . import localmt
        if not localmt.available():
            return ""
        return (localmt.translate_lines([{"id": 0, "text": question, "language": None}]).get(0) or "").strip()
    except Exception:  # noqa: BLE001 - the question is still searched in its own words
        log.exception("offline translation of a question failed")
        return ""


def keyword_answer(rec_id: int, question: str, lines: list[dict]) -> dict:
    """Works without any key: finds the lines that best match the question's words,
    preferring lines spoken by anyone the question names."""
    english = in_english(question)
    q = same_things(_tokens(question) | _tokens(english)) - {"many", "much"}
    # A question in English about lines in Hindi or Telugu shares no words with them. When the lines have no
    # English yet, the model on this computer writes it first (flagged like any line it translates), so the
    # question has something to match.
    if (english or not _indic(question)) and any(ln["text"] and not ln.get("translation") and _indic(ln["text"]) > 0.3 for ln in lines):
        lines = [dict(ln) for ln in lines]
        localinsights._translate_missing(rec_id, lines)
    speakers = db.rows("SELECT id, label FROM speakers WHERE recording_id = ?", rec_id)

    def said_as(label: str) -> set[str]:   # "Dr Rao" is also asked about as "the doctor"
        words = _tokens(label.rstrip("?"))
        return words | ({"doctor"} if "dr" in words else set())
    named = {s["id"] for s in speakers if said_as(s["label"]) & q}
    q -= set().union(*(_tokens(s["label"]) for s in speakers)) if speakers else set()
    q -= {"ji", "sahab", "doctor", "dr"} if named else set()
    bags = [_tokens(ln["text"]) | _tokens(ln.get("translation") or "") for ln in lines]
    # Rarer words count more: "test" in 2 of 9 lines beats "sugar" in 4 of 9.
    idf = {w: math.log((1 + len(lines)) / (1 + sum(w in b for b in bags))) + 1 for w in q}
    scored = []
    for ln, words in zip(lines, bags):
        hits = sum(idf[w] for w in q & words) + sum(0.5 * idf[w] for w in q - words if any(_near(w, x) for x in words))
        if hits and (ln["text"] or "").rstrip().endswith(("?", "？")):
            hits *= 0.6   # a question in the conversation is rarely the answer to one about it
        if hits and named and ln["speaker_id"] in named:
            hits += 1.5   # only on top of matching words: a name alone doesn't make a line the answer
        if hits:
            scored.append((hits, ln))
    scored.sort(key=lambda x: (-x[0], x[1]["start"]))
    top = [ln for h, ln in scored[:2] if h >= 1 and h >= scored[0][0] * 0.75]
    asked_promise = bool((_tokens(question) | _tokens(english)) & PROMISE_WORDS)
    if named and asked_promise:
        # "What did Rahul promise?": the word "promise" is in no line; what Rahul said he will do is.
        mine = [ln for ln in lines if ln["speaker_id"] in named
                and localinsights.is_promise(ln["text"] or "", ln.get("translation") or "")]
        if mine:
            top = mine[:2]
    if not top:
        return {"answer": "I couldn't find that in this conversation.", "found": False, "line_ids": [],
                "source": "keywords"}
    parts = [f"[S{ln['speaker_id']}] said: “{ln.get('translation') or ln['text']}”" for ln in top]
    return {"answer": " ".join(parts), "found": True, "line_ids": [ln["id"] for ln in top], "source": "keywords"}
