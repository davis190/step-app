import json
from datetime import date

from stepchallenge.domain import ledger
from stepchallenge.handlers import web_api


def _ev(path, email="c@example.com", verified="true", method="GET"):
    return {"rawPath": path, "requestContext": {"http": {"method": method, "path": path},
            "authorizer": {"jwt": {"claims": {"email": email, "email_verified": verified}}}}}


def _call(*a, **k):
    r = web_api.handler(_ev(*a, **k), None)
    return r["statusCode"], json.loads(r["body"])


def test_auth():
    assert _call("/api/me", email="x@example.com")[0] == 403
    assert _call("/api/me", verified="false")[0] == 403
    assert _call("/api/me", method="POST")[0] == 405


def test_routes(monkeypatch):
    monkeypatch.setattr(web_api.weeks, "local_today", lambda tz: date(2026, 12, 22))
    ledger.set_entry("clayton", date(2025, 12, 27), 85000, source="t", by="t", op="a")
    ledger.set_entry("ashley", date(2025, 12, 27), 70000, source="t", by="t", op="b")
    ledger.set_entry("clayton", date(2026, 1, 3), 85000, source="t", by="t", op="c")
    s, me = _call("/api/me", email="A@Example.com")
    assert s == 200 and me["person"] == "ashley" and me["seasons"] == [2025, 2026]
    # today 2026-12-22 → latest Dec 19; 12 weeks back, never before the first entry (2025-12-27)
    ow = me["open_weeks"]
    assert ow[0] == {"week_end": "2026-12-19", "entered": {}, "missing": ["clayton", "ashley"]} and len(ow) == 12
    s, season = _call("/api/season/2025")
    assert s == 200 and season["standings"]["clayton"]["wins"] == 1
    assert _call("/api/season/2019")[0] == 404
    s, at = _call("/api/alltime")
    assert s == 200 and at["head_to_head"]["clayton"] == 1 and len(at["seasons"]) == 2
    assert _call("/api/nope")[0] == 404


def test_open_weeks_lists_partial_weeks():
    ledger.set_entry("clayton", date(2026, 12, 5), 85000, source="t", by="t", op="a")
    ledger.set_entry("ashley", date(2026, 12, 5), 70000, source="t", by="t", op="b")
    ledger.set_entry("ashley", date(2026, 12, 12), 71000, source="t", by="t", op="c")
    assert ledger.open_weeks(date(2026, 12, 19)) == [
        {"week_end": "2026-12-19", "entered": {}, "missing": ["clayton", "ashley"]},
        {"week_end": "2026-12-12", "entered": {"ashley": 71000}, "missing": ["clayton"]}]
