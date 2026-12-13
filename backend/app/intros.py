"""Names people give themselves in the conversation.

Someone who meets many people in a day (a mentor going round project teams, a seminar, interviews) asks each
one's name once, out loud. "My name is Ravi", or "What's your name?" answered with "Ravi", already says whose
voice it is, so that voice is named without a naming step, and the name is on the transcript, in the summary
and in the answers ("Who said the demo was ready?" "Ravi did.").

A wrong name on a line is worse than an empty one, so a name is taken only when:

- the speaker says it of themselves in their own line ("my name is …", "myself …", "मेरा नाम … है", "నా పేరు …"),
  or their line answers a question about their name asked by a different voice just before;
- the name is really in that line (nlu.supported, the check a name said to the app goes through);
- the same voice does not give two different names, and two voices do not give the same one;
- the voice did not itself ask "what's your name?" just before (then two people were joined into one voice);
- the voice is still unnamed (status "unknown"), or a weak match waiting to be confirmed ("Priya?": the person
  saying their own name settles it, whichever name it is). A voice recognised from a saved voiceprint and a
  name a person gave are never changed.

"This is Ravi, he built the backend", "Ravi, tell me about your project" and "I'm fine" name nobody.

Rules first (English, Hindi and Telugu, in their own script or in Latin letters). When a language model is
configured it reads the transcript too, for the other languages and for words the recogniser wrote oddly; what
it returns goes through the same checks. Only the name is kept: the voice itself is saved, as always, only
after that person says "I agree".
"""
from __future__ import annotations

import json
import logging
import re
import time

from . import config, db, insights, llm, nlu

log = logging.getLogger("whosaid.intros")

OPEN = ("unknown", "maybe")   # voices a self-given name may be put on
ASK_GAP_S = 12.0        # an answer comes within this many seconds of the question
ANSWER_MAX_WORDS = 7    # "Ravi", "I'm Ravi sir", "జీ, నా పేరు సునీత": not a paragraph that happens to hold a name
MODEL_TIMEOUT = 20.0

# Words that end a name, or show that what follows "my name is" is not one ("my name is on the list").
STOP = set("""and aur mariyu or but so i im i'm i'll i've i'd we we're we'll you he she they it he's she's it's
that's main mai mein nenu memu from se nunchi of in on at the a an is am are was not no there here also too
already written missing wrong what kya kahan kaha nahi nahin ledu kaadu list lo undi kada likha likhi
hai he h hain hoon hu hun hoo tha thi working work studying student doing currently basically actually
name naam peru uska uski iska iski inka inki unka unki his her their them him
और या लेकिन मैं हम से में पर है हैं हूँ हूं नहीं क्या कहाँ कहां यहाँ लिस्ट लिखा नाम उसका उसकी इनका उनका
నేను మేము నుంచి లో కాదు లేదు మరియు ఏంటి ఎక్కడ లిస్ట్ పేరు ఉంది""".split())
# Small words before a name ("uh my name is um Arjun", "जी, सुनीता") and after it ("Ravi sir", "रवि है").
FILLER = set("""um uh er hmm like so okay ok well ji haan han yes yeah sir madam hi hello hey namaste oh
जी हाँ हां सर मैडम నమస్తే అండి andi sar""".split())
TAIL = set("hai he h hain hoon hu hun है हैं हूँ हूं speaking here bol raha rahi".split()) | set(nlu.HONORIFICS)

