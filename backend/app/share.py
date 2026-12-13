"""Share and speak back: spoken replies (Sarvam Bulbul), meeting minutes as Markdown, and a short spoken
recap of a conversation to send as a voice note.

Speech is cached on disk by a hash of (model, voice, language, pace, text), so the same prompt or the same
recap is only paid for once.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import config, db, insights, llm, memory, sarvam

TTS_DIR = config.DATA_DIR / "tts"
TTS_LANGS = {"bn-IN", "en-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"}
# Unicode block of each Indian script -> the voice language for text written in it.
SCRIPTS = [(0x0900, 0x097F, "hi-IN"), (0x0980, 0x09FF, "bn-IN"), (0x0A00, 0x0A7F, "pa-IN"), (0x0A80, 0x0AFF, "gu-IN"),
           (0x0B00, 0x0B7F, "od-IN"), (0x0B80, 0x0BFF, "ta-IN"), (0x0C00, 0x0C7F, "te-IN"), (0x0C80, 0x0CFF, "kn-IN"),
           (0x0D00, 0x0D7F, "ml-IN")]


def voice_language(text: str, ui_lang: str = "en-IN") -> str:
    """The language to speak `text` in: its script decides (Devanagari -> Hindi, or Marathi if that's the
    user's language); Latin text (English or romanised Hindi) uses the user's language."""
    counts: dict[str, int] = {}
    for ch in text:
        o = ord(ch)
        for lo, hi, code in SCRIPTS:
            if lo <= o <= hi:
                counts[code] = counts.get(code, 0) + 1
                break
    if counts:
        code = max(counts, key=counts.get)
        return "mr-IN" if code == "hi-IN" and ui_lang == "mr-IN" else code
    return ui_lang if ui_lang in TTS_LANGS else "en-IN"


def voice_for(lang: str) -> tuple[str, str]:
    """(model, speaker) for a language: the one voice set in SARVAM_TTS_SPEAKER, or that language's
    conversational persona, or the older model's voice for a language that has none."""
    if config.SARVAM_TTS_SPEAKER:
        return config.SARVAM_TTS_MODEL, config.SARVAM_TTS_SPEAKER
    if lang in config.TTS_VOICES:
        return config.SARVAM_TTS_MODEL, config.TTS_VOICES[lang]
    return config.TTS_FALLBACK_MODEL, config.TTS_FALLBACK_SPEAKER


def speech(text: str, ui_lang: str = "en-IN", pace: float | None = None, voice: str = "") -> Path:
    """MP3 of `text` spoken by Sarvam, from the cache when possible. `voice`: the speaker the person picked in
    Settings; used only when it is one of the voices offered for the language being spoken (config.TTS_CHOICES)."""
    text = re.sub(r"\s+", " ", text or "").strip()
    lang = voice_language(text, ui_lang)
    pace = config.SARVAM_TTS_PACE if pace is None else pace
    model, speaker = voice_for(lang)
    if voice and voice in {v[0] for v in config.TTS_CHOICES.get(lang, [])}:
        model, speaker = config.SARVAM_TTS_MODEL, voice
    key = hashlib.sha256(f"{model}|{speaker}|{lang}|{pace}|{text}".encode()).hexdigest()
    path = TTS_DIR / f"{key[:40]}.mp3"
    if not path.exists():
        try:
            audio = sarvam.tts(text, lang, pace, model, speaker)
        except sarvam.SarvamError as e:
            # A persona Sarvam no longer accepts (400): the older model's voice still speaks.
            if getattr(e, "status", None) != 400 or (model, speaker) == (config.TTS_FALLBACK_MODEL, config.TTS_FALLBACK_SPEAKER):
                raise
            audio = sarvam.tts(text, lang, pace, config.TTS_FALLBACK_MODEL, config.TTS_FALLBACK_SPEAKER)
        TTS_DIR.mkdir(exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(audio)
        tmp.replace(path)
    return path


# ---- the conversation as plain facts ---------------------------------------------

def _labels(rec_id: int) -> dict[int, str]:
    return {s["id"]: s["label"].rstrip("?") for s in db.rows("SELECT id, label FROM speakers WHERE recording_id = ?", rec_id)}


def _labels_as_shown(rec_id: int) -> dict[int, str]:
    return {s["id"]: s["label"] for s in db.rows("SELECT id, label FROM speakers WHERE recording_id = ?", rec_id)}


def _fill(text: str, labels: dict[int, str]) -> str:
    return memory.TAG.sub(lambda m: labels.get(int(m.group(1)), "someone"), text or "")


def _clock(sec: float) -> str:
    sec = int(sec or 0)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


def _long(sec: float) -> str:
    sec = int(round(sec or 0))
    if sec < 60:
        return f"{sec} second{'s' if sec != 1 else ''}"
    m = round(sec / 60)
    return f"{m} minute{'s' if m != 1 else ''}"


def _when(ts: float, tz: int | None, fmt: str) -> str:
    """Format a time in the user's zone. `tz` is the browser's getTimezoneOffset() (minutes, UTC minus local)."""
    t = time.gmtime(ts - tz * 60) if tz is not None else time.localtime(ts)
    return time.strftime(fmt.replace("%-d", str(t.tm_mday)), t)


SOFT_START = {"every", "each", "today", "tomorrow", "tonight", "next", "this", "in", "by", "within", "after",
              "before", "daily", "weekly", "once", "twice", "soon", "later", "at", "on"}


def _due(due: str) -> str:
    """'Every day' -> 'every day' (it follows a comma); names of days and dates keep their capitals."""
    due = (due or "").strip()
    first = due.split(" ", 1)[0].lower()
    return due[0].lower() + due[1:] if due and first in SOFT_START else due


def _promise(owner: str, task: str, due: str) -> str:
    """'Speaker 1', 'Book the test', 'Saturday' -> 'Speaker 1 will book the test, Saturday.'"""
    task = task.strip().rstrip(".")
    if task[:1].isupper() and not task[1:2].isupper():
        task = task[0].lower() + task[1:]
    return f"{owner} will {task}" + (f", {_due(due)}." if due else ".")


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def facts(rec_id: int, tz: int | None = None) -> dict | None:
    rec = db.row("SELECT * FROM recordings WHERE id = ?", rec_id)
    if not rec:
        return None
    labels = _labels(rec_id)
    segs = db.rows("SELECT speaker_id, start, end, text, translation FROM segments WHERE recording_id = ? ORDER BY start", rec_id)
    talk: dict[int, float] = {}
    for s in segs:
        if s["speaker_id"]:
            talk[s["speaker_id"]] = talk.get(s["speaker_id"], 0) + s["end"] - s["start"]
    total = sum(talk.values()) or 1
    people = [{"name": labels[sid], "seconds": secs, "share": round(100 * secs / total)}
              for sid, secs in sorted(talk.items(), key=lambda kv: -kv[1]) if sid in labels]
    ins = json.loads(rec["insights"]) if rec["insights"] else None
    return {"rec": rec, "labels": labels, "segments": segs, "people": people, "insights": ins,
            "tasks": memory.tasks(rec_id=rec_id),
            "when": _when(rec["created_at"], tz, "%A %-d %B %Y, %H:%M")}


def minutes_markdown(rec_id: int, tz: int | None = None) -> str | None:
    f = facts(rec_id, tz)
    if not f:
        return None
    rec, labels, ins = f["rec"], f["labels"], f["insights"]
    out = [f"# {rec['title']}", "", f"{f['when']}. {_long(rec['duration'])}.", ""]
    out += ["## People", ""] + [f"- {p['name']}: {p['share']}% of the talking ({_long(p['seconds'])})" for p in f["people"]] + [""]
    if ins:
        out += ["## Summary", "", _fill(ins.get("overview", ""), labels), ""]
        if ins.get("decisions"):
            out += ["## Decisions", ""] + [f"- {_fill(d, labels)}" for d in ins["decisions"]] + [""]
    if f["tasks"]:
        out += ["## Promises", ""]
        for t in f["tasks"]:
            who = (t["owner_label"] or "Someone").rstrip("?")
            out.append(f"- [{'x' if t['done'] else ' '}] **{who}**: {t['text']}" + (f" ({_due(t['due'])})" if t["due"] else ""))
        out.append("")
    if ins and ins.get("people"):
        out += ["## What each person said", ""]
        for p in ins["people"]:
            out.append(f"**{_fill(p.get('speaker', ''), labels)}**")
            out += [f"- {_fill(pt, labels)}" for pt in p.get("points", [])] + [""]
    out += ["## Transcript", ""]
    shown = _labels_as_shown(rec_id)   # a voice WhoSaid was not sure of keeps its "?" on its lines
    if any(v.endswith("?") for v in shown.values()):
        out += ["_A name with ? is a voice WhoSaid was not sure of._", ""]
    for s in f["segments"]:
        who = shown.get(s["speaker_id"], "Someone")
        line = f"**{_clock(s['start'])} {who}:** {s['text'] or '[unclear]'}"
        if s["translation"] and s["translation"] != s["text"]:
            line += f"  \n_{s['translation']}_"
        out += [line, ""]
    out.append("Made with WhoSaid: every line has a name on it.")
    return "\n".join(out).strip() + "\n"


def transcript_text(rec_id: int, view: str = "original", tz: int | None = None) -> str | None:
    """The named transcript as plain text, to save, paste or print. view: "original" (the words as spoken),
    "english" (the English of each line where there is one), "both" (the words, then their English).
    One line per turn: "[00:07] Dr Rao: ...". Unsure names keep their "?", lines with no words say [unclear]."""
    f = facts(rec_id, tz)
    if not f:
        return None
    rec = f["rec"]
    shown = _labels_as_shown(rec_id)
    names = [p["name"] for p in f["people"]]
    head = [rec["title"], f"{f['when']} · {_long(rec['duration'])} · "
            + (f"{len(names)} {'person' if len(names) == 1 else 'people'}: {', '.join(names)}" if names else "nobody named")]
    if view == "english":
        head.append("In English (translated where the words were in another language).")
    if any(v.endswith("?") for v in shown.values()):
        head.append("A name with ? is a voice WhoSaid was not sure of.")
    out = head + [""]
    width = max([len(_clock(rec["duration"] or 0))] + [5])
    for s in f["segments"]:
        who = shown.get(s["speaker_id"], "Someone")
        text, eng = (s["text"] or "").strip(), (s["translation"] or "").strip()
        words = (eng or text) if view == "english" else text
        out.append(f"[{_clock(s['start']).rjust(width)}] {who}: {words or '[unclear]'}")
        if view == "both" and eng and eng != text:
            out.append(" " * (width + 3) + f"English: {eng}")
    out += ["", "Made with WhoSaid: every line has a name on it."]
    return "\n".join(out) + "\n"


def recap_text(rec_id: int, tz: int | None = None) -> str:
    """A short spoken recap in English: what it was, who was there, what was decided, who promised what."""
    f = facts(rec_id, tz)
    rec, labels, ins = f["rec"], f["labels"], f["insights"]
    if not ins:   # with no key or no internet this is the summary worked out on this computer
        ins = insights.generate(rec_id)
        if ins.get("error"):
            ins = None
        f = facts(rec_id, tz)
    names = [p["name"] for p in f["people"]]
    title = re.sub(r"\s*\(demo\)\s*$", "", rec["title"])
    parts = [f"{title}, recorded {_when(rec['created_at'], tz, '%A %-d %B')}."]
    if names:
        parts.append(f"{len(names)} people spoke: {_and(names)}." if len(names) > 1 else f"{names[0]} spoke.")
    if ins:
        parts.append(_fill(ins.get("overview", ""), labels))
        if ins.get("decisions"):
            parts.append("Decided: " + " ".join(_fill(d, labels).rstrip(".") + "." for d in ins["decisions"][:4]))
    open_tasks = [t for t in f["tasks"] if not t["done"]][:6]
    if open_tasks:
        parts.append("Promises: " + " ".join(
            _promise((t["owner_label"] or "Someone").rstrip("?"), t["text"], t["due"]) for t in open_tasks))
    if not ins and not open_tasks:
        lines = [s for s in f["segments"] if s["text"]][:4]
        parts += [f"{labels.get(s['speaker_id'], 'Someone')} said: {s['translation'] or s['text']}" for s in lines]
    return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()


LANG_NAMES = {"hi-IN": ("Hindi", "Devanagari"), "te-IN": ("Telugu", "Telugu"), "ta-IN": ("Tamil", "Tamil"),
              "kn-IN": ("Kannada", "Kannada"), "mr-IN": ("Marathi", "Devanagari"), "bn-IN": ("Bengali", "Bengali"),
              "gu-IN": ("Gujarati", "Gujarati"), "ml-IN": ("Malayalam", "Malayalam"), "pa-IN": ("Punjabi", "Gurmukhi"),
              "od-IN": ("Odia", "Odia")}
RECAP_SCHEMA = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"], "additionalProperties": False}


def translate_recap(text: str, lang: str, names: list[str]) -> str:
    """Translate the recap for speaking. Names must survive: a plain translator turns "Speaker 1" into
    "chairman 1", so the language model does it with an explicit rule; Mayura is the fallback."""
    language, script = LANG_NAMES[lang]
    if config.llm_enabled():
        system = (f"Translate a short spoken recap of a recorded conversation into natural, everyday spoken {language}, "
                  f"in {script} script, as a person would say it in a voice note. People's names must stay the same names: "
                  f"write them in {script} script by sound, never translate them. 'Speaker 1', 'Speaker 2' and so on are "
                  f"labels for voices nobody has named: write the English word 'Speaker' by sound in {script} script with "
                  f"the same number. Keep numbers as digits. Add nothing. Reply with JSON only: {{\"text\": \"...\"}}")
        try:
            out = llm.chat_json(system, f"Names: {', '.join(names) or 'none'}\n\nRecap:\n{text}", RECAP_SCHEMA,
                                effort="low", sarvam_max_tokens=1500).get("text", "").strip()
            if out:
                return out
        except Exception:  # noqa: BLE001 - fall back to the plain translator
            pass
    chunks, cur = [], ""  # Mayura takes up to 1,000 characters: translate sentence groups
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if len(cur) + len(sent) > 900 and cur:
            chunks.append(cur); cur = ""
        cur = f"{cur} {sent}".strip()
    if cur:
        chunks.append(cur)
    return " ".join(sarvam.translate(c, "en-IN", lang) for c in chunks)


def recap_audio(rec_id: int, ui_lang: str = "en-IN", tz: int | None = None) -> tuple[Path, str]:
    """The recap, translated into the user's language when it isn't English, then spoken."""
    text = recap_text(rec_id, tz)
    if ui_lang in LANG_NAMES:
        text = translate_recap(text, ui_lang, sorted(set(_labels(rec_id).values())))
    return speech(text[:2500], ui_lang), text


def file_slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (title or "conversation").lower()).strip("-")[:60] or "conversation"
