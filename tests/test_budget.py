import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from splitstats.store import MemoryStore
from budget_guard import Guard
from importlib.util import spec_from_file_location, module_from_spec

spec = spec_from_file_location(
    "control", Path(__file__).resolve().parents[1] / "scripts/budget-control.py"
)
control = module_from_spec(spec)
spec.loader.exec_module(control)


class Budget(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.gateway = Mock()
        self.functions = Mock()
        self.gateway.get_route.return_value = {"AuthorizationType": "AWS_IAM"}
        self.functions.get_event_source_mapping.return_value = {"State": "Disabled"}
        self.guard = Guard(
            self.store, self.gateway, self.functions, "api", "route", "mapping", "topic"
        )

    def test_signed_topic_pause_reconcile_manual_resume_and_duplicate_notification(
        self,
    ):
        event = {
            "Records": [
                {
                    "EventSource": "aws:sns",
                    "Sns": {"TopicArn": "topic", "MessageId": "notice-1"},
                }
            ]
        }
        self.guard.handle(event)
        self.assertTrue(self.store.get("CONTROL#BUDGET")["paused"])
        self.functions.update_event_source_mapping.assert_called_with(
            UUID="mapping", Enabled=False
        )
        with self.assertRaises(ValueError):
            self.guard.handle({"action": "resume"})
        self.guard.handle({"action": "resume", "acknowledgeBudgetOverrun": True})
        self.assertFalse(self.store.get("CONTROL#BUDGET")["paused"])
        self.guard.handle(event)
        self.assertFalse(self.store.get("CONTROL#BUDGET")["paused"])

    def test_partial_pause_is_latched_and_both_controls_attempted(self):
        self.gateway.update_route.side_effect = RuntimeError("unavailable")
        with self.assertRaises(RuntimeError):
            self.guard.handle({"action": "pause"})
        self.assertTrue(self.store.get("CONTROL#BUDGET")["paused"])
        self.functions.update_event_source_mapping.assert_called()
        self.gateway.update_route.side_effect = None
        self.guard.handle({"action": "reconcile"})
        self.gateway.update_route.assert_called_with(
            ApiId="api", RouteId="route", AuthorizationType="AWS_IAM"
        )

    def test_wrong_topic_cannot_pause(self):
        with self.assertRaises(ValueError):
            self.guard.handle(
                {
                    "Records": [
                        {
                            "EventSource": "aws:sns",
                            "Sns": {"TopicArn": "other", "MessageId": "id"},
                        }
                    ]
                }
            )
        self.assertIsNone(self.store.get("CONTROL#BUDGET"))

    def test_failed_resume_repauses_and_retains_data(self):
        self.store.put("PRIVATE", "META", {"preserved": True})
        self.guard.handle({"action": "pause"})
        self.functions.update_event_source_mapping.side_effect = RuntimeError("busy")
        with self.assertRaises(RuntimeError):
            self.guard.handle({"action": "resume", "acknowledgeBudgetOverrun": True})
        self.assertTrue(self.store.get("CONTROL#BUDGET")["paused"])
        self.assertTrue(self.store.get("PRIVATE")["preserved"])

    def test_operator_resume_failure_attempts_to_pause_both_services(self):
        client = Mock()
        calls = []

        def invoke(**kwargs):
            command = json.loads(kwargs["Payload"])["action"]
            calls.append((kwargs["FunctionName"], command))
            if kwargs["FunctionName"] == "stats" and command == "resume":
                raise RuntimeError("failed")
            return {"Payload": io.BytesIO(b"{}")}

        client.invoke.side_effect = invoke
        with self.assertRaises(RuntimeError):
            control.coordinate(client, ["sharing", "stats"], "resume", True)
        self.assertIn(("sharing", "pause"), calls)
        self.assertIn(("stats", "pause"), calls)

    def test_latch_failure_still_blocks_api_and_queue(self):
        original = self.store.put

        def fail_latch(pk, sk, value, **kwargs):
            if pk == "CONTROL#BUDGET":
                raise RuntimeError("storage unavailable")
            return original(pk, sk, value, **kwargs)

        self.store.put = fail_latch
        with self.assertRaises(RuntimeError):
            self.guard.handle({"action": "pause"})
        self.gateway.update_route.assert_called_with(
            ApiId="api", RouteId="route", AuthorizationType="AWS_IAM"
        )
        self.functions.update_event_source_mapping.assert_called_with(
            UUID="mapping", Enabled=False
        )

    def test_initial_pause_is_reconciled_and_disabled_service_stays_disabled_on_resume(
        self,
    ):
        self.guard.initial_paused = True
        self.guard.enabled = False
        self.guard.handle({"action": "reconcile"})
        self.gateway.update_route.assert_called()
        self.guard.handle({"action": "resume", "acknowledgeBudgetOverrun": True})
        self.functions.update_event_source_mapping.assert_called_with(
            UUID="mapping", Enabled=False
        )
