"""Bugs and ideas → App Hub (apphub_feedback.py: this account's apphub-feedback table + bucket).

Slack: "@step-challenge log this bug …" (or "… log a feature …", "… log this"; in a DM no @ is needed) — caught
before parsing, never sent to a model and never counted as an entry. In a thread, the whole thread is kept
(messages + their files); otherwise just that message. Web: the footer's "Report a problem or idea"
(POST /api/feedback). Logs carry the item id only — never the text.
"""

from __future__ import annotations

import json
import logging

from stepchallenge import apphub_feedback, people
from stepchallenge.slack import api as slack

log = logging.getLogger(__name__)
APP = "stepchallenge"


def wants_log(msg: dict) -> bool:
    text = msg.get("text") or ""
    bot = slack.bot_user_id()
    addressed = msg.get("im") or (bot and f"<@{bot}>" in text)
    return bool(addressed) and apphub_feedback.is_log_request(text)


def from_slack(msg: dict, sender: people.Person) -> str:
    """Store the request (thread or message) and say so in the thread. Returns the item id."""
    channel, ts = msg["channel"], msg["ts"]
    root = msg.get("thread_ts") or ts
    in_thread = root != ts
    try:
        got = slack.get("conversations.replies", channel=channel, ts=root, limit=100)
        messages = got.get("messages") or []
        if not in_thread:
            messages = messages[:1]
    except Exception as e:                 # history unreadable: keep at least the message itself
        log.warning(json.dumps({"event": "feedback_history_failed", "error": type(e).__name__}))
        messages = [{"user": sender.slack_user_id, "text": msg.get("text") or "", "ts": ts, "files": msg.get("files") or []}]
    ctx, files = apphub_feedback.slack_context(None, channel, ts=ts, thread_ts=root if in_thread else None,
                                               messages=messages,
                                               download=lambda f: slack.download(f, apphub_feedback.MAX_FILE_BYTES))
    fid = apphub_feedback.log(app=APP, text=apphub_feedback.request_text(msg.get("text") or ""), source="slack",
                              reporter={"slack": sender.slack_user_id, "slack_team": msg.get("team") or slack.team_id()},
                              context=ctx, files=files)
    log.info(json.dumps({"event": "feedback_logged", "id": fid, "messages": len(ctx["messages"]), "files": len(files)}))
    what = "this thread" if in_thread else "that"
    slack.post(channel, f":memo: Logged {what} as *{fid}* — it's on the list of bugs and ideas to work through.",
               thread_ts=None if msg.get("im") and not msg.get("thread_ts") else root)
    return fid


def handle_turn(msg: dict, sender: people.Person) -> bool:
    """True if this turn was a log request (handled here; the parser never sees it)."""
    if not wants_log(msg):
        return False
    try:
        from_slack(msg, sender)
    except Exception:
        log.exception("feedback log failed")
        slack.post(msg["channel"], ":warning: I couldn't log that just now — try again in a minute.",
                   thread_ts=msg.get("thread_ts") or msg["ts"])
    return True
