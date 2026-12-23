"""Who is in the challenge. Rows live in the data table (scripts/setup_people.py) — never in code or git.

PERSON#<key>  {key, name, slack_user_id, emails[], divisor (default daily goal), order}
The person a Slack message is *from* is always the sender; who it is *for* is the sender unless they name
the other person ("Ashley 80k").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from stepchallenge import db

PK = "CHALLENGE#main"


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    slack_user_id: str | None = None
    emails: tuple[str, ...] = field(default_factory=tuple)
    divisor: int = 10000
    order: int = 0


def _from_row(r: dict) -> Person:
    return Person(key=r["key"], name=r["name"], slack_user_id=r.get("slack_user_id"),
                  emails=tuple(e.lower() for e in r.get("emails") or []), divisor=int(r.get("divisor") or 10000),
                  order=int(r.get("order") or 0))


def all_people() -> list[Person]:
    rows = db.data().query(PK, "PERSON#")
    return sorted((_from_row(r) for r in rows), key=lambda p: (p.order, p.key))


def get(key: str) -> Person | None:
    return next((p for p in all_people() if p.key == key), None)


def by_slack(user_id: str | None) -> Person | None:
    return next((p for p in all_people() if user_id and p.slack_user_id == user_id), None)


def by_email(email: str | None) -> Person | None:
    e = (email or "").strip().lower()
    return next((p for p in all_people() if e and e in p.emails), None)


def by_name(name: str | None, people: list[Person] | None = None) -> Person | None:
    n = re.sub(r"[^a-z]", "", (name or "").lower())
    if not n:
        return None
    ps = people or all_people()
    return next((p for p in ps if re.sub(r"[^a-z]", "", p.name.lower()) == n or p.key == n), None)


def put(p: Person) -> None:
    db.data().put({"pk": PK, "sk": f"PERSON#{p.key}", "key": p.key, "name": p.name,
                   "slack_user_id": p.slack_user_id, "emails": list(p.emails), "divisor": p.divisor,
                   "order": p.order})
