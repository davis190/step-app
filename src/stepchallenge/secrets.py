"""SSM Parameter Store access for secrets and IDs (cached per container). Never log the values."""

from __future__ import annotations

import functools
import os

import boto3

from stepchallenge.settings import get_settings


@functools.cache
def _ssm():
    return boto3.client("ssm")


@functools.cache
def get_secret(name: str) -> str:
    """Return /stepchallenge/<name>. Env var STEPCHALLENGE_<NAME> overrides (local dev / tests)."""
    env_key = "STEPCHALLENGE_" + name.upper().replace("/", "_")
    if env_key in os.environ:
        return os.environ[env_key]
    resp = _ssm().get_parameter(Name=f"{get_settings().ssm_prefix}/{name}", WithDecryption=True)
    return resp["Parameter"]["Value"]


def get_optional(name: str) -> str | None:
    try:
        return get_secret(name)
    except Exception:
        return None
