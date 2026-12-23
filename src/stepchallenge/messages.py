"""Slack text and Block Kit — rendered by code from ledger/stats data. No model writes any of this."""

from __future__ import annotations

import json
import math
from datetime import date

from stepchallenge.domain import scoring, weeks
from stepchallenge.settings import load_config


def n(x: int | None) -> str:
    return "—" if x is None else f"{x:,}"


def sc(x: float | None) -> str:
    """Scores are cut, not rounded, to 2 places: 6.998 shows 6.99, so "7.00" always means the goal was met."""
    if x is None:
        return "—"
    return f"{math.floor(round(x * 100, 6)) / 100:.2f}"


def mention(p) -> str:
    return f"<@{p.slack_user_id}>" if getattr(p, "slack_user_id", None) else p.name


def site() -> str:
    return load_config("app").get("site_url", "")


# ── buttons ──────────────────────────────────────────────────────────────────

def button(action_id: str, text: str, value: dict, style: str | None = None) -> dict:
    b = {"type": "button", "action_id": action_id, "text": {"type": "plain_text", "text": text},
         "value": json.dumps(value, separators=(",", ":"))}
    if style:
        b["style"] = style
    return b


def section(text: str) -> dict:
    return {"type": "section", "text": {"type": "mrkdwn", "text": text}}


def context(text: str) -> dict:
    return {"type": "context", "elements": [{"type": "mrkdwn", "text": text}]}


def actions(*buttons: dict) -> dict:
    return {"type": "actions", "elements": list(buttons)}


# ── entries ──────────────────────────────────────────────────────────────────

def saved_line(name: str, w: date, steps: int, divisor: int, before: int | None, *, by_other: str | None = None) -> str:
    s = f":white_check_mark: *{name}* · week of {weeks.label(w)} · *{n(steps)}* steps (score {sc(steps / divisor)})"
    if before is not None:
        s += f" — was {n(before)}"
    if by_other:
        s += f" _(entered by {by_other})_"
    return s


def proposal_blocks(text: str, pid: str) -> list[dict]:
    return [section(text), actions(button("confirm", "Save it", {"p": pid}, "primary"),
                                   button("cancel", "Cancel", {"p": pid}))]


def undo_button(w: date, person: str, op: str) -> dict:
    return button("undo", "Undo", {"w": w.isoformat(), "k": person, "o": op})


# ── weekly result ────────────────────────────────────────────────────────────

def result_post(season: dict, week_end: str, ppl: list, highlights: list[str]) -> tuple[str, list[dict]]:
    names = {p.key: p.name for p in ppl}
    w = next(x for x in season["weeks"] if x["week_end"] == week_end)
    keys = [p.key for p in ppl]
    label = weeks.label(date.fromisoformat(week_end))
    if w["winner"]:
        loser = next(k for k in keys if k != w["winner"])
        head = (f":trophy: *{names[w['winner']]} wins the week of {label}* — "
                f"{sc(w['scores'][w['winner']])} to {sc(w['scores'][loser])}")
    else:
        head = f":handshake: *The week of {label} is a tie* — {sc(w['scores'][keys[0]])} each"
    lines = []
    for k in keys:
        m = w["margins"].get(k, 0)
        tail = f"won by {n(m)} steps" if m > 0 else (f"needed {n(-m)} more" if m < 0 else "dead even")
        goal = " :dart:" if w["scores"][k] >= scoring.GOAL_SCORE else ""
        lines.append(f"• *{names[k]}* {n(w['steps'][k])} steps · score {sc(w['scores'][k])}{goal} · {tail}")
    rec = w["record"]
    record = " – ".join(f"{names[k]} {rec[k]}" for k in keys) + (f" ({rec['ties']} tie{'s' * (rec['ties'] != 1)})"
                                                                  if rec["ties"] else "")
    blocks = [section(head), section("\n".join(lines)), section(f"*{season['year']} season:* {record}")]
    if highlights:
        blocks.append(context("  ·  ".join(highlights)))
    if site():
        blocks.append(context(f"<{site()}|Dashboard> · :dart: = averaged the daily goal"))
    text = f"{head}\n" + "\n".join(lines) + f"\n{season['year']} season: {record}"
    return text, blocks


