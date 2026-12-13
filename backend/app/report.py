"""A visit report for a conversation at a clinic or hospital: why they came, what the doctor said, medicines,
tests, advice, follow-up and when to call. Separate from the summary (insights.py) on purpose: it has its own
column (recordings.report), its own endpoint and its own card, and it is written only when someone asks for it,
so no other kind of conversation is touched.

A wrong dose on a page is worse than a missing one, so nothing the model writes is shown on trust:

1. every item names the transcript line it rests on and copies the words it read there ("quote");
2. the quote must be found in that line (or the line is found from the quote); if not, the item is dropped;
3. every number in the item must be among the numbers that can be read in that line (digits, or number words
   in English, Hindi or Telugu, in the words as spoken or their English); if one is not, the item is not shown
   and the person's own words are listed under "could not be confirmed" with their clip;
4. a medicine's name must be found in the line, in any script (nlu.supported), or it is treated the same way.

Speakers are [S12] tags, as in the summary, so renaming a voice never needs a new report.
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata

from . import calendar, config, db, insights, llm, nlu

log = logging.getLogger("whosaid.report")

REPORT_TIMEOUT = 60.0
SECTIONS = ("reason", "doctor_said", "tests", "advice", "follow_up", "warning_signs", "unclear")
ROLES = ("doctor", "nurse", "patient", "family", "other")
MAX_ITEMS = 12          # per section: a report, not a second transcript

SYSTEM = """You write a visit report from the transcript of a conversation at a clinic, hospital, pharmacy or lab in India (often mixing Hindi, Telugu, Tamil, English, etc.), for the patient and their family to keep.
It is a record of what was SAID, not medical advice. Use only what is in the transcript. Never add a diagnosis, a medicine, a dose, a number or a date that nobody said. If something was not said, leave it out or leave the field empty.
Always refer to people ONLY by their tag, e.g. [S12].
Every item must rest on ONE transcript line: "line_id" is that line's #id, and "quote" is the words of that line the item is read from, copied exactly as they are written in the transcript (same language, same script, no changes; a part of the line is enough).
Reply with JSON only:
{"clinical": true,
 "visit": "one sentence: who came to whom, and why",
 "people": [{"speaker": "[S12]", "role": "doctor | nurse | patient | family | other"}],
 "reason": [{"text": "what the patient or family reported: complaints, readings, how the medicine is being taken", "line_id": 0, "quote": ""}],
 "doctor_said": [{"text": "what the doctor or nurse found, explained or asked", "line_id": 0, "quote": ""}],
 "medicines": [{"name": "the medicine's name as said, or empty string if no name was said", "dose": "how much", "when": "when to take it", "how_long": "for how long, or empty string", "line_id": 0, "quote": ""}],
 "tests": [{"text": "a test or scan that was ordered or agreed, and when", "line_id": 0, "quote": ""}],
 "advice": [{"text": "food, rest, exercise and other instructions", "line_id": 0, "quote": ""}],
 "follow_up": [{"text": "when to come back or call again", "line_id": 0, "quote": ""}],
 "warning_signs": [{"text": "when to call or come at once", "line_id": 0, "quote": ""}],
 "unclear": [{"text": "something that matters and was left unclear, to ask the doctor about", "line_id": 0, "quote": ""}]}
