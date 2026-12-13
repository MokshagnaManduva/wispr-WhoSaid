"""A summary worked out on this computer, with no language model. The last fallback of insights.generate:
used when no key is set, or when the service that writes summaries fails (no internet, no credit).

A language model writes a summary in its own words. Rules can't, so this one never tries: everything it
shows is a count, or a line somebody said, quoted with the speaker's tag. That keeps the product's rule
(a wrong word shown confidently is worse than none) without a model to trust.

- overview: who spoke, for how long, who spoke most, and how many promises and agreements were found;
- people: each person's one or two most telling lines (rare words, numbers, days, money, times);
- tasks (promises): lines where someone says they will do something ("I will", "main ... karunga",
  "... చేస్తాను"), with a date only when the line names exactly one clear day;
- decisions: a line with something concrete in it (a number, a day, money) that another voice agrees to
  in the very next line ("theek hai", "okay", "సరే").

Lines not in English are first translated by the model on this computer when it is there (app/localmt.py),
so the quotes can be read in English like a model-written summary; without it the quotes stay as spoken.
The result has the same shape as the model-written one, with "source": "local".
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import re

from . import calendar, db, localmt

log = logging.getLogger("whosaid.localinsights")

MAX_QUOTE = 170          # characters of a line shown as a quote
PEOPLE_POINTS = 2        # lines quoted per person
MAX_TASKS = 8
MAX_DECISIONS = 4
AGREE_GAP_S = 6.0        # the agreeing line starts within this long of the end of the one agreed to
AGREE_MAX_WORDS = 7      # and is short: a long reply is a reply, not just a yes

STOP = set("""
a an the is are was were be been am to of in on at for and or but so if then than that this these those it its
there here what when where who whom which why how did do does done say said tell told me my mine you your yours
we our ours they their them he she his her him i with from by as not no yes ok okay will would can could should
shall have has had just also very too about up down out into over again all any some more most much many one
kya kab kahan kaun kaise kitna kitni kitne ne ki ka ke ko se hai hain tha thi the ho bhi to toh na nahi haan
mein main hum tum aap ye yeh wo woh aur par
""".split())

# ---- promises ---------------------------------------------------------------

# "I will", "I'll", "we will", "I am going to", "let me": not "I will not", and not a question.
# "We are going to" is left out: in a discussion it is mostly an opinion about what should happen.
PROMISE_EN = re.compile(
    r"\b(?:i|we)\s*(?:'ll|’ll|\s+will|\s+shall)\b(?!\s+(?:not|never)\b)"
    r"|\bi\s*(?:'m|’m|\s+am)\s+going\s+to\b"
    r"|\blet\s+me\b", re.I)
# First-person future endings. Hindi in Latin letters (karunga, dungi, aaoonga) and in Devanagari; Telugu
# (చేస్తాను, వస్తాను, పంపిస్తాము). The ending has to follow at least two letters of a verb.
PROMISE_HI_LATIN = re.compile(r"\b[a-z]{1,}(?:unga|ungi|oonga|oongi|uunga|uungi)\b", re.I)
PROMISE_HI = re.compile(r"[ऀ-ॿ]{1,}(?:ूंगा|ूँगा|ूंगी|ूँगी|ूगा|ूगी|ऊंगा|ऊँगा|ऊंगी|ऊँगी|ुंगा|ुंगी)(?![ऀ-ॿ])")
PROMISE_TE = re.compile(r"[ఀ-౿]{2,}(?:స్తాను|తాను|స్తాము|తాము)(?![ఀ-౿])")
QUESTION_START = re.compile(r"^\s*(?:will|shall|should|can|could|do|does|did|what|when|where|who|why|how|kya|क्या)\b", re.I)

# ---- days ---------------------------------------------------------------------

WEEKDAY_WORDS = [
    ("monday", "mon", "somvar", "somwar", "सोमवार", "సోమవారం"),
    ("tuesday", "tue", "tues", "mangalvar", "mangalwar", "मंगलवार", "మంగళవారం"),
    ("wednesday", "wed", "budhvar", "budhwar", "बुधवार", "బుధవారం"),
    ("thursday", "thu", "thurs", "guruvar", "guruwar", "brihaspativar", "veervar", "गुरुवार", "बृहस्पतिवार", "గురువారం"),
    ("friday", "fri", "shukravar", "shukrawar", "शुक्रवार", "శుక్రవారం"),
    ("saturday", "sat", "shanivar", "shaniwar", "शनिवार", "శనివారం"),
    ("sunday", "sun", "ravivar", "raviwar", "itvar", "itwar", "रविवार", "इतवार", "ఆదివారం"),
]
# Days counted from the recording day. "kal" is tomorrow here because it is only read in a line that
# promises something (a future verb); on its own it could as well be yesterday.
OFFSET_WORDS = [
    (2, ("day after tomorrow", "parson", "parso", "परसों", "ఎల్లుండి")),
    (1, ("tomorrow", "kal", "कल", "రేపు")),
    (0, ("today", "tonight", "this evening", "aaj", "आज", "ఈరోజు", "ఈ రోజు")),
]
TIME_EN = re.compile(r"\bat\s+(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?![a-z])", re.I)
CONCRETE = re.compile(r"\d|₹|\brs\b|\brupees?\b|\brupaye\b|रुपये|రూపాయ", re.I)

AGREE = re.compile(
    r"^\W*(?:ok(?:ay)?|yes|yeah|fine|agreed|done|sure|alright|all right|right|deal|that works|sounds good"
    r"|theek hai|thik hai|theek|haan|han|ji haan|ji|pakka|chalega|bilkul"
    r"|ठीक है|ठीक|हाँ|हां|जी|पक्का|चलेगा|बिल्कुल|बिलकुल"
    r"|sare|sarey|avunu|alage|alaage|సరే|అవును|అలాగే|ఓకే|ओके)(?![\w\u0900-\u097F\u0C00-\u0C7F])", re.I)


def _word(w: str) -> str:
    """A word as a pattern that doesn't match inside a longer word, in any of the three scripts."""
    return rf"(?<![\wऀ-ॿఀ-౿]){re.escape(w)}(?![\wऀ-ॿఀ-౿])"


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[\wऀ-෿]+", (text or "").lower()) if w not in STOP and len(w) > 1]


