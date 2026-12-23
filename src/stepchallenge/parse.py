"""Typed messages and screenshots → validated, structured proposals. The model reports; this module decides.

Typed input: a bare number ("82,431", "86.2k") is parsed here without a model call. Anything else goes to the
parser role. Screenshots go to the reader role; the weekly total is the printed total, or the sum of seven
printed daily counts (summed here) — never a number the model computed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from stepchallenge import llm
from stepchallenge.domain import weeks
from stepchallenge.settings import load_prompt

_NUM = re.compile(r"^\s*(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*([kKmM])?\s*(?:steps?)?\s*[.!]?\s*$")


def number(text: str) -> int | None:
    """'82,431' / '82431' / '86k' / '86.2K' / '1.1m' / '82,431 steps' → int; anything else → None."""
    m = _NUM.match(text or "")
    if not m:
        return None
    raw, unit = m.group(1).replace(",", ""), (m.group(2) or "").lower()
    if "." in raw and not unit:
        return None
    val = float(raw) * {"": 1, "k": 1000, "m": 1_000_000}[unit]
    return round(val)


@dataclass
class Entry:
    person: str                 # "me" or a participant name
    steps: int
    week: dict                  # resolved later by weeks.resolve
    parts: list[int] = field(default_factory=list)


@dataclass
class Parsed:
    intent: str                 # entry | question | other
    entries: list[Entry] = field(default_factory=list)
    question: str | None = None
    week: dict | None = None
    note: str | None = None
    model: dict | None = None   # meta when a model was used


PARSER_TOOL = {
    "name": "record_message",
    "description": "Record what the Slack message says.",
    "schema": {
        "type": "object",
        "properties": {
            "intent": {"type": "string", "enum": ["entry", "question", "other"]},
            "entries": {"type": "array", "items": {
                "type": "object",
                "properties": {
                    "person": {"type": "string"},
                    "steps_parts": {"type": "array", "items": {"type": "integer"}},
                    "week": {"type": "object", "properties": {
                        "kind": {"type": "string", "enum": ["latest", "weeks_ago", "date"]},
                        "weeks_ago": {"type": "integer"}, "date": {"type": "string"}},
                        "required": ["kind"]},
                },
                "required": ["person", "steps_parts", "week"]}},
            "question": {"type": "string", "enum": ["status", "missing", "help", "week"]},
            "week": {"type": "object", "properties": {
                "kind": {"type": "string", "enum": ["latest", "weeks_ago", "date"]},
                "weeks_ago": {"type": "integer"}, "date": {"type": "string"}}},
            "note": {"type": "string"},
        },
        "required": ["intent"],
    },
}

READER_TOOL = {
    "name": "record_screenshot",
    "description": "Record what the screenshot shows about steps.",
    "schema": {
        "type": "object",
        "properties": {
            "is_steps_screen": {"type": "boolean"},
            "period": {"type": "string", "enum": ["week", "day", "other"]},
            "range_start": {"type": ["string", "null"]},
            "range_end": {"type": ["string", "null"]},
            "total_shown": {"type": ["integer", "null"]},
            "average_shown": {"type": ["integer", "null"]},
            "daily": {"type": "array", "items": {"type": "object", "properties": {
                "label": {"type": "string"}, "date": {"type": ["string", "null"]}, "steps": {"type": "integer"}},
                "required": ["label", "steps"]}},
            "notes": {"type": "string"},
        },
        "required": ["is_steps_screen", "period"],
    },
}


def _context(today: date, sender: str, names: list[str]) -> str:
    last = weeks.latest_closed(today)
    return (f"Today is {today.strftime('%A')}, {today.isoformat()}. The latest finished week is Sunday "
            f"{weeks.week_start(last).isoformat()} – Saturday {last.isoformat()}. Sender: {sender}. "
            f"Participants: {', '.join(names)}.")


def _week(h) -> dict:
    if not isinstance(h, dict) or h.get("kind") not in ("latest", "weeks_ago", "date"):
        return {"kind": "latest"}
    return {k: h[k] for k in ("kind", "weeks_ago", "date") if k in h}


def parse_text(text: str, *, today: date, sender: str, names: list[str], person_key: str | None = None,
               slack_user: str | None = None, thread_week: date | None = None, overrides: dict | None = None,
               client=None) -> Parsed:
    n = number(text)
    if n is not None:
        return Parsed("entry", [Entry("me", n, {"kind": "latest"}, [n])])
    ctx = _context(today, sender, names)
    if thread_week:
        ctx += (f" This message is a reply in the thread for the week of Sunday "
                f"{weeks.week_start(thread_week).isoformat()} – Saturday {thread_week.isoformat()}; a total with "
                f"no week mentioned is for that week (kind \"latest\").")
    out, meta = llm.call_tool("parser", load_prompt("parser"),
                              [{"text": ctx}, {"text": f"Message:\n{text[:2000]}"}],
                              PARSER_TOOL, person=person_key, slack_user=slack_user, feature="text",
                              overrides=overrides, client=client)
    return from_model(out, meta)


def from_model(out: dict, meta: dict | None = None) -> Parsed:
    intent = out.get("intent") if out.get("intent") in ("entry", "question", "other") else "other"
    entries = []
    for e in out.get("entries") or [] if intent == "entry" else []:
        parts = [int(x) for x in e.get("steps_parts") or [] if isinstance(x, int | float) and x >= 0]
        if not parts:
            continue
        entries.append(Entry(str(e.get("person") or "me"), sum(parts), _week(e.get("week")), parts))
    if intent == "entry" and not entries:
        intent = "other"
    q = out.get("question") if intent == "question" else None
    return Parsed(intent, entries, q if q in ("status", "missing", "help", "week") else ("status" if q else None),
                  _week(out.get("week")) if out.get("week") else None, out.get("note"), meta)


# ── screenshots ──────────────────────────────────────────────────────────────

@dataclass
class Reading:
    ok: bool
    steps: int | None = None
    week: date | None = None             # resolved week (its Saturday), if the dates make it clear
    how: str = ""                        # "total shown" | "sum of 7 days"
    problem: str | None = None           # why it can't be used as-is (shown to the person)
    raw: dict | None = None
    model: dict | None = None


IMAGE_FORMATS = {"png": "png", "jpg": "jpeg", "jpeg": "jpeg", "gif": "gif", "webp": "webp"}


def image_format(name: str, mimetype: str | None = None) -> str | None:
    ext = (mimetype or "").split("/")[-1] if (mimetype or "").startswith("image/") else name.rsplit(".", 1)[-1]
    return IMAGE_FORMATS.get(ext.lower())


def read_screenshot(data: bytes, fmt: str, *, today: date, person_key: str | None = None,
                    slack_user: str | None = None, overrides: dict | None = None, client=None) -> Reading:
    out, meta = llm.call_tool("reader", load_prompt("reader"),
                              [{"text": f"Today is {today.strftime('%A')}, {today.isoformat()}."},
                               {"image": {"format": fmt, "source": {"bytes": data}}}],
                              READER_TOOL, person=person_key, slack_user=slack_user, feature="screenshot",
                              overrides=overrides, client=client)
    r = interpret(out, today)
    r.model = meta
    return r


def interpret(out: dict, today: date) -> Reading:
    """Model's reading → a usable weekly total (or the reason it isn't one). All checks and sums are here."""
    if not out.get("is_steps_screen"):
        return Reading(False, problem="That doesn't look like a steps screen.", raw=out)
    week = None
    end = _date(out.get("range_end"))
    start = _date(out.get("range_start"))
    if end:
        if end > today:
            end = None
        elif weeks.week_end(end) == end and (start is None or (end - start).days == 6):
            week = end
        elif start and start.weekday() == 6 and (end - start).days <= 6:    # starts on a Sunday
            week = weeks.week_end(start)             # a week still in progress when the screenshot was taken
    if out.get("period") == "day":
        return Reading(False, week=week, problem="That's a single day — I need the week view (Week tab).", raw=out)
    total = out.get("total_shown")
    daily = [d for d in out.get("daily") or [] if isinstance(d.get("steps"), int) and d["steps"] >= 0]
    if isinstance(total, int) and total > 0:
        return Reading(True, total, week, "total shown", raw=out)
    if len(daily) == 7:
        return Reading(True, sum(d["steps"] for d in daily), week, "sum of 7 days", raw=out)
    if daily:
        return Reading(False, sum(d["steps"] for d in daily), week, f"sum of {len(daily)} days",
                       problem=f"I could only read {len(daily)} of the 7 days, so I can't be sure of the total.",
                       raw=out)
    return Reading(False, week=week, problem="I couldn't find a weekly total on that screen.", raw=out)


def _date(s) -> date | None:
    try:
        return date.fromisoformat(str(s)) if s else None
    except ValueError:
        return None