Rules:
- "role" only when the words make it clear ("Doctor sahab" said to someone makes that person the doctor); otherwise "other".
- Write numbers as digits ("2 tablets", "210", "after 2 weeks") and keep them exactly as said. Keep timings in the speakers' words ("Saturday", "after 2 weeks"): do not work out dates.
- A medicine with no name said ("the tablet", "dawai", "goli") gets "name": "". Never guess which medicine it is.
- One fact goes in one section only. Short, plain English sentences. Give every key, with [] for a section nothing was said about.
- If this is not a visit to a doctor, clinic, hospital, pharmacy or lab, reply {"clinical": false, "visit": "", "people": [], "reason": [], "doctor_said": [], "medicines": [], "tests": [], "advice": [], "follow_up": [], "warning_signs": [], "unclear": []}.
A complete example, from a different conversation (lines #71 to #76, [S8] and [S9]):
{"clinical": true,
 "visit": "[S9] saw [S8] about a fever and a cough that started three days ago.",
 "people": [{"speaker": "[S8]", "role": "doctor"}, {"speaker": "[S9]", "role": "patient"}],
 "reason": [{"text": "[S9] has had a fever for 3 days; it was 101 last night.", "line_id": 71, "quote": "teen din se bukhar hai, kal raat ek sau ek tha"}],
 "doctor_said": [{"text": "[S8] said the chest is clear and it looks like a viral fever.", "line_id": 72, "quote": "chest clear hai, viral fever lag raha hai"}],
 "medicines": [{"name": "Paracetamol", "dose": "1 tablet of 650", "when": "3 times a day after food", "how_long": "3 days", "line_id": 73, "quote": "Paracetamol 650 din mein teen baar, khaane ke baad, teen din tak"}],
 "tests": [{"text": "A blood test if the fever is still there after 3 days.", "line_id": 74, "quote": "teen din baad bhi bukhar rahe to blood test karwa lenge"}],
 "advice": [{"text": "Drink plenty of water and rest.", "line_id": 75, "quote": "paani zyada peejiye aur aaram kijiye"}],
 "follow_up": [],
 "warning_signs": [{"text": "Come at once if there is trouble breathing.", "line_id": 76, "quote": "saans lene mein takleef ho to turant aaiye"}],
 "unclear": []}"""

_ITEM = {"type": "object",
         "properties": {"text": {"type": "string"}, "line_id": {"type": "integer"}, "quote": {"type": "string"}},
         "required": ["text", "line_id", "quote"], "additionalProperties": False}
_ITEMS = {"type": "array", "items": _ITEM}
SCHEMA = {
    "type": "object",
    "properties": {
        "clinical": {"type": "boolean"},
        "visit": {"type": "string"},
        "people": {"type": "array", "items": {
            "type": "object",
            "properties": {"speaker": {"type": "string"}, "role": {"type": "string", "enum": list(ROLES)}},
            "required": ["speaker", "role"], "additionalProperties": False}},
        "reason": _ITEMS, "doctor_said": _ITEMS,
        "medicines": {"type": "array", "items": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "dose": {"type": "string"}, "when": {"type": "string"},
                           "how_long": {"type": "string"}, "line_id": {"type": "integer"}, "quote": {"type": "string"}},
            "required": ["name", "dose", "when", "how_long", "line_id", "quote"], "additionalProperties": False}},
        "tests": _ITEMS, "advice": _ITEMS, "follow_up": _ITEMS, "warning_signs": _ITEMS, "unclear": _ITEMS,
    },
    "required": ["clinical", "visit", "people", "reason", "doctor_said", "medicines", "tests", "advice", "follow_up",
                 "warning_signs", "unclear"],
    "additionalProperties": False,
}


# ---- is this a clinic or hospital conversation? (only decides how loudly the button is offered) ---------------

_STRONG = set("""doctor doctors dr daktar daaktar hospital clinic nurse patient prescription pharmacy chemist
डॉक्टर डाक्टर डॉक्टर्स अस्पताल हॉस्पिटल क्लिनिक नर्स मरीज मरीज़ पर्चा
డాక్టర్ డాక్టరు ఆసుపత్రి హాస్పిటల్ క్లినిక్ నర్స్ రోగి""".split())
_OTHER = set("""tablet tablets pill pills capsule capsules medicine medicines medication dose dosage syrup injection
insulin antibiotic antibiotics mg bp fever cough pain infection symptom symptoms diabetes thyroid surgery operation
checkup scan xray ecg dizzy dizziness vomiting swelling allergy
goli goliyan goliyaan dawa dawai dawaai bukhar bukhaar dard khansi khaansi chakkar ulti sujan mandu mandulu
टैबलेट गोली गोलियां गोलियाँ दवा दवाई दवाइयां दवाइयाँ कैप्सूल सिरप इंजेक्शन इंसुलिन खुराक डोज बीपी शुगर बुखार खांसी
खाँसी दर्द चक्कर उल्टी सूजन इन्फेक्शन ऑपरेशन जांच जाँच एक्सरे
మందు మందులు మాత్ర మాత్రలు టాబ్లెట్ టాబ్లెట్లు గోలీ సిరప్ ఇంజెక్షన్ ఇన్సులిన్ డోస్ బీపీ షుగర్ జ్వరం దగ్గు నొప్పి
వాంతులు వాపు ఆపరేషన్ పరీక్ష""".split())
_PAIRS = ("blood test", "blood pressure", "sugar test", "x ray", "blood sugar", "शुगर टेस्ट", "ब्लड टेस्ट", "ब्लड प्रेशर")


def looks_clinical(lines: list[dict]) -> bool:
    """A doctor or hospital word and one more medical word, or three different medical words. Cheap, and only a
    hint: the report is written when a person asks for it, never because this said yes."""
    words: set[str] = set()
    text = " "
    for ln in lines:
        t = nlu.norm(f"{ln.get('text') or ''} {ln.get('translation') or ''}")
        words.update(t.split())
        text += t
    other = {w for w in words if w in _OTHER} | {p for p in _PAIRS if f" {p} " in text}
    strong = words & _STRONG
    return bool(strong and other) or len(other) >= 3


# ---- reading numbers out of a line -------------------------------------------------------------------------------

def _plain(word: str) -> str:
    """One spelling for a number word: no nukta, chandrabindu as anusvara, no zero-width joiners."""
    return (unicodedata.normalize("NFC", word).replace("\u093c", "").replace("\u0901", "\u0902")
            .replace("\u200c", "").replace("\u200d", ""))


_EN = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
       "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
       "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40,
       "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000}
_HI_1_99 = """एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस
इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ
इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी
इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पंचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे""".split()
assert len(_HI_1_99) == 99
_HI = {_plain(w): n for n, w in enumerate(_HI_1_99, 1)}
_HI.update({_plain(w): n for w, n in {
    "शून्य": 0, "छः": 6, "छे": 6, "पाँच": 5, "पन्द्रह": 15, "सौ": 100, "हज़ार": 1000, "डेढ़": 1.5, "ढाई": 2.5, "अढ़ाई": 2.5,
}.items()})
_HI_ROMAN = {"ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
             "chhah": 6, "cheh": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "dus": 10, "gyarah": 11, "barah": 12,
             "baarah": 12, "pandrah": 15, "bees": 20, "bis": 20, "pachees": 25, "pachis": 25, "tees": 30,
             "chalis": 40, "chalees": 40, "pachas": 50, "pachaas": 50, "sattar": 70, "assi": 80, "nabbe": 90,
             "sau": 100, "hazar": 1000, "hazaar": 1000, "dedh": 1.5, "dhai": 2.5, "adhai": 2.5}
_TE = {"ఒకటి": 1, "ఒక": 1, "ఒక్క": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "అయిదు": 5, "ఆరు": 6, "ఏడు": 7,
       "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "పదకొండు": 11, "పన్నెండు": 12, "పదమూడు": 13, "పద్నాలుగు": 14,
       "పదిహేను": 15, "పదహారు": 16, "పదిహేడు": 17, "పద్దెనిమిది": 18, "పంతొమ్మిది": 19, "ఇరవై": 20, "ముప్పై": 30,
       "ముప్ఫై": 30, "నలభై": 40, "యాభై": 50, "అరవై": 60, "డెబ్బై": 70, "ఎనభై": 80, "తొంభై": 90, "వంద": 100,
       "వందల": 100, "నూరు": 100, "వెయ్యి": 1000, "వేల": 1000,
       # hundreds as they are said joined up ("నూట నాలుగు" = 104, "రెండొందలు" = 200)
       "నూట": 100, "నూటా": 100, "రెండొందల": 200, "మూడొందల": 300, "నాలుగొందల": 400, "ఐదొందల": 500, "ఆరొందల": 600,
       "వేయి": 1000, "ఇద్దరు": 2, "ముగ్గురు": 3, "iddaru": 2, "mugguru": 3,
       "okati": 1, "oka": 1, "rendu": 2, "moodu": 3, "mudu": 3, "nalugu": 4, "naalugu": 4, "aidu": 5, "aaru": 6,
       "edu": 7, "yedu": 7, "enimidi": 8, "tommidi": 9, "padi": 10, "iravai": 20, "muppai": 30, "nalabhai": 40,
       "yabhai": 50, "aravai": 60, "debbai": 70, "enabhai": 80, "tombhai": 90, "vanda": 100, "vandala": 100,
       "vandalu": 100, "nooru": 100, "nuru": 100, "noota": 100, "nuta": 100, "veyyi": 1000}
_TE = {_plain(w): n for w, n in _TE.items()}
_HALF = {_plain(w): n for w, n in {"साढ़े": 0.5, "saadhe": 0.5, "sadhe": 0.5, "सवा": 0.25, "sawa": 0.25}.items()}
_WORD = re.compile(r"[\wऀ-෿]+")
_DIGITS = re.compile(r"\d+(?:\.\d+)?")


def _word_value(word: str, spoken: bool):
    """The number a word stands for, or None. `spoken`: a transcript line (Hindi and Telugu words count too, and
    a Telugu word may carry an ending: రెండుసార్లు); a report item is English only."""
    w = _plain(word)
    if w in _EN:
        return _EN[w]
    if not spoken:
        return None
    for table in (_HI, _HI_ROMAN, _TE):
        if w in table:
            return table[w]
    if "\u0c00" <= w[:1] <= "\u0c7f":
        starts = [te for te in _TE if len(te) >= 3 and w.startswith(te)]
        if starts:
            return _TE[max(starts, key=len)]
    return None


def _compose(vals: list[float]) -> list[float]:
    """Number words said one after another, as numbers: [2, 100, 10] is 210; [20, 1] is 21; [2, 20] stays 2 and 20."""
    out: list[float] = []
    total, cur = 0.0, None
    for v in vals:
        if v == 100:
            cur = (cur or 1) * 100
        elif v == 1000:
            total += (cur or 1) * 1000
            cur = None
        elif cur is None:
            cur = v
        elif cur >= 100 and cur % 100 == 0 and v < 100:
            cur += v
        elif cur % 10 == 0 and 20 <= cur % 100 <= 90 and v < 10:
            cur += v
        else:
            out.append(total + cur)
            total, cur = 0.0, v
    if cur is not None or total:
        out.append(total + (cur or 0))
    # "six fifty", "one twenty": how doses and readings are often said (not "three, ten": that is two numbers)
    if len(vals) == 2 and 1 <= vals[0] <= 9 and vals[0] == int(vals[0]) and 20 <= vals[1] <= 90 and vals[1] % 10 == 0:
        out.append(vals[0] * 100 + vals[1])
    return out


def numbers(text: str, spoken: bool) -> set[float]:
    """Every number in a text: digits (in any script) and number words. In a report item (`spoken` False) the
    word "one" is not counted, because it is as often a pronoun as a count; the digit 1 is."""
    text = unicodedata.normalize("NFKC", re.sub(r"\[S\d+\]", " ", text or "")).lower()
    text = "".join(str(unicodedata.digit(ch)) if ch.isdigit() and not ch.isascii() else ch for ch in text)
    out: set[float] = set()
    run: list[float] = []
    plus = 0.0

    def flush():
        nonlocal run
        out.update(_compose(run))
        run = []

    for token in _WORD.findall(text):
        digits = _DIGITS.findall(token)
        if digits:
            flush()
            out.update(float(d) for d in digits)
            plus = 0.0
            continue
        if spoken and _plain(token) in _HALF:
            flush()
            plus = _HALF[_plain(token)]
            continue
        v = _word_value(token, spoken)
        if v is None or (not spoken and token == "one"):
            flush()
            plus = 0.0
            continue
        run.append(v + plus)
        plus = 0.0
    flush()
    return out


_READABLE = re.compile(r"[a-z0-9\u0900-\u097f\u0c00-\u0c7f]", re.I)


def _can_read_numbers(line: dict) -> bool:
    """Number words can be read in English, Hindi and Telugu. A line in another script with no English beside it
    cannot be checked for them."""
    if line.get("translation"):
        return True
    letters = [ch for ch in line.get("text") or "" if ch.isalpha()]
    return not letters or sum(bool(_READABLE.match(ch)) for ch in letters) / len(letters) > 0.8


# ---- checking what the model wrote ---------------------------------------------------------------------------------

GENERIC_MEDICINE = set("""tablet tablets pill pills capsule capsules medicine medicines medication dawa dawai dawaai
goli syrup injection drops ointment cream tonic the a same new old""".split())


def _quote_in(quote: str, line: dict) -> bool:
    q = nlu.norm(quote).split()
    if not q:
        return False
    for text in (line.get("text"), line.get("translation")):
        t = nlu.norm(text or "")
        if f" {' '.join(q)} " in t:
            return True
        have = set(t.split())
        if len(q) >= 3 and sum(w in have for w in q) / len(q) >= 0.8:
            return True
    return False


def _line_for(item: dict, by_id: dict[int, dict]) -> dict | None:
    """The line an item rests on: the one it names if its quote is there, else the one the quote is found in."""
    lid = str(item.get("line_id") or "").strip().lstrip("#")
    line = by_id.get(int(lid)) if lid.isdigit() else None
    quote = str(item.get("quote") or "")
    if line and _quote_in(quote, line):
        return line
    exact = f" {nlu.norm(quote).strip()} "
    if len(exact.split()) >= 2:
        for other in by_id.values():
            if exact in nlu.norm(other.get("text") or "") or exact in nlu.norm(other.get("translation") or ""):
                return other
    return None


def check(raw: dict, lines: list[dict]) -> dict:
    """The report with only what the transcript bears out (see the top of this file). `lines` are
    insights.transcript_lines rows. Returns the stored shape; `dropped` counts items with no usable line."""
    by_id = {ln["id"]: ln for ln in lines if ln.get("text")}
    speaker_ids = {ln["speaker_id"] for ln in lines}
    tagged = lambda v: insights.fix_tags(str(v or "").strip(), speaker_ids)   # noqa: E731 - "S12" -> "[S12]"
    out: dict = {"visit": tagged(raw.get("visit")), "people": [], "medicines": [], "not_confirmed": [], "dropped": 0}
    for p in raw.get("people") or []:
        m = re.fullmatch(r"\[S(\d+)\]", str((p or {}).get("speaker") or "").strip())
        if m and int(m.group(1)) in speaker_ids and not any(x["speaker"] == m.group(0) for x in out["people"]):
            out["people"].append({"speaker": m.group(0), "role": p.get("role") if p.get("role") in ROLES else "other"})

    def settle(item: dict, fields: list[str], name: str = "") -> dict | None:
        """The item with its line, or None when it is dropped or set aside as not confirmed."""
        line = _line_for(item, by_id)
        if line is None:
            out["dropped"] += 1
            log.info("report item dropped, no line bears it out: %r", {k: item.get(k) for k in (*fields, "quote")})
            return None
        said = f"{line['text']} {line.get('translation') or ''}"
        why = ""
        kept = {f: tagged(item.get(f)) for f in fields}   # the quote is left exactly as the model copied it
        wanted = numbers(" ".join(kept.values()), spoken=False)
        unread = False
        if wanted - numbers(said, spoken=True):
            if _can_read_numbers(line):
                why = "number"
            else:
                unread = True
        if not why and name and not nlu.supported(name, said):
            why = "name"
        if why:
            entry = {"quote": str(item.get("quote") or "").strip(), "line_id": line["id"], "why": why}
            if entry not in out["not_confirmed"]:
                out["not_confirmed"].append(entry)
            log.info("report item not confirmed (%s): %r", why, kept)
            return None
        kept.update(line_id=line["id"], quote=str(item.get("quote") or "").strip())
        if unread:
            kept["numbers_unchecked"] = True
        return kept

    for sec in SECTIONS:
        out[sec] = []
        for item in (raw.get(sec) or [])[:MAX_ITEMS]:
            if isinstance(item, dict) and insights.has_words(item.get("text")):
                kept = settle(item, ["text"])
                if kept:
                    out[sec].append(kept)
    for item in (raw.get("medicines") or [])[:MAX_ITEMS]:
        if not isinstance(item, dict) or not any(insights.has_words(item.get(f)) for f in ("name", "dose", "when")):
            continue
        name = " ".join(w for w in str(item.get("name") or "").split() if w.lower().strip(".,") not in GENERIC_MEDICINE)
        kept = settle({**item, "name": name}, ["name", "dose", "when", "how_long"], name)
        if kept:
            out["medicines"].append(kept)
    return out


def has_content(rep: dict) -> bool:
    return bool(rep.get("medicines") or any(rep.get(sec) for sec in SECTIONS))


# ---- writing it ------------------------------------------------------------------------------------------------------

def _by_model(system: str, user: str) -> dict:
    """The model's reply, asked once more when the first has no visit line or nothing in any section."""
    last: dict = {}
    for _ in range(2):
        r = llm.chat_json(system, user, SCHEMA, effort="medium", sarvam_max_tokens=4000, timeout=REPORT_TIMEOUT)
        if not isinstance(r, dict):
            continue
        last = r
        if r.get("clinical") is False:
            return r
        if insights.has_words(r.get("visit")) and (r.get("medicines") or any(r.get(sec) for sec in SECTIONS)):
            return r
    if not last:
        raise ValueError("the reply had no report in it")
    return last


def generate(rec_id: int, ai: bool = False) -> dict:
    """Write and store the visit report. The clinic demo carries one (like its summary), used unless `ai` asks
    for a model to write it. Everything else needs a language model: there is no rule-built report, because a
    dose picked out by rules is not something to put in front of a family."""
    from . import demo
    lines = insights.transcript_lines(rec_id)
    if not any(ln["text"] for ln in lines):
        return {"error": "There are no words to write a report from yet."}
    bundled = demo.report(rec_id) if not (ai and config.llm_enabled()) else None
    if bundled is not None:
        rep = check(bundled, lines)
        rep["source"] = "demo"
    elif not config.llm_enabled():
        return {"error": "A visit report is written by a language model. Add a Claude or Sarvam key to make one."}
    else:
        rec = db.row("SELECT created_at FROM recordings WHERE id = ?", rec_id)
        user = (f"Recorded on {calendar.context_line(rec['created_at'] if rec else db.now())}.\n"
                f"Speakers:\n{insights._speaker_key(rec_id)}\n\nTranscript:\n{insights._prompt_transcript(lines)}")
        raw = _by_model(SYSTEM, user)   # raises when the service can't be reached: main turns that into a message
        if raw.get("clinical") is False:
            return {"error": "This doesn't read like a visit to a doctor, clinic or hospital, so no report was written."}
        rep = check(raw, lines)
        rep["source"] = llm.provider()
    if not has_content(rep):
        return {"error": "Nothing in the report could be matched to the words of the conversation, so none is shown."}
    rep["made_at"] = db.now()
    db.execute("UPDATE recordings SET report = ? WHERE id = ?", json.dumps(rep, ensure_ascii=False), rec_id)
    return rep


def retag(rec_id: int, old_sid: int, new_sid: int) -> None:
    """Two voices were merged: the report's tags for the one that is gone now name the one it joined."""
    row = db.row("SELECT report FROM recordings WHERE id = ?", rec_id)
    if not row or not row["report"] or f"[S{old_sid}]" not in row["report"]:
        return
    rep = json.loads(row["report"].replace(f"[S{old_sid}]", f"[S{new_sid}]"))
    seen, people = set(), []
    for p in rep.get("people") or []:
        if p["speaker"] not in seen:
            seen.add(p["speaker"])
            people.append(p)
    rep["people"] = people
    db.execute("UPDATE recordings SET report = ? WHERE id = ?", json.dumps(rep, ensure_ascii=False), rec_id)
