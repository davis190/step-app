"""Every number the dashboard and the Slack posts show. Pure functions over week rows — no I/O, no model.

Weeks count toward records only when complete (every participant entered). Months go by the week-ending date.
Distance is an estimate (≈ 2,000 steps per mile) and is labelled as one wherever it's shown.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from stepchallenge.domain import scoring, weeks

STEPS_PER_MILE = 2000
MILESTONE = 1_000_000


def _week_rows(rows: list[dict], keys: list[str], divs: dict[str, int]) -> list[dict]:
    """Season week rows (sorted) → per-week dicts with scores/winner/margins and running totals."""
    out = []
    rec = {k: 0 for k in keys} | {"ties": 0}
    cum = dict.fromkeys(keys, 0)
    n_entered = dict.fromkeys(keys, 0)
    for r in sorted(rows, key=lambda r: r["week_end"]):
        ents = r.get("entries") or {}
        steps = {k: int(ents[k]["steps"]) for k in keys if k in ents}
        for k, v in steps.items():
            cum[k] += v
            n_entered[k] += 1
        w = {"week_end": r["week_end"], "steps": steps,
             "scores": {k: round(v / divs[k], 4) for k, v in steps.items()},
             "complete": len(steps) == len(keys), "winner": None, "tie": False, "margins": {}}
        if w["complete"]:
            res = scoring.result(steps, {k: divs[k] for k in keys})
            w["winner"], w["tie"], w["margins"] = res.winner, res.tie, res.margins
            if res.tie:
                rec["ties"] += 1
            else:
                rec[res.winner] += 1
        w["record"] = dict(rec)
        w["cum_steps"] = dict(cum)
        w["season_score"] = {k: round(cum[k] / (n_entered[k] * divs[k]), 4) for k in keys if n_entered[k]}
        out.append(w)
    return out


def _streaks(done: list[dict]) -> tuple[dict, dict]:
    """Longest win streak per person, and the current one ({holder, length}; holder None after a tie)."""
    longest: dict[str, dict] = {}
    holder, length, start = None, 0, None
    for w in done:
        if w["winner"] and w["winner"] == holder:
            length += 1
        else:
            holder, length, start = w["winner"], (1 if w["winner"] else 0), w["week_end"]
        if holder and length > longest.get(holder, {}).get("length", 0):
            longest[holder] = {"length": length, "start": start, "end": w["week_end"]}
    return longest, {"holder": holder, "length": length}


def season(year: int, rows: list[dict], divs: dict[str, int], people: list[dict], today: date | None = None) -> dict:
    keys = [p["key"] for p in people]
    ws = _week_rows(rows, keys, divs)
    done = [w for w in ws if w["complete"]]
    longest, current = _streaks(done)
    standings = {}
    for k in keys:
        mine = [w for w in ws if k in w["steps"]]
        steps = [w["steps"][k] for w in mine]
        total = sum(steps)
        n = len(steps)
        won = [w for w in done if w["winner"] == k]
        lost = [w for w in done if w["winner"] and w["winner"] != k]
        best = max(mine, key=lambda w: w["steps"][k], default=None)
        worst = min(mine, key=lambda w: w["steps"][k], default=None)
        goal = [w for w in mine if w["scores"][k] >= scoring.GOAL_SCORE]
        standings[k] = {
            "wins": len(won), "losses": len(lost), "ties": sum(1 for w in done if w["tie"]),
            "weeks": n, "total_steps": total,
            "avg_weekly": round(total / n) if n else None, "avg_daily": round(total / n / 7) if n else None,
            "season_score": round(total / (n * divs[k]), 3) if n else None,
            "goal_weeks": len(goal), "goal_rate": round(len(goal) / n, 3) if n else None,
            "best_week": {"week_end": best["week_end"], "steps": best["steps"][k]} if best else None,
            "worst_week": {"week_end": worst["week_end"], "steps": worst["steps"][k]} if worst else None,
            "avg_margin_won": round(sum(w["margins"][k] for w in won) / len(won)) if won else None,
            "longest_streak": longest.get(k),
            "miles": round(total / STEPS_PER_MILE),
        }
    # pace: average weekly steps × weeks in the season (only for a season still in progress)
    last_week = weeks.latest_closed(date(year, 12, 31))
    n_weeks = len(weeks.weeks_between(date(year, 1, 1), last_week))
    if today and today.year == year:
        for k in keys:
            s = standings[k]
            if s["avg_weekly"]:
                s["projected_total"] = s["total_steps"] + s["avg_weekly"] * max(0, n_weeks - s["weeks"])
    # records
    def _rec(w):
        return {"week_end": w["week_end"], "steps": w["steps"], "scores": w["scores"], "winner": w["winner"],
                "margin": w["margins"].get(w["winner"]) if w["winner"] else 0}
    decided = [w for w in done if w["winner"]]
    gap = lambda w: abs(w["scores"][keys[0]] - w["scores"][keys[1]]) if len(keys) == 2 else 0  # noqa: E731
    records = {
        "biggest_win": _rec(max(decided, key=gap)) if decided else None,
        "closest": _rec(min(done, key=gap)) if done else None,
        "most_combined": _rec(max(done, key=lambda w: sum(w["steps"].values()))) if done else None,
        "fewest_combined": _rec(min(done, key=lambda w: sum(w["steps"].values()))) if done else None,
        "both_hit_goal": sum(1 for w in done if all(s >= scoring.GOAL_SCORE for s in w["scores"].values())),
    }
    # months
    months: dict[str, dict] = {}
    for w in ws:
        m = w["week_end"][:7]
        mo = months.setdefault(m, {"month": m, "wins": dict.fromkeys(keys, 0), "ties": 0,
                                   "steps": dict.fromkeys(keys, 0), "weeks": dict.fromkeys(keys, 0)})
        for k, v in w["steps"].items():
            mo["steps"][k] += v
            mo["weeks"][k] += 1
        if w["complete"]:
            if w["tie"]:
                mo["ties"] += 1
            else:
                mo["wins"][w["winner"]] += 1
    for mo in months.values():
        mo["avg_weekly"] = {k: round(mo["steps"][k] / mo["weeks"][k]) if mo["weeks"][k] else None for k in keys}
    # rolling 4-week average steps
    for i, w in enumerate(ws):
        win = ws[max(0, i - 3): i + 1]
        w["rolling4"] = {k: round(sum(x["steps"][k] for x in win if k in x["steps"])
                                  / max(1, sum(1 for x in win if k in x["steps"]))) for k in keys}
    leader = None
    if done:
        rec = done[-1]["record"]
        top = max(rec[k] for k in keys)
        leaders = [k for k in keys if rec[k] == top]
        leader = leaders[0] if len(leaders) == 1 else None
    return {"year": year, "divisors": divs, "people": people, "weeks": ws, "standings": standings,
            "current_streak": current, "records": records, "months": sorted(months.values(), key=lambda m: m["month"]),
            "leader": leader, "weeks_in_season": n_weeks, "goal_score": scoring.GOAL_SCORE,
            "steps_per_mile": STEPS_PER_MILE}


def all_time(by_season: dict[int, dict]) -> dict:
    """by_season: year → season() output."""
    if not by_season:
        return {"seasons": [], "head_to_head": {}, "total_steps": {}, "yoy": []}
    people = next(iter(by_season.values()))["people"]
    keys = [p["key"] for p in people]
    h2h = dict.fromkeys(keys, 0) | {"ties": 0}
    total = dict.fromkeys(keys, 0)
    best_ever: dict[str, dict] = {}
    streak_ever: dict[str, dict] = {}
    seasons = []
    yoy: dict[int, dict] = defaultdict(dict)
    for year, s in sorted(by_season.items()):
        st = s["standings"]
        for k in keys:
            h2h[k] += st[k]["wins"]
            total[k] += st[k]["total_steps"]
            b = st[k]["best_week"]
            if b and b["steps"] > best_ever.get(k, {}).get("steps", -1):
                best_ever[k] = b
            ls = st[k]["longest_streak"]
            if ls and ls["length"] > streak_ever.get(k, {}).get("length", 0):
                streak_ever[k] = ls
        h2h["ties"] += st[keys[0]]["ties"]
        wins = {k: st[k]["wins"] for k in keys}
        top = max(wins.values()) if wins else 0
        champs = [k for k in keys if wins[k] == top]
        seasons.append({"year": year, "wins": wins, "ties": st[keys[0]]["ties"],
                        "total_steps": {k: st[k]["total_steps"] for k in keys},
                        "season_score": {k: st[k]["season_score"] for k in keys},
                        "weeks": len(s["weeks"]), "leader": champs[0] if len(champs) == 1 else None})
        for i, w in enumerate(s["weeks"], start=1):
            yoy[i][str(year)] = {"week_end": w["week_end"], "steps": w["steps"]}
    return {"people": people, "seasons": seasons, "head_to_head": h2h, "total_steps": total,
            "miles": {k: round(v / STEPS_PER_MILE) for k, v in total.items()},
            "best_week_ever": best_ever, "longest_streak_ever": streak_ever,
            "yoy": [{"week": n, "by_year": v} for n, v in sorted(yoy.items())]}


def highlights(s: dict, week_end: str, names: dict[str, str]) -> list[str]:
    """A few true, code-computed fun facts about one completed week, for the Slack result post."""
    ws = s["weeks"]
    i = next((n for n, w in enumerate(ws) if w["week_end"] == week_end), None)
    if i is None or not ws[i]["complete"]:
        return []
    w = ws[i]
    keys = [p["key"] for p in s["people"]]
    done_before = [x for x in ws[:i] if x["complete"]]
    out = []
    # streaks
    _, cur = _streaks([*done_before, w])
    _, prev = _streaks(done_before)
    if w["winner"] and cur["length"] >= 2:
        out.append(f"{names[w['winner']]}'s {_ordinal(cur['length'])} straight win.")
    if prev["holder"] and prev["length"] >= 3 and prev["holder"] != w["winner"]:
        breaker = names[w["winner"]] if w["winner"] else "A tie"
        out.append(f"{breaker} snaps {names[prev['holder']]}'s {prev['length']}-week streak.")
    # personal bests this season
    for k in keys:
        earlier = [x["steps"][k] for x in ws[:i] if k in x["steps"]]
        if earlier and w["steps"][k] > max(earlier):
            out.append(f"{names[k]}'s best week of {s['year']} ({w['steps'][k]:,}).")
    # closest / biggest margin so far this season
    if len(keys) == 2 and len(done_before) >= 3:
        gap = lambda x: abs(x["scores"][keys[0]] - x["scores"][keys[1]])  # noqa: E731
        if gap(w) < min(gap(x) for x in done_before):
            out.append(f"Closest week of {s['year']} so far.")
        elif w["winner"] and gap(w) > max(gap(x) for x in done_before):
            out.append(f"Biggest blowout of {s['year']} so far.")
    # goals
    hit = [k for k in keys if w["scores"][k] >= scoring.GOAL_SCORE]
    if len(hit) == len(keys):
        out.append("Both of you averaged your daily goal. :tada:")
    # milestones (cumulative season steps crossing a million)
    for k in keys:
        before = ws[i - 1]["cum_steps"][k] if i else 0
        after = w["cum_steps"][k]
        if after // MILESTONE > before // MILESTONE:
            out.append(f"{names[k]} passes {after // MILESTONE} million steps for {s['year']}.")
    return out[:4]


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"
