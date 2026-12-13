"""Promises into the main user's calendar, with no account: a prefilled Google Calendar link or an .ics file.

Rules (a misread date would put a wrong event in a real calendar):
- only promises with a clear day (due_date) get a calendar entry; the rest stay in the Promises list;
- a repeating promise repeats in the calendar only when both the rhythm and the end are clear;
- every event carries the original words, the conversation and a link back to the clip;
- nothing is added without a tap: these are links and files, never writes to anyone's calendar.

Google Calendar sync (OAuth) is planned for after the finale; `tasks.calendar_event_id` is reserved for it.
"""
from __future__ import annotations

import contextvars
import datetime as dt
import hashlib
import re
from urllib.parse import quote, urlencode

from . import config

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^([01]?\d|2[0-3])[:.]([0-5]\d)$")
REPEATS = {"daily": "DAILY", "weekly": "WEEKLY"}
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
EVENT_MINUTES = 30  # a promise with a time becomes a 30-minute event

# The address the app was opened on, set per request by main.py, so events can link back to the clip.
_base_url: contextvars.ContextVar[str] = contextvars.ContextVar("whosaid_base_url", default="")


def set_base_url(url: str) -> None:
    _base_url.set((url or "").rstrip("/"))


def base_url() -> str:
    return config.PUBLIC_URL or _base_url.get()


# ---- dates ------------------------------------------------------------------

def tz() -> dt.tzinfo:
    try:
        return ZoneInfo(config.TIMEZONE)  # type: ignore[misc]
    except Exception:
        # No time zone database: India has no daylight saving, so a fixed +05:30 is exact for the default.
        return dt.timezone(dt.timedelta(hours=5, minutes=30)) if config.TIMEZONE == "Asia/Kolkata" else dt.timezone.utc


