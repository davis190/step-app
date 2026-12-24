"""API Gateway → Lambda: Slack Events API, interactivity (buttons) and the /steps slash command.

Within Slack's 3-second window: verify the HMAC on the raw body, accept only the workspace's participants in the
challenge channel (or a DM with the bot), claim the event key in DynamoDB, then enqueue to SQS FIFO. Everything
goes to ONE message group so entries, confirmations and result posts are processed strictly in order — the
volume is a handful of messages a week. Acknowledge only after the queue accepted the work; if enqueueing fails,
release the claim and return 500 so Slack retries. Logs never contain message text.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import json
import logging
import urllib.parse

import boto3

from stepchallenge import people, state
from stepchallenge.secrets import get_optional
from stepchallenge.settings import get_settings
from stepchallenge.slack import api as slack
from stepchallenge.slack.verify import verify_signature

log = logging.getLogger()
log.setLevel(logging.INFO)
GROUP = "challenge"
ACCEPTED_SUBTYPES = {None, "file_share", "thread_broadcast"}
ACTIONS = {"confirm", "cancel", "undo"}


@functools.cache
def _sqs():
    return boto3.client("sqs")


def _resp(status: int, body: dict | str = "") -> dict:
    if isinstance(body, dict):
        return {"statusCode": status, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}
    return {"statusCode": status, "body": body}


def enqueue(msg: dict, dedup: str) -> None:
    _sqs().send_message(QueueUrl=get_settings().work_queue_url, MessageBody=json.dumps(msg),
                        MessageGroupId=GROUP, MessageDeduplicationId=hashlib.sha256(dedup.encode()).hexdigest())


def _files(ev: dict) -> list[dict]:
    keep = ("id", "name", "mimetype", "size", "url_private_download", "url_private")
    return [{k: f.get(k) for k in keep} for f in ev.get("files") or []][:5]


def accept_message(ev: dict, team: str | None) -> tuple[bool, str]:
    """Pure policy: is this a message the bot should read? (reason for logs)"""
    if ev.get("type") != "message":
        return False, "not a message"
    if team != slack.team_id():
        return False, "other workspace"
    if ev.get("bot_id") or ev.get("subtype") not in ACCEPTED_SUBTYPES:
        return False, "bot or edit/system subtype"
    if ev.get("user") == slack.bot_user_id():
        return False, "own message"
    if not people.by_slack(ev.get("user")):
        return False, "not a participant"
    if ev.get("channel_type") == "im":
        return True, "dm"
    if ev.get("channel") != slack.channel("challenge"):
        return False, "other channel"
    return True, "challenge channel"


def handle_event_callback(payload: dict) -> dict:
    ev = payload.get("event") or {}
    ok, reason = accept_message(ev, payload.get("team_id"))
    if not ok:
        log.info(json.dumps({"event": "ignored", "reason": reason}))
        return _resp(200)
    key = f"{payload.get('team_id')}/{ev['channel']}/{ev['ts']}"
    if not state.claim_new(key, {"channel": ev["channel"], "ts": ev["ts"], "n_files": len(ev.get("files") or [])}):
        log.info(json.dumps({"event": "duplicate"}))
        return _resp(200)
    msg = {"kind": "turn", "key": key, "channel": ev["channel"], "ts": ev["ts"], "thread_ts": ev.get("thread_ts"),
           "text": ev.get("text") or "", "files": _files(ev), "user": ev["user"],
           "im": ev.get("channel_type") == "im", "team": payload.get("team_id")}
    try:
        enqueue(msg, key)
    except Exception:
        log.exception("enqueue failed")
        state.release(key)
        return _resp(500, "retry")
    log.info(json.dumps({"event": "queued", "reason": reason}))
    return _resp(200)


def handle_interaction(payload: dict) -> dict:
    user = (payload.get("user") or {}).get("id")
    team = (payload.get("team") or {}).get("id") or (payload.get("user") or {}).get("team_id")
    if payload.get("type") != "block_actions" or team != slack.team_id() or not people.by_slack(user):
        log.info(json.dumps({"event": "ignored_action"}))
        return _resp(200)
    channel = (payload.get("channel") or {}).get("id") or (payload.get("container") or {}).get("channel_id")
    message = payload.get("message") or {}
    msg_ts = message.get("ts") or (payload.get("container") or {}).get("message_ts")
    for a in payload.get("actions") or []:
        if a.get("action_id") not in ACTIONS:
            continue
        key = f"{team}/{channel}/{msg_ts}/action/{a.get('action_id')}/{a.get('action_ts')}"
        if not state.claim_new(key, {"channel": channel, "action": a.get("action_id")}):
            continue
        msg = {"kind": "action", "key": key, "channel": channel, "message_ts": msg_ts,
               "thread_ts": message.get("thread_ts") or msg_ts, "action_id": a["action_id"],
               "value": a.get("value") or "{}", "user": user}
        try:
            enqueue(msg, key)
        except Exception:
            log.exception("enqueue failed")
            state.release(key)
            return _resp(500, "retry")
    return _resp(200)


def handle_slash(form: dict) -> dict:
    if form.get("team_id") != slack.team_id() or not people.by_slack(form.get("user_id")):
        return _resp(200, {"response_type": "ephemeral", "text": "This step challenge is private."})
    key = f"slash/{form.get('trigger_id') or form.get('response_url')}"
    enqueue({"kind": "slash", "key": key, "text": form.get("text", ""), "channel": form.get("channel_id"),
             "response_url": form.get("response_url"), "user": form.get("user_id"), "team": form.get("team_id")}, key)
    return _resp(200)


def handler(event, _context):
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode()
    secret = get_optional("slack/signing_secret")
    if not secret:                      # not set up yet (README step 5) — refuse without raising (no alarm)
        log.warning("slack signing secret not configured")
        return _resp(401, "not configured")
    if not verify_signature(secret, headers.get("x-slack-request-timestamp"), body, headers.get("x-slack-signature")):
        log.warning("bad slack signature")
        return _resp(401, "invalid signature")
    if headers.get("content-type", "").startswith("application/json"):
        payload = json.loads(body)
        if payload.get("type") == "url_verification":
            return _resp(200, {"challenge": payload["challenge"]})
        if payload.get("type") == "event_callback":
            return handle_event_callback(payload)
        return _resp(200)
    form = dict(urllib.parse.parse_qsl(body))
    if "payload" in form:
        return handle_interaction(json.loads(form["payload"]))
    if "command" in form:
        return handle_slash(form)
    return _resp(400, "unsupported request")
