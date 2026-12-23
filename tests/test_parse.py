from datetime import date

import pytest

from stepchallenge import parse

T = date(2026, 12, 22)   # Tuesday; latest finished week is Sun Dec 13 – Sat Dec 19


@pytest.mark.parametrize(("text", "want"), [
    ("82,431", 82431), ("82431", 82431), ("86k", 86000), ("86.2K", 86200), ("1.1m", 1100000),
    ("82,431 steps", 82431), (" 77705 ", 77705), ("82.5", None), ("12k today", None), ("Ashley 80k", None),
    ("8,24,31", None), ("", None),
])
def test_number(text, want):
    assert parse.number(text) == want


def test_bare_number_needs_no_model(monkeypatch):
    monkeypatch.setattr(parse.llm, "call_tool", lambda *a, **k: pytest.fail("model called"))
    p = parse.parse_text("82,431", today=T, sender="Clayton", names=["Clayton", "Ashley"])
    assert p.intent == "entry" and p.entries[0].steps == 82431 and p.entries[0].person == "me"


def test_from_model_sums_parts_and_cleans():
    p = parse.from_model({"intent": "entry", "entries": [
        {"person": "me", "steps_parts": [77705, 4000], "week": {"kind": "date", "date": "2026-12-06"}},
        {"person": "Ashley", "steps_parts": [], "week": {"kind": "latest"}},          # dropped: no number
        {"person": "Ashley", "steps_parts": [80000], "week": {"kind": "bogus"}}]})
    assert [(e.person, e.steps, e.week) for e in p.entries] == [
        ("me", 81705, {"kind": "date", "date": "2026-12-06"}), ("Ashley", 80000, {"kind": "latest"})]
    assert parse.from_model({"intent": "entry", "entries": []}).intent == "other"
    assert parse.from_model({"intent": "weird"}).intent == "other"
    q = parse.from_model({"intent": "question", "question": "week", "week": {"kind": "weeks_ago", "weeks_ago": 2}})
    assert q.question == "week" and q.week == {"kind": "weeks_ago", "weeks_ago": 2}


def test_interpret_total_and_week():
    r = parse.interpret({"is_steps_screen": True, "period": "week", "range_start": "2026-12-13",
                         "range_end": "2026-12-19", "total_shown": 81234}, T)
    assert r.ok and r.steps == 81234 and r.week == date(2026, 12, 19) and r.how == "total shown"
    r = parse.interpret({"is_steps_screen": True, "period": "week", "range_start": "2026-12-14",
                         "range_end": "2026-12-20", "total_shown": 81234}, T)
    assert r.week is None                         # Mon–Sun range isn't a Fitbit week → worker uses the latest


def test_interpret_sums_seven_days_and_rejects_partial():
    days = [{"label": d, "steps": 10000 + i} for i, d in enumerate("MTWTFSS")]
    r = parse.interpret({"is_steps_screen": True, "period": "week", "daily": days}, T)
    assert r.ok and r.steps == sum(10000 + i for i in range(7)) and r.week is None
    r = parse.interpret({"is_steps_screen": True, "period": "week", "daily": days[:5]}, T)
    assert not r.ok and "5 of the 7" in r.problem


def test_interpret_rejects_day_view_and_non_steps():
    assert not parse.interpret({"is_steps_screen": True, "period": "day", "total_shown": 12000}, T).ok
    assert not parse.interpret({"is_steps_screen": False, "period": "other"}, T).ok


def test_interpret_week_in_progress_and_future_dates():
    r = parse.interpret({"is_steps_screen": True, "period": "week", "range_start": "2026-12-20",
                         "range_end": "2026-12-22", "total_shown": 20000}, T)
    assert r.week == date(2026, 12, 26)          # this week, in progress → worker refuses: not over yet
    r = parse.interpret({"is_steps_screen": True, "period": "week", "range_start": "2026-12-27",
                         "range_end": "2027-01-02", "total_shown": 20000}, T)
    assert r.week is None                         # future end date ignored


def test_image_format():
    assert parse.image_format("x.PNG") == "png"
    assert parse.image_format("x", "image/jpeg") == "jpeg"
    assert parse.image_format("x.pdf") is None
