from datetime import date

import pytest

from stepchallenge.domain import ledger, scoring, stats, weeks
from stepchallenge.domain.ledger import LedgerError
from stepchallenge.domain.weeks import WeekError

SAT = date(2026, 12, 19)   # week Sun Dec 13 – Sat Dec 19


def test_week_end_and_latest():
    assert weeks.week_end(date(2026, 12, 13)) == SAT          # Sunday starts the week
    assert weeks.week_end(date(2026, 12, 16)) == SAT
    assert weeks.week_end(SAT) == SAT
    assert weeks.week_start(SAT) == date(2026, 12, 13)
    assert weeks.latest_closed(date(2026, 12, 20)) == SAT       # Sunday → yesterday's week (reminder day)
    assert weeks.latest_closed(date(2026, 12, 22)) == SAT       # Tuesday
    assert weeks.latest_closed(SAT) == SAT                      # Saturday night counts for that week
    assert weeks.latest_closed(date(2026, 12, 18)) == date(2026, 12, 12)
    # the sheet's Sun Dec 28, 2025 row = Dec 21–27 → 2025; its Sun Jan 4, 2026 row = Dec 28–Jan 3 → 2026
    assert weeks.season_of(date(2025, 12, 27)) == 2025 and weeks.season_of(date(2026, 1, 3)) == 2026


def test_labels():
    assert weeks.label(SAT) == "Dec 13–19"
    assert weeks.label(date(2026, 12, 5)) == "Nov 29–Dec 5"
    assert weeks.label(SAT, year=True) == "Dec 13–19, 2026"
    assert weeks.label(date(2026, 1, 3)) == "Dec 28, 2025–Jan 3, 2026"


def test_resolve():
    t = date(2026, 12, 23)
    assert weeks.resolve(None, t) == SAT
    assert weeks.resolve({"kind": "weeks_ago", "weeks_ago": 1}, t) == date(2026, 12, 12)
    assert weeks.resolve({"kind": "date", "date": "2026-12-13"}, t) == SAT                  # "week of 12/13"
    assert weeks.resolve({"kind": "date", "date": "2026-12-19"}, t) == SAT                  # "week ending 12/19"
    assert weeks.resolve({"kind": "date", "date": "2026-12-10"}, t) == date(2026, 12, 12)   # any day in the week
    with pytest.raises(WeekError):
        weeks.resolve({"kind": "date", "date": "2026-12-20"}, t)                            # this week: not over
    with pytest.raises(WeekError):
        weeks.resolve({"kind": "date", "date": "nope"}, t)


def test_scoring_matches_sheet():
    # 2026-01-04 row: Clayton 52,664 / 12,000 vs Ashley 63,898 / 10,500
    r = scoring.result({"clayton": 52664, "ashley": 63898}, {"clayton": 12000, "ashley": 10500})
    assert r.winner == "ashley"
    assert round(r.scores["clayton"], 4) == 4.3887 and round(r.scores["ashley"], 4) == 6.0855
    assert r.margins["ashley"] == round((63898 / 10500 - 52664 / 12000) * 10500)   # sheet column G
    assert r.margins["clayton"] == round((52664 / 12000 - 63898 / 10500) * 12000)  # fixed: 12,000 not 12,500
    assert r.margins["clayton"] < 0 < r.margins["ashley"]


def test_tie_is_exact():
    r = scoring.result({"clayton": 84000, "ashley": 73500}, {"clayton": 12000, "ashley": 10500})
    assert r.tie and r.winner is None and r.margins == {"clayton": 0, "ashley": 0}


def test_set_entry_idempotent_and_undo():
    r1 = ledger.set_entry("clayton", SAT, 80000, source="slack", by="clayton", op="a")
    assert r1.changed and r1.before is None and not r1.complete
    assert not ledger.set_entry("clayton", SAT, 80000, source="slack", by="clayton", op="a").changed  # redelivery
    r2 = ledger.set_entry("clayton", SAT, 85000, source="slack", by="clayton", op="b")
    assert r2.before == 80000
    u = ledger.undo("clayton", SAT, "b", by="clayton", undo_op="undo/b")
    assert u.steps == 80000
    with pytest.raises(LedgerError):
        ledger.undo("clayton", SAT, "b", by="clayton", undo_op="undo/other")      # 85,000 is no longer current
    assert ledger.undo("clayton", SAT, "a", by="clayton", undo_op="undo/a").steps is None
    assert ledger.get_week(SAT)["entries"] == {}


