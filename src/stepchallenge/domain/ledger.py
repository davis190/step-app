"""Weekly step totals — the system of record.

data table, partition CHALLENGE#main:
  SEASON#<year>                 {year, divisors{person: daily goal}} — frozen from each person's default the
                                first time the season is written; edit the row to change a season's goals
  WEEK#<YYYY-MM-DD>             (the week's Saturday) {week_end, season, entries{person: {steps, source, by, at, op}}, revision,
                                result_post{channel, ts} once the result was posted}
  HIST#<week>#<person>#<op>     {before, after, by, at} — one row per change; undo restores `before`
  WEEKTHREAD#<week>             {channel, ts} — the week's Slack thread (replies there count for that week)
  THREAD#<channel>#<ts>         {week_end} — reverse lookup for an incoming thread reply

Every write carries an op id (the Slack event/button key): a redelivery with the same op is a no-op. Writes
are conditional on the week's revision, so two people entering at once can't lose an update.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from stepchallenge import db, people
from stepchallenge.domain import weeks

PK = people.PK
MIN_STEPS, MAX_STEPS = 0, 700_000            # hard limits: outside → rejected
LOW_STEPS, HIGH_STEPS = 10_000, 250_000      # unusual: allowed, but only after a Confirm


class LedgerError(ValueError):
    """Shown to the person as-is."""


@dataclass(frozen=True)
class Receipt:
    week: date
    person: str
    steps: int | None
    before: int | None
    op: str
    changed: bool            # False = same value / same op already applied
    complete: bool           # every participant has a total for the week


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ── seasons ──────────────────────────────────────────────────────────────────

def divisors(season: int, *, create: bool = False) -> dict[str, int]:
    row = db.data().get(PK, f"SEASON#{season}")
    if row:
        return {k: int(v) for k, v in row["divisors"].items()}
    d = {p.key: p.divisor for p in people.all_people()}
    if create:
        try:
            db.data().put_new({"pk": PK, "sk": f"SEASON#{season}", "year": season, "divisors": d})
        except db.Conflict:
            return divisors(season)
    return d


def set_divisors(season: int, d: dict[str, int]) -> None:
    db.data().put({"pk": PK, "sk": f"SEASON#{season}", "year": season, "divisors": {k: int(v) for k, v in d.items()}})


def seasons() -> list[int]:
    years = {int(r["year"]) for r in db.data().query(PK, "SEASON#")}
    years |= {int(r["season"]) for r in db.data().query(PK, "WEEK#")}
    return sorted(years)


# ── weeks ────────────────────────────────────────────────────────────────────

def get_week(w: date) -> dict | None:
    return db.data().get(PK, f"WEEK#{w.isoformat()}")


def all_weeks(season: int | None = None) -> list[dict]:
    if season is None:
        return db.data().query(PK, "WEEK#")
    return db.data().query(PK, start=f"WEEK#{season}-01-01", end=f"WEEK#{season}-12-31")


def is_complete(item: dict | None, keys: list[str] | None = None) -> bool:
    keys = keys or [p.key for p in people.all_people()]
    ents = (item or {}).get("entries") or {}
    return bool(keys) and all(k in ents for k in keys)


def check_steps(steps: int) -> None:
    if not isinstance(steps, int) or steps < MIN_STEPS or steps > MAX_STEPS:
        raise LedgerError(f"{steps:,} doesn't look like a weekly step total.")


def unusual(steps: int) -> bool:
    return steps < LOW_STEPS or steps > HIGH_STEPS


def set_entry(person: str, w: date, steps: int | None, *, source: str, by: str, op: str,
              attempts: int = 4) -> Receipt:
    """Set (or with steps=None, clear) one person's total for a week. Idempotent per op."""
    if steps is not None:
        check_steps(steps)
    if weeks.week_end(w) != w:
        raise LedgerError(f"{w} isn't a week-ending Saturday.")
    if person not in {p.key for p in people.all_people()}:
        raise LedgerError(f"Unknown person {person!r}.")
    sk = f"WEEK#{w.isoformat()}"
    divisors(weeks.season_of(w), create=True)
    for _ in range(attempts):
        cur = db.data().get(PK, sk)
        entries = dict((cur or {}).get("entries") or {})
        old = entries.get(person)
        if old and old.get("op") == op:          # redelivery
            return Receipt(w, person, old.get("steps"), None, op, False, is_complete(cur))
        before = old.get("steps") if old else None
        if before == steps:
            return Receipt(w, person, steps, before, op, False, is_complete(cur))
        if steps is None:
            entries.pop(person, None)
        else:
            entries[person] = {"steps": steps, "source": source, "by": by, "at": _now(), "op": op}
        item = {**(cur or {}), "pk": PK, "sk": sk, "week_end": w.isoformat(), "season": weeks.season_of(w),
                "entries": entries, "revision": int((cur or {}).get("revision", 0)) + 1}
        try:
            if cur is None:
                db.data().put_new(item)
            else:
                db.data().put_if_revision(item, int(cur.get("revision", 0)))
        except db.Conflict:
            time.sleep(0.05)
            continue
        db.data().put({"pk": PK, "sk": f"HIST#{w.isoformat()}#{person}#{op}", "week_end": w.isoformat(),
                       "person": person, "before": old, "after": entries.get(person), "by": by, "at": _now(),
                       "op": op})
        return Receipt(w, person, steps, before, op, True, is_complete(item))
    raise LedgerError("Someone else was saving at the same moment — try again.")


