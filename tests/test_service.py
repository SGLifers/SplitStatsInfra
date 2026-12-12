import copy
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from splitstats.model import Problem, consolidate, validate, digest
from splitstats.store import MemoryStore, AwsStore
from splitstats.service import Service
from splitstats.api import Api


def observation(n=1):
    return {
        "schemaVersion": 1,
        "observationId": f"obs-{n}",
        "matchKey": {
            "collectorId": "collector",
            "sourceGenerationId": "generation",
            "matchStartOffset": n * 100,
        },
        "source": "game_log",
        "sourceRevision": 1,
        "startedAt": f"2026-11-26T12:{n%60:02d}:00Z",
        "endedAt": f"2026-11-26T12:{n%60:02d}:50Z",
        "clockStatus": "verified",
        "completion": "complete",
        "sourceRole": "server",
        "mode": {"family": "domination", "rulesScope": "unknown"},
        "map": "Abyss",
        "participants": [
            {"id": "p1", "displayName": "Alice", "isBot": False},
            {"id": "p2", "displayName": "Robot", "isBot": True},
        ],
        "rounds": [
            {
                "ordinal": 1,
                "outcome": "Experience.Outcome.Winner",
                "winners": ["Team_0"],
                "scores": [
                    {"label": "Team_0", "kind": "team", "value": 100},
                    {"label": "Team_1", "kind": "team", "value": 80},
                ],
            }
        ],
        "medals": [{"position": n, "code": "MD_Defender", "participantId": "p1"}],
    }


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.queue = []
        self.s = Service(
            self.store, "guild", self.queue.append, clock=lambda: 1795694400
        )

    def drain(self):
        while self.queue:
            self.s.process(self.queue.pop(0))

    def add(self, value):
        self.s.receive(value, "host")
        self.drain()

    def link(self, name="Alice", discord="123456", jid="link-1", **extras):
        self.s.submit_admin(
            {"action": "link", "discordId": discord, "gameName": name, **extras},
            "admin",
            jid,
        )
        self.drain()
        return digest(["guild", discord])[:32]

    def test_backfill_totals_latest_ten_bot_exclusion_and_repeat(self):
        for n in range(1, 13):
            self.add(observation(n))
        pid = self.link()
        self.link("Robot", "987654", "link-robot")
        profile = self.s.public("players/" + pid)
        self.assertEqual(profile["totals"]["totals"]["matches"], 12)
        self.assertEqual(profile["totals"]["totals"]["medals.total"], 12)
        recent = self.s.public("players/" + pid + "/matches")["matches"]
        self.assertEqual(len(recent), 10)
        self.assertEqual(recent[0]["endedAt"], "2026-11-26T12:12:50+00:00")
        self.assertEqual(
            len(self.s.public("modes/community~domination~unknown/matches")["matches"]),
            10,
        )
        board = self.s.public("leaderboards")["rows"]
        self.assertEqual(len(board), 1)
        self.assertEqual(board[0]["playerId"], pid)
        self.add(observation(1))
        self.s.process({"kind": "observation", "id": "obs-1"})
        self.assertEqual(
            self.s.public("players/" + pid)["totals"]["totals"]["matches"], 12
        )
        self.assertEqual(self.s.reconcile(), 0)

    def test_late_enrichment_is_replacement_not_addition_and_conflict_unknown(self):
        pid = self.link()
        self.add(observation())
        enriched = observation()
        enriched.update(observationId="ocr", source="scoreboard", rounds=[], medals=[])
        enriched["participants"][0]["metrics"] = {
            "combat.kills": 10,
            "combat.deaths": 2,
            "combat.damage": 0,
        }
        self.add(enriched)
        self.add(enriched)
        p = self.s.public("players/" + pid)["totals"]
        self.assertEqual(p["totals"]["combat.kills"], 10)
        self.assertEqual(p["totals"]["matches"], 1)
        mem = copy.deepcopy(enriched)
        mem.update(observationId="memory", source="game_memory")
        mem["participants"][0]["metrics"]["combat.kills"] = 12
        self.add(mem)
        p = self.s.public("players/" + pid)["totals"]
        self.assertEqual(p["coverage"]["combat.kills"], 0)
        self.assertEqual(p["pairMatches"], 0)
        self.assertEqual(p["totals"]["combat.damage"], 0)
        self.assertEqual(p["coverage"]["combat.damage"], 1)

    def test_enrichment_before_base_and_canonical_revision_replacement(self):
        pid = self.link()
        enriched = observation()
        enriched.update(observationId="ocr", source="scoreboard", rounds=[], medals=[])
        enriched["participants"][0]["metrics"] = {"combat.kills": 3}
        self.add(enriched)
        self.assertEqual(self.s.receipt("ocr", "host")["status"], "received")
        self.add(observation())
        self.assertEqual(self.s.receipt("ocr", "host")["status"], "published")
        enriched.update(observationId="ocr2", sourceRevision=2)
        enriched["participants"][0]["metrics"]["combat.kills"] = 5
        self.add(enriched)
        self.assertEqual(
            self.s.public("players/" + pid)["totals"]["totals"]["combat.kills"], 5
        )

    def test_ambiguous_names_alias_collision_and_no_network_identifiers(self):
        v = observation()
        v["participants"].append({"id": "p3", "displayName": "Alice", "isBot": False})
        self.add(v)
        pid = self.link()
        rows = self.s.public("leaderboards")["rows"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["identityBasis"] == "match_participant" for r in rows))
        self.assertNotIn(pid, [r["playerId"] for r in rows])
        self.link("Alice", "777777", "collision")
        self.assertEqual(
            self.store.get("JOBS#guild", "collision")["status"], "rejected"
        )
        v = observation(2)
        v["peer"] = "EOS:secret"
        with self.assertRaises(Problem):
            validate(v)

    def test_effective_interval_and_rename_preserve_profile(self):
        self.add(observation())
        pid = self.link(effectiveFrom="2026-11-27T00:00:00Z")
        rows = self.s.public("leaderboards")["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["identityStatus"], "unlinked")
        self.assertNotEqual(rows[0]["playerId"], pid)
        self.link("Other Name", "123456", "other-alias")
        self.assertEqual(self.store.get("PLAYERS#guild", pid)["displayName"], "Other Name")

    def test_retry_after_partial_index_failure_repairs_without_double_count(self):
        pid = self.link()
        original = self.s._publish
        self.s._publish = lambda *args: (_ for _ in ()).throw(
            RuntimeError("simulated crash")
        )
        self.s.receive(observation(), "host")
        with self.assertRaises(RuntimeError):
            self.drain()
        self.s._publish = original
        self.s.reconcile()
        self.drain()
        self.assertEqual(
            self.s.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )

    def test_publication_retry_keeps_completed_scopes_and_index_checkpoint(self):
        pid = self.link()
        original = self.s._publish
        published = []
        def fail_second_scope(scope, players, *caches):
            if published:
                raise RuntimeError("simulated timeout after first scope")
            original(scope, players, *caches)
            published.append(scope)
        self.s._publish = fail_second_scope
        self.s.receive(observation(), "host")
        with self.assertRaises(RuntimeError):
            self.drain()
        receipt = self.store.get("RECEIPTS#guild", "obs-1")
        self.assertIn("indexedRevision", receipt)
        self.assertEqual(receipt["status"], "processing")
        self.assertNotIn(published[0], dict(self.store.query("DIRTY#guild")))
        resumed = []
        def publish(scope, players, *caches):
            resumed.append(scope)
            return original(scope, players, *caches)
        self.s._publish = publish
        self.s._index = lambda *args, **kwargs: self.fail("Committed indexing was repeated")
        self.s.reconcile()
        self.drain()
        self.assertNotIn(published[0], resumed)
        self.assertEqual(self.s.receipt("obs-1", "host")["status"], "published")
        self.assertFalse(self.store.query("DIRTY#guild"))
        self.assertEqual(self.s.public("players/" + pid)["totals"]["totals"]["matches"], 1)

    def test_terminal_duplicates_do_not_contend_for_index_lease(self):
        self.add(observation())
        self.store.put("PENDING#guild", "obs-1", {"kind": "observation", "id": "obs-1"})
        original = self.store.lock
        self.store.lock = lambda *_: self.fail("A completed duplicate acquired the index lease")
        try:
            self.assertEqual(self.s.process({"kind":"observation", "id":"obs-1"})["status"], "published")
            self.assertIsNone(self.store.get("PENDING#guild", "obs-1"))
        finally:
            self.store.lock = original
        self.s.initial_paused = True
        with self.assertRaises(Problem):
            self.s.process({"kind":"observation", "id":"obs-1"})

    def test_incomplete_client_no_outcome_and_authority_loss_never_rank(self):
        pid = self.link()
        for n, update in enumerate(
            [
                {"completion": "incomplete"},
                {"sourceRole": "client"},
                {"rounds": []},
                {"authorityLost": True},
            ],
            1,
        ):
            value = observation(n)
            value.update(update)
            self.add(value)
        self.assertEqual(self.s.public("leaderboards")["rows"], [])

    def test_intake_conflict_collector_binding_and_pause(self):
        self.add(observation())
        v = observation()
        v["map"] = "Other"
        with self.assertRaises(Problem):
            self.s.receive(v, "host")
        with self.assertRaises(Problem):
            self.s.receive(observation(2), "other-host")
        self.store.put("CONTROL#BUDGET", "META", {"paused": True})
        with self.assertRaises(Problem):
            self.s.receive(observation(2), "host")
        self.assertEqual(self.s.reconcile(), 0)

    def test_invalid_numbers_and_source_revision_conflict(self):
        v = observation()
        v["participants"][0]["metrics"] = {"combat.kills": True}
        v["source"] = "scoreboard"
        with self.assertRaises(Problem):
            validate(v)
        v = observation()
        other = copy.deepcopy(v)
        other["map"] = "Other"
        with self.assertRaises(Problem):
            consolidate([v, other])

    def test_manual_resolution_and_alias_retirement_rebuild_history(self):
        from splitstats.model import match_id

        value = observation()
        value["participants"].append(
            {"id": "p3", "displayName": "Alice", "isBot": False}
        )
        self.add(value)
        pid = self.link()
        self.s.submit_admin(
            {
                "action": "resolve",
                "discordId": "123456",
                "matchId": match_id(value),
                "participantId": "p1",
            },
            "admin",
            "resolve-1",
        )
        self.drain()
        self.assertEqual(
            self.s.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )
        self.add(observation(2))
        self.s.submit_admin(
            {
                "action": "alias-remove",
                "discordId": "123456",
                "gameName": "Alice",
                "effectiveTo": "2026-11-26T12:01:55Z",
            },
            "admin",
            "retire-1",
        )
        self.drain()
        self.assertEqual(
            self.s.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )
        self.assertEqual(
            len(self.s.public("players/" + pid + "/matches")["matches"]), 1
        )

    def test_backfill_batches_keep_public_snapshot_until_finished(self):
        for n in range(1, 13):
            self.add(observation(n))
        before = self.s.public("leaderboards")
        self.s.submit_admin(
            {"action": "link", "discordId": "123456", "gameName": "Alice"},
            "admin",
            "batch",
        )
        self.s.process(self.queue.pop(0))
        self.assertEqual(self.store.get("JOBS#guild", "batch")["affectedMatches"], 8)
        self.assertEqual(self.s.public("leaderboards"), before)
        self.drain()
        self.assertEqual(self.s.public("leaderboards")["rows"][0]["value"], 12)
        self.assertEqual(self.store.query("REBUILD#guild"), [])

    def test_ambiguous_medal_is_missing_instead_of_zero(self):
        value = observation()
        value["medals"][0].update(participantId=None, displayName="Alice")
        pid = self.link()
        self.add(value)
        profile = self.s.public("players/" + pid)
        self.assertEqual(profile["totals"]["totals"]["matches"], 1)
        self.assertEqual(profile["totals"]["coverage"].get("medals.total", 0), 0)

    def test_enrichment_metadata_and_human_identity_are_conservative(self):
        value = observation()
        value["participants"][0]["isBot"] = None
        enriched = copy.deepcopy(value)
        enriched.update(
            observationId="memory", source="game_memory", rounds=[], medals=[]
        )
        enriched["participants"][0]["isBot"] = False
        enriched["mode"]["family"] = "koth"
        match = consolidate([value, enriched])
        self.assertEqual(match["mode"]["family"], "unknown")
        self.assertIs(match["participants"][0]["isBot"], False)
        enriched["scope"] = "tournament#wrong"
        with self.assertRaises(Problem):
            consolidate([value, enriched])


class Auth:
    admin_ids = {"admin"}
    admin_roles = {"role"}

    def authenticate(self, value, admin=False):
        if value != "Bearer valid":
            raise Problem(401, "Unauthorized.")
        return "admin" if admin else "host"


class ApiTests(ServiceTests):
    def event(self, path, method="GET", body=None, headers=None, query=None):
        return {
            "rawPath": path,
            "requestContext": {"http": {"method": method}},
            "headers": headers or {},
            "body": json.dumps(body) if body is not None else "",
            "queryStringParameters": query,
        }

    def test_public_history_cannot_be_paginated_or_addressed_by_id(self):
        self.add(observation())
        pid = self.link()
        api = Api(self.s, Auth())
        r = api.handle(
            self.event("/v1/stats/players/" + pid + "/matches", query={"cursor": "10"})
        )
        self.assertEqual(r["statusCode"], 400)
        self.assertEqual(
            api.handle(self.event("/v1/stats/matches/any"))["statusCode"], 404
        )
        r = api.handle(self.event("/v1/stats/players/" + pid))
        self.assertNotIn("discordId", r["body"])
        self.assertNotIn("path", r["body"])

    def test_unauthorized_missing_idempotency_and_receipt_ownership(self):
        api = Api(self.s, Auth())
        v = observation()
        self.assertEqual(
            api.handle(
                self.event(
                    "/v1/stats/observations",
                    "POST",
                    v,
                    {"content-type": "application/json"},
                )
            )["statusCode"],
            401,
        )
        self.assertEqual(
            api.handle(
                self.event(
                    "/v1/stats/observations",
                    "POST",
                    v,
                    {
                        "content-type": "application/json",
                        "authorization": "Bearer valid",
                    },
                )
            )["statusCode"],
            400,
        )
        r = api.handle(
            self.event(
                "/v1/stats/observations",
                "POST",
                v,
                {
                    "content-type": "application/json",
                    "authorization": "Bearer valid",
                    "idempotency-key": v["observationId"],
                },
            )
        )
        self.assertEqual(r["statusCode"], 202)

    def test_signed_discord_commands_replay_and_wrong_guild(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
        api = Api(self.s, Auth(), public, clock=lambda: 1000)
        v = {
            "id": "interaction1",
            "type": 2,
            "guild_id": "guild",
            "member": {"user": {"id": "admin"}, "roles": ["role"]},
            "data": {
                "name": "stats",
                "options": [
                    {
                        "name": "link",
                        "options": [
                            {"name": "member", "value": "123456"},
                            {"name": "game-name", "value": "Alice"},
                        ],
                    }
                ],
            },
        }

        def send(v, stamp="1000"):
            raw = json.dumps(v)
            headers = {
                "x-signature-timestamp": stamp,
                "x-signature-ed25519": key.sign(stamp.encode() + raw.encode()).hex(),
            }
            return api.handle(
                {
                    "rawPath": "/v1/stats/discord/interactions",
                    "requestContext": {"http": {"method": "POST"}},
                    "headers": headers,
                    "body": raw,
                }
            )

        self.assertEqual(send(v)["statusCode"], 200)
        self.assertEqual(send(v)["statusCode"], 200)
        self.drain()
        self.assertEqual(len(self.store.query("AUDIT#guild")), 1)
        self.assertEqual(send(v, "1")["statusCode"], 401)
        v["guild_id"] = "other"
        self.assertEqual(send(v)["statusCode"], 403)


class AwsTests(ServiceTests):
    def setUp(self):
        from moto import mock_aws
        import boto3

        self.mock = mock_aws()
        self.mock.start()
        self.addCleanup(self.mock.stop)
        os.environ["AWS_DEFAULT_REGION"] = "us-west-2"
        d = boto3.resource("dynamodb", region_name="us-west-2")
        table = d.create_table(
            TableName="state",
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        s3 = boto3.client("s3", region_name="us-west-2")
        s3.create_bucket(
            Bucket="stats-test-archive",
            CreateBucketConfiguration={"LocationConstraint": "us-west-2"},
        )
        self.store = AwsStore(table, "stats-test-archive", s3)
        self.queue = []
        self.s = Service(
            self.store, "guild", self.queue.append, clock=lambda: 1795694400
        )
