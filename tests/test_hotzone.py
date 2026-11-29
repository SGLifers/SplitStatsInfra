import copy
import unittest

from splitstats.model import Problem, consolidate, validate
from splitstats.names import log_family
import test_scoreboards as native_tests
from test_scoreboards import native
from test_service import observation


class MultiTeamHotzoneTests(unittest.TestCase):
    setUp = native_tests.NativeTests.setUp
    drain = native_tests.NativeTests.drain
    add = native_tests.NativeTests.add

    def evidence(self):
        base = observation()
        # The currently running older desktop submits unknown plus exact evidence.
        base['mode']['family'] = 'unknown'
        base['modeEvidence'] = ['MultiteamHotzone']
        base['map'] = '/MAP_Fracture/MultiTeam_Fracture'
        base['participants'] += [{'id':'p3','displayName':'Guest','isBot':None}]
        value = native(base)
        value['scoreboard']['rows'][2]['teamIndex'] = 6
        value['scoreboard']['columns'][4] = 'Captures'
        for row in value['scoreboard']['rows']:
            row['cells'][4] = '0'
        return base, value

    def test_exact_experience_and_multiteam_roster_keep_distinct_mode(self):
        base, value = self.evidence()
        validate(value)
        merged = consolidate([base, value])
        self.assertEqual(merged['mode']['family'], 'multiteam_hotzone')
        self.assertTrue(merged['eligible'])
        self.assertEqual(merged['scoreboardSummary']['coveredPlayers'], 2)
        self.assertEqual(merged['participants'][2]['metrics']['combat.kills'], 3)
        self.assertNotIn('objective.hill_time', merged['participants'][0]['metrics'])
        self.assertEqual(merged['participants'][0]['metrics']['objective.captures'], 0)
        value['scoreboard']['rows'][0]['cells'][4] = '1:20'
        self.assertIsNone(consolidate([base, value])['participants'][0]['metrics'].get('objective.captures'))
        base['modeEvidence'] = ['Hotzone']
        self.assertEqual(log_family(base), 'hotzone')
        base['modeEvidence'].append('MultiteamHotzone')
        self.assertEqual(log_family(base), 'unknown')

    def test_retry_revision_bots_and_unlinked_player_season_projections(self):
        base, value = self.evidence()
        self.add(value)
        self.add(base)
        self.add(value)
        recent = self.s.public('matches', {'mode':'multiteam_hotzone','season':'initial'})['matches']
        self.assertEqual(len(recent), 1)
        self.assertEqual((recent[0]['modeLabel'],recent[0]['map']), ('Multi-team Hotzone','Fracture'))
        self.assertEqual({p['displayName'] for p in recent[0]['players']}, {'Alice','Guest'})
        guest = next(p for p in recent[0]['players'] if p['displayName'] == 'Guest')
        self.assertEqual(guest['identityStatus'], 'unlinked')
        revision = copy.deepcopy(value)
        revision.update(observationId='hotzone-revision', sourceRevision=2)
        revision['scoreboard']['rows'][0]['cells'][1] = '9'
        self.add(revision)
        profile = self.s.public('players/' + self.pid, {'season':'initial'})
        self.assertEqual(profile['totals']['totals']['matches'], 1)
        self.assertEqual(profile['totals']['totals']['combat.kills'], 9)
        recent = self.s.public('matches', {'mode':'multiteam_hotzone','season':'initial'})['matches']
        self.assertEqual(recent[0]['players'][0]['metrics']['objective.captures'], 0)
        self.assertNotIn('objective.captures', profile['totals']['totals'])
        self.assertEqual(len(self.s.public('modes/season#initial~multiteam_hotzone~unknown/matches', {'season':'initial'})['matches']), 1)

    def test_ffa_and_incomplete_outcomes_cannot_publish_native_metrics(self):
        for mutate in [lambda b,n:n['scoreboard'].update(isFreeForAll=True),
                       lambda b,n:b.update(completion='incomplete'),
                       lambda b,n:b.update(sourceRole='client')]:
            base, value = self.evidence()
            mutate(base, value)
            with self.assertRaises(Problem):
                consolidate([base, value])
