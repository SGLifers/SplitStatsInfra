import copy
import json
from pathlib import Path
import unittest

import jsonschema
from splitstats.model import Problem, consolidate, validate
import test_scoreboards as native_tests
from test_scoreboards import native
from test_service import observation


class TeamTests(unittest.TestCase):
    setUp = native_tests.NativeTests.setUp
    drain = native_tests.NativeTests.drain
    add = native_tests.NativeTests.add

    def evidence(self):
        base = observation()
        base['modeEvidence'] = ['Domination']
        base['map'] = '/MAP_Erosion/MultiTeam_Erosion'
        base['participants'].append({'id':'p3','displayName':'Guest','isBot':None})
        value = native(base)
        value['scoreboard']['columns'][4] = 'Captures'
        for row, name in zip(value['scoreboard']['rows'], ['Red','Blue','Green']):
            row['teamName'] = name
        return base, value

    def test_native_team_names_reach_public_scoreboards_and_refine_domination(self):
        base, value = self.evidence()
        validate(value)
        schema = json.loads((Path(__file__).resolve().parents[1]/'contracts/observation-v1.schema.json').read_text())
        jsonschema.Draft202012Validator(schema).validate(value)
        self.add(base)
        self.add(value)
        self.add(value)
        recent = self.s.public('matches', {'mode':'multiteam_domination'})['matches']
        self.assertEqual(len(recent),1)
        self.assertEqual((recent[0]['modeLabel'],recent[0]['map']),('Multi-team Domination','Erosion'))
        self.assertEqual([(p['team'],p['teamIndex']) for p in recent[0]['players']], [('Red',1),('Green',3)])
        self.assertEqual(recent[0]['players'][0]['metrics']['objective.captures'],17)
        self.assertEqual(self.s.public('players/'+self.pid)['totals']['totals']['matches'],1)
        revision = copy.deepcopy(value)
        revision.update(observationId='team-revision', sourceRevision=2)
        revision['scoreboard']['rows'][0]['teamName'] = 'Orange'
        self.add(revision)
        self.assertEqual(self.s.public('matches')['matches'][0]['players'][0]['team'],'Orange')
        self.assertEqual(self.s.public('players/'+self.pid)['totals']['totals']['matches'],1)

    def test_legacy_names_fallback_and_ffa_omit_teams(self):
        base = observation()
        base['mode']['family'] = 'deathmatch'
        value = native(base)
        merged = consolidate([base,value])
        self.assertEqual(merged['participants'][0]['team'],'Team 1')
        value['scoreboard']['isFreeForAll'] = True
        self.assertNotIn('teamIndex',consolidate([base,value])['participants'][0])
        self.assertNotIn('team',consolidate([base,value])['participants'][0])
        base, value = self.evidence()
        base['participants'].pop()
        value['scoreboard']['rows'].pop()
        self.assertEqual(consolidate([base,value])['mode']['family'],'domination')

    def test_invalid_or_inconsistent_team_names_rejected(self):
        for name in ['', 'bad\nname', 'x'*129, 123, None]:
            _,value = self.evidence()
            value['scoreboard']['rows'][0]['teamName'] = name
            with self.assertRaises(Problem): validate(value)
        _,value = self.evidence()
        value['scoreboard']['rows'][1]['teamIndex'] = 1
        with self.assertRaises(Problem): validate(value)
