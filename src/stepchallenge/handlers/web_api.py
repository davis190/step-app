"""Web dashboard API (API Gateway HTTP API + Cognito JWT authorizer → Lambda). Read-only.

The caller must be a participant (verified Google email on a PERSON row). Routes:
  GET /api/me                 → {person, name, people, seasons, today, timezone, latest_week, open_weeks}
  GET /api/season/<year>      → domain.stats.season (weeks, standings, records, months, streaks)
  GET /api/alltime            → domain.stats.all_time (seasons, head-to-head, year over year)
Logs carry route, status and duration only.
"""

from __future__ import annotations

import json
import logging
import re
import time

from stepchallenge import people, stats_service
from stepchallenge.domain import ledger, weeks
from stepchallenge.settings import load_config

log = logging.getLogger()
log.setLevel(logging.INFO)


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _resp(status: int, body: dict) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"},
            "body": json.dumps(body, default=str)}


def caller(event: dict) -> people.Person:
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    if str(claims.get("email_verified", "")).lower() not in ("true", "1"):
        raise HttpError(403, "email not verified")
    p = people.by_email(claims.get("email"))
    if not p:
        raise HttpError(403, "this account isn't set up yet")
    return p


def route(method: str, path: str, p: people.Person) -> dict:
    tz = load_config("app")["timezone"]
    today = weeks.local_today(tz)
    if method != "GET":
        raise HttpError(405, "read-only")
    if path == "/api/me":
        return {"person": p.key, "name": p.name, "people": stats_service.people_dicts(),
                "seasons": ledger.seasons(), "today": today.isoformat(), "timezone": tz,
                "latest_week": weeks.latest_closed(today).isoformat(),
                "open_weeks": ledger.open_weeks(weeks.latest_closed(today))}
    if m := re.fullmatch(r"/api/season/(\d{4})", path):
        year = int(m.group(1))
        if year not in ledger.seasons():
            raise HttpError(404, f"no {year} season")
        return stats_service.season(year, today)
    if path == "/api/alltime":
        return stats_service.all_time(today)
    raise HttpError(404, "not found")


def handler(event, _context):
    t0 = time.monotonic()
    http = (event.get("requestContext") or {}).get("http") or {}
    method, path = http.get("method", "GET"), event.get("rawPath") or http.get("path") or ""
    status = 200
    try:
        body = route(method, path, caller(event))
    except HttpError as e:
        status, body = e.status, {"error": str(e)}
    except Exception:
        log.exception("web api error")
        status, body = 500, {"error": "something went wrong"}
    log.info(json.dumps({"event": "web", "route": re.sub(r"\d{4}", ":year", path), "status": status,
                         "ms": int((time.monotonic() - t0) * 1000)}))
    return _resp(status, body)
