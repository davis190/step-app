"""Model spend: one row per call, a running total per UTC day, the daily hard stop, and App Hub usage events.

  events table  USAGE#<day> / <iso>#<rand>   role, model, tokens, cost, person (registry key) — no content
                SPEND#<day> / -               the day's total (USD)
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import UTC, datetime

from stepchallenge import apphub_usage, db
from stepchallenge.settings import load_config

log = logging.getLogger(__name__)
TTL_DAYS = 400


def _day() -> str:
    return datetime.now(UTC).date().isoformat()


def cost_usd(model_id: str, u: dict) -> float | None:
    p = load_config("model_prices").get(model_id)
    if not p:
        return None
    return (int(u.get("inputTokens", 0)) * p["input"] + int(u.get("outputTokens", 0)) * p["output"]) / 1_000_000


def record(role: str, model_id: str, u: dict, *, person: str | None = None, slack_user: str | None = None,
           feature: str | None = None, latency_ms: int | None = None) -> float | None:
    cost = cost_usd(model_id, u)
    day = _day()
    ttl = int(time.time()) + TTL_DAYS * 86400
    try:
        db.events().put({"pk": f"USAGE#{day}", "sk": f"{datetime.now(UTC).isoformat()}#{uuid.uuid4().hex[:6]}",
                         "role": role, "model": model_id, "tokens": u, "cost_usd": cost, "unpriced": cost is None,
                         "person": person, "feature": feature, "ttl": ttl})
        cur = db.events().get(f"SPEND#{day}", "-") or {"usd": 0.0}
        db.events().put({"pk": f"SPEND#{day}", "sk": "-", "usd": float(cur.get("usd", 0)) + (cost or 0), "ttl": ttl})
    except Exception:
        log.exception("usage record failed")          # never fails the turn
    apphub_usage.report(app="stepchallenge", model=model_id, tokens=apphub_usage.tokens_from({"usage": u}),
                        agent=role, feature=feature, latency_ms=latency_ms,
                        slack_user=slack_user)
    return cost


def spent_today() -> float:
    return float((db.events().get(f"SPEND#{_day()}", "-") or {}).get("usd", 0))


def over_daily_limit() -> bool:
    return spent_today() >= float((load_config("app").get("budget") or {}).get("daily_model_usd", 1.0))
