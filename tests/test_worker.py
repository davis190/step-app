import json
from datetime import date

import pytest

from stepchallenge import parse, state
from stepchallenge.domain import ledger
from stepchallenge.handlers import worker

SAT = date(2026, 12, 19)
_n = {"i": 0}


def turn(text="", user="UCLAY", files=None, **kw):
    _n["i"] += 1
    msg = {"kind": "turn", "key": f"T1/CCHAL/{_n['i']}.0", "channel": "CCHAL", "ts": f"{_n['i']}.0",
           "text": text, "user": user, "files": files or [], **kw}
    worker.process(msg)
    return msg


def press(fake_slack, post, action, user="UCLAY"):
    b = next(b for b in fake_slack.buttons(post) if b["action_id"] == action)
    _n["i"] += 1
    worker.process({"kind": "action", "key": f"act{_n['i']}", "channel": post["channel"],
                    "message_ts": post["ts"], "thread_ts": post["thread_ts"], "action_id": action,
                    "value": b["value"], "user": user})


@pytest.fixture
def no_model(monkeypatch):
    monkeypatch.setattr(parse.llm, "call_tool", lambda *a, **k: pytest.fail("model called"))


def model_says(monkeypatch, out):
    monkeypatch.setattr(parse.llm, "call_tool", lambda *a, **k: (out, {"model_id": "fake"}))


def test_number_saves_and_result_posts_when_both_in(fake_slack, today, no_model):
    turn("88,000")
    assert ledger.get_week(SAT)["entries"]["clayton"]["steps"] == 88000
    saved = fake_slack.posts[-1]
    assert "Clayton" in saved["text"] and saved["thread_ts"]
    assert any(b["action_id"] == "undo" for b in fake_slack.buttons(saved))
    assert not any(p["channel"] == "CCHAL" and p["thread_ts"] is None for p in fake_slack.posts)  # no result yet
    turn("70,000", user="UASH")
    results = [p for p in fake_slack.posts if p["thread_ts"] is None]
    assert len(results) == 1 and "Clayton wins the week of Dec 13–19" in results[0]["text"]
    assert ledger.get_week(SAT)["result_post"]["ts"] == results[0]["ts"]


def test_replacing_asks_then_updates_result(fake_slack, today, no_model):
    turn("88,000")
    turn("70,000", user="UASH")
    turn("60,000", user="UASH")                                       # different → proposal
    prop = fake_slack.posts[-1]
    assert "already has *70,000*" in prop["text"]
    assert ledger.get_week(SAT)["entries"]["ashley"]["steps"] == 70000
    press(fake_slack, prop, "confirm", user="UASH")
    assert ledger.get_week(SAT)["entries"]["ashley"]["steps"] == 60000
    result_ts = ledger.get_week(SAT)["result_post"]["ts"]
    assert any(u["ts"] == result_ts for u in fake_slack.updates)       # result edited in place
    assert any("Result updated" in p["text"] for p in fake_slack.posts)


def test_only_sender_or_target_can_confirm(fake_slack, today, monkeypatch):
    model_says(monkeypatch, {"intent": "entry", "entries": [
        {"person": "Ashley", "steps_parts": [5000], "week": {"kind": "latest"}}]})
    turn("Ashley 5k")                                                  # unusual → proposal
    prop = fake_slack.posts[-1]
    from stepchallenge import people

    people.put(people.Person(key="sam", name="Sam", slack_user_id="USAM", divisor=10000, order=2))
    press(fake_slack, prop, "confirm", user="USAM")
    assert fake_slack.ephemerals and not ledger.get_week(SAT)
    press(fake_slack, prop, "confirm", user="UCLAY")
    assert ledger.get_week(SAT)["entries"]["ashley"]["by"] == "clayton"


def test_cancel(fake_slack, today, no_model):
    turn("5,000")
    prop = fake_slack.posts[-1]
    press(fake_slack, prop, "cancel")
    assert "Cancelled" in fake_slack.updates[-1]["text"] and not ledger.get_week(SAT)


def test_undo_withdraws_result(fake_slack, today, no_model):
    turn("88,000")
    turn("70,000", user="UASH")
    saved = next(p for p in reversed(fake_slack.posts) if p["thread_ts"] and "Ashley" in p["text"])
    press(fake_slack, saved, "undo", user="UASH")
    assert "ashley" not in ledger.get_week(SAT)["entries"]
    assert "waiting on Ashley" in fake_slack.updates[-1]["text"]


def test_model_entry_for_other_person_and_week(fake_slack, today, monkeypatch):
    model_says(monkeypatch, {"intent": "entry", "entries": [
        {"person": "Ashley", "steps_parts": [77705, 4000], "week": {"kind": "weeks_ago", "weeks_ago": 1}}]})
    turn("ashley did 77705 + 4000 the week before")
    e = ledger.get_week(date(2026, 12, 12))["entries"]["ashley"]
    assert e["steps"] == 81705 and e["by"] == "clayton"
    assert "entered by Clayton" in fake_slack.posts[-1]["text"]


