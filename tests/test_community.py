import copy
import unittest

from splitstats.model import Problem, digest
from splitstats.service import Service
from splitstats.store import MemoryStore
from test_service import observation


class CommunityDisplayTests(unittest.TestCase):
    def setUp(self):
        self.queue = []
        self.now = 1795900000
        self.service = Service(MemoryStore(), 'guild', self.queue.append, clock=lambda: self.now)
        self.pid = digest(['guild', '123456'])[:32]
        self.service.submit_admin({'action': 'link', 'discordId': '123456', 'gameName': 'Alice'}, 'admin', 'link')
        self.drain()

    def drain(self):
        while self.queue:
            self.service.process(self.queue.pop(0))

    def add(self, n, mode='domination'):
        value = observation(n)
        value.update(clockStatus='unverified', startedAt=None, endedAt=None)
        value['mode']['family'] = mode
        value['medals'].append({'position': n + 100, 'code': 'MD_BotOnly', 'participantId': 'p2'})
        self.service.receive(value, 'host')
        self.drain()
        self.now += 1
        return value

    def test_community_recent_ten_are_unique_across_modes_and_link_only_reviewed_humans(self):
        for n in range(1, 13):
            self.add(n, 'koth' if n % 2 else 'domination')
        recent = self.service.public('matches', {'season': 'initial'})['matches']
        self.assertEqual(len(recent), 10)
        self.assertEqual(len({m['id'] for m in recent}), 10)
        self.assertEqual({m['mode'] for m in recent}, {'koth', 'domination'})
        self.assertEqual([m['sortTime'] for m in recent], sorted([m['sortTime'] for m in recent], reverse=True))
        self.assertTrue(all([p['playerId'] for p in m['players']] == [self.pid] for m in recent))
        for query in ({'cursor': 'anything'}, {'limit': '100'}, {'after': 'yesterday'}):
            with self.assertRaises(Problem):
                self.service.public('matches', query)

    def test_all_time_medals_survive_rollover_without_bot_counts_or_season_filtering(self):
        self.add(1)
        self.service.start_season({'id': 'new', 'label': 'New season'}, 'admin')
        self.now += 1
        self.add(2, 'koth')
        medals = self.service.public('medals')
        self.assertEqual(medals['period'], 'all_time')
        self.assertEqual([(m['key'], m['count']) for m in medals['medals']], [('MD_Defender', 2)])
        self.assertEqual(medals['medals'][0]['leaders'][0]['playerId'], self.pid)
        self.assertEqual(len(self.service.public('matches', {'season': 'new'})['matches']), 1)
        self.assertEqual(len(self.service.public('matches')['matches']), 2)
        for query in ({'season': 'new'}, {'mode': 'koth'}, {'scope': 'community'}):
            with self.assertRaises(Problem):
                self.service.public('medals', query)

    def test_revision_replaces_recent_rows_and_medals_and_drops_stale_mode(self):
        original = self.add(1)
        revision = copy.deepcopy(original)
        revision.update(observationId='correction', sourceRevision=2)
        revision['mode']['family'] = 'koth'
        revision['medals'] = []
        self.service.receive(revision, 'host')
        self.drain()
        recent = self.service.public('matches')['matches']
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]['mode'], 'koth')
        self.assertEqual(self.service.public('medals')['medals'], [])
        self.assertEqual(self.service.public('modes/community~domination~unknown/matches')['matches'], [])

    def test_empty_community_has_empty_views(self):
        self.assertEqual(self.service.public('medals')['medals'], [])
        self.assertEqual(self.service.public('matches')['matches'], [])

    def test_medal_total_includes_players_beyond_top_ten_and_retains_ties(self):
        for n in range(1, 13):
            name = 'Human' + str(n)
            self.service.submit_admin({'action': 'link', 'discordId': str(200000 + n), 'gameName': name}, 'admin', 'link-' + str(n))
            self.drain()
            value = observation(n)
            value['participants'][0]['displayName'] = name
            self.service.receive(value, 'host')
            self.drain()
        medal = self.service.public('medals')['medals'][0]
        self.assertEqual(medal['count'], 12)
        self.assertEqual(medal['playerCount'], 12)
        self.assertEqual(len(medal['leaders']), 10)
        self.assertTrue(all(row['rank'] == 1 for row in medal['leaders']))
