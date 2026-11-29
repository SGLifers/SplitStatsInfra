import copy
import unittest
import test_service
from test_service import observation
from splitstats.names import map_label
from splitstats.model import consolidate, validate, Problem


class NameTests(unittest.TestCase):
    def test_map_paths_and_existing_titles(self):
        for raw, expected in {
            "/MAP_Ozone_Night/Ozone_Night_Main": "Ozone Night",
            "/MAP_Core/Core_Main": "Core",
            "/MAP_Fracture/MultiTeam_Fracture": "Fracture",
            "/MAP_Hammerhead/Hammerhead_Main?listen": "Hammerhead",
            "/MAP_Simulation/SimulationAnomaly/SimulationAnomaly_Main": "Simulation Anomaly",
            "/MAP_Stadium/StadiumV2_Main": "Stadium V2",
            "/MAP_Foregone_Destruction/Maps/Foregone_Destruction": "Foregone Destruction",
            "/Game/Maps/UEDPIE_0_Terra13_Main.Terra13_Main": "Terra 13",
            "!Jump Party Sick": "!Jump Party Sick",
            "Custom_Map_Main": "Custom_Map_Main",
            None: None,
        }.items():
            self.assertEqual(map_label(raw), expected)

    def test_explicit_takedown_and_generic_deathmatch(self):
        v = observation()
        v["mode"]["family"] = "unknown"
        self.assertEqual(consolidate([v])["mode"]["family"], "unknown")
        v["modeEvidence"] = ["Deathmatch"]
        self.assertEqual(consolidate([v])["mode"]["family"], "deathmatch")
        v["rounds"][0]["reason"] = "Experience.OutcomeReason.Takedown.TeamWipe"
        self.assertEqual(consolidate([v])["mode"]["family"], "takedown")
        v["modeEvidence"].append("KOTH")
        self.assertEqual(consolidate([v])["mode"]["family"], "unknown")

    def test_legacy_objective_medal_and_enrichment_conflict(self):
        v = observation()
        v["mode"]["family"] = "unknown"
        v["medals"][0]["code"] = "MD_Takedown_TeamWipe"
        self.assertEqual(consolidate([v])["mode"]["family"], "takedown")
        enriched = copy.deepcopy(v)
        enriched.update(
            source="scoreboard", observationId="enrichment", rounds=[], medals=[]
        )
        enriched["mode"]["family"] = "koth"
        self.assertEqual(consolidate([v, enriched])["mode"]["family"], "unknown")

    def test_bounded_log_only_mode_evidence(self):
        v = observation()
        for evidence in ["Deathmatch", ["a"] * 65, [None], ["bad name"]]:
            v["modeEvidence"] = evidence
            with self.assertRaises(Problem):
                validate(v)
        v["modeEvidence"] = ["Deathmatch"]
        validate(v)
        v.update(source="scoreboard", medals=[], rounds=[])
        with self.assertRaises(Problem):
            validate(v)


class ProjectionNameTests(unittest.TestCase):
    setUp = test_service.ServiceTests.setUp
    drain = test_service.ServiceTests.drain
    add = test_service.ServiceTests.add
    link = test_service.ServiceTests.link

    def test_map_correction_is_match_specific_audited_retryable_and_keeps_raw_evidence(self):
        from splitstats.model import match_id
        pid = self.link()
        base = observation()
        base['map'] = '/MAP_Creative_WetOcean/WetOcean_Main'
        base['mode']['family'] = 'gungame'
        self.add(base)
        other = observation(2)
        other['map'] = base['map']
        self.add(other)
        mid = match_id(base)
        totals = self.s.public('players/' + pid)['totals']
        for _ in range(2):
            self.s.correct_map(mid, 'Forest of Fades', base['map'], 'reviewed-operator')
        self.assertEqual(self.s.public('players/' + pid)['totals'], totals)
        recent = {m['id']: m['map'] for m in self.s.public('matches')['matches']}
        self.assertEqual(recent[mid], 'Forest of Fades')
        self.assertEqual(recent[match_id(other)], 'Wet Ocean')
        self.assertEqual(self.s.public('modes/community~gungame~unknown/matches')['matches'][0]['map'], 'Forest of Fades')
        self.assertEqual(next(m for m in self.s.public('players/' + pid + '/matches')['matches'] if m['id'] == mid)['map'], 'Forest of Fades')
        self.assertEqual(self.store.get('MATCHES#guild', mid)['match']['map'], base['map'])
        self.assertEqual(self.store.get('MAPCORRECTIONS#guild', mid)['actor'], 'reviewed-operator')
        with self.assertRaises(Problem):
            self.s.correct_map(mid, 'Wrong map', '/MAP_Core/Core_Main', 'operator')
        self.store.put('CONTROL#BUDGET', 'META', {'paused': True})
        with self.assertRaises(Problem):
            self.s.correct_map(mid, 'Wrong map', base['map'], 'operator')

    def test_reclassification_moves_mode_contributions_without_duplicates(self):
        pid = self.link()
        v = observation()
        v["mode"]["family"] = "unknown"
        v["map"] = "/MAP_Ozone_Night/Ozone_Night_Main"
        self.add(v)
        corrected = copy.deepcopy(v)
        corrected.update(
            observationId="corrected", sourceRevision=2, modeEvidence=["Deathmatch"]
        )
        corrected["rounds"][0]["reason"] = "Experience.OutcomeReason.Takedown.TeamWipe"
        self.add(corrected)
        self.add(corrected)
        recent = self.s.public("players/" + pid + "/matches")["matches"]
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]["mode"], "takedown")
        self.assertEqual(recent[0]["modeLabel"], "Takedown")
        self.assertEqual(recent[0]["map"], "Ozone Night")
        self.assertEqual(
            self.s.public("modes/community~unknown~unknown/matches")["matches"], []
        )
        self.assertNotIn(
            "community~unknown~unknown",
            {m["id"] for m in self.s.public("modes")["modes"]},
        )
        self.assertEqual(
            self.s.public("players/" + pid)["totals"]["totals"]["matches"], 1
        )
        self.assertEqual(
            self.store.get("MATCHES#guild", recent[0]["id"])["match"]["map"], v["map"]
        )
