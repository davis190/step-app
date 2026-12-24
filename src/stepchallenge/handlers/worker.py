"""SQS FIFO → Lambda: messages, buttons, slash commands and scheduled reminders, one at a time.

Message flow: screenshot → reader model → a proposal with Save/Cancel (always confirmed). Typed text → a bare
number is parsed by code; anything else by the parser model → entries / question / other. An entry saves at once
(with an Undo button) unless it replaces a different total or looks unusual — then it's a proposal. Whenever a
week gains its last total (or a total changes after the result was posted), the result post is created or
edited in the challenge channel.

Week threads: each week can have one thread in the challenge channel (the Sunday reminder opens it; `/steps
thread <date>` opens one for any past week). A reply in it counts for that week whenever it's sent; its top
message keeps a live status, and the result is posted in it (also sent to the channel).

The EventBridge schedules invoke this function directly with {"kind": "reminder"}; that path only enqueues, so
reminders are processed in the same single message group as everything else.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date

from stepchallenge import (
    apphub_usage,
    feedback_log,
    llm,
    messages,
    parse,
    people,
    state,
    stats_service,
    usage,
)
from stepchallenge.domain import ledger, stats, weeks
from stepchallenge.domain.ledger import LedgerError
from stepchallenge.domain.weeks import WeekError
from stepchallenge.settings import load_config
from stepchallenge.slack import api as slack

log = logging.getLogger()
log.setLevel(logging.INFO)

ME = {"me", "i", "myself", "mine", "self"}


def _tz() -> str:
    return load_config("app")["timezone"]


def today() -> date:
    return weeks.local_today(_tz())


def _reply(msg: dict, text: str, blocks: list | None = None) -> dict:
    root = msg.get("thread_ts") or msg.get("ts") or msg.get("message_ts")
    return slack.post(msg["channel"], text, thread_ts=None if msg.get("im") and not msg.get("thread_ts") else root,
                      blocks=blocks)


def _clean(text: str) -> str:
    text = re.sub(r"<@[A-Z0-9]+>", "", text or "")
    return re.sub(r"\s+", " ", text).strip()


# ── turns ────────────────────────────────────────────────────────────────────

def handle_turn(msg: dict) -> None:
    sender = people.by_slack(msg.get("user"))
    if not sender:
        return
    if feedback_log.handle_turn(msg, sender):      # "@step-challenge log this bug …" → App Hub, no model, no entry
        return
    apphub_usage.event(app="stepchallenge", action="slack_message", slack_user=sender.slack_user_id,
                       slack_team=msg.get("team"))
    t = today()
    tw = ledger.thread_week(msg["channel"], msg.get("thread_ts"))      # a reply in a week's thread
    limits = load_config("app")["limits"]
    images = [f for f in msg.get("files") or [] if parse.image_format(f.get("name") or "", f.get("mimetype"))]
    if images:
        if usage.over_daily_limit():
            _reply(msg, "Today's model budget is used up, so I can't read screenshots until tomorrow — "
                        "type your total instead (e.g. `82,431`).")
            return
        for f in images[: limits["max_files_per_message"]]:
            _screenshot(msg, sender, f, t, limits["max_file_bytes"], tw)
        return
    text = _clean(msg.get("text"))
    if not text:
        return
    ppl = people.all_people()
    if parse.number(text) is None and usage.over_daily_limit():
        _reply(msg, "Today's model budget is used up — type just the number (e.g. `82,431`) and I'll save it.")
        return
    try:
        parsed = parse.parse_text(text, today=t, sender=sender.name, names=[p.name for p in ppl],
                                  person_key=sender.key, slack_user=sender.slack_user_id, thread_week=tw)
    except llm.ModelError:
        log.exception("parser failed")
        _reply(msg, ":warning: I couldn't read that just now. Type just your total (e.g. `82,431`) and "
                    "I'll save it.")
        return
    log.info(json.dumps({"event": "parsed", "intent": parsed.intent, "entries": len(parsed.entries),
                         "model": (parsed.model or {}).get("model_id")}))
    if parsed.intent == "entry":
        apply_entries(msg, sender, parsed.entries, t, source="slack", thread_week=tw)
    elif parsed.intent == "question":
        _reply(msg, answer(parsed.question or "status", parsed.week, t, base=tw))


def _target(name: str, sender: people.Person, ppl: list[people.Person]) -> people.Person | None:
    if name.strip().lower() in ME:
        return sender
    return people.by_name(name, ppl)


def apply_entries(msg: dict, sender: people.Person, entries: list[parse.Entry], t: date, *, source: str,
                  thread_week: date | None = None) -> None:
    ppl = people.all_people()
    changed: set[date] = set()
    latest_for_sender = False
    for i, e in enumerate(entries):
        target = _target(e.person, sender, ppl)
        if not target:
            _reply(msg, f":question: I don't know who “{e.person}” is — I only know "
                        f"{', '.join(p.name for p in ppl)}.")
            continue
        try:
            w = weeks.resolve(e.week, t, base=thread_week)
            ledger.check_steps(e.steps)
        except (WeekError, LedgerError) as err:
            _reply(msg, f":warning: {err}")
            continue
        latest_for_sender |= target.key == sender.key and e.week.get("kind") == "latest" and not thread_week
        cur = ((ledger.get_week(w) or {}).get("entries") or {}).get(target.key)
        before = cur.get("steps") if cur else None
        op = f"{msg['key']}#{i}"
        reasons = []
        if before is not None and before != e.steps:
            reasons.append(f"{target.name} already has *{messages.n(before)}* for that week — replace it?")
        if ledger.unusual(e.steps):
            reasons.append(f"*{messages.n(e.steps)}* is an unusual weekly total — is that right?")
        if reasons:
            _propose(msg, sender, target, w, e.steps, op, source, reasons, parts=e.parts)
            continue
        r = ledger.set_entry(target.key, w, e.steps, source=source, by=sender.key, op=op)
        _saved(msg, sender, target, r)
        if r.changed:
            apphub_usage.event(app="stepchallenge", action="steps_logged", slack_user=sender.slack_user_id,
                               slack_team=msg.get("team"))
        if r.changed:
            changed.add(w)
    if latest_for_sender:
        _gap_hint(msg, sender, t)
    for w in sorted(changed):
        refresh_week(w)


def _saved(msg: dict, sender: people.Person, target: people.Person, r: ledger.Receipt) -> None:
    div = ledger.divisors(weeks.season_of(r.week))[target.key]
    line = messages.saved_line(target.name, r.week, r.steps, div, r.before,
                               by_other=sender.name if sender.key != target.key else None)
    if not r.changed:
        line += " _(already saved)_"
    blocks = [messages.section(line)]
    if r.changed:
        blocks.append(messages.actions(messages.undo_button(r.week, target.key, r.op)))
    _reply(msg, line, blocks)


def _propose(msg: dict, sender, target, w: date, steps: int, op: str, source: str, reasons: list[str],
             parts: list[int] | None = None, note: str | None = None) -> None:
    pid = state.put_proposal({"sender": sender.key, "target": target.key, "week": w.isoformat(), "steps": steps,
                              "op": op, "source": source})
    how = f" ({' + '.join(messages.n(p) for p in parts)})" if parts and len(parts) > 1 else ""
    text = (f"*{target.name}* · week of {weeks.label(w)} · *{messages.n(steps)}* steps{how}\n"
            + "\n".join(reasons) + (f"\n_{note}_" if note else ""))
    _reply(msg, text, messages.proposal_blocks(text, pid))


def _gap_hint(msg: dict, sender: people.Person, t: date) -> None:
    last = weeks.latest_closed(t)
    gaps = ledger.gaps(sender.key, last, weeks.season_of(last))[-3:]
    if gaps:
        ex = gaps[-1]
        _reply(msg, f"_You're also missing {', '.join(weeks.label(g) for g in gaps)} — reply in that week's thread "
                    f"(`/steps thread {weeks.week_start(ex).isoformat()}` opens one) or type "
                    f"`80k for the week of {weeks.week_start(ex).month}/{weeks.week_start(ex).day}`._")


def _screenshot(msg: dict, sender: people.Person, f: dict, t: date, max_bytes: int,
                thread_week: date | None = None) -> None:
    name = f.get("name") or "screenshot"
    try:
        data = slack.download(f, max_bytes)
        reading = parse.read_screenshot(data, parse.image_format(name, f.get("mimetype")), today=t,
                                        person_key=sender.key, slack_user=sender.slack_user_id)
    except slack.SlackError as e:
        _reply(msg, f":warning: I couldn't open {name}: {e}")
        return
    except llm.ModelError:
        log.exception("reader failed")
        _reply(msg, ":warning: I couldn't read that screenshot just now — type your total instead (e.g. `82,431`).")
        return
    log.info(json.dumps({"event": "screenshot", "ok": reading.ok, "how": reading.how,
                         "model": (reading.model or {}).get("model_id")}))
    if not reading.ok:
        extra = f" I read {messages.n(reading.steps)} ({reading.how})." if reading.steps else ""
        _reply(msg, f":frame_with_picture: {reading.problem}{extra} You can type the total instead (e.g. `82,431`).")
        return
    w = reading.week or thread_week or weeks.latest_closed(t)
    if w > weeks.latest_closed(t):
        _reply(msg, f":frame_with_picture: That week ({weeks.label(w)}) isn't over yet — "
                    f"I read {messages.n(reading.steps)} so far.")
        return
    cur = ((ledger.get_week(w) or {}).get("entries") or {}).get(sender.key)
    fallback = "this thread's week" if thread_week else "the latest week"
    reasons = [f"From your screenshot ({reading.how})" + ("" if reading.week else
                                                          f" — no dates on it, so I used {fallback}") + "."]
    if thread_week and reading.week and reading.week != thread_week:
        reasons.append(f"_The screenshot's dates are for {weeks.label(reading.week)}, not this thread's week._")
    if cur and cur.get("steps") != reading.steps:
        reasons.append(f"You already have *{messages.n(cur['steps'])}* for that week — replace it?")
    if ledger.unusual(reading.steps):
        reasons.append("That's an unusual weekly total — double-check it.")
    _propose(msg, sender, sender, w, reading.steps, f"{msg['key']}#img#{f.get('id')}", "screenshot", reasons)


# ── weekly result + week threads ─────────────────────────────────────────────

def refresh_week(w: date) -> None:
    refresh_result(w)
    refresh_thread_root(w)


def refresh_result(w: date) -> None:
    item = ledger.get_week(w) or {}
    post = item.get("result_post")
    ppl = people.all_people()
    if ledger.is_complete(item, [p.key for p in ppl]):
        s = stats_service.season(weeks.season_of(w), today())
        hl = stats.highlights(s, w.isoformat(), {p.key: p.name for p in ppl})
        text, blocks = messages.result_post(s, w.isoformat(), ppl, hl)
        if post:
            slack.update(post["channel"], post["ts"], text, blocks=blocks)
            slack.post(post["channel"], ":pencil2: Result updated after a correction.",
                       thread_ts=post.get("thread_ts") or post["ts"])
        else:
            th = ledger.week_thread(w)
            if th:      # in the week's thread, also shown in the channel
                r = slack.post(th["channel"], text, blocks=blocks, thread_ts=th["ts"], broadcast=True)
                ledger.set_result_post(w, th["channel"], r["ts"], th["ts"])
            else:
                ch = slack.channel("challenge")
                r = slack.post(ch, text, blocks=blocks)
                ledger.set_result_post(w, ch, r["ts"])
    elif post:
        text, blocks = messages.withdrawn_post(w.isoformat(), ledger.missing(w))
        slack.update(post["channel"], post["ts"], text, blocks=blocks)


def _root(w: date, intro: str | None = None) -> tuple[str, list[dict]]:
    item = ledger.get_week(w) or {}
    ppl = people.all_people()
    result = None
    if ledger.is_complete(item, [p.key for p in ppl]):
        s = stats_service.season(weeks.season_of(w), today())
        wk = next(x for x in s["weeks"] if x["week_end"] == w.isoformat())
        who = next((p.name for p in ppl if p.key == wk["winner"]), None)
        result = {"line": f":trophy: {who} won the week — result below." if who else ":handshake: A tie — result below."}
    return messages.week_thread_root(w, ppl, item.get("entries") or {}, result, intro=intro)


def refresh_thread_root(w: date) -> None:
    th = ledger.week_thread(w)
    if th:
        text, blocks = _root(w, th.get("intro"))
        slack.update(th["channel"], th["ts"], text, blocks=blocks)


def open_week_thread(w: date, intro: str | None = None) -> tuple[dict, bool]:
    """The week's thread, posting it if it doesn't exist yet. → (thread, created)"""
    th = ledger.week_thread(w)
    if th:
        return th, False
    ch = slack.channel("challenge")
    text, blocks = _root(w, intro)
    r = slack.post(ch, text, blocks=blocks)
    ledger.set_week_thread(w, ch, r["ts"], intro=intro)
    return ledger.week_thread(w), True


def handle_open_threads(msg: dict) -> None:
    """{"kind": "open_threads", "weeks": ["YYYY-MM-DD", ...]} — any day in each week; oldest first."""
    t = today()
    for d in sorted({weeks.resolve({"kind": "date", "date": x}, t) for x in msg.get("weeks") or []}):
        open_week_thread(d)


# ── questions / slash ────────────────────────────────────────────────────────

def answer(question: str, week_hint: dict | None, t: date, *, base: date | None = None) -> str:
    ppl = people.all_people()
    if question == "help":
        return messages.HELP
    last = weeks.latest_closed(t)
    if question == "week":
        try:
            w = weeks.resolve(week_hint, t, base=base)
        except WeekError as e:
            return f":warning: {e}"
        return messages.week_detail(stats_service.season(weeks.season_of(w), t), w.isoformat(), ppl)
    missing_now = ledger.missing(last)
    if question == "missing":
        gaps = {p.key: ledger.gaps(p.key, last, weeks.season_of(last)) for p in ppl}
        lines = [f"Week of {weeks.label(last)}: " + (f"waiting on {', '.join(p.name for p in missing_now)}"
                                                          if missing_now else "both totals are in.")]
        for p in ppl:
            if gaps[p.key]:
                lines.append(f"{p.name} is also missing {', '.join(weeks.label(g) for g in gaps[p.key])}")
        return "\n".join(lines)
    season = weeks.season_of(last)
    gaps = {p.key: ledger.gaps(p.key, last, season) for p in ppl}
    return messages.status(stats_service.season(season, t), ppl, t, missing_now, gaps)


def handle_slash(msg: dict) -> None:
    apphub_usage.event(app="stepchallenge", action="slash_command", slack_user=msg.get("user"), slack_team=msg.get("team"))
    words = (msg.get("text") or "").strip().split()
    cmd = (words[0].lower() if words else "status")
    t = today()
    hint = None
    if cmd in ("week", "thread"):
        arg = words[1] if len(words) > 1 else ""
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", arg)
        if not m:
            slack.respond(msg["response_url"], f"Usage: `/steps {cmd} 2026-12-13` (any day in the week)")
            return
        hint = {"kind": "date", "date": f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"}
        if cmd == "thread":
            try:
                w = weeks.resolve(hint, t)
            except WeekError as e:
                slack.respond(msg["response_url"], f":warning: {e}")
                return
            _, created = open_week_thread(w)
            slack.respond(msg["response_url"], f":thread: {'Opened' if created else 'There is already'} a thread for "
                                               f"the week of {weeks.label(w, year=True)} in the challenge channel — "
                                               "reply there with each total.")
            return
    elif cmd not in ("status", "missing", "help"):
        cmd = "help"
    slack.respond(msg["response_url"], answer(cmd, hint, t))


# ── buttons ──────────────────────────────────────────────────────────────────

def handle_action(msg: dict) -> None:
    user = people.by_slack(msg.get("user"))
    if not user:
        return
    try:
        value = json.loads(msg.get("value") or "{}")
    except json.JSONDecodeError:
        return
    aid = msg["action_id"]
    if aid in ("confirm", "cancel"):
        p = state.get_proposal(str(value.get("p")))
        if not p:
            slack.update(msg["channel"], msg["message_ts"], "That request expired — enter the total again.")
            return
        if user.key not in (p["sender"], p["target"]):
            slack.ephemeral(msg["channel"], msg["user"], "Only the person who entered it (or it's for) can do that.")
            return
        if not state.take_proposal(str(value.get("p")), "confirmed" if aid == "confirm" else "cancelled"):
            return
        if aid == "cancel":
            slack.update(msg["channel"], msg["message_ts"], f":x: Cancelled — nothing saved. _({user.name})_")
            return
        target = people.get(p["target"])
        w = date.fromisoformat(p["week"])
        try:
            r = ledger.set_entry(p["target"], w, int(p["steps"]), source=p["source"], by=p["sender"], op=p["op"])
        except LedgerError as e:
            slack.update(msg["channel"], msg["message_ts"], f":warning: {e}")
            return
        div = ledger.divisors(weeks.season_of(w))[p["target"]]
        line = messages.saved_line(target.name, w, r.steps, div, r.before,
                                   by_other=(people.get(p["sender"]) or user).name if p["sender"] != p["target"] else None)
        slack.update(msg["channel"], msg["message_ts"], line,
                     blocks=[messages.section(line), messages.actions(messages.undo_button(w, p["target"], r.op))])
        if r.changed:
            refresh_week(w)
        return
    if aid == "undo":
        w = date.fromisoformat(value["w"])
        target = people.get(value["k"])
        try:
            r = ledger.undo(value["k"], w, value["o"], by=user.key, undo_op=f"undo/{value['o']}")
        except LedgerError as e:
            slack.post(msg["channel"], f":warning: {e}", thread_ts=msg.get("thread_ts"))
            return
        now = "removed" if r.steps is None else f"back to {messages.n(r.steps)}"
        line = f":leftwards_arrow_with_hook: Undone — {target.name}'s week of {weeks.label(w)} is {now}."
        slack.update(msg["channel"], msg["message_ts"], line, blocks=[messages.section(line)])
        if r.changed:
            refresh_week(w)


# ── reminders ────────────────────────────────────────────────────────────────

def handle_reminder(msg: dict) -> None:
    t = today()
    cfg = load_config("app").get("reminders") or {}
    is_sunday = t.weekday() == 6
    if not ((is_sunday and cfg.get("sunday", True)) or t.weekday() in (cfg.get("nudge_days") or [])):
        return
    last = weeks.latest_closed(t)
    missing = ledger.missing(last)
    if not missing or not state.claim_once(f"reminder/{t.isoformat()}"):
        return
    if is_sunday:       # the week's thread: its top message is the reminder, and it mentions whoever is missing
        open_week_thread(last, f":athletic_shoe: *Sunday step check — the week of {weeks.label(last, year=True)}*")
        return
    who = " ".join(messages.mention(p) for p in missing)
    text = f":hourglass_flowing_sand: Still waiting on {who} for the week of {weeks.label(last)} — reply here."
    th, _ = open_week_thread(last)
    slack.post(th["channel"], text, thread_ts=th["ts"])


# ── entry point ──────────────────────────────────────────────────────────────

HANDLERS = {"turn": handle_turn, "action": handle_action, "slash": handle_slash, "reminder": handle_reminder,
            "open_threads": handle_open_threads}


def process(msg: dict) -> None:
    key = msg.get("key") or f"{msg['kind']}/{msg.get('id')}"
    if not state.start(key):
        log.info(json.dumps({"event": "skip", "kind": msg.get("kind")}))
        return
    try:
        HANDLERS[msg["kind"]](msg)
    except Exception as e:
        state.fail(key, type(e).__name__)
        raise
    state.finish(key)


def handler(event, _context):
    if "Records" not in event:            # EventBridge schedule → enqueue into the single group
        from stepchallenge.handlers.slack_ingress import enqueue

        key = f"reminder/{today().isoformat()}"
        enqueue({"kind": "reminder", "key": key}, key)
        return {"queued": key}
    for record in event["Records"]:
        process(json.loads(record["body"]))
    return {"ok": True}