def test_future_week_and_unknown_person(fake_slack, today, monkeypatch):
    model_says(monkeypatch, {"intent": "entry", "entries": [
        {"person": "Bob", "steps_parts": [80000], "week": {"kind": "latest"}},
        {"person": "me", "steps_parts": [80000], "week": {"kind": "date", "date": "2026-12-23"}}]})
    turn("bob 80k, me 80k for this week")
    texts = [p["text"] for p in fake_slack.posts]
    assert any("don't know who “Bob”" in t for t in texts) and any("isn't over yet" in t for t in texts)
    assert not ledger.get_week(SAT)


def test_question_and_other(fake_slack, today, monkeypatch):
    turn_count = len(fake_slack.posts)
    model_says(monkeypatch, {"intent": "other"})
    turn("nice job!")
    assert len(fake_slack.posts) == turn_count                         # chatter → no reply
    model_says(monkeypatch, {"intent": "question", "question": "missing"})
    turn("who's missing?")
    assert "waiting on Clayton, Ashley" in fake_slack.posts[-1]["text"]


def test_gap_hint(fake_slack, today, no_model):
    ledger.set_entry("clayton", date(2026, 12, 5), 80000, source="t", by="clayton", op="x")
    turn("88,000")
    assert "also missing Dec 6–12" in fake_slack.posts[-1]["text"]


def test_screenshot_proposal(fake_slack, today, monkeypatch):
    model_says(monkeypatch, {"is_steps_screen": True, "period": "week", "range_start": "2026-12-06",
                             "range_end": "2026-12-12", "total_shown": 81234})
    turn(files=[{"id": "F1", "name": "fitbit.png", "mimetype": "image/png"}])
    prop = fake_slack.posts[-1]
    assert "81,234" in prop["text"] and "Dec 6–12" in prop["text"] and "total shown" in prop["text"]
    assert not ledger.get_week(date(2026, 12, 12))
    press(fake_slack, prop, "confirm")
    assert ledger.get_week(date(2026, 12, 12))["entries"]["clayton"]["source"] == "screenshot"


def test_redelivery_is_a_noop(fake_slack, today, no_model):
    m = turn("88,000")
    n = len(fake_slack.posts)
    worker.process(m)
    assert len(fake_slack.posts) == n


def test_reminders(fake_slack, today):
    today(date(2026, 12, 27))                                          # Sunday → week Dec 20–26
    worker.process({"kind": "reminder", "key": "r1"})
    assert "Sunday step check" in fake_slack.posts[-1]["text"] and "<@UCLAY>" in fake_slack.posts[-1]["text"]
    worker.process({"kind": "reminder", "key": "r2"})                  # same day → once
    assert len(fake_slack.posts) == 1
    today(date(2026, 12, 28))                                          # Monday nudge
    ledger.set_entry("clayton", date(2026, 12, 26), 80000, source="t", by="clayton", op="c")
    worker.process({"kind": "reminder", "key": "r3"})
    assert "Still waiting on <@UASH>" in fake_slack.posts[-1]["text"] and "<@UCLAY>" not in fake_slack.posts[-1]["text"]
    today(date(2026, 12, 31))                                          # Thursday: no nudges
    worker.process({"kind": "reminder", "key": "r4"})
    assert len(fake_slack.posts) == 2


def test_slash(fake_slack, today):
    ledger.set_entry("clayton", date(2026, 12, 12), 85000, source="t", by="clayton", op="a")
    ledger.set_entry("ashley", date(2026, 12, 12), 70000, source="t", by="ashley", op="b")
    worker.process({"kind": "slash", "key": "s1", "text": "", "response_url": "x", "user": "UCLAY"})
    assert "Clayton leads 2026" in fake_slack.responses[-1]
    worker.process({"kind": "slash", "key": "s2", "text": "week 2026-12-08", "response_url": "x", "user": "UCLAY"})
    assert "Winner: Clayton" in fake_slack.responses[-1]
    worker.process({"kind": "slash", "key": "s3", "text": "zzz", "response_url": "x", "user": "UCLAY"})
    assert "How to enter steps" in fake_slack.responses[-1]


def test_budget_stop_still_allows_numbers(fake_slack, today, monkeypatch, no_model):
    monkeypatch.setattr(worker.usage, "over_daily_limit", lambda: True)
    turn("88,000")
    assert ledger.get_week(SAT)["entries"]["clayton"]["steps"] == 88000
    turn("put me down for 88k")
    assert "budget" in fake_slack.posts[-1]["text"]


def test_proposal_expired(fake_slack, today, no_model):
    turn("5,000")
    prop = fake_slack.posts[-1]
    pid = json.loads(fake_slack.buttons(prop)[0]["value"])["p"]
    state.take_proposal(pid, "cancelled")
    press(fake_slack, prop, "confirm")
    assert not ledger.get_week(SAT)


# ── week threads ─────────────────────────────────────────────────────────────

def _thread(fake_slack, w):
    th = ledger.week_thread(w)
    return th, next(p for p in fake_slack.posts if p["ts"] == th["ts"])


