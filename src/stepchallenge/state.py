"""Durable event claims and one-shot markers (events table, TTL).

  EVENT#<key>     queued|processing|done|failed, lease, attempts — Slack retries and SQS redeliveries collapse here
  ONCE#<key>      a one-shot marker (a reminder fired, …)
  PROPOSAL#<id>   an entry waiting for its Confirm button (7 days)
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from stepchallenge import db

EVENT_TTL = 30 * 86400
LEASE_SECONDS = 150          # > worker timeout (120 s)
PROPOSAL_TTL = 7 * 86400


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def claim_new(key: str, summary: dict) -> bool:
    """Ingress: record the event before acknowledging Slack. False = already known (duplicate delivery)."""
    try:
        db.events().put_new({"pk": f"EVENT#{key}", "sk": "-", "status": "queued", "attempts": 0,
                             "summary": summary, "created_at": _now(), "ttl": int(time.time()) + EVENT_TTL})
        return True
    except db.Conflict:
        return False


def release(key: str) -> None:
    db.events().delete(f"EVENT#{key}", "-")


def start(key: str) -> dict | None:
    """Worker: take the lease. None = done already or another worker holds a live lease."""
    now = int(time.time())
    ev = db.events()
    cur = ev.get(f"EVENT#{key}", "-")
    if cur is None:
        try:
            ev.put_new({"pk": f"EVENT#{key}", "sk": "-", "status": "queued", "attempts": 0, "created_at": _now(),
                        "ttl": now + EVENT_TTL})
        except db.Conflict:
            pass
        cur = ev.get(f"EVENT#{key}", "-")
    if cur["status"] == "done":
        return None
    if cur["status"] == "processing" and cur.get("lease_until", 0) > now:
        return None
    try:
        return ev.update_if(f"EVENT#{key}", "-",
                            {"status": "processing", "lease_until": now + LEASE_SECONDS,
                             "attempts": int(cur.get("attempts", 0)) + 1, "started_at": _now()},
                            {"status": cur["status"], "attempts": cur.get("attempts", 0)})
    except db.Conflict:
        return None


def finish(key: str, result: dict | None = None) -> None:
    db.events().update_if(f"EVENT#{key}", "-", {"status": "done", "finished_at": _now(), "result": result or {}}, {})


def fail(key: str, error: str) -> None:
    db.events().update_if(f"EVENT#{key}", "-", {"status": "failed", "error": error[:500], "lease_until": 0}, {})


def claim_once(key: str, ttl_seconds: int = 86400 * 40) -> bool:
    try:
        db.events().put_new({"pk": f"ONCE#{key}", "sk": "-", "ttl": int(time.time()) + ttl_seconds})
        return True
    except db.Conflict:
        return False


# ── proposals (entries waiting for Confirm) ─────────────────────────────────

def put_proposal(p: dict) -> str:
    pid = uuid.uuid4().hex[:12]
    db.events().put({"pk": f"PROPOSAL#{pid}", "sk": "-", **p, "status": "open", "created_at": _now(),
                     "ttl": int(time.time()) + PROPOSAL_TTL})
    return pid


def take_proposal(pid: str, status: str) -> dict | None:
    """open → confirmed|cancelled, once. None = gone, expired or already handled."""
    try:
        return db.events().update_if(f"PROPOSAL#{pid}", "-", {"status": status, "closed_at": _now()},
                                     {"_exists": True, "status": "open"})
    except db.Conflict:
        return None


def get_proposal(pid: str) -> dict | None:
    return db.events().get(f"PROPOSAL#{pid}", "-")
