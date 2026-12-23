"""Shared by scripts: point the app at the deployed tables (stack outputs) unless DATA_TABLE is already set."""

from __future__ import annotations

import os

import boto3

STACK = os.environ.get("APP_STACK", "stepchallenge-prod")


def use_stack() -> None:
    if os.environ.get("DATA_TABLE"):
        return
    cf = boto3.client("cloudformation")
    outs = {o["OutputKey"]: o["OutputValue"] for o in cf.describe_stacks(StackName=STACK)["Stacks"][0]["Outputs"]}
    os.environ["DATA_TABLE"] = outs["DataTableName"]
    os.environ["EVENTS_TABLE"] = outs["EventsTableName"]
