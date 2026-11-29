import json
import unittest
from unittest.mock import Mock, patch

import handler
from splitstats.model import Problem


class WorkerRetryTests(unittest.TestCase):
    def run_worker(self, service, context=None):
        record = {"messageId": "queue-message", "body": json.dumps({"id": "observation"})}
        with patch.object(handler, "components", return_value=(service, Mock())), patch.object(handler.time, "sleep") as sleep:
            result = handler.worker({"Records": [record]}, context)
        return result, sleep

    def test_log_and_scoreboard_contention_retries_same_message(self):
        service = Mock()
        service.process.side_effect = [Problem(503, "Index is busy."), Problem(503, "Index is busy."), None]
        result, sleep = self.run_worker(service)
        self.assertEqual(result, {"batchItemFailures": []})
        self.assertEqual(service.process.call_count, 3)
        self.assertTrue(all(call.args == ({"id": "observation"},) for call in service.process.call_args_list))
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2])

    def test_persistent_lock_returns_partial_batch_failure_after_bound(self):
        service = Mock()
        service.process.side_effect = Problem(503, "Index is busy.")
        result, sleep = self.run_worker(service)
        self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "queue-message"}]})
        self.assertEqual(service.process.call_count, 6)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2, 4, 8, 8])

    def test_other_failures_and_low_time_return_to_queue_without_retry(self):
        for error, context in [(Problem(403, "Statistics paused."), None), (Problem(503, "Unavailable."), None),
                               (RuntimeError("storage failed"), None), (Problem(503, "Index is busy."), Mock(get_remaining_time_in_millis=lambda: 10000))]:
            with self.subTest(error=str(error)):
                service = Mock()
                service.process.side_effect = error
                result, sleep = self.run_worker(service, context)
                self.assertEqual(result, {"batchItemFailures": [{"itemIdentifier": "queue-message"}]})
                self.assertEqual(service.process.call_count, 1)
                sleep.assert_not_called()
