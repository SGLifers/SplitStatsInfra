import importlib.util
import json
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "tournament_import",
    Path(__file__).resolve().parents[1] / "imports/tournaments/import_tournament.py",
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Tournament(unittest.TestCase):
    def test_import_is_data_only_idempotent_scoped_and_preserves_missing_boards(self):
        d = {
            "matches": [
                {
                    "Match": n,
                    "Map": "Abyss",
                    "Winner": "Alpha",
                    "Team 0": 100,
                    "Team 1": 80,
                }
                for n in (1, 2)
            ],
            "teams": [
                {"Match": n, "Team": team}
                for n in (1, 2)
                for team in ("Alpha", "Bravo")
            ],
            "players": [
                {"Match": n, "Player": "Alice", "Total medals": 1} for n in (1, 2)
            ],
            "events": [
                {
                    "Match": n,
                    "Player": "Alice",
                    "Medal": "Defender",
                    "Medal code": "MD_Defender",
                }
                for n in (1, 2)
            ],
            "scoreboards": [
                {
                    "Match": 1,
                    "Player": "Alice",
                    "Kills": 0,
                    "Deaths": 2,
                    "Damage": 0,
                    "XP": 500,
                    "Hill Time": 10,
                    "Team": "Alpha",
                }
            ],
        }
        raw = ("window.SPLITSTATS_DATA = " + json.dumps(d) + ";").encode()
        first = module.convert(raw, "test-event", "Test Event", "2026-10-04T00:00:00Z")
        second = module.convert(raw, "test-event", "Test Event", "2026-10-04T00:00:00Z")
        self.assertEqual(first, second)
        self.assertEqual(len(first), 3)
        self.assertEqual(sum(len(v["medals"]) for v in first), 2)
        self.assertEqual(first[0]["medals"][0]["code"], "MD_Defender")
        self.assertTrue(all(v["scope"] == "tournament#test-event" for v in first))
        boards = [v for v in first if v["source"] == "scoreboard"]
        self.assertEqual(len(boards), 1)
        self.assertEqual(boards[0]["participants"][0]["metrics"]["combat.kills"], 0)
        # A reviewed OCR spelling must be reconciled before participant IDs exist.
        variant = json.loads(json.dumps(d))
        variant["scoreboards"][0]["Player"] = "Alice truncated"
        variant_raw = ("window.SPLITSTATS_DATA = " + json.dumps(variant) + ";").encode()
        reconciled = module.convert(
            variant_raw,
            "test-event",
            "Test Event",
            "2026-10-04T00:00:00Z",
            {"Alice truncated": "Alice"},
            source_commit="reviewed-source",
        )
        self.assertTrue(all(len(v["participants"]) == 1 for v in reconciled))
        self.assertEqual(reconciled[1]["participants"][0]["metrics"]["combat.kills"], 0)
        self.assertEqual(reconciled[0]["event"]["sourceCommit"], "reviewed-source")
        revised = module.convert(
            raw, "test-event", "Test Event", "2026-10-04T00:00:00Z", source_revision=2
        )
        self.assertNotEqual(revised[0]["observationId"], first[0]["observationId"])
        with self.assertRaises(ValueError):
            module.convert(
                raw + b"alert(1);", "test-event", "Test Event", "2026-10-04T00:00:00Z"
            )
