"""Memory across conversations: search every line, follow a person through all their conversations,
keep one list of promises, and answer questions about everything recorded.

People are linked by `speakers.person_id`: a registered voice is matched automatically, and naming a voice
("This is Ramesh") links it to the person with that name (created without a voice if needed).
"""
from __future__ import annotations

import re
import time

from . import calendar, config, db, insights, llm

HL_START, HL_END = "\x01", "\x02"  # highlight markers in search snippets; the UI turns them into <mark>


def fts_query(text: str, any_word: bool = False) -> str:
    """User words -> a safe FTS5 query: each word quoted and prefix-matched ("tablet" finds "tablets")."""
    words = sorted(insights._tokens(text), key=len, reverse=True)[:12]
    terms = [f'"{w.replace(chr(34), "")}"*' for w in words if w.replace('"', "")]
    return (" OR " if any_word else " AND ").join(terms)


LINE_COLS = ("s.id, s.recording_id, s.start, s.end, s.text, s.translation, s.speaker_id, sp.label, sp.color,"
             " sp.person_id, r.title, r.created_at")
LINE_JOIN = ("FROM segments s JOIN recordings r ON r.id = s.recording_id"
             " LEFT JOIN speakers sp ON sp.id = s.speaker_id")


def search_lines(q: str, person_id: int | None = None, limit: int = 60, any_word: bool = False) -> list[dict]:
    match = fts_query(q, any_word)
    if not match:
        return []
    where, args = "", [match]
    if person_id:
        where, args = " AND sp.person_id = ?", [match, person_id]
    return db.rows(
        f"SELECT {LINE_COLS}, highlight(segments_fts, 0, '{HL_START}', '{HL_END}') AS text_hl,"
        f" highlight(segments_fts, 1, '{HL_START}', '{HL_END}') AS translation_hl, bm25(segments_fts) AS rank"
        f" FROM segments_fts JOIN segments s ON s.id = segments_fts.rowid"
        f" JOIN recordings r ON r.id = s.recording_id LEFT JOIN speakers sp ON sp.id = s.speaker_id"
        f" WHERE segments_fts MATCH ? AND r.status = 'ready'{where} ORDER BY rank LIMIT {int(limit)}", *args)


def search(q: str, person_id: int | None = None) -> dict:
    q = (q or "").strip()
    lines = search_lines(q, person_id)
    if not lines:  # nothing has every word: show lines with any of them
        lines = search_lines(q, person_id, any_word=True)
    like = f"%{q}%"
    convs = db.rows("SELECT id, title, created_at, duration FROM recordings WHERE status = 'ready' AND title LIKE ?"
                    " ORDER BY created_at DESC LIMIT 8", like) if q and not person_id else []
    people = [db.public_person(p) for p in db.rows("SELECT * FROM people WHERE name LIKE ? ORDER BY name LIMIT 8", like)] \
        if q and not person_id else []
    # Group lines by conversation, best match first.
    groups: dict[int, dict] = {}
    for ln in lines:
        g = groups.setdefault(ln["recording_id"], {"recording_id": ln["recording_id"], "title": ln["title"],
                                                   "created_at": ln["created_at"], "lines": []})
        g["lines"].append({k: ln[k] for k in ("id", "start", "end", "text_hl", "translation_hl", "speaker_id",
                                              "label", "color", "person_id")})
    for g in groups.values():
        g["lines"].sort(key=lambda x: x["start"])
    return {"query": q, "count": len(lines), "groups": list(groups.values()), "conversations": convs, "people": people}


# ---- people ---------------------------------------------------------------

def person_stats() -> dict[int, dict]:
    """Conversations, talk time and open promises for every person, in two queries."""
    out: dict[int, dict] = {}
    for r in db.rows("SELECT sp.person_id AS pid, COUNT(DISTINCT sp.recording_id) AS convs,"
                     " COALESCE(SUM(s.end - s.start), 0) AS secs"
                     " FROM speakers sp JOIN recordings r ON r.id = sp.recording_id AND r.status = 'ready'"
                     " LEFT JOIN segments s ON s.speaker_id = sp.id"
                     " WHERE sp.person_id IS NOT NULL GROUP BY sp.person_id"):
        out[r["pid"]] = {"conversations": r["convs"], "talk_seconds": round(r["secs"], 1), "open_tasks": 0}
    for r in db.rows("SELECT sp.person_id AS pid, COUNT(*) AS n FROM tasks t JOIN speakers sp ON sp.id = t.owner_speaker_id"
                     " WHERE t.done = 0 AND sp.person_id IS NOT NULL GROUP BY sp.person_id"):
        out.setdefault(r["pid"], {"conversations": 0, "talk_seconds": 0, "open_tasks": 0})["open_tasks"] = r["n"]
    return out


