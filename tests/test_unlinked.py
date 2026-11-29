import copy
import unittest

from splitstats.model import digest
from splitstats.service import Service
from splitstats.store import MemoryStore
from test_service import observation
from test_scoreboards import native


class UnlinkedTests(unittest.TestCase):
    def setUp(self):
        self.queue = []
        self.store = MemoryStore()
        self.s = Service(self.store, 'guild', self.queue.append, clock=lambda: 1795900000)

    def drain(self):
        while self.queue:
            self.s.process(self.queue.pop(0))

    def add(self, value):
        self.s.receive(value, 'host')
        self.drain()

    def test_unlinked_humans_have_totals_medals_search_recent_and_native_metrics(self):
        for n in range(1, 13):
            base = observation(n)
            base['mode']['family'] = 'koth'
            self.add(base)
            self.add(native(base))
        rows = self.s.public('leaderboards', {'metric':'combat.kills', 'season':'initial'})['rows']
        self.assertEqual(len(rows), 1)
        player = rows[0]
        self.assertEqual(player['identityStatus'], 'unlinked')
        self.assertEqual(player['value'], 36)
        pid = player['playerId']
        profile = self.s.public('players/' + pid)
        self.assertEqual(profile['totals']['totals']['matches'], 12)
        self.assertEqual(profile['identityBasis'], 'game_name')
        self.assertNotIn('discordId', profile)
        self.assertEqual(len(self.s.public('players/' + pid + '/matches')['matches']), 10)
        self.assertEqual(self.s.public('players', {'prefix':'ali'})['players'][0]['playerId'], pid)
        medal = self.s.public('medals')['medals'][0]
        self.assertEqual(medal['count'], 12)
        self.assertEqual(medal['leaders'][0]['identityStatus'], 'unlinked')
        recent = self.s.public('matches')['matches']
        self.assertEqual(recent[0]['players'][0]['playerId'], pid)
        self.assertEqual(recent[0]['players'][0]['identityStatus'], 'unlinked')
        self.assertTrue(all(p['displayName'] != 'Robot' for m in recent for p in m['players']))

    def test_admin_link_moves_history_without_duplicate_totals_and_removal_restores_it(self):
        base = observation()
        self.add(base)
        provisional = self.s.public('players')['players'][0]['playerId']
        for jid in ('link', 'repeat'):
            self.s.submit_admin({'action':'link','gameName':'Alice','discordId':'123456'}, 'admin', jid)
            self.drain()
        pid = digest(['guild', '123456'])[:32]
        players = self.s.public('players')['players']
        self.assertEqual([p['playerId'] for p in players], [pid])
        self.assertNotIn('identityStatus', players[0])
        self.assertEqual(self.s.public('players/' + pid)['totals']['totals']['matches'], 1)
        self.assertEqual(self.s.public('players/' + provisional)['totals']['coverage'], {})
        self.assertEqual(self.s.public('medals')['medals'][0]['count'], 1)
        self.s.submit_admin({'action':'alias-remove','gameName':'Alice','discordId':'123456','effectiveTo':'2026-11-25T00:00:00Z'}, 'admin', 'remove')
        self.drain()
        self.assertEqual([p['playerId'] for p in self.s.public('players')['players']], [provisional])
        self.assertEqual(self.s.public('medals')['medals'][0]['count'], 1)

    def test_duplicate_names_never_merge_with_each_other_or_other_matches(self):
        for n in (1, 2):
            base = observation(n)
            base['participants'].append({'id':'p3','displayName':'Alice','isBot':False})
            self.add(base)
        players = self.s.public('players')['players']
        self.assertEqual(len(players), 4)
        for p in players:
            self.assertEqual(p['identityBasis'], 'match_participant')
            self.assertEqual(self.s.public('players/' + p['playerId'])['totals']['totals']['matches'], 1)

    def test_bot_reclassification_revision_and_retries_remove_prior_provisional_contribution(self):
        base = observation()
        self.add(base)
        self.add(base)
        self.assertEqual(len(self.s.public('players')['players']), 1)
        revised = copy.deepcopy(base)
        revised.update(observationId='bot-correction', sourceRevision=2)
        revised['participants'][0]['isBot'] = True
        self.add(revised)
        self.assertEqual(self.s.public('players')['players'], [])
        self.assertEqual(self.s.public('medals')['medals'], [])
        self.assertEqual(self.s.public('matches')['matches'][0]['players'], [])

    def test_unknown_bot_identity_does_not_create_a_provisional_human_profile(self):
        base = observation()
        base['participants'][0]['isBot'] = None
        self.add(base)
        self.assertEqual(self.s.public('players')['players'], [])


if __name__ == '__main__':
    unittest.main()
