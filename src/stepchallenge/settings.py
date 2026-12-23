"""Runtime settings (env vars) and packaged YAML config."""

from __future__ import annotations

import functools
import os
from dataclasses import dataclass
from importlib import resources

import yaml


@dataclass(frozen=True)
class Settings:
    data_bucket: str | None
    data_table: str | None
    events_table: str | None
    work_queue_url: str | None
    ssm_prefix: str
    stage: str

    @property
    def is_aws(self) -> bool:
        return bool(self.data_table)


@functools.cache
def get_settings() -> Settings:
    return Settings(
        data_bucket=os.environ.get("DATA_BUCKET"),
        data_table=os.environ.get("DATA_TABLE"),
        events_table=os.environ.get("EVENTS_TABLE"),
        work_queue_url=os.environ.get("WORK_QUEUE_URL"),
        ssm_prefix=os.environ.get("SSM_PREFIX", "/stepchallenge"),
        stage=os.environ.get("STAGE", "local"),
    )


@functools.cache
def load_config(name: str) -> dict:
    """Load a YAML file packaged under stepchallenge/config/."""
    text = resources.files("stepchallenge.config").joinpath(f"{name}.yaml").read_text()
    return yaml.safe_load(text) or {}


def load_prompt(name: str) -> str:
    return resources.files("stepchallenge.prompts").joinpath(f"{name}.md").read_text()