def list_people() -> list[dict]:
    stats = person_stats()
    out = []
    for p in db.rows("SELECT * FROM people ORDER BY is_demo, name"):
        out.append({**db.public_person(p), **stats.get(p["id"], {"conversations": 0, "talk_seconds": 0, "open_tasks": 0})})
    return out


def person(pid: int) -> dict | None:
    p = db.row("SELECT * FROM people WHERE id = ?", pid)
    if not p:
        return None
    convs = db.rows(
        "SELECT r.id, r.title, r.created_at, r.duration, sp.id AS speaker_id, sp.color, sp.status,"
        " COALESCE((SELECT SUM(s.end - s.start) FROM segments s WHERE s.speaker_id = sp.id), 0) AS seconds,"
        " (SELECT COUNT(*) FROM segments s WHERE s.speaker_id = sp.id) AS lines"
        " FROM speakers sp JOIN recordings r ON r.id = sp.recording_id"
        " WHERE sp.person_id = ? AND r.status = 'ready' ORDER BY r.created_at DESC", pid)
    recent = db.rows(f"SELECT {LINE_COLS} {LINE_JOIN} WHERE sp.person_id = ? AND r.status = 'ready' AND s.text != ''"
                     " ORDER BY r.created_at DESC, s.start LIMIT 40", pid)
    langs = [r["language"] for r in db.rows(
        "SELECT s.language, COUNT(*) AS n FROM segments s JOIN speakers sp ON sp.id = s.speaker_id"
        " WHERE sp.person_id = ? AND s.language IS NOT NULL GROUP BY s.language ORDER BY n DESC", pid)]
    return {**db.public_person(p), **person_stats().get(pid, {"conversations": 0, "talk_seconds": 0, "open_tasks": 0}),
            "conversation_list": convs, "lines": recent, "languages": langs,
            "tasks": tasks(person_id=pid)}


# ---- the main user ("you") ----------------------------------------------------

def owner_id() -> int | None:
    r = db.row("SELECT id FROM people WHERE is_owner = 1 ORDER BY id LIMIT 1")
    return r["id"] if r else None


def set_owner(pid: int | None) -> None:
    """At most one main user: choosing one clears the others; None clears it."""
    with db.conn() as c:
        c.execute("UPDATE people SET is_owner = CASE WHEN id = ? THEN 1 ELSE 0 END", (pid or 0,))


def me() -> dict:
    """Who "you" are, and, when nobody is chosen yet, a suggestion: the person in the most conversations
    (at least two, and more than anyone else). The app asks; it never assumes."""
    pid = owner_id()
    out = {"me": None, "suggestion": None}
    if pid:
        p = db.row("SELECT * FROM people WHERE id = ?", pid)
        out["me"] = {**db.public_person(p), **person_stats().get(pid, {"conversations": 0, "talk_seconds": 0, "open_tasks": 0})}
        out["me"]["dated_promises"] = len(tasks(done=False, mine=True, dated=True))
        return out
    stats = person_stats()
    real = {p["id"]: p for p in db.rows("SELECT * FROM people WHERE is_demo = 0")}
    ranked = sorted(((s["conversations"], pid) for pid, s in stats.items() if pid in real), reverse=True)
    if ranked and ranked[0][0] >= 2 and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]):
        p = real[ranked[0][1]]
        out["suggestion"] = {"id": p["id"], "name": p["name"], "conversations": ranked[0][0]}
    return out


# ---- tasks (promises) -------------------------------------------------------

