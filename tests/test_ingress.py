import hashlib
import hmac
import json
import time

import pytest

from stepchallenge.handlers import slack_ingress as ing


@pytest.fixture
def queued(monkeypatch, fake_slack):
    out = []
    monkeypatch.setattr(ing, "enqueue", lambda msg, dedup: out.append(msg))
    monkeypatch.setenv("STEPCHALLENGE_SLACK_SIGNING_SECRET", "s3cret")
    from stepchallenge import secrets

    secrets.get_secret.cache_clear()
    return out


def _signed(body: str, secret="s3cret", ctype="application/json"):
    ts = str(int(time.time()))
    sig = "v0=" + hmac.new(secret.encode(), f"v0:{ts}:{body}".encode(), hashlib.sha256).hexdigest()
    return {"headers": {"X-Slack-Request-Timestamp": ts, "X-Slack-Signature": sig, "Content-Type": ctype},
            "body": body}


def _event(**ev):
    base = {"type": "message", "channel": "CCHAL", "user": "UCLAY", "ts": "1.1", "text": "82,431"}
    return json.dumps({"type": "event_callback", "team_id": "T1", "event": {**base, **ev}})


def test_bad_signature(queued):
    e = _signed(_event(), secret="wrong")
    assert ing.handler(e, None)["statusCode"] == 401 and not queued


def test_accepts_participant_in_channel_once(queued):
    assert ing.handler(_signed(_event()), None)["statusCode"] == 200
    assert ing.handler(_signed(_event()), None)["statusCode"] == 200       # Slack retry
    assert len(queued) == 1 and queued[0]["kind"] == "turn" and queued[0]["user"] == "UCLAY"


@pytest.mark.parametrize("ev", [
    {"channel": "COTHER"}, {"user": "USTRANGER"}, {"bot_id": "B1"}, {"subtype": "message_changed"},
    {"user": "UBOT"},
])
def test_ignores(queued, ev):
    ing.handler(_signed(_event(**ev)), None)
    assert not queued


def test_dm_and_file_share(queued):
    ing.handler(_signed(_event(channel="D1", channel_type="im", ts="2.2")), None)
    ing.handler(_signed(_event(subtype="file_share", ts="3.3", files=[{"id": "F1", "name": "a.png"}])), None)
    assert [m["im"] for m in queued] == [True, False] and queued[1]["files"][0]["id"] == "F1"


def test_url_verification(queued):
    r = ing.handler(_signed(json.dumps({"type": "url_verification", "challenge": "abc"})), None)
    assert json.loads(r["body"]) == {"challenge": "abc"}


def test_not_configured_is_401_not_500(monkeypatch, fake_slack):
    from stepchallenge import secrets

    monkeypatch.delenv("STEPCHALLENGE_SLACK_SIGNING_SECRET", raising=False)
    secrets.get_secret.cache_clear()
    monkeypatch.setattr(secrets, "_ssm", lambda: (_ for _ in ()).throw(RuntimeError("no ssm")))
    assert ing.handler(_signed(_event()), None)["statusCode"] == 401