def week_thread_root(w: date, ppl: list, entries: dict, result: dict | None, *, intro: str | None = None
                     ) -> tuple[str, list[dict]]:
    """The top message of a week's thread. Kept current: who's in, who's missing, the winner."""
    head = intro or f":athletic_shoe: *Steps for the week of {weeks.label(w, year=True)}*"
    how = ("Reply in this thread with your total (e.g. `82,431`) or a Fitbit Week screenshot — "
           "any time, even weeks later.")
    marks = []
    for p in ppl:
        e = entries.get(p.key)
        marks.append(f":white_check_mark: {p.name} {n(e['steps'])}" if e else f":hourglass_flowing_sand: {mention(p)}")
    status = "   ".join(marks)
    if result:
        status += f"\n{result['line']}"
    text = f"{head}\n{how}\n{status}"
    return text, [section(head), context(how), section(status)]


def withdrawn_post(week_end: str, waiting: list) -> tuple[str, list[dict]]:
    t = (f":hourglass: Week of {weeks.label(date.fromisoformat(week_end))}: a total was removed — waiting on "
         f"{', '.join(p.name for p in waiting)}.")
    return t, [section(t)]


# ── status / help ────────────────────────────────────────────────────────────

def status(season: dict, ppl: list, today: date, missing_now: list, gaps: dict[str, list[date]]) -> str:
    names = {p.key: p.name for p in ppl}
    keys = [p.key for p in ppl]
    st = season["standings"]
    out = []
    done = [w for w in season["weeks"] if w["complete"]]
    if done:
        rec = done[-1]["record"]
        lead = season["leader"]
        head = (f"*{names[lead]} leads {season['year']}*" if lead else f"*{season['year']} is all square*")
        rs = " – ".join(str(rec[k]) for k in keys) + (f" – {rec['ties']}" if rec["ties"] else "")
        out.append(f"{head} {rs} ({' – '.join(names[k] for k in keys)}{' – ties' if rec['ties'] else ''})")
        out.append("Season score: " + " · ".join(f"{names[k]} {sc(st[k]['season_score'])}" for k in keys))
        out.append("Steps: " + " · ".join(f"{names[k]} {n(st[k]['total_steps'])}" for k in keys))
        cur = season["current_streak"]
        if cur["holder"] and cur["length"] >= 2:
            out.append(f"Streak: {names[cur['holder']]} has won {cur['length']} straight")
    else:
        out.append(f"*{season['year']}*: no finished weeks yet.")
    last = weeks.latest_closed(today)
    if missing_now:
        out.append(f"Week of {weeks.label(last)}: waiting on {', '.join(p.name for p in missing_now)}")
    else:
        out.append(f"Week of {weeks.label(last)}: both totals are in.")
    for k, gs in gaps.items():
        if gs:
            shown = ", ".join(weeks.label(g) for g in gs[-4:])
            out.append(f"{names[k]} is also missing: {shown}" + (f" (+{len(gs) - 4} more)" if len(gs) > 4 else ""))
    if site():
        out.append(f"<{site()}|Dashboard>")
    return "\n".join(out)


def week_detail(season: dict, week_end: str, ppl: list) -> str:
    names = {p.key: p.name for p in ppl}
    w = next((x for x in season["weeks"] if x["week_end"] == week_end), None)
    label = weeks.label(date.fromisoformat(week_end), year=True)
    if not w:
        return f"Nothing entered for the week of {label}."
    parts = [f"*Week of {label}*"]
    for p in ppl:
        k = p.key
        parts.append(f"• {names[k]}: {n(w['steps'].get(k))}" + (f" (score {sc(w['scores'][k])})" if k in w["scores"] else ""))
    if w["complete"]:
        parts.append(f"Winner: {names[w['winner']]}" if w["winner"] else "A tie.")
    return "\n".join(parts)


HELP = """*How to enter steps*
• Reply in a week's thread with your total (`82,431`, `86.2k`) — it counts for that week, even weeks later.
• Or type it in the channel — it goes to the week that just ended (weeks are Sunday–Saturday, like Fitbit).
• A different week: `80k for the week of 12/13`, `75,000 for two weeks ago`.
• For the other person: `Ashley 80,123`.
• Or post a screenshot of the Fitbit *Week* view — I'll read it and ask you to confirm.
• Fix a total by entering it again (I'll ask before replacing), or press *Undo*.
*Ask me* "what's the score?", "who's missing?", "how did week 12/14 go?"
*Slash command* `/steps status` · `/steps missing` · `/steps week 2026-12-13` · `/steps thread 2026-12-13` (open a week's thread) · `/steps help`
Scores: weekly steps ÷ your daily goal (7.00 = hit it every day on average). Higher score wins."""
