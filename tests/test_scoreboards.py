import copy
import json
import sys
import unittest
import importlib.util
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from splitstats.model import Problem, consolidate, digest, validate
from splitstats.scoreboards import BUILDS, PROFILE
from splitstats.service import Service
from splitstats.store import MemoryStore
from splitstats.api import Api
from test_service import observation


def native(base, ffa=False):
    value = copy.deepcopy(base)
    value.update(observationId=base['observationId'] + '-native', source='scoreboard',
                 participants=[], rounds=[], medals=[], mode={'family': 'unknown', 'rulesScope': 'unknown'},
                 startedAt=None, endedAt=None, clockStatus='unverified')
    value.pop('modeEvidence', None)
    value['scoreboard'] = {'profile': PROFILE, 'gameBuild': next(iter(BUILDS)),
        'capturedAt': '2026-11-28T20:00:00Z', 'isFreeForAll': ffa,
        'columns': ['XP', 'Kills', 'Damage', 'Deaths', 'Hill Time', 'Future stat'],
        'rows': [{'rowId': 'r' + str(i), 'gameName': p['displayName'],
                  'isBot': i == 1, 'teamIndex': i + 1,
                  'cells': ['1,200', '3', '0', '2', '17', 'unknown']} for i, p in enumerate(base['participants'])]}
    return value


