"""Load from the ledger → domain.stats (shared by the web API and the Slack worker)."""

from __future__ import annotations

from datetime import date

from stepchallenge import people
from stepchallenge.domain import ledger, stats


def people_dicts() -> list[dict]:
    return [{"key": p.key, "name": p.name} for p in people.all_people()]


def season(year: int, today: date | None = None) -> dict:
    return stats.season(year, ledger.all_weeks(year), ledger.divisors(year), people_dicts(), today)


def all_time(today: date | None = None) -> dict:
    return stats.all_time({y: season(y, today) for y in ledger.seasons()})