def _quote(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= MAX_QUOTE else text[:MAX_QUOTE].rsplit(" ", 1)[0] + "…"


def _is_question(text: str) -> bool:
    t = (text or "").strip()
    return t.endswith(("?", "？")) or bool(QUESTION_START.match(t))


def is_promise(original: str, english: str) -> bool:
    """Someone saying they will do something, in the words as spoken or in their English."""
    if _is_question(english) or _is_question(original):
        return False
    return bool(PROMISE_EN.search(english or "") or PROMISE_EN.search(original or "")
                or PROMISE_HI_LATIN.search(original or "") or PROMISE_HI.search(original or "")
                or PROMISE_TE.search(original or ""))


def day_said(texts: list[str], day0: dt.date) -> tuple[str, str]:
    """(the day as it was said, its date as YYYY-MM-DD) when the line names exactly one clear day; otherwise
    ("", ""). Two different days in one line, or none, is left alone: a promise without a date is fine, a
    promise on the wrong day is not."""
    found: dict[str, str] = {}   # date -> the word that named it
    blob = " \n ".join(t for t in texts if t).lower()
    covered = blob
    for offset, words in OFFSET_WORDS:   # longest phrases first, so "day after tomorrow" isn't read as "tomorrow"
        for w in words:
            if re.search(_word(w), covered):
                found.setdefault((day0 + dt.timedelta(days=offset)).isoformat(), w)
                covered = re.sub(_word(w), " ", covered)
    for idx, words in enumerate(WEEKDAY_WORDS):
        for w in words:
            if len(w) > 3 and re.search(_word(w), covered):   # "sat", "sun", "mon" alone are too often other words
                ahead = (idx - day0.weekday()) % 7 or 7       # "Saturday" said on a Saturday: next week
                found.setdefault((day0 + dt.timedelta(days=ahead)).isoformat(), w)
    if len(found) != 1:
        return "", ""
    date, word = next(iter(found.items()))
    return word, date


def time_said(english: str) -> str:
    """"at 5 pm" -> "17:00". Only a clock time with am or pm; anything looser is left out."""
    m = TIME_EN.search(english or "")
    if not m:
        return ""
    hour, minute, half = int(m.group(1)), int(m.group(2) or 0), m.group(3).lower().replace(".", "")
    if not 1 <= hour <= 12 or minute > 59:
        return ""
    hour = hour % 12 + (12 if half == "pm" else 0)
    return f"{hour:02d}:{minute:02d}"


def _translate_missing(rec_id: int, lines: list[dict]) -> None:
    """English for the lines that have none, from the model on this computer, saved and flagged like any
    other line it translates (a service redoes them later)."""
    left = [ln for ln in lines if ln["text"] and not ln.get("translation")]
    if not left or not localmt.available():
        return
    langs = {r["id"]: r["language"] for r in db.rows("SELECT id, language FROM segments WHERE recording_id = ?", rec_id)}
    try:
        done = localmt.translate_lines([{**ln, "language": langs.get(ln["id"])} for ln in left])
    except Exception:  # noqa: BLE001 - the summary is still worth having in the words as spoken
        log.exception("offline translation for the summary failed (recording %s)", rec_id)
        return
    for ln in left:
        out = (done.get(ln["id"]) or "").strip()
        if out and out != ln["text"]:
            db.execute("UPDATE segments SET translation = ?, translation_offline = 1 WHERE id = ?", out, ln["id"])
            ln["translation"] = out


def promises(lines: list[dict], day0: dt.date) -> list[dict]:
    """The lines where someone says they will do something, as tasks (same keys as the model's).
    Also the backstop for a model-written summary that came back without any (insights.generate)."""
    en = lambda ln: ln.get("translation") or ln["text"]  # noqa: E731
    tasks = []
    for ln in lines:
        if len(tasks) >= MAX_TASKS:
            break
        if not ln["text"] or ln["speaker_id"] is None:
            continue
        if len(_tokens(en(ln))) < 2 or not is_promise(ln["text"], en(ln)):
            continue
        due, due_date = day_said([ln["text"], ln.get("translation") or ""], day0)
        tasks.append({"owner": f"[S{ln['speaker_id']}]", "to": "", "task": _quote(en(ln)), "due": due,
                      "due_date": due_date, "due_time": time_said(en(ln)) if due_date else "", "repeat": "",
                      "repeat_until": "", "line_id": ln["id"]})
    return tasks


def build(rec_id: int, lines: list[dict]) -> dict:
    """The summary for one recording from its transcript lines (insights.transcript_lines)."""
    lines = [dict(ln) for ln in lines if ln["text"] and ln["speaker_id"] is not None]
    _translate_missing(rec_id, lines)
    rec = db.row("SELECT created_at FROM recordings WHERE id = ?", rec_id)
    day0 = calendar.local(rec["created_at"] if rec else db.now()).date()
    en = lambda ln: ln.get("translation") or ln["text"]  # noqa: E731
    tag = lambda ln: f"[S{ln['speaker_id']}]"            # noqa: E731

    # Who spoke, in the order they first speak, with their share of the talking time.
    secs: dict[int, float] = {}
    for ln in lines:
        secs[ln["speaker_id"]] = secs.get(ln["speaker_id"], 0.0) + max(0.0, ln["end"] - ln["start"])
    order = list(secs)
    total = sum(secs.values()) or 1.0

    tasks = promises(lines, day0)

    # Things agreed: something concrete, and another voice saying yes straight after.
    decisions = []
    for a, b in zip(lines, lines[1:]):
        if len(decisions) >= MAX_DECISIONS:
            break
        if a["speaker_id"] == b["speaker_id"] or b["start"] - a["end"] > AGREE_GAP_S or _is_question(en(a)):
            continue
        concrete = CONCRETE.search(a["text"]) or CONCRETE.search(en(a)) or day_said([a["text"], en(a)], day0)[1]
        said_yes = (AGREE.match(b["text"]) or AGREE.match(en(b))) and len(b["text"].split()) <= AGREE_MAX_WORDS
        if concrete and said_yes and len(_tokens(en(a))) >= 3:
            decisions.append(f"{tag(a)} said “{_quote(en(a))}” and {tag(b)} agreed.")

    # Each person's most telling lines: rare words count more, and so does anything concrete.
    bags = [set(_tokens(en(ln))) for ln in lines]
    n = len(lines)
    idf = {w: math.log((1 + n) / (1 + sum(w in b for b in bags))) + 1 for b in bags for w in b}
    people = []
    for sid in order:
        scored = []
        for ln, bag in zip(lines, bags):
            if ln["speaker_id"] != sid or len(bag) < 3:
                continue
            score = sum(idf[w] for w in bag) / math.sqrt(len(bag))
            if CONCRETE.search(ln["text"]) or CONCRETE.search(en(ln)):
                score *= 1.5
            scored.append((score, ln))
        top = sorted(sorted(scored, key=lambda x: -x[0])[:PEOPLE_POINTS], key=lambda x: x[1]["start"])
        if top:
            people.append({"speaker": f"[S{sid}]", "points": [f"“{_quote(en(ln))}”" for _, ln in top]})

    # The overview: only things that were counted.
    who = [f"[S{sid}]" for sid in order]
    names = who[0] if len(who) == 1 else ", ".join(who[:-1]) + " and " + who[-1]
    minutes, seconds = divmod(int(round(total)), 60)
    spoke = f"{minutes} min {seconds} s" if minutes else f"{seconds} s"
    overview = f"{names} spoke for {spoke} in all."
    if len(order) > 1:
        top_sid = max(secs, key=secs.get)
        overview += f" [S{top_sid}] spoke most ({round(100 * secs[top_sid] / total)}% of the talking)."
    found = []
    if tasks:
        found.append(f"{len(tasks)} promise{'s' if len(tasks) != 1 else ''}")
    if decisions:
        found.append(f"{len(decisions)} thing{'s' if len(decisions) != 1 else ''} agreed")
    overview += f" Found: {' and '.join(found)}." if found else " No promises or agreements were picked out."

    return {"overview": overview, "people": people, "decisions": decisions, "tasks": tasks, "source": "local"}