def local(ts: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(ts, tz())


def context_line(ts: float) -> str:
    """For the summary prompt: "Thursday 10 December 2026, 14:05 (time zone Asia/Kolkata)"."""
    d = local(ts)
    return f"{d.strftime('%A')} {d.day} {d.strftime('%B %Y, %H:%M')} (time zone {config.TIMEZONE})"


def _date(s: str) -> dt.date | None:
    s = (s or "").strip()
    if not DATE_RE.match(s):
        return None
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def clean_due(task: dict, recorded_ts: float) -> dict:
    """The date fields of one promise, kept only when they make sense:
    a real date from the recording day to 3 years later, a real HH:MM time, and a repeat only with a clear end."""
    out = {"due_date": "", "due_time": "", "repeats": "", "repeat_until": ""}
    day0 = local(recorded_ts).date()
    due = _date(task.get("due_date") or "")
    if not due or not (day0 - dt.timedelta(days=1) <= due <= day0 + dt.timedelta(days=3 * 366)):
        return out
    repeats = (task.get("repeat") or task.get("repeats") or "").strip().lower()
    until = _date(task.get("repeat_until") or "")
    if repeats:
        if repeats not in REPEATS or not until or until < due or until > due + dt.timedelta(days=366):
            return out  # a repeating promise without a clear end stays in the list, never half-guessed
        out["repeats"], out["repeat_until"] = repeats, until.isoformat()
    out["due_date"] = due.isoformat()
    m = TIME_RE.match((task.get("due_time") or "").strip())
    if m:
        out["due_time"] = f"{int(m.group(1)):02d}:{m.group(2)}"
    return out


def resolve_demo_due(task: dict, recorded_ts: float) -> dict:
    """Bundled demos say "Saturday" in their words; their tasks carry `due_weekday` or `due_offset_days`
    so the date is worked out from the day the demo is loaded (never invented for tasks without one)."""
    task = dict(task)
    day0 = local(recorded_ts).date()
    weekday = (task.pop("due_weekday", "") or "").lower()
    offset = task.pop("due_offset_days", None)
    if weekday in WEEKDAYS:
        ahead = (WEEKDAYS.index(weekday) - day0.weekday()) % 7 or 7  # "Saturday" said on a Saturday: next week
        task["due_date"] = (day0 + dt.timedelta(days=ahead)).isoformat()
    elif isinstance(offset, int):
        task["due_date"] = (day0 + dt.timedelta(days=offset)).isoformat()
    days = task.pop("repeat_for_days", None)  # "for 5 days": the end of a repeating promise
    if isinstance(days, int) and days > 0 and task.get("due_date"):
        task["repeat_until"] = (_date(task["due_date"]) + dt.timedelta(days=days - 1)).isoformat()
    return task


# ---- events -----------------------------------------------------------------

def _fmt_day(d: str) -> str:
    x = dt.date.fromisoformat(d)
    return f"{x.strftime('%a')} {x.day} {x.strftime('%b %Y')}"


def event(task: dict, line: dict | None = None) -> dict | None:
    """Everything a calendar needs for one promise (a row from memory.tasks), or None without a clear date.
    Titles: "You: book the blood test", "Dr Rao: call you"."""
    if not task.get("due_date"):
        return None
    who = "You" if task.get("by_me") else (task.get("owner_label") or "Someone").rstrip("?")
    what = (task.get("text_you") or task.get("text") or "").strip().rstrip(".")
    if what[:1].isupper() and not what[1:2].isupper():
        what = what[0].lower() + what[1:]
    title = f"{who}: {what}"

    start_day = dt.date.fromisoformat(task["due_date"])
    ev: dict = {"title": title, "all_day": not task.get("due_time")}
    if ev["all_day"]:
        ev["start"], ev["end"] = start_day, start_day + dt.timedelta(days=1)
    else:
        h, m = map(int, task["due_time"].split(":"))
        start = dt.datetime.combine(start_day, dt.time(h, m), tz()).astimezone(dt.timezone.utc)
        ev["start"], ev["end"] = start, start + dt.timedelta(minutes=EVENT_MINUTES)
    ev["rrule"] = ""
    if task.get("repeats") in REPEATS and task.get("repeat_until"):
        until = dt.date.fromisoformat(task["repeat_until"])
        if ev["all_day"]:
            until_s = until.strftime("%Y%m%d")  # same value type as DTSTART (RFC 5545)
        else:  # a DTSTART in UTC needs UNTIL in UTC: the last day at the same local time
            until_s = dt.datetime.combine(until, dt.time(h, m), tz()).astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        ev["rrule"] = f"FREQ={REPEATS[task['repeats']]};UNTIL={until_s}"

    base = base_url()
    link = f"{base}/#/results/{task['recording_id']}" + (f"/{line['id']}" if line else "")
    parts = []
    if line:
        said_by = (line.get("label") or "Someone").rstrip("?")
        parts.append(f"“{line['text']}”" if line.get("text") else "")
        if line.get("translation") and line["translation"] != line.get("text"):
            parts.append(f"({line['translation']})")
        parts.append(f"{said_by}, at {int(line['start'] // 60):02d}:{int(line['start'] % 60):02d}")
    if task.get("due"):
        parts.append(f"When, in their words: {task['due']}")
    if task.get("to_label"):
        parts.append(f"Promised to: {'you' if task.get('to_me') else task['to_label'].rstrip('?')}")
    recorded = local(task["recorded_at"]) if task.get("recorded_at") else None
    parts.append(f"From “{task.get('title') or 'a conversation'}”"
                 + (f", recorded {recorded.day} {recorded.strftime('%b %Y')}" if recorded else ""))
    parts.append(f"Listen: {link}")
    parts.append("Added from WhoSaid. Check the date against the words above.")
    ev["description"] = "\n".join(p for p in parts if p)
    ev["url"] = link
    ev["uid"] = (f"whosaid-{task['recording_id']}-"
                 f"{hashlib.sha1((task.get('text') or '').lower().encode()).hexdigest()[:12]}@whosaid")
    return ev


def google_url(ev: dict) -> str:
    """A prefilled "create event" page in Google Calendar. Nothing is saved until the user taps Save."""
    if ev["all_day"]:
        dates = f"{ev['start'].strftime('%Y%m%d')}/{ev['end'].strftime('%Y%m%d')}"
    else:
        dates = f"{ev['start'].strftime('%Y%m%dT%H%M%SZ')}/{ev['end'].strftime('%Y%m%dT%H%M%SZ')}"
    params = {"action": "TEMPLATE", "text": ev["title"], "dates": dates,
              "details": ev["description"][:1500], "ctz": config.TIMEZONE}
    if ev["rrule"]:
        params["recur"] = f"RRULE:{ev['rrule']}"
    # Spaces as %20 (not +), and the "/" between the dates left as it is, as in Google's documented links.
    return "https://calendar.google.com/calendar/render?" + urlencode(params, safe="/", quote_via=quote)


# ---- .ics (RFC 5545) ------------------------------------------------------------

def ics_text(s: str) -> str:
    """Escape a TEXT value: backslash, semicolon, comma and newlines."""
    s = (s or "").replace("\r\n", "\n").replace("\r", "\n")
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    """One content line, folded at 75 octets (continuations start with a space), never inside a UTF-8 character."""
    out, cur, limit = [], b"", 75
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > limit:
            out.append(cur)
            cur, limit = b"", 74  # the leading space counts
        cur += b
    out.append(cur)
    return "\r\n ".join(x.decode("utf-8") for x in out) + "\r\n"


def ics(events: list[dict]) -> str:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//WhoSaid//Promises//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{ics_text('WhoSaid promises')}"]
    for ev in events:
        lines += ["BEGIN:VEVENT", f"UID:{ev['uid']}", f"DTSTAMP:{stamp}"]
        if ev["all_day"]:
            lines += [f"DTSTART;VALUE=DATE:{ev['start'].strftime('%Y%m%d')}",
                      f"DTEND;VALUE=DATE:{ev['end'].strftime('%Y%m%d')}"]
        else:
            lines += [f"DTSTART:{ev['start'].strftime('%Y%m%dT%H%M%SZ')}",
                      f"DTEND:{ev['end'].strftime('%Y%m%dT%H%M%SZ')}"]
        if ev["rrule"]:
            lines.append(f"RRULE:{ev['rrule']}")
        lines += [f"SUMMARY:{ics_text(ev['title'])}", f"DESCRIPTION:{ics_text(ev['description'])}"]
        if ev["url"].startswith(("http://", "https://")):
            lines.append(f"URL:{ev['url']}")
        lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(fold(x) for x in lines)


def links(task: dict) -> dict | None:
    """What the Promises screen shows for a dated promise: a Google link and the .ics address."""
    from . import db
    if not task.get("due_date"):
        return None
    ev = event(task, source_line(task, db))
    return {"google": google_url(ev), "ics": f"/api/tasks/{task['id']}/ics", "title": ev["title"]}


def source_line(task: dict, db) -> dict | None:
    if not task.get("line_id"):
        return None
    return db.row("SELECT s.id, s.start, s.end, s.text, s.translation, sp.label FROM segments s"
                  " LEFT JOIN speakers sp ON sp.id = s.speaker_id WHERE s.id = ? AND s.recording_id = ?",
                  task["line_id"], task["recording_id"])


def events_for(tasks: list[dict]) -> list[dict]:
    from . import db
    return [e for t in tasks if (e := event(t, source_line(t, db)))]
