"""Cognito pre-sign-up trigger: only participants' registered Google emails may create a web login.

Emails are on the PERSON rows in the data table (scripts/setup_people.py) — never in code. Logs carry no email.
"""

from __future__ import annotations

import json
import logging

from stepchallenge import people

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, _context):
    email = ((event.get("request") or {}).get("userAttributes") or {}).get("email")
    if not people.by_email(email):
        log.info(json.dumps({"event": "web_signup_denied", "trigger": event.get("triggerSource")}))
        raise Exception("This account isn't invited.")      # Cognito shows a generic error page
    log.info(json.dumps({"event": "web_signup_allowed", "trigger": event.get("triggerSource")}))
    return event