class NativeTests(unittest.TestCase):
    def test_initial_season_is_displayed_as_p2p_without_moving_its_history(self):
        self.add(observation())
        before = self.s.public('players/' + self.pid, {'season':'initial'})
        self.store.put('SEASONS#guild','initial',{'id':'initial','label':'Initial season','from':None,'to':None})
        seasons = self.s.public('seasons')
        self.assertEqual(seasons['active'],'initial')
        self.assertEqual(seasons['seasons'][0]['label'],'P2P')
        self.assertEqual(self.s.public('players/' + self.pid, {'season':'initial'}),before)
        self.assertEqual(self.store.get('SEASONS#guild','initial')['label'],'Initial season')

    def setUp(self):
        self.store = MemoryStore()
        self.queue = []
        self.now = 1795694400
        self.s = Service(self.store, 'guild', self.queue.append, clock=lambda: self.now)
        self.s.submit_admin({'action': 'link', 'gameName': 'Alice', 'discordId': '123456'}, 'admin', 'link')
        self.drain()
        self.pid = digest(['guild', '123456'])[:32]

    def drain(self):
        while self.queue:
            self.s.process(self.queue.pop(0))

    def add(self, value):
        self.s.receive(value, 'host')
        self.drain()

    def test_modes_and_label_mapping_preserve_zero_unknown_and_bot_identity(self):
        for family, ffa, expected in [('koth', False, 'koth'), ('takedown', False, 'takedown'),
                                      ('deathmatch', False, 'tdm'), ('deathmatch', True, 'ffa')]:
            with self.subTest(family=family, ffa=ffa):
                base = observation()
                base['mode']['family'] = family
                base['participants'][0]['isBot'] = None
                value = native(base, ffa)
                validate(value)
                merged = consolidate([base, value])
                self.assertEqual(merged['mode']['family'], expected)
                human, bot = merged['participants']
                self.assertEqual(human['metrics']['combat.damage'], 0)
                self.assertEqual(human['metrics']['experience.xp'], 1200)
                self.assertEqual(human['metrics']['combat.kills'], 3)
                self.assertEqual(human['metrics'].get('objective.hill_time'), 17 if family == 'koth' else None)
                self.assertTrue(bot['isBot'])
                self.assertIn('Future stat', merged['scoreboardSummary']['unmappedColumns'])
                self.assertNotIn('scoreboard.score', human['metrics'])

    def test_out_of_order_retry_and_revision_replace_contributions_once(self):
        base = observation()
        base['mode']['family'] = 'koth'
        value = native(base)
        self.add(value)
        self.assertEqual(self.s.receipt(value['observationId'], 'host')['status'], 'received')
        self.add(base)
        self.add(value)
        profile = self.s.public('players/' + self.pid)
        self.assertEqual(profile['totals']['totals']['matches'], 1)
        self.assertEqual(profile['totals']['totals']['combat.kills'], 3)
        revision = copy.deepcopy(value)
        revision.update(observationId='native-revision', sourceRevision=2)
        revision['scoreboard']['rows'][0]['cells'][1] = '9'
        self.add(revision)
        profile = self.s.public('players/' + self.pid, {'season': 'initial'})
        self.assertEqual(profile['totals']['totals']['combat.kills'], 9)
        self.assertEqual(profile['totals']['totals']['matches'], 1)
        recent = self.s.public('modes/season#initial~koth~unknown/matches', {'season': 'initial'})['matches']
        self.assertEqual(len(recent), 1)
        self.assertEqual(len(recent[0]['players']), 1)
        self.assertEqual(recent[0]['scoreboard']['coveredPlayers'], 1)

    def test_ambiguous_names_and_bad_display_numbers_do_not_get_guessed(self):
        base = observation()
        base['mode']['family'] = 'koth'
        value = native(base)
        value['scoreboard']['rows'][0]['cells'] = ['1.200', '-1', 'NaN', '2', '1:20', '99']
        merged = consolidate([base, value])
        self.assertIsNone(merged['participants'][0]['metrics'].get('experience.xp'))
        self.assertIsNone(merged['participants'][0]['metrics'].get('objective.hill_time'))
        value['scoreboard']['rows'][1]['gameName'] = 'Alice'
        merged = consolidate([base, value])
        self.assertEqual(merged['participants'][0]['metrics'], {})
        self.assertEqual(merged['scoreboardSummary']['coveredPlayers'], 0)

    def test_duplicate_columns_unknown_fields_bad_builds_and_injected_metrics(self):
        base = observation()
        base['mode']['family'] = 'koth'
        value = native(base)
        value['scoreboard']['columns'][2] = 'Kills'
        self.assertNotIn('combat.kills', consolidate([base, value])['participants'][0]['metrics'])
        for change in [lambda v: v['scoreboard'].update(gameBuild='a' * 64),
                       lambda v: v['scoreboard']['rows'][1].update(rowId='r0'),
                       lambda v: v['scoreboard'].update(processId=123),
                       lambda v: v.update(participants=[{'id': 'p1', 'displayName': 'Alice', 'metrics': {'combat.kills': 999}}])]:
            bad = native(base)
            change(bad)
            with self.assertRaises(Problem):
                validate(bad)

    def test_map_mode_authority_and_ffa_conflicts_reject_enrichment(self):
        for mutate in [lambda b, n: n.update(map='Other map'),
                       lambda b, n: b['mode'].update(family='firecracker'),
                       lambda b, n: b.update(completion='incomplete'),
                       lambda b, n: n['scoreboard'].update(isFreeForAll=True)]:
            base = observation()
            base['mode']['family'] = 'koth'
            value = native(base)
            mutate(base, value)
            with self.assertRaises(Problem):
                consolidate([base, value])

    def test_invalid_enrichment_arriving_first_cannot_poison_the_base_match(self):
        base = observation()
        base['mode']['family'] = 'koth'
        value = native(base)
        value['map'] = 'Wrong map'
        self.add(value)
        self.add(base)
        self.assertEqual(self.s.receipt(base['observationId'], 'host')['status'], 'published')
        self.assertEqual(self.s.receipt(value['observationId'], 'host')['status'], 'rejected')
        self.assertEqual(self.s.public('players/' + self.pid)['totals']['totals']['matches'], 1)

    def test_seasons_freeze_assignment_late_enrichment_and_ten_recent(self):
        base = observation()
        base['mode']['family'] = 'koth'
        self.add(base)
        self.s.start_season({'id': 'second', 'label': 'Season two'}, 'admin')
        self.add(native(base))
        self.assertEqual(self.s.public('players/' + self.pid, {'season': 'initial'})['totals']['totals']['combat.kills'], 3)
        for n in range(2, 14):
            current = observation(n)
            current.update(startedAt=None, endedAt=None, clockStatus='unverified')
            current['mode']['family'] = 'koth'
            self.add(current)
            self.add(native(current))
        recent = self.s.public('players/' + self.pid + '/matches', {'season': 'second'})['matches']
        self.assertEqual(len(recent), 10)
        profile = self.s.public('players/' + self.pid, {'season': 'second'})
        self.assertEqual(profile['totals']['totals']['matches'], 12)
        self.assertEqual(profile['totals']['totals']['combat.kills'], 36)
        self.assertEqual(len(self.s.public('modes/season#second~koth~unknown/matches', {'season': 'second'})['matches']), 10)
        with self.assertRaises(Problem):
            self.s.start_season({'id': 'initial', 'label': 'Reused'}, 'admin')

    def test_native_bot_flag_excludes_previously_unknown_bot_after_alias_backfill(self):
        base = observation()
        base['mode']['family'] = 'koth'
        base['participants'][1]['isBot'] = None
        self.add(base)
        self.s.submit_admin({'action': 'link', 'gameName': 'Robot', 'discordId': '987654'}, 'admin', 'robot')
        self.drain()
        self.add(native(base))
        board = self.s.public('leaderboards', {'metric': 'combat.kills', 'season': 'initial'})['rows']
        self.assertEqual([r['playerId'] for r in board], [self.pid])

    def test_legacy_season_projection_migration_is_bounded_idempotent_and_respects_pause(self):
        module_path = Path(__file__).resolve().parents[1] / 'scripts/manage-seasons.py'
        spec = importlib.util.spec_from_file_location('manage_seasons', module_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for n in range(1, 4):
            self.add(observation(n))
        before = self.s.public('players/' + self.pid)['totals']['totals']['matches']
        preview = module.reindex(self.s, limit=1)
        self.assertEqual(preview['matches'], 1)
        self.assertEqual(preview['remaining'], 2)
        module.reindex(self.s, limit=2, apply=True)
        module.reindex(self.s, limit=2, apply=True)
        self.assertEqual(self.s.public('players/' + self.pid, {'season': 'initial'})['totals']['totals']['matches'], before)
        self.store.put('CONTROL#BUDGET', 'META', {'paused': True})
        with self.assertRaises(Problem):
            module.reindex(self.s, apply=True)

    def test_season_rollover_api_requires_admin_and_is_idempotent(self):
        class Auth:
            def authenticate(self, token, admin=False):
                if token != 'admin-token' or not admin:
                    raise Problem(403, 'Admin required.')
                return 'reviewed-admin'
        api = Api(self.s, Auth())
        event = {'rawPath': '/v1/stats/admin/seasons',
                 'requestContext': {'http': {'method': 'POST'}},
                 'headers': {'content-type': 'application/json'},
                 'body': json.dumps({'id': 'two', 'label': 'Season two'})}
        self.assertEqual(api.handle(event)['statusCode'], 403)
        event['headers']['authorization'] = 'admin-token'
        self.assertEqual(api.handle(event)['statusCode'], 200)
        self.assertEqual(api.handle(event)['statusCode'], 200)
        self.assertEqual(self.s.public('seasons')['active'], 'two')
        self.assertEqual(self.store.get('AUDIT#guild', 'season-two')['actor'], 'reviewed-admin')


if __name__ == '__main__':
    unittest.main()
