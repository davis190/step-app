"""Bedrock Converse with one forced tool call → structured output. No agent framework, no memory.

The model only ever reports what a message or screenshot says; code validates every field. Model IDs come from
config/models.yaml; a transient failure (throttle, timeout, unavailable) retries once on the role's fallback.
Logs carry role, model, tokens and latency — never message text or images.
"""

from __future__ import annotations

import functools
import json
import logging
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from stepchallenge import usage
from stepchallenge.settings import load_config

log = logging.getLogger(__name__)
TRANSIENT = {"ThrottlingException", "ServiceUnavailableException", "ModelTimeoutException",
             "ModelNotReadyException", "InternalServerException"}


class ModelError(RuntimeError):
    pass


@functools.cache
def _bedrock():
    return boto3.client("bedrock-runtime", region_name="us-east-1",
                        config=Config(read_timeout=60, retries={"mode": "standard", "max_attempts": 2}))


def role_config(role: str, overrides: dict | None = None) -> dict:
    cfg = dict(load_config("models")["roles"][role])
    if overrides and overrides.get(role):
        cfg["model_id"] = overrides[role]
    return cfg


def call_tool(role: str, system: str, content: list[dict], tool: dict, *, person: str | None = None,
              slack_user: str | None = None, feature: str | None = None, overrides: dict | None = None, client=None) -> tuple[dict, dict]:
    """→ (tool input, meta{model_id, usage, cost_usd, latency_ms}). `tool` = {name, description, schema}."""
    cfg = role_config(role, overrides)
    fallback = None if overrides else (load_config("models").get("fallback") or {}).get(role)
    models = [cfg["model_id"], *([fallback] if fallback and fallback != cfg["model_id"] else [])]
    req = {"system": [{"text": system}], "messages": [{"role": "user", "content": content}],
           "inferenceConfig": {"maxTokens": cfg.get("max_tokens", 800), "temperature": cfg.get("temperature", 0.0)},
           "toolConfig": {"tools": [{"toolSpec": {"name": tool["name"], "description": tool["description"],
                                                  "inputSchema": {"json": tool["schema"]}}}],
                          "toolChoice": {"tool": {"name": tool["name"]}}}}
    br = client or _bedrock()
    last: Exception | None = None
    for mid in models:
        t0 = time.monotonic()
        try:
            resp = br.converse(modelId=mid, **req)
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code")
            last = e
            log.warning(json.dumps({"event": "model_error", "role": role, "model": mid, "code": code}))
            if code in TRANSIENT or code in ("AccessDeniedException", "ResourceNotFoundException"):
                continue
            raise ModelError(code or "model error") from e
        ms = int((time.monotonic() - t0) * 1000)
        meta = {"model_id": mid, "usage": resp.get("usage") or {}, "latency_ms": ms, "fallback": mid != models[0]}
        meta["cost_usd"] = usage.record(role, mid, meta["usage"], person=person, slack_user=slack_user,
                                        feature=feature, latency_ms=ms)
        for block in (resp.get("output") or {}).get("message", {}).get("content", []):
            if "toolUse" in block and block["toolUse"].get("name") == tool["name"]:
                log.info(json.dumps({"event": "model_call", "role": role, "model": mid, "ms": ms,
                                     "in": meta["usage"].get("inputTokens"), "out": meta["usage"].get("outputTokens")}))
                return block["toolUse"].get("input") or {}, meta
        raise ModelError("the model didn't return structured output")
    raise ModelError(f"no model available ({type(last).__name__ if last else 'none'})")