def test_entry_limits_and_unknown_person():
    with pytest.raises(LedgerError):
        ledger.set_entry("clayton", date(2026, 12, 20), 80000, source="slack", by="clayton", op="x")  # Sunday
    with pytest.raises(LedgerError):
        ledger.set_entry("clayton", SAT, 900_000, source="slack", by="clayton", op="x")
    with pytest.raises(LedgerError):
        ledger.set_entry("bob", SAT, 80000, source="slack", by="clayton", op="x")
    assert ledger.unusual(5000) and ledger.unusual(300_000) and not ledger.unusual(80000)


def test_divisors_frozen_per_season():
    ledger.set_entry("clayton", SAT, 80000, source="slack", by="clayton", op="a")
    assert ledger.divisors(2026) == {"clayton": 12000, "ashley": 10500}
    ledger.set_divisors(2027, {"clayton": 12500, "ashley": 11000})
    assert ledger.divisors(2027)["clayton"] == 12500 and ledger.divisors(2026)["clayton"] == 12000


def test_gaps_start_at_first_entered_week():
    for w in (date(2026, 11, 28), date(2026, 12, 5)):
        ledger.set_entry("ashley", w, 70000, source="t", by="ashley", op=f"a{w}")
    ledger.set_entry("clayton", date(2026, 11, 28), 70000, source="t", by="clayton", op="c")
    assert ledger.gaps("clayton", SAT, 2026) == [date(2026, 12, 5), date(2026, 12, 12)]
    assert ledger.gaps("ashley", SAT, 2026) == [date(2026, 12, 12)]


PEOPLE = [{"key": "clayton", "name": "Clayton"}, {"key": "ashley", "name": "Ashley"}]
DIVS = {"clayton": 12000, "ashley": 10500}


def _rows(pairs, start=date(2026, 1, 3)):
    from datetime import timedelta

    out = []
    for i, (c, a) in enumerate(pairs):
        ents = {}
        if c is not None:
            ents["clayton"] = {"steps": c}
        if a is not None:
            ents["ashley"] = {"steps": a}
        out.append({"week_end": (start + timedelta(weeks=i)).isoformat(), "entries": ents})
    return out


def test_season_stats():
    rows = _rows([(90000, 70000), (90000, 70000), (90000, 70000), (60000, 90000), (84000, 73500), (80000, None)])
    s = stats.season(2026, rows, DIVS, PEOPLE, date(2026, 2, 20))
    st = s["standings"]
    assert (st["clayton"]["wins"], st["ashley"]["wins"], st["clayton"]["ties"]) == (3, 1, 1)
    assert st["clayton"]["weeks"] == 6 and st["ashley"]["weeks"] == 5
    assert st["clayton"]["longest_streak"]["length"] == 3
    assert s["current_streak"] == {"holder": None, "length": 0}                  # last complete week was a tie
    assert s["weeks"][-1]["complete"] is False and s["weeks"][-1]["record"]["clayton"] == 3
    assert st["clayton"]["total_steps"] == 494000
    assert st["clayton"]["season_score"] == round(494000 / (6 * 12000), 3)
    assert st["clayton"]["goal_weeks"] == 4                                       # 90k ×3 + 84k (exactly 7.0)
    assert s["records"]["closest"]["week_end"] == rows[4]["week_end"]
    assert s["leader"] == "clayton"
    assert "projected_total" in st["clayton"]
    assert s["months"][0]["month"] == "2026-01" and s["months"][0]["wins"]["clayton"] == 3


def test_highlights():
    rows = _rows([(90000, 70000), (91000, 70000), (95000, 70000), (60000, 100000)])
    names = {"clayton": "Clayton", "ashley": "Ashley"}
    s = stats.season(2026, rows, DIVS, PEOPLE)
    assert "Clayton's 3rd straight win." in stats.highlights(s, rows[2]["week_end"], names)
    hl = stats.highlights(s, rows[3]["week_end"], names)
    assert "Ashley snaps Clayton's 3-week streak." in hl
    assert "Ashley's best week of 2026 (100,000)." in hl


def test_all_time():
    a = stats.season(2025, _rows([(90000, 70000)], date(2025, 1, 4)), DIVS, PEOPLE)
    b = stats.season(2026, _rows([(60000, 90000), (90000, 70000)]), DIVS, PEOPLE)
    t = stats.all_time({2025: a, 2026: b})
    assert t["head_to_head"] == {"clayton": 2, "ashley": 1, "ties": 0}
    assert t["yoy"][0]["by_year"]["2025"]["steps"]["clayton"] == 90000
    assert [x["year"] for x in t["seasons"]] == [2025, 2026]


def test_scores_display_cut_not_rounded():
    from stepchallenge.messages import sc

    assert sc(83977 / 12000) == "6.99"          # 6.998 — not a goal week, never shows 7.00
    assert sc(7.0) == "7.00" and sc(84000 / 12000) == "7.00" and sc(9.675) == "9.67" and sc(None) == "—"