# "What is your name?" in the words as spoken or their English. Never "the name of your project".
_ASK = re.compile(
    r" (?:your|ur) (?:good |full |first |sweet )?name(?! of)\b"
    r"| (?:aapka|apka|aap ka|aapke|tumhara|tumhaara|tera|thumhara|apna) (?:shubh |pura |poora )?(?:naam|name) "
    r"| (?:आपका|आप का|तुम्हारा|तेरा|आपके|अपना) (?:शुभ |पूरा )?नाम "
    r"|^ (?:aur )?naam (?:kya|bataiye|batao|bolo|boliye)"
    r"|^ (?:और )?नाम (?:क्या|बताइए|बताओ|बोलिए)"
    r"| (?:mee|mi|nee|ni|meeru) (?:peru|name) "
    r"| (?:మీ|నీ) పేరు "
    r"|^ (?:mari )?peru (?:enti|emiti|cheppandi|cheppu)"
    r"|^ పేరు (?:ఏంటి|ఏమిటి|చెప్పండి|చెప్పు)"
    r"|^ (?:and )?(?:who are you|you are) $")
_NOT_ASK = re.compile(r" name of | ka naam | का नाम | (?:project|app|team|college|company|startup) (?:ka |ki |का |की )?(?:name|naam|नाम) "
                      r"| (?:project|app|team|college|company) peru ")

_HELLO = r"(?:hi|hello|hey|namaste|good morning|good afternoon|good evening)(?: everyone| all| sir| madam| guys| team)?"
# The speaker saying their own name; the name is what `n` holds. Tried on the whole line and on each clause of it.
_SELF = [
    re.compile(r" my (?:good |full )?name(?: is| s|'s)? (?P<n>.+)$"),
    re.compile(r"^ (?:\S+ ){0,3}?(?<!by )myself (?P<n>.+)$"),
    re.compile(r"^ (?:" + _HELLO + r" )?this is (?P<n>\S+(?: \S+)?) (?:speaking|here|this side) "),
    re.compile(r"^ (?:" + _HELLO + r" )?this side (?P<n>.+)$"),
    re.compile(r"^ (?:" + _HELLO + r" )?(?P<n>\S+(?: \S+)?) (?:this side|here)(?: sir| madam)? $"),
    re.compile(r"^ " + _HELLO + r" (?:i am|i'm|im|main|mai|nenu) (?P<n>.+)$"),   # only after a greeting
    re.compile(r" mera (?:shubh |pura |poora )?(?:naam|name) (?P<n>.+)$"),
    re.compile(r" मेरा (?:शुभ |पूरा )?नाम (?P<n>.+)$"),
    re.compile(r" (?:naa|na) (?:peru|name) (?P<n>.+)$"),
    re.compile(r" నా పేరు (?P<n>.+)$"),
]
# Only as the answer to a name question: on their own these start too many other sentences ("I'm fine").
_ANSWER = [
    re.compile(r"^ (?:\S+ ){0,2}?(?:i am|i'm|im|it's|its|it is) (?P<n>.+)$"),
    re.compile(r"^ (?:\S+ ){0,2}?(?:main|mai|mein) (?P<n>.+)$"),
    re.compile(r"^ (?:\S+ ){0,2}?मैं (?P<n>.+)$"),
    re.compile(r"^ (?:\S+ ){0,2}?nenu (?P<n>.+)$"),
    re.compile(r"^ (?:\S+ ){0,2}?నేను (?P<n>.+)$"),
]


def _texts(line: dict) -> list[str]:
    """What to read: the whole line and each clause of it (cut at . ? ! , ;), as written, as English written in
    Indian letters read back as English, and the same for its translation. Whole lines first."""
    whole, parts = [], []
    for text in (line.get("text"), line.get("translation")):
        if not (text or "").strip():
            continue
        for piece, into in [(text, whole)] + [(c, parts) for c in re.split(r"[.?!।,;]+", text) if c.strip()]:
            t = nlu.norm(piece)
            for r in (t, nlu._demisscript(t)):
                if r.strip() and r not in whole and r not in parts:
                    into.append(r)
    return whole + parts


def _is_ask(line: dict) -> bool:
    return any(_ASK.search(t) and not _NOT_ASK.search(t) for t in _texts(line))