def tasks(done: bool | None = None, person_id: int | None = None, rec_id: int | None = None,
          mine: bool = False, dated: bool = False) -> list[dict]:
    """Promises. `mine`: only those made by or to the main user. `dated`: only those with a clear day."""
    where, args = ["r.status = 'ready'"], []
    if done is not None:
        where.append("t.done = ?"); args.append(1 if done else 0)
    if person_id:
        where.append("sp.person_id = ?"); args.append(person_id)
    if rec_id:
        where.append("t.recording_id = ?"); args.append(rec_id)
    if dated:
        where.append("t.due_date != ''")
    out = db.rows(
        "SELECT t.id, t.recording_id, t.owner_speaker_id, t.owner, t.text, t.due, t.done, t.done_at, t.created_at,"
        " t.to_speaker_id, t.due_date, t.due_time, t.repeats, t.repeat_until, t.line_id,"
        " sp.label AS owner_label, sp.color AS owner_color, sp.person_id AS owner_person_id,"
        " sp2.label AS to_label, sp2.color AS to_color, sp2.person_id AS to_person_id,"
        " r.title, r.created_at AS recorded_at"
        " FROM tasks t JOIN recordings r ON r.id = t.recording_id LEFT JOIN speakers sp ON sp.id = t.owner_speaker_id"
        " LEFT JOIN speakers sp2 ON sp2.id = t.to_speaker_id"
        f" WHERE {' AND '.join(where)} ORDER BY t.done, r.created_at DESC, t.id", *args)
    # The main user's voices: promises they made, or that were made to them. In older promises (no "to"),
    # their [S<id>] tag inside the task text counts as "to you".
    me_id = owner_id()
    my_sids = {r["id"] for r in db.rows("SELECT id FROM speakers WHERE person_id = ?", me_id)} if me_id else set()
    for t in out:
        t["by_me"] = t["owner_speaker_id"] in my_sids
        t["to_me"] = (t["to_speaker_id"] in my_sids if t["to_speaker_id"]
                      else any(int(m) in my_sids for m in TAG.findall(t["text"])))
        t["mine"] = t["by_me"] or t["to_me"]
    if mine:
        out = [t for t in out if t["mine"]]
    # Task text can mention people by tag ("WhatsApp the report to [S2]"): show their current names.
    ids = {int(m) for t in out for m in TAG.findall(t["text"] + t["due"])}
    labels = {r["id"]: r["label"].rstrip("?") for r in
              db.rows(f"SELECT id, label FROM speakers WHERE id IN ({','.join('?' * len(ids))})", *ids)} if ids else {}
    for t in out:
        raw = t["text"]
        for k in ("text", "due"):
            t[k] = TAG.sub(lambda m: labels.get(int(m.group(1)), "someone"), t[k])
        # For calendar titles: "Dr Rao: call you" rather than "Dr Rao: call Rahul".
        t["text_you"] = TAG.sub(lambda m: "you" if int(m.group(1)) in my_sids else labels.get(int(m.group(1)), "someone"),
                                raw) if my_sids else t["text"]
        t["calendar"] = calendar.links(t)
    return out


TAG = re.compile(r"\[S(\d+)\]")


def set_task(task_id: int, done: bool) -> bool:
    if not db.row("SELECT id FROM tasks WHERE id = ?", task_id):
        return False
    db.execute("UPDATE tasks SET done = ?, done_at = ? WHERE id = ?", 1 if done else 0, db.now() if done else None, task_id)
    return True


# ---- asking across every conversation ---------------------------------------

ASK_ALL_SYSTEM = """You answer a question using ONLY lines from several recorded conversations (Indian, often mixing Hindi, Telugu, English and other languages).
Each line is given as: #id [conversation title, date] Name mm:ss: words (English: translation).
Answer in the same language and script the question is asked in, in one to three short spoken-style sentences, naming who said it and in which conversation (or when).
If the lines do not contain the answer, say so plainly and set "found" to false.
Work in this order: first pick the lines (#id) that answer the question, then copy their words into "quote", then write the answer from those words.
Reply with JSON only, with the keys in this order, like these three examples (from other conversations):
{"line_ids": [41], "quote": "Monday ko chaabi main le aaunga", "answer": "Ramesh said he will bring the keys on Monday, in the society meeting of 3 Dec.", "found": true}
{"line_ids": [44, 45], "quote": "किराया आठ हज़ार रहेगा", "answer": "शर्मा जी ने 5 दिसंबर की बातचीत में कहा कि किराया आठ हज़ार रहेगा।", "found": true}
{"line_ids": [], "quote": "", "answer": "None of these conversations says that.", "found": false}
The second example was asked in Hindi, so it is answered in Hindi: always answer in the language and script of the question."""


def _date(ts: float) -> str:
    return time.strftime("%d %b %Y", time.localtime(ts))


def _named_people(question: str) -> list[int]:
    """The people a question names. By spelling, or by sound for names of four letters or more written another way:
    a person saved as "Ria" (as the recogniser wrote it) is the one meant by "What did Riya say?" (13 Dec)."""
    from . import nlu   # here, not at the top: nlu is a large module and memory is imported early
    q = insights._tokens(question)
    sounds = {nlu.phon(w) for w in q if len(w) >= 4}
    out = []
    for p in db.rows("SELECT id, name FROM people"):
        words = insights._tokens(p["name"])
        if words & q or any(len(w) >= 3 and nlu.phon(w) in sounds for w in words):
            out.append(p["id"])
    return out


TITLE_NOISE = {"conversation", "conversations", "demo", "test", "recording", "upload", "meeting", "talk", "talking",
               "about", "with", "the", "and", "for", "dec", "jan", "nov", "new", "check", "quality", "video"}


