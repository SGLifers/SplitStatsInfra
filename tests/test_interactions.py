"""Discord ACKs must not wait for the data service or execute commands inline."""

import base64
import io
import json
import os
import time
import unittest
import urllib.error
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import handler
from splitstats.interactions import accept, deliver


class Interactions(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw().hex()
        self.queue = Mock()
        self.guild = "1532233096571650159"

    def event(self, value, encoded=False, age=0):
        stamp = str(int(time.time()) - age)
        raw = json.dumps(value).encode()
        return {
            "rawPath": "/v1/stats/discord/interactions",
            "requestContext": {"http": {"method": "POST"}},
            "body": base64.b64encode(raw).decode() if encoded else raw.decode(),
            "isBase64Encoded": encoded,
            "headers": {
                "x-signature-timestamp": stamp,
                "x-signature-ed25519": self.key.sign(stamp.encode() + raw).hex(),
                "authorization": "must-not-be-forwarded",
            },
        }

    def command(self):
        return {
            "type": 2,
            "id": "1576334232375001241",
            "application_id": "1574270195906642051",
            "token": "synthetic_interaction_token_123456",
            "guild_id": self.guild,
            "member": {"user": {"id": "694716899136634930"}, "roles": ["admin"]},
            "data": {"name": "stats", "options": [{"name": "aliases"}]},
        }

    def accept(self, event):
        return accept(event, self.public, self.guild, {"admin"}, set(), self.queue)

    def test_cold_ping_never_constructs_service_or_aws_clients(self):
        event = self.event({"type": 1})
        with patch.dict(os.environ, {"DISCORD_PUBLIC_KEY": self.public, "GUILD_ID": self.guild}), patch.object(handler, "components") as components, patch.object(handler, "enqueue_interaction") as enqueue:
            response = handler.api(event, None)
        self.assertEqual(json.loads(response["body"]), {"type": 1})
        components.assert_not_called()
        enqueue.assert_not_called()

    def test_signed_admin_command_is_deferred_privately_without_execution(self):
        event = self.event(self.command(), encoded=True)
        response = self.accept(event)
        self.assertEqual(json.loads(response["body"]), {"type": 5, "data": {"flags": 64}})
        queued = self.queue.call_args.args[0]
        self.assertEqual(queued["kind"], "discord_interaction")
        self.assertEqual(queued["event"]["body"], event["body"])
        self.assertNotIn("authorization", queued["event"]["headers"])

    def test_unsigned_expired_wrong_guild_and_nonadmin_never_enqueue(self):
        invalid = self.event(self.command())
        invalid["headers"]["x-signature-ed25519"] = "0" * 128
        self.assertEqual(self.accept(invalid)["statusCode"], 401)
        self.assertEqual(self.accept(self.event(self.command(), age=301))["statusCode"], 401)
        for field, value in [("guild_id", "other"), ("member", {"user": {"id": "other"}, "roles": []})]:
            command = self.command()
            command[field] = value
            self.assertEqual(self.accept(self.event(command))["statusCode"], 403)
        self.queue.assert_not_called()

    def test_failed_durable_handoff_does_not_acknowledge(self):
        self.queue.side_effect = RuntimeError("synthetic queue failure")
        self.assertEqual(self.accept(self.event(self.command()))["statusCode"], 503)

    def test_disabled_service_rejects_commands_but_still_answers_signed_ping(self):
        response = accept(self.event(self.command()), self.public, self.guild, {"admin"}, set(), self.queue, enabled=False)
        self.assertEqual(response["statusCode"], 503)
        response = accept(self.event({"type": 1}), self.public, self.guild, {"admin"}, set(), self.queue, enabled=False)
        self.assertEqual(json.loads(response["body"]), {"type": 1})
        self.queue.assert_not_called()

    def test_worker_edits_original_ephemeral_reply_without_mentions(self):
        api = Mock()
        api.handle.return_value = {"statusCode": 200, "body": json.dumps({"type": 4, "data": {"content": "No linked aliases.", "flags": 64}})}
        opened = Mock(return_value=io.BytesIO(b"{}"))
        event = self.event(self.command())
        deliver(event, api, opened)
        api.handle.assert_called_once_with(event)
        request = opened.call_args.args[0]
        self.assertEqual(request.method, "PATCH")
        self.assertTrue(request.full_url.endswith("/messages/@original"))
        self.assertEqual(json.loads(request.data), {"content": "No linked aliases.", "allowed_mentions": {"parse": []}})

    def test_expired_callbacks_do_not_execute_and_retry_errors_hide_token(self):
        api = Mock()
        deliver(self.event(self.command(), age=841), api)
        api.handle.assert_not_called()
        api.handle.return_value = {"statusCode": 200, "body": json.dumps({"type": 4, "data": {"content": "Done"}})}
        opened = Mock(side_effect=urllib.error.HTTPError("https://discord.com/secret-token", 500, "failed", {}, None))
        with self.assertRaisesRegex(RuntimeError, "Discord command reply needs retry") as error:
            deliver(self.event(self.command()), api, opened)
        self.assertNotIn("secret-token", str(error.exception))

    def test_worker_dispatches_interactions_without_treating_them_as_match_jobs(self):
        service, api = Mock(), Mock()
        event = self.event(self.command())
        record = {"messageId": "command", "body": json.dumps({"kind": "discord_interaction", "event": event})}
        with patch.object(handler, "components", return_value=(service, api)), patch("splitstats.interactions.deliver") as delivered:
            response = handler.worker({"Records": [record]}, None)
        self.assertEqual(response, {"batchItemFailures": []})
        delivered.assert_called_once_with(event, api)
        service.process.assert_not_called()