def _mid_caps(raw: str) -> set[str]:
    """Latin words written with a capital that are not the first word of a sentence: the recogniser's own sign
    that it heard a name."""
    out, first = set(), True
    for w in (raw or "").split():
        core = w.strip(".,!?\"'()।")
        if core[:1].isupper() and not first:
            out.add(core.lower())
        first = w.endswith((".", "?", "!", "।"))
    return out


def _name(words: str, raw: str, known: list[str], trust: bool = False) -> str:
    """The name at the start of `words` (lower case), or ''. A Latin word counts as a name when it is a common
    first name, a known person, or written with a capital inside a sentence (`trust`: it is the whole reply to
    "what's your name?"). A word in an Indian script counts unless it is a sentence word. A second word is
    kept only when it is plainly part of the name."""
    ws = words.split()
    while ws and ws[0] in FILLER:
        ws.pop(0)
    caps = _mid_caps(raw)
    known_words = {w.lower() for k in known for w in k.split()}
    take: list[str] = []
    for i, w in enumerate(ws[:3]):
        title = w in nlu.TITLES and not take
        if not title:
            if w in STOP or w in FILLER or w in TAIL or w in nlu.NOT_NAME or w in nlu.COMMON_EN or any(ch.isdigit() for ch in w):
                break
            latin = nlu.is_latin(w)
            namely = bool(nlu.common_name(w)) or w in caps or w in known_words
            if not take or (len(take) == 1 and take[0] in nlu.TITLES):
                if latin and not (namely or trust):
                    break
            else:
                rest = [x for x in ws[i + 1:] if x not in TAIL and x not in FILLER]
                if not (namely if latin else (not rest or bool(nlu.common_name(w)))):
                    break
        take.append(w)
        if len([t for t in take if t not in nlu.TITLES]) == 2:
            break
    if not [t for t in take if t not in nlu.TITLES]:
        return ""
    # a common first name is written the common way ("इमरान" is Imran, not the letter table's Imaran)
    parts = [nlu.TITLES[t] if t in nlu.TITLES else (nlu.common_name(t) or nlu.clean_name(t)) for t in take]
    name = " ".join(p for p in parts if p)
    if len(name.replace("Dr ", "")) < 2:
        return ""
    return nlu.snap_known(name, known)


def _self_named(line: dict, answering: bool, known: list[str]) -> str:
    """The name this line's speaker gives for themselves, or ''."""
    raw = f"{line.get('text') or ''} {line.get('translation') or ''}"
    texts = _texts(line)
    for t in texts:
        for pat in _SELF:
            m = pat.search(t)
            if m:
                name = _name(m.group("n"), raw, known)
                if name:
                    return name
    if not answering:
        return ""
    for t in texts:
        if len(t.split()) > ANSWER_MAX_WORDS:
            continue
        for pat in _ANSWER:
            m = pat.search(t)
            if m:
                name = _name(m.group("n"), raw, known, trust=True)
                if name:
                    return name
    # the name alone as the reply: "Ravi.", "Suresh, sir.", "जी, सुनीता शर्मा।", "రవి గారు"
    for t in texts:
        ws = [w for w in t.split() if w not in FILLER and w not in TAIL]
        if not ws or len(ws) > 3 or len(t.split()) > 5:
            continue
        name = _name(" ".join(ws), raw, known, trust=True)
        if name and len(name.split()) == len(ws):   # the whole reply is the name, not its first word
            return name
    return ""


def find(lines: list[dict], known: list[str] | None = None) -> list[dict]:
    """Every self-given name in a transcript: [{speaker_id, name, line_id}]. `lines` are rows with id,
    speaker_id, start, end, text, translation, in order. Conflicts are not resolved here (see settle)."""
    known = known or []
    out: list[dict] = []
    prev = None
    for ln in lines:
        if not (ln.get("text") or "").strip():
            continue
        answering = bool(prev and prev["speaker_id"] != ln["speaker_id"] and _is_ask(prev)
                         and ln.get("start", 0) - prev.get("end", 0) <= ASK_GAP_S)
        # The same voice asking "what's your name?" and then giving one is two people the voice separation has
        # joined into one: a name put on that voice would sit on both of them, so none is.
        joined = bool(prev and prev["speaker_id"] == ln["speaker_id"] and _is_ask(prev))
        name = _self_named(ln, answering, known) if ln.get("speaker_id") is not None and not joined else ""
        if name and nlu.supported(name, f"{ln.get('text') or ''} {ln.get('translation') or ''}"):
            out.append({"speaker_id": ln["speaker_id"], "name": name, "line_id": ln["id"], "by": "rules"})
        prev = ln
    return out


