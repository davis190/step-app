"""Week math. A challenge week is a Fitbit week: Sunday → Saturday. Weeks are keyed by their Saturday.

A season is the calendar year of the week's Saturday. The spreadsheet dated each row with the Sunday after the
week (the day totals were entered, under a "Week ending" header): sheet date − 1 day = the week's Saturday.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SATURDAY = 5


class WeekError(ValueError):
    """The week asked for can't be used (in the future, malformed…). The message is shown to the person."""


def week_end(d: date) -> date:
    """The Saturday that ends the Sunday–Saturday week containing d."""
    return d + timedelta(days=(SATURDAY - d.weekday()) % 7)


def week_start(w: date) -> date:
    """The Sunday that starts the week ending on Saturday w."""
    return w - timedelta(days=6)


def latest_closed(today: date) -> date:
    """The most recent week that has ended: today if today is Saturday (Saturday-night entries), else last Saturday.
    On Sunday — reminder day — that's yesterday."""
    return today - timedelta(days=(today.weekday() - SATURDAY) % 7)


def season_of(week: date) -> int:
    return week.year


def local_today(tz: str, now: datetime | None = None) -> date:
    return (now or datetime.now(ZoneInfo(tz))).astimezone(ZoneInfo(tz)).date()


def resolve(hint: dict | None, today: date, *, base: date | None = None) -> date:
    """A week hint from the parser → the week's Saturday. Code decides; the model only reports what was said.

    hint: {"kind": "latest"} | {"kind": "weeks_ago", "weeks_ago": n} | {"kind": "date", "date": "YYYY-MM-DD"}
    A date is any day in the week (its Sunday start, its Saturday end, or anything between).
    base: in a week's thread, "latest" means that week and "N weeks ago" counts back from it.
    """
    hint = hint or {"kind": "latest"}
    last = latest_closed(today)
    if base is not None and hint.get("kind") in ("latest", "weeks_ago", None):
        last = min(base, last)
    kind = hint.get("kind") or "latest"
    if kind == "latest":
        return last
    if kind == "weeks_ago":
        n = int(hint.get("weeks_ago") or 0)
        if n < 0 or n > 104:
            raise WeekError("I can only go back up to two years.")
        return last - timedelta(weeks=n)
    if kind == "date":
        try:
            d = date.fromisoformat(str(hint.get("date")))
        except ValueError as e:
            raise WeekError(f"I couldn't read the date {hint.get('date')!r}.") from e
        w = week_end(d)
        if w > last:
            raise WeekError(f"The week of {label(w)} isn't over yet.")
        return w
    raise WeekError(f"Unknown week hint {kind!r}.")


def label(w: date, *, year: bool = False) -> str:
    """The week ending Saturday w as its Fitbit range: 'Dec 13–19', 'Nov 29–Dec 5', 'Dec 28, 2025–Jan 3, 2026'."""
    s = week_start(w)
    if s.year != w.year:
        return f"{s.strftime('%b')} {s.day}, {s.year}–{w.strftime('%b')} {w.day}, {w.year}"
    tail = f", {w.year}" if year else ""
    if s.month == w.month:
        return f"{s.strftime('%b')} {s.day}–{w.day}{tail}"
    return f"{s.strftime('%b')} {s.day}–{w.strftime('%b')} {w.day}{tail}"


def weeks_between(first: date, last: date) -> list[date]:
    """Saturdays of every week whose Saturday falls in [first, last]."""
    out, w = [], week_end(first)
    while w <= last:
        out.append(w)
        w += timedelta(weeks=1)
    return out
