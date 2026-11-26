"""Latched statistics cutoff subscribed to the existing account budget topic."""

import json
import os
import time
import uuid
from splitstats.model import Problem
from splitstats.store import AwsStore


class Guard:
    def __init__(
        self,
        store,
        gateway,
        functions,
        api_id,
        route_id,
        mapping,
        topic,
        enabled=True,
        initial_paused=False,
    ):
        self.store, self.gateway, self.functions = store, gateway, functions
        self.api_id, self.route_id, self.mapping, self.topic = (
            api_id,
            route_id,
            mapping,
            topic,
        )
        self.enabled, self.initial_paused = enabled, initial_paused

    def state(self):
        return self.store.get("CONTROL#BUDGET") or {
            "paused": self.initial_paused,
            "notifications": [],
        }

    def status(self):
        state = self.state()
        return {
            **state,
            "configuredEnabled": self.enabled,
            "apiBlocked": self.gateway.get_route(
                ApiId=self.api_id, RouteId=self.route_id
            ).get("AuthorizationType")
            == "AWS_IAM",
            "queueDisabled": self.functions.get_event_source_mapping(UUID=self.mapping)[
                "State"
            ]
            == "Disabled",
        }

    def enforce(self, paused):
        failures = []
        for operation in (
            lambda: self.gateway.update_route(
                ApiId=self.api_id,
                RouteId=self.route_id,
                AuthorizationType="AWS_IAM" if paused else "NONE",
            ),
            lambda: self.functions.update_event_source_mapping(
                UUID=self.mapping, Enabled=not paused and self.enabled
            ),
        ):
            try:
                operation()
            except Exception:
                failures.append("control")
        if failures:
            raise RuntimeError("Statistics budget controls need reconciliation.")

    def pause(self, reason, notification=None):
        state = self.store.get("CONTROL#BUDGET") or {"notifications": []}
        seen = state.get("notifications", [])
        if notification in seen:
            if state.get("paused"):
                self.enforce(True)
            return self.status()
        if notification:
            seen.append(notification)
        failures = []
        try:
            self.store.put(
                "CONTROL#BUDGET",
                "META",
                {
                    "paused": True,
                    "reason": reason,
                    "changedAt": int(time.time()),
                    "notifications": seen[-256:],
                },
            )
        except Exception:
            failures.append("latch")
        try:
            self.enforce(True)
        except Exception:
            failures.append("controls")
        if failures:
            raise RuntimeError(
                "Statistics cutoff incomplete; retry and inspect guard alarms."
            )
        return self.status()

    def handle(self, event):
        if event.get("action") == "status" and "Records" not in event:
            return self.status()
        with self.store.lock("budget"):
            if "Records" in event:
                records = event["Records"]
                if not records or any(
                    r.get("EventSource") != "aws:sns"
                    or r.get("Sns", {}).get("TopicArn") != self.topic
                    or not isinstance(r.get("Sns", {}).get("MessageId"), str)
                    for r in records
                ):
                    raise ValueError("Unexpected budget notification source.")
                for r in records:
                    self.pause("monthly-budget-exceeded", r["Sns"]["MessageId"])
                return self.status()
            action = event.get("action")
            if action == "pause":
                return self.pause("operator-pause")
            if action == "reconcile":
                if self.state().get("paused"):
                    self.enforce(True)
                return {"reconciled": True}
            if action == "resume":
                if event.get("acknowledgeBudgetOverrun") is not True:
                    raise ValueError("Resume requires acknowledgeBudgetOverrun=true.")
                previous = self.store.get("CONTROL#BUDGET") or {"notifications": []}
                try:
                    self.enforce(False)
                    self.store.put(
                        "CONTROL#BUDGET",
                        "META",
                        {
                            **previous,
                            "paused": False,
                            "reason": "operator-resume",
                            "changedAt": int(time.time()),
                        },
                    )
                except Exception:
                    self.pause("resume-failed")
                    raise
                return self.status()
            raise ValueError("Unknown budget action.")


def handler(event, context):
    import boto3
    from botocore.config import Config

    config = Config(
        connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 1}
    )
    store = AwsStore(
        boto3.resource("dynamodb", config=config).Table(os.environ["STATE_TABLE"]),
        os.environ["ARCHIVE_BUCKET"],
        boto3.client("s3", config=config),
    )
    return Guard(
        store,
        boto3.client("apigatewayv2", config=config),
        boto3.client("lambda", config=config),
        os.environ["API_ID"],
        os.environ["API_ROUTE_ID"],
        os.environ["MAPPING_UUID"],
        os.environ["BUDGET_TOPIC_ARN"],
        os.environ.get("STATISTICS_ENABLED", "false") == "true",
        os.environ.get("INITIAL_PAUSED", "false") == "true",
    ).handle(event)