MODEL_SYSTEM = """You read the transcript of an in-person Indian conversation (often mixing Hindi, Telugu, Tamil, English, etc.) and list the people who say THEIR OWN name.
List a speaker only when that speaker's own line gives their own name: "My name is Ravi", "Myself Ravi", "मेरा नाम रवि है", "నా పేరు రవి", "en peyar Ravi", or their answer to a question asking their name ("What's your name?" "Ravi").
Do NOT list: a name said about someone else ("This is Ravi", "He is Arjun"), a person spoken to by name ("Ravi, tell me about your project"), the name of a project, app, team, company or place, or a title alone ("the doctor").
"speaker" is the tag of the person whose name it is, e.g. [S12]. "name" is in Latin letters with capitals ("Ravi", "Sunita Sharma", "Dr Rao"), without ji, garu, sir or madam. "line_id" is the #id of that speaker's own line where the name is said.
Reply with JSON only. If nobody says their own name: {"people": []}.
An example, from a different conversation:
{"people": [{"speaker": "[S4]", "name": "Ravi", "line_id": 58}, {"speaker": "[S6]", "name": "Sunita", "line_id": 61}]}"""
MODEL_SCHEMA = {
    "type": "object",
    "properties": {"people": {"type": "array", "items": {
        "type": "object",
        "properties": {"speaker": {"type": "string"}, "name": {"type": "string"}, "line_id": {"type": "integer"}},
        "required": ["speaker", "name", "line_id"], "additionalProperties": False}}},
    "required": ["people"], "additionalProperties": False,
}


def by_model(rec_id: int, lines: list[dict], known: list[str]) -> list[dict]:
    """What the language model finds, each one checked: the cited line is that speaker's own, and the name is in it."""
    user = f"Speakers:\n{insights._speaker_key(rec_id)}\n\nTranscript:\n{insights._prompt_transcript(lines)}"
    reply = llm.chat_json(MODEL_SYSTEM, user, MODEL_SCHEMA, effort="low", sarvam_max_tokens=800, timeout=MODEL_TIMEOUT)
    by_id = {ln["id"]: ln for ln in lines}
    out = []
    for p in (reply or {}).get("people") or []:
        if not isinstance(p, dict):
            continue
        m = re.search(r"S(\d+)", str(p.get("speaker") or ""))
        lid = str(p.get("line_id") or "").lstrip("#")
        line = by_id.get(int(lid)) if lid.isdigit() else None
        name = nlu.clean_name(str(p.get("name") or ""))
        if not m or not line or not name or line["speaker_id"] != int(m.group(1)):
            continue
        before = [ln for ln in lines if ln["text"] and ln["start"] < line["start"]]
        if before and before[-1]["speaker_id"] == line["speaker_id"] and _is_ask(before[-1]):
            log.info("model's name %r: the same voice asked for the name just before; left out", name)
            continue   # two people joined into one voice (see find)
        if name.lower() in nlu.TITLES or not nlu.supported(name, f"{line.get('text') or ''} {line.get('translation') or ''}"):
            log.info("model's name %r not borne out by its line; left out", name)
            continue
        out.append({"speaker_id": line["speaker_id"], "name": nlu.snap_known(name, known), "line_id": line["id"], "by": "model"})
    return out


def _same(a: str, b: str) -> bool:
    return a.lower() == b.lower() or "".join(nlu._key_words(a)) == "".join(nlu._key_words(b))


