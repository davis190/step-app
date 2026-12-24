"""App Hub: "@bot log this bug" never reaches the parser or the ledger; activity events never break a turn."""
import json

from stepchallenge import apphub_feedback, apphub_signin, apphub_usage, feedback_log
from stepchallenge.domain import ledger
from stepchallenge.handlers import web_api
from stepchallenge.slack import api as slack_api
from tests.test_worker import no_model, turn  # noqa: F401 — shared fixture


def test_log_request_is_stored_not_parsed(fake_slack, today, no_model, monkeypatch):  # noqa: F811
    logged = []
    monkeypatch.setattr(slack_api, "get", lambda *a, **k: {"messages": [{"user": "UCLAY", "text": "x", "ts": "1.0"}]})
    monkeypatch.setattr(apphub_feedback, "log", lambda **kw: logged.append(kw) or "FB-TEST01")
    turn("<@UBOT> log this bug: the chart says 88,000 twice")
    assert logged and logged[0]["app"] == "stepchallenge" and logged[0]["source"] == "slack"
    assert logged[0]["reporter"] == {"slack": "UCLAY", "slack_team": "T1"}
    assert "FB-TEST01" in fake_slack.posts[-1]["text"]
    assert not ledger.seasons()                                   # the 88,000 was not saved as an entry


def test_plain_messages_are_not_log_requests(fake_slack):
    assert not feedback_log.wants_log({"text": "log this bug", "channel": "CCHAL"})            # no @ in a channel
    assert feedback_log.wants_log({"text": "log this bug: x", "im": True})
    assert not feedback_log.wants_log({"text": "<@UBOT> 82,000", "channel": "CCHAL"})


def test_turns_send_activity(fake_slack, today, no_model, monkeypatch):  # noqa: F811
    sent = []
    monkeypatch.setattr(apphub_usage, "event", lambda **kw: sent.append(kw["action"]))
    turn("88,000", team="T1")
    assert sent == ["slack_message", "steps_logged"]


def test_web_feedback(monkeypatch):
    got = []
    monkeypatch.setattr(apphub_feedback, "web_submit", lambda **kw: got.append(kw) or "FB-WEB001")
    ev = {"rawPath": "/api/feedback", "body": json.dumps({"text": "hi"}),
          "requestContext": {"http": {"method": "POST"},
                             "authorizer": {"jwt": {"claims": {"email": "c@example.com", "email_verified": "true"}}}}}
    r = web_api.handler(ev, None)
    assert r["statusCode"] == 200 and json.loads(r["body"]) == {"id": "FB-WEB001"}
    assert got[0]["app"] == "stepchallenge" and got[0]["email"] == "c@example.com"


def test_signin_trigger_returns_event_even_when_sending_fails(monkeypatch):
    monkeypatch.setenv("APPHUB_APP", "stepchallenge")
    monkeypatch.delenv("APPHUB_USAGE", raising=False)

    def boom(*a):
        raise RuntimeError("down")
    monkeypatch.setattr(apphub_signin, "_send", boom)
    e = {"triggerSource": "TokenGeneration_HostedAuth", "request": {"userAttributes": {"email": "a@example.test"}},
         "response": {}}
    assert apphub_signin.handler(e, None) is e