def undo(person: str, w: date, op: str, *, by: str, undo_op: str) -> Receipt:
    """Restore what was there before `op` — only while the total is still the one `op` set."""
    h = db.data().get(PK, f"HIST#{w.isoformat()}#{person}#{op}")
    if not h:
        raise LedgerError("I can't find that change.")
    cur = ((get_week(w) or {}).get("entries") or {}).get(person) or {}
    if cur.get("op") == undo_op:                                   # redelivery of this undo
        return Receipt(w, person, cur.get("steps"), None, undo_op, False, is_complete(get_week(w)))
    if cur.get("steps") != (h.get("after") or {}).get("steps"):
        raise LedgerError("That total has changed since — enter the right one instead.")
    before = h.get("before") or {}
    r = set_entry(person, w, before.get("steps"), source="undo", by=by, op=undo_op)
    return r


def set_result_post(w: date, channel: str, ts: str, thread_ts: str | None = None) -> None:
    db.data().update_if(PK, f"WEEK#{w.isoformat()}",
                        {"result_post": {"channel": channel, "ts": ts, "thread_ts": thread_ts}}, {"_exists": True})


# ── week threads ─────────────────────────────────────────────────────────────

def week_thread(w: date) -> dict | None:
    return db.data().get(PK, f"WEEKTHREAD#{w.isoformat()}")


def thread_week(channel: str | None, ts: str | None) -> date | None:
    if not channel or not ts:
        return None
    row = db.data().get(PK, f"THREAD#{channel}#{ts}")
    return date.fromisoformat(row["week_end"]) if row else None


def set_week_thread(w: date, channel: str, ts: str, *, intro: str | None = None) -> None:
    db.data().put({"pk": PK, "sk": f"WEEKTHREAD#{w.isoformat()}", "week_end": w.isoformat(), "channel": channel,
                   "ts": ts, "intro": intro, "created_at": _now()})
    db.data().put({"pk": PK, "sk": f"THREAD#{channel}#{ts}", "week_end": w.isoformat()})


def missing(w: date) -> list[people.Person]:
    ents = (get_week(w) or {}).get("entries") or {}
    return [p for p in people.all_people() if p.key not in ents]


def open_weeks(last: date, *, lookback: int = 12) -> list[dict]:
    """Finished weeks (up to `last`, newest first) someone still hasn't entered — at most `lookback` weeks back,
    never before the first week anyone ever entered. → [{week_end, entered: {person: steps}, missing: [person]}]"""
    keys = [p.key for p in people.all_people()]
    ever = [w for y in seasons() for w in (r["week_end"] for r in all_weeks(y))]
    if not ever or not keys:
        return []
    first = max(date.fromisoformat(min(ever)), last - timedelta(weeks=lookback - 1))
    out = []
    for w in reversed(weeks.weeks_between(first, last)):
        ents = (get_week(w) or {}).get("entries") or {}
        miss = [k for k in keys if k not in ents]
        if miss:
            out.append({"week_end": w.isoformat(), "entered": {k: int(v["steps"]) for k, v in ents.items()},
                        "missing": miss})
    return out


def gaps(person: str, before: date, season: int) -> list[date]:
    """Weeks earlier in the season (before `before`) this person never entered, oldest first."""
    have = {r["week_end"]: r for r in all_weeks(season)}
    if not have:
        return []
    first = date.fromisoformat(min(have))
    return [w for w in weeks.weeks_between(first, before) if w < before
            and person not in ((have.get(w.isoformat()) or {}).get("entries") or {})]
