from __future__ import annotations

import os
from datetime import date

import pytest

for k in ("DATA_TABLE", "EVENTS_TABLE", "DATA_BUCKET", "WORK_QUEUE_URL"):
    os.environ.pop(k, None)
os.environ["APPHUB_USAGE"] = "off"

from stepchallenge import db, people  # noqa: E402
from stepchallenge.slack import api as slack_api  # noqa: E402

CLAYTON = people.Person(key="clayton", name="Clayton", slack_user_id="UCLAY", emails=("c@example.com",),
                        divisor=12000, order=0)
ASHLEY = people.Person(key="ashley", name="Ashley", slack_user_id="UASH", emails=("a@example.com",),
                       divisor=10500, order=1)


class FakeSlack:
    def __init__(self):
        self.posts: list[dict] = []
        self.updates: list[dict] = []
        self.ephemerals: list[dict] = []
        self.responses: list[str] = []
        self.files: dict[str, bytes] = {}
        self._ts = 1000

    def post(self, channel, text, *, thread_ts=None, blocks=None, broadcast=False):
        self._ts += 1
        ts = f"{self._ts}.0001"
        self.posts.append({"channel": channel, "text": text, "thread_ts": thread_ts, "blocks": blocks, "ts": ts,
                           "broadcast": broadcast})
        return {"ts": ts}

    def update(self, channel, ts, text, *, blocks=None):
        self.updates.append({"channel": channel, "ts": ts, "text": text, "blocks": blocks})
        return {}

    def ephemeral(self, channel, user, text, thread_ts=None):
        self.ephemerals.append({"channel": channel, "user": user, "text": text})

    def respond(self, url, text, **_):
        self.responses.append(text)

    def download(self, f, max_bytes):
        return self.files.get(f["id"], b"img")

    def channel(self, role):
        return {"challenge": "CCHAL", "ops": "COPS"}[role]

    def team_id(self):
        return "T1"

    def bot_user_id(self):
        return "UBOT"

    def buttons(self, post):
        out = []
        for b in post.get("blocks") or []:
            if b.get("type") == "actions":
                out += b["elements"]
        return out


@pytest.fixture(autouse=True)
def mem():
    db.reset_memory()
    people.put(CLAYTON)
    people.put(ASHLEY)
    yield
    db.reset_memory()


@pytest.fixture
def fake_slack(monkeypatch):
    fs = FakeSlack()
    for name in ("post", "update", "ephemeral", "respond", "download", "channel", "team_id", "bot_user_id"):
        monkeypatch.setattr(slack_api, name, getattr(fs, name))
    return fs


@pytest.fixture
def today(monkeypatch):
    """Freeze 'today' for the worker (default Monday 2026-12-22)."""
    from stepchallenge.handlers import worker

    box = {"d": date(2026, 12, 22)}
    monkeypatch.setattr(worker, "today", lambda: box["d"])

    def set_(d):
        box["d"] = d
    return set_