def _with_titled(cands: list[dict], question: str, pid_filter: int | None, per_recording: int = 40,
                 most: int = 2) -> list[dict]:
    """The candidate lines, plus the lines of up to `most` conversations whose title shares a telling word with
    the question (newest first). With a model these lines are what it reads; without one they are only added when
    nothing else matched, so a keyword answer is not buried."""
    q = {w for w in insights._tokens(question) if len(w) >= 4 and w not in TITLE_NOISE}
    if not q or pid_filter:
        return cands
    if cands and not config.llm_enabled():
        return cands
    have = {c["id"] for c in cands}
    out, added = list(cands), 0
    for r in db.rows("SELECT id, title FROM recordings WHERE status = 'ready' ORDER BY created_at DESC LIMIT 200"):
        words = {w for w in insights._tokens(r["title"]) if len(w) >= 4 and w not in TITLE_NOISE}
        if not any(a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a))) for a in q for b in words):
            continue
        rows = db.rows(f"SELECT {LINE_COLS} {LINE_JOIN} WHERE s.recording_id = ? AND s.text != '' ORDER BY s.start"
                       " LIMIT ?", r["id"], per_recording)
        out += [x for x in rows if x["id"] not in have]
        have |= {x["id"] for x in rows}
        added += 1
        if added >= most:
            break
    return out


def ask(question: str, person_id: int | None = None) -> dict:
    question = (question or "").strip()
    named = [person_id] if person_id else _named_people(question)
    # Leave out the names themselves when searching: "what did Dr Rao say about rice" -> rice.
    words = question
    for pid in named:
        p = db.row("SELECT name FROM people WHERE id = ?", pid)
        for w in (p["name"] if p else "").split():
            words = words.replace(w, " ")
    pid_filter = named[0] if len(named) == 1 else None
    # asked in Telugu or Hindi letters: its English goes along, so it can match English and mixed lines
    words = f"{words} {insights.in_english(question)}".strip()
    cands = search_lines(words, pid_filter, limit=40, any_word=True)
    if not cands and pid_filter:  # nothing matched the words: what this person said lately
        cands = db.rows(f"SELECT {LINE_COLS} {LINE_JOIN} WHERE sp.person_id = ? AND r.status = 'ready' AND s.text != ''"
                        " ORDER BY r.created_at DESC, s.start LIMIT 40", pid_filter)
    # A question that names a conversation by its title ("who came along with the patient in the clinic?", the
    # conversation is called "Clinic visit") is about that conversation, though nobody in it says "clinic": its
    # lines go in too, whole, so the model can work the answer out from who says what (13 Dec).
    cands = _with_titled(cands, f"{question} {insights.in_english(question)}", pid_filter)
    if not cands:
        return {"answer": "I couldn't find that in your conversations.", "found": False, "lines": [], "source": "search"}

    by_id = {c["id"]: c for c in cands}
    fallback = False   # True when a key is set and the model couldn't answer
    if config.llm_enabled():
        ctx = "\n".join(
            f"#{c['id']} [{c['title']}, {_date(c['created_at'])}] {(c['label'] or 'Someone').rstrip('?')}"
            f" {insights._fmt(c['start'])}: {c['text']}" + (f" (English: {c['translation']})" if c.get("translation") else "")
            for c in sorted(cands, key=lambda c: (c["created_at"], c["start"])))
        try:
            res = insights.ask_model(ASK_ALL_SYSTEM, f"Lines:\n{ctx}\n\nQuestion: {question}\nAnswer in: "
                                     f"{insights.answer_language(question)}", 900)
            if not res.get("found"):
                return {"answer": "I couldn't find that in your conversations.", "found": False, "lines": [],
                        "source": llm.provider()}
            ids = [int(str(i).lstrip("#")) for i in res.get("line_ids", []) if str(i).lstrip("#").isdigit()]
            ids = [i for i in ids if i in by_id][:4]
            return {"answer": res["answer"], "found": bool(res.get("found", ids)),
                    "lines": [_cite(by_id[i]) for i in ids], "source": llm.provider()}
        except Exception as e:  # noqa: BLE001 - no internet, no credit, a broken reply: fall through to the lines
            insights.log.warning("answer by %s failed (%s): best-matching lines instead", llm.provider(), e)
            fallback = True

    # No key: the best-matching lines, said plainly.
    top = cands[:2] if "rank" in cands[0] else cands[:1]
    parts = [f"{(c['label'] or 'Someone').rstrip('?')} said “{c.get('translation') or c['text']}” "
             f"({c['title']}, {_date(c['created_at'])})." for c in top]
    return {"answer": " ".join(parts), "found": True, "lines": [_cite(c) for c in top], "source": "keywords",
            "fallback": fallback}


def _cite(c: dict) -> dict:
    return {k: c.get(k) for k in ("id", "recording_id", "title", "created_at", "start", "end", "text", "translation",
                                  "speaker_id", "label", "color", "person_id")}