def test_reply_in_old_week_thread_counts_for_that_week(fake_slack, today, no_model):
    old = date(2026, 12, 5)                                            # Nov 29–Dec 5, entered weeks later
    worker.process({"kind": "open_threads", "key": "o1", "weeks": ["2026-12-01", "2026-12-13"]})
    th, root = _thread(fake_slack, old)
    assert "Nov 29–Dec 5, 2026" in root["text"] and root["thread_ts"] is None and "<@UCLAY>" in root["text"]
    assert ledger.week_thread(SAT)                                     # second week has its own thread
    turn("91,000", thread_ts=th["ts"])
    assert ledger.get_week(old)["entries"]["clayton"]["steps"] == 91000
    assert not (ledger.get_week(SAT) or {}).get("entries")
    assert fake_slack.posts[-1]["thread_ts"] == th["ts"]               # confirmation stays in the thread
    assert not any("also missing" in p["text"] for p in fake_slack.posts)
    assert ":white_check_mark: Clayton 91,000" in fake_slack.updates[-1]["text"]   # root kept current
    turn("80,000", user="UASH", thread_ts=th["ts"])
    result = next(p for p in fake_slack.posts if "wins the week of Nov 29–Dec 5" in p["text"])
    assert result["thread_ts"] == th["ts"] and result["broadcast"]
    assert ledger.get_week(old)["result_post"]["thread_ts"] == th["ts"]
    assert "won the week" in fake_slack.updates[-1]["text"]
    n = len(fake_slack.posts)
    worker.process({"kind": "open_threads", "key": "o2", "weeks": ["2026-12-05"]})   # idempotent
    assert len(fake_slack.posts) == n


def test_thread_reply_with_explicit_week_and_correction(fake_slack, today, monkeypatch):
    worker.process({"kind": "open_threads", "key": "o1", "weeks": ["2026-12-05"]})
    th, _ = _thread(fake_slack, date(2026, 12, 5))
    model_says(monkeypatch, {"intent": "entry", "entries": [
        {"person": "me", "steps_parts": [70000], "week": {"kind": "date", "date": "2026-12-08"}}]})
    turn("70k for the week of 12/6", thread_ts=th["ts"])               # an explicit week still wins
    assert ledger.get_week(date(2026, 12, 12))["entries"]["clayton"]["steps"] == 70000
    model_says(monkeypatch, {"intent": "entry", "entries": [{"person": "me", "steps_parts": [88000],
                                                             "week": {"kind": "latest"}}]})
    turn("mine was 88k", thread_ts=th["ts"])
    assert ledger.get_week(date(2026, 12, 5))["entries"]["clayton"]["steps"] == 88000


def test_screenshot_without_dates_in_thread_uses_thread_week(fake_slack, today, monkeypatch):
    worker.process({"kind": "open_threads", "key": "o1", "weeks": ["2026-12-05"]})
    th, _ = _thread(fake_slack, date(2026, 12, 5))
    monkeypatch.setattr(worker.slack, "download", lambda f, m: b"img")
    monkeypatch.setattr(parse, "read_screenshot", lambda *a, **k: parse.Reading(
        ok=True, steps=90000, week=None, how="weekly total", problem=None, model=None))
    turn("", files=[{"id": "F1", "name": "a.png", "mimetype": "image/png"}], thread_ts=th["ts"])
    p = fake_slack.posts[-1]
    assert "Nov 29–Dec 5" in p["text"] and "this thread's week" in p["text"]


def test_sunday_reminder_opens_thread_and_nudges_reply_in_it(fake_slack, today, no_model):
    today(date(2026, 12, 27))
    worker.process({"kind": "reminder", "key": "r1"})
    th, root = _thread(fake_slack, date(2026, 12, 26))
    assert "Sunday step check" in root["text"] and "Reply in this thread" in root["text"]
    today(date(2026, 12, 28))
    worker.process({"kind": "reminder", "key": "r2"})
    assert fake_slack.posts[-1]["thread_ts"] == th["ts"] and "Still waiting" in fake_slack.posts[-1]["text"]
    turn("85,000", thread_ts=th["ts"])                                 # Monday reply → Dec 20–26
    assert ledger.get_week(date(2026, 12, 26))["entries"]["clayton"]["steps"] == 85000
    assert "Sunday step check" in fake_slack.updates[-1]["text"]       # intro kept on refresh


def test_slash_thread(fake_slack, today):
    worker.process({"kind": "slash", "key": "s1", "text": "thread 2026-12-09", "response_url": "x", "user": "UCLAY"})
    assert "Opened a thread for the week of Dec 6–12, 2026" in fake_slack.responses[-1]
    assert ledger.week_thread(date(2026, 12, 12))
    worker.process({"kind": "slash", "key": "s2", "text": "thread 2026-12-10", "response_url": "x", "user": "UCLAY"})
    assert "already" in fake_slack.responses[-1] and len(fake_slack.posts) == 1
    worker.process({"kind": "slash", "key": "s3", "text": "thread 2027-03-01", "response_url": "x", "user": "UCLAY"})
    assert "isn't over yet" in fake_slack.responses[-1]
