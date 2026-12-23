"""Minimal Slack Web API client (bot token from SSM). Honors 429 Retry-After."""

from __future__ import annotations

import functools
import logging
import time

import httpx

from stepchallenge.secrets import get_optional, get_secret
from stepchallenge.settings import load_config

log = logging.getLogger(__name__)
_http = httpx.Client(base_url="https://slack.com/api", timeout=15)


class SlackError(RuntimeError):
    def __init__(self, msg: str, code: str | None = None):
        super().__init__(msg)
        self.code = code


def _request(verb: str, method: str, attempts: int = 3, **kw) -> dict:
    token = get_secret("slack/bot_token")
    for i in range(attempts):
        resp = _http.request(verb, f"/{method}", headers={"Authorization": f"Bearer {token}"}, **kw)
        if resp.status_code == 429 and i < attempts - 1:
            time.sleep(min(int(resp.headers.get("Retry-After", "1")), 20))
            continue
        resp.raise_for_status()
        data = resp.json()
        if not data.get("ok"):
            raise SlackError(f"{method}: {data.get('error')}", data.get("error"))
        return data
    raise SlackError(f"{method}: rate limited", "ratelimited")


def call(method: str, **payload) -> dict:
    return _request("POST", method, json=payload)


def get(method: str, **params) -> dict:
    return _request("GET", method, params=params)


@functools.cache
def team_id() -> str:
    return get_secret("slack/team_id")


@functools.cache
def bot_user_id() -> str | None:
    return get_optional("slack/bot_user_id") or call("auth.test").get("user_id")


@functools.cache
def _channels_by_name() -> dict[str, str]:
    out, cursor = {}, None
    while True:
        params = {"types": "private_channel,public_channel", "limit": 500, "exclude_archived": "true"}
        if cursor:
            params["cursor"] = cursor
        data = get("conversations.list", **params)
        out.update({c["name"]: c["id"] for c in data.get("channels", [])})
        cursor = (data.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            return out


@functools.cache
def channel(role: str) -> str:
    """'challenge' | 'ops' → channel id. SSM slack/channel/<role> wins; else looked up by the configured name."""
    cid = get_optional(f"slack/channel/{role}")
    if cid:
        return cid
    name = load_config("app")["channels"][role]
    cid = _channels_by_name().get(name)
    if not cid:
        raise SlackError(f"channel #{name} not found (create it and /invite the bot)", "channel_not_found")
    return cid


def post(channel_id: str, text: str, *, thread_ts: str | None = None, blocks: list | None = None,
         broadcast: bool = False) -> dict:
    payload = {"channel": channel_id, "text": text, "unfurl_links": False, "unfurl_media": False}
    if thread_ts:
        payload["thread_ts"] = thread_ts
        if broadcast:
            payload["reply_broadcast"] = True       # thread reply that also shows in the channel
    if blocks:
        payload["blocks"] = blocks
    return call("chat.postMessage", **payload)


def update(channel_id: str, ts: str, text: str, *, blocks: list | None = None) -> dict:
    return call("chat.update", channel=channel_id, ts=ts, text=text, blocks=blocks or [])


def ephemeral(channel_id: str, user: str, text: str, thread_ts: str | None = None) -> None:
    payload = {"channel": channel_id, "user": user, "text": text}
    if thread_ts:
        payload["thread_ts"] = thread_ts
    call("chat.postEphemeral", **payload)


def react(channel_id: str, ts: str, name: str) -> None:
    try:
        call("reactions.add", channel=channel_id, timestamp=ts, name=name)
    except SlackError as e:
        if e.code != "already_reacted":
            log.warning("reaction failed: %s", e.code)


def respond(response_url: str, text: str, *, ephemeral_: bool = True, blocks: list | None = None) -> None:
    """Slash-command reply via its response_url (only hooks.slack.com)."""
    if not response_url.startswith("https://hooks.slack.com/"):
        raise SlackError("bad response_url", "bad_response_url")
    body = {"response_type": "ephemeral" if ephemeral_ else "in_channel", "text": text}
    if blocks:
        body["blocks"] = blocks
    httpx.post(response_url, json=body, timeout=10).raise_for_status()


def download(file: dict, max_bytes: int) -> bytes:
    """Slack-hosted file via bearer token. Only files.slack.com URLs — never send the token elsewhere."""
    url = file.get("url_private_download") or file.get("url_private") or ""
    if not url.startswith("https://files.slack.com/"):
        raise SlackError("file is not hosted by Slack", "bad_file_url")
    if (file.get("size") or 0) > max_bytes:
        raise SlackError(f"{file.get('name')}: too large", "too_large")
    token = get_secret("slack/bot_token")
    buf = bytearray()
    with httpx.stream("GET", url, headers={"Authorization": f"Bearer {token}"}, follow_redirects=False,
                      timeout=30) as r:
        if r.status_code != 200:
            raise SlackError(f"{file.get('name')}: download failed (HTTP {r.status_code})", "download_failed")
        if r.headers.get("content-type", "").startswith("text/html"):
            raise SlackError(f"{file.get('name')}: download returned a login page (files:read scope?)",
                             "download_failed")
        for chunk in r.iter_bytes():
            buf += chunk
            if len(buf) > max_bytes:
                raise SlackError(f"{file.get('name')}: too large", "too_large")
    return bytes(buf)


def notify_ops(text: str) -> None:
    """Best-effort post to the ops channel; never raises."""
    try:
        post(channel("ops"), text)
    except Exception:
        log.exception("could not post to ops channel")
