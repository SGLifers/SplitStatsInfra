import copy
import json
import unittest
from unittest.mock import Mock

from splitstats.admin import bulk, prepare_links, review, batch_status
from splitstats.api import Api
from splitstats.http import Authorizer
from splitstats.identity import alias_names
from splitstats.model import Problem, digest, name_key
from splitstats.service import Service
from splitstats.store import MemoryStore
from test_service import observation


class IdentityAndAdmin(unittest.TestCase):
    def test_browser_preflight_succeeds_without_authenticating_or_reading_private_data(
        self,
    ):
        auth, service = Mock(), Mock()
        response = Api(service, auth).handle(
            {
                "rawPath": "/v1/stats/admin/auth/start",
                "requestContext": {"http": {"method": "OPTIONS"}},
                "headers": {"origin": "https://sglifers.github.io"},
            }
        )
        self.assertEqual(response["statusCode"], 204)
        self.assertEqual(response["body"], "")
        auth.authenticate.assert_not_called()
        service.public.assert_not_called()

    def setUp(self):
        self.store, self.queue = MemoryStore(), []
        self.service = Service(
            self.store, "guild", self.queue.append, clock=lambda: 1795694400
        )

    def drain(self):
        while self.queue:
            self.service.process(self.queue.pop(0))

    def add(self, name, n=1):
        value = observation(n)
        value["participants"][0]["displayName"] = name
        self.service.receive(value, "host")
        self.drain()

    def link(self, name, discord="123456", job="link", **extra):
        self.service.submit_admin(
            {"action": "link", "discordId": discord, "gameName": name, **extra},
            "admin",
            job,
        )
        self.drain()
        return digest(["guild", discord])[:32]

    def test_full_steam_name_backfills_truncated_match_without_reupload(self):
        full = "cowchaser | discord.gg/sglifers"
        self.add("cowchaser | discord.")
        self.assertEqual(self.service.public("players")["players"][0]["identityStatus"], "unlinked")
        pid = self.link(full)
        self.assertEqual(
            self.service.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )
        self.assertEqual(len(self.store.query("RECEIPTS#guild")), 1)
        self.assertEqual(self.store.get("JOBS#guild", "link")["affectedMatches"], 1)
        self.link(full, job="repeat")
        self.assertEqual(
            self.service.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )
        self.assertEqual(len(self.store.query("PLAYERALIASES#guild#" + pid)), 1)

    def test_shared_twenty_character_prefix_rejects_other_identity(self):
        prefix = "abcdefghijklmnopqrst"
        self.link(prefix + "Alpha")
        self.link(prefix + "Beta", "654321", "collision")
        self.assertEqual(
            self.store.get("JOBS#guild", "collision")["status"], "rejected"
        )
        self.assertEqual(len(self.store.query("PLAYERS#guild")), 1)

    def test_legacy_long_alias_is_reserved_and_can_be_upgraded(self):
        full = "cowchaser | discord.gg/sglifers"
        pid = digest(["guild", "123456"])[:32]
        alias = {"playerId": pid, "spelling": full, "from": None, "to": None}
        self.store.put(
            "PLAYERS#guild",
            pid,
            {"playerId": pid, "discordId": "123456", "displayName": "cowchaser"},
        )
        self.store.put("ALIAS#guild#" + digest(name_key(full)), "legacy", alias)
        self.store.put(
            "PLAYERALIASES#guild#" + pid, digest(name_key(full)) + "#legacy", alias
        )
        self.link("cowchaser | discord." + "other", "654321", "conflict")
        self.assertEqual(self.store.get("JOBS#guild", "conflict")["status"], "rejected")
        self.add("cowchaser | discord.")
        self.link(full, job="upgrade")
        self.assertEqual(
            self.service.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )
        self.assertEqual(len(self.store.query("PLAYERALIASES#guild#" + pid)), 1)

    def test_full_alias_retirement_removes_future_truncated_ownership(self):
        full = "cowchaser | discord.gg/sglifers"
        self.add(full[:20], 1)
        self.add(full[:20], 2)
        pid = self.link(full)
        self.service.submit_admin(
            {
                "action": "alias-remove",
                "discordId": "123456",
                "gameName": full,
                "effectiveTo": "2026-11-26T12:01:55Z",
            },
            "admin",
            "retire",
        )
        self.drain()
        self.assertEqual(
            self.service.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )

    def test_truncate_before_unicode_normalization_and_casefold(self):
        full = "ß" * 20 + "suffix"
        self.assertEqual(alias_names(full)[1], "ß" * 20)
        self.add("ß" * 20)
        pid = self.link(full)
        self.assertEqual(
            self.service.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )
        self.assertEqual(alias_names("😀" * 21)[1], "😀" * 20)

    def test_review_excludes_linked_and_known_bot_names(self):
        self.add("Alice")
        self.assertEqual(
            [v["gameName"] for v in review(self.service)["names"]], ["Alice"]
        )
        self.link("Alice")
        self.assertEqual(review(self.service)["names"], [])
        self.assertEqual(
            review(self.service, include_linked=True)["names"][0]["linkedDiscordIds"],
            ["123456"],
        )

    def test_bulk_preview_never_writes_and_apply_is_idempotent(self):
        self.add("Alice")
        links = [
            {"gameName": "Alice", "discordId": "123456", "displayName": "Discord Alice"}
        ]
        before = copy.deepcopy(self.store.items)
        self.assertTrue(bulk(self.service, links, "admin", "", True)["valid"])
        self.assertEqual(self.store.items, before)
        first = bulk(self.service, links, "admin", "batch")
        self.assertEqual(first, bulk(self.service, links, "admin", "batch"))
        self.drain()
        self.assertEqual(
            batch_status(self.service, "batch")["jobs"][0]["status"], "published"
        )
        self.assertEqual(len(self.store.query("JOBS#guild")), 1)
        with self.assertRaises(Problem):
            bulk(
                self.service,
                [
                    {
                        "gameName": "Other",
                        "discordId": "123456",
                        "displayName": "Discord Alice",
                    }
                ],
                "admin",
                "batch",
            )

    def test_conflicts_inside_batch_prevent_all_writes(self):
        prefix = "abcdefghijklmnopqrst"
        links = [
            {"gameName": prefix + "A", "discordId": "123456"},
            {"gameName": prefix + "B", "discordId": "654321"},
        ]
        result = bulk(self.service, links, "admin", "", True)
        self.assertFalse(result["valid"])
        with self.assertRaises(Problem):
            bulk(self.service, links, "admin", "conflict")
        self.assertEqual(self.store.query("JOBS#guild"), [])

    def test_private_review_and_directory_require_admin_and_never_cache(self):
        auth = Mock()
        auth.authenticate.side_effect = Problem(403, "Admin required.")
        api = Api(self.service, auth)
        for suffix in ("names", "members", "batches/test", "me"):
            event = {
                "rawPath": "/v1/stats/admin/" + suffix,
                "requestContext": {"http": {"method": "GET"}},
                "headers": {},
            }
            result = api.handle(event)
            self.assertEqual(result["statusCode"], 403)
            self.assertEqual(result["headers"]["Cache-Control"], "no-store")
        auth.members.assert_not_called()

    def test_member_selection_is_verified_and_cannot_assign_bots(self):
        auth = Mock()
        auth.member.return_value = {
            "user": {"id": "123456", "username": "alice", "bot": True}
        }
        with self.assertRaises(Problem):
            prepare_links(
                {"links": [{"gameName": "Alice", "discordId": "123456"}]}, auth
            )

    def test_web_login_never_returns_nonadmin_bearer_session(self):
        auth = Authorizer("https://identity.test", "guild", lambda: "bot")
        auth._post_identity = Mock(return_value={"status": "ready", "token": "private"})
        auth.authenticate = Mock(side_effect=Problem(403, "Admin required."))
        with self.assertRaises(Problem):
            auth.poll_login({"requestId": "r" * 43, "verifier": "v" * 64})
        auth.authenticate.assert_called_once_with("Bearer private", admin=True)

    def test_browser_login_requires_json_and_only_forwards_the_pkce_challenge(self):
        auth = Mock()
        auth.start_login.return_value = {
            "requestId": "r" * 43,
            "authorizationUrl": "https://discord.com/oauth2/authorize",
        }
        api = Api(self.service, auth)
        event = {
            "rawPath": "/v1/stats/admin/auth/start",
            "requestContext": {"http": {"method": "POST"}},
            "headers": {},
            "body": json.dumps({"challenge": "c" * 43}),
        }
        self.assertEqual(api.handle(event)["statusCode"], 415)
        auth.start_login.assert_not_called()
        event["headers"]["content-type"] = "application/json"
        response = api.handle(event)
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(response["headers"]["Cache-Control"], "no-store")
        auth.start_login.assert_called_once_with({"challenge": "c" * 43})