def settle(found: list[dict]) -> list[dict]:
    """One name per voice and one voice per name, or neither: a voice that gives two different names, and a name
    two voices give, are left for a person to sort out. When the rules and the model agree, the model's
    spelling is kept (it writes a name said in an Indian script better than the letter table does)."""
    per: dict[int, list[dict]] = {}
    for f in found:
        per.setdefault(f["speaker_id"], []).append(f)
    one: list[dict] = []
    for sid, fs in per.items():
        if any(not _same(fs[0]["name"], f["name"]) for f in fs[1:]):
            log.info("voice %s gave more than one name (%s): not named", sid, sorted({f["name"] for f in fs}))
            continue
        best = next((f for f in fs if f["by"] == "model"), fs[0])
        by = "both" if len({f["by"] for f in fs}) > 1 else best["by"]
        first = min(fs, key=lambda f: f["line_id"])
        one.append({**best, "line_id": first["line_id"], "by": by})
    out = []
    for f in one:
        if any(g is not f and _same(g["name"], f["name"]) for g in one):
            log.info("two voices gave the name %s: neither named", f["name"])
            continue
        out.append(f)
    return out


def apply(rec_id: int, use_model: bool = True) -> dict:
    """Name the still-unnamed voices of a recording that gave their own name. Safe to run again (after missing
    lines are written): voices already named, recognised or waiting to be confirmed are not touched. Returns
    what goes into the recording's diag: {"intros": [...], "intros_by": ...}."""
    t0 = time.monotonic()
    lines = insights.transcript_lines(rec_id)
    speakers = {s["id"]: s for s in db.rows("SELECT id, label, status FROM speakers WHERE recording_id = ?", rec_id)}
    if not any(ln["text"] for ln in lines) or not any(s["status"] in OPEN for s in speakers.values()):
        return {}
    known = [p["name"] for p in db.rows("SELECT name FROM people")]
    found = find(lines, known)
    source = "rules"
    if use_model and config.llm_enabled():
        try:
            found += by_model(rec_id, lines, known)
            source = llm.provider() or "rules"
        except Exception as e:  # noqa: BLE001 - no internet, no credit, a reply that is not JSON: the rules stand
            log.warning("names from the conversation: the model could not be asked (%s); rules only", e)
    named = []
    for f in settle(found):
        sp = speakers.get(f["speaker_id"])
        taken = {s["label"].lower() for s in speakers.values() if s is not sp and s["status"] not in OPEN}
        if not sp or sp["status"] not in OPEN or f["name"].lower() in taken:
            continue
        person_id = db.person_for_name(f["name"])   # a name only: no voice is saved without "I agree"
        db.execute("UPDATE speakers SET label = ?, person_id = ?, suggested_person_id = NULL, status = 'named',"
                   " intro_line_id = ? WHERE id = ? AND status IN ('unknown', 'maybe')",
                   f["name"], person_id, f["line_id"], sp["id"])
        sp["status"], sp["label"] = "named", f["name"]
        named.append({"speaker_id": sp["id"], "name": f["name"], "line_id": f["line_id"], "by": f["by"]})
    if named:
        log.info("recording %s: %d voice(s) named from what they said", rec_id, len(named))
    return {"intros": named, "intros_by": source, "intros_seconds": round(time.monotonic() - t0, 2)}


def note(rec_id: int, result: dict) -> None:
    """Add a later run's names to the recording's diag (the first run's are written by the pipeline)."""
    if not result.get("intros"):
        return
    row = db.row("SELECT diag FROM recordings WHERE id = ?", rec_id)
    diag = json.loads(row["diag"]) if row and row["diag"] else {}
    diag["intros"] = (diag.get("intros") or []) + result["intros"]
    diag["intros_by"] = result.get("intros_by")
    db.execute("UPDATE recordings SET diag = ? WHERE id = ?", json.dumps(diag), rec_id)
