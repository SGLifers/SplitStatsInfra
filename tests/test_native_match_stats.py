import copy
import unittest
import test_native_counters as fixtures
counters=fixtures.counters
from splitstats.model import Problem, consolidate, validate


def match_stats(**counts):
    return {'profile':'gf1047-match-counts-v1', 'context':counters()['context'], 'counts':counts}


class MatchStatTests(unittest.TestCase):
    setUp = fixtures.CounterTests.setUp
    add = fixtures.CounterTests.add

    def test_new_counts_reach_match_profile_season_and_boards_once(self):
        row=self.value['scoreboard']['rows'][0]
        row['nativeMatchStats']=match_stats(mvps=1,teamMvps=1,bestOnTeam=1,teabags=4)
        row['nativeCounters']['weapons'][0]['counts']['headshotKills']=2
        self.add(self.base);self.add(self.value);self.add(self.value)
        expected={'performance.mvps':1,'performance.team_mvps':1,'performance.best_on_team':1,
                  'social.teabags':4,'combat.headshot_kills':2}
        for season in ({},{'season':'initial'}):
            for metric,count in expected.items():
                board=self.service.public('leaderboards',{**season,'metric':metric})
                self.assertEqual(board['rows'][0]['value'],count)
                profile=self.service.public('players/'+board['rows'][0]['playerId'],season)
                self.assertEqual(profile['totals']['totals'][metric],count)
                self.assertEqual(profile['totals']['coverage'][metric],1)
        human=next(p for p in self.service.public('matches')['matches'][0]['players'] if p['displayName']=='Alice')
        for metric,count in expected.items():self.assertEqual(human['metrics'][metric],count)
        self.assertEqual(human['weaponStats']['rows'][0]['counts']['headshotKills'],2)

    def test_portal_and_quick_swap_counts_reach_public_views_without_merging_medals(self):
        self.value['scoreboard']['rows'][0]['nativeMatchStats']=match_stats(quickSwapKills=3,portalKills=2)
        self.add(self.base);self.add(self.value);self.add(self.value)
        for metric,count in [('combat.quick_swap_kills',3),('combat.portal_kills',2)]:
            for season in ({},{'season':'initial'}):
                board=self.service.public('leaderboards',{**season,'metric':metric})
                self.assertEqual(board['rows'][0]['value'],count)
                profile=self.service.public('players/'+board['rows'][0]['playerId'],season)
                self.assertEqual(profile['totals']['totals'][metric],count)
                self.assertEqual(profile['totals']['coverage'][metric],1)
        human=next(p for p in self.service.public('matches')['matches'][0]['players'] if p['displayName']=='Alice')
        self.assertEqual(human['metrics']['combat.portal_kills'],2)
        revision=copy.deepcopy(self.value);revision.update(observationId='portal-correction',sourceRevision=2)
        revision['scoreboard']['rows'][0]['nativeMatchStats']=match_stats(portalKills=0)
        self.add(revision)
        human=next(p for p in self.service.public('matches')['matches'][0]['players'] if p['displayName']=='Alice')
        self.assertEqual(human['metrics']['combat.portal_kills'],0)
        self.assertNotIn('combat.quick_swap_kills',human['metrics'])

    def test_revision_replaces_counts_and_missing_does_not_become_zero(self):
        self.value['scoreboard']['rows'][0]['nativeMatchStats']=match_stats(mvps=1,teabags=4)
        self.add(self.base);self.add(self.value)
        revision=copy.deepcopy(self.value);revision.update(observationId='match-stats-correction',sourceRevision=2)
        revision['scoreboard']['rows'][0]['nativeMatchStats']=match_stats(teabags=0)
        self.add(revision)
        row=next(p for p in self.service.public('matches')['matches'][0]['players'] if p['displayName']=='Alice')
        self.assertEqual(row['metrics']['social.teabags'],0)
        self.assertNotIn('performance.mvps',row['metrics'])

    def test_invalid_counts_contexts_and_private_fields_are_rejected(self):
        for evidence in [match_stats(mvps=2),match_stats(mvps=True),match_stats(teabags=-1),
                         match_stats(teabags=1.5),match_stats(quickSwapKills=True),match_stats(portalKills=-1),match_stats(unknown=1),
                         {**match_stats(mvps=1),'address':12345}]:
            invalid=copy.deepcopy(self.value);invalid['scoreboard']['rows'][0]['nativeMatchStats']=evidence
            with self.subTest(evidence=evidence),self.assertRaises(Problem):validate(invalid)
        for key,value in [('team','1'),('map','GF1047MapData:MapData_Core'),('weapon','loadoutitem:'+'a'*32)]:
            invalid=copy.deepcopy(self.value);evidence=match_stats(mvps=1)
            evidence['context'][key]=value;invalid['scoreboard']['rows'][0]['nativeMatchStats']=evidence
            with self.subTest(key=key),self.assertRaises(Problem):validate(invalid)

    def test_match_and_team_awards_cannot_name_multiple_winners(self):
        for key in ('mvps','teamMvps','bestOnTeam'):
            invalid=copy.deepcopy(self.value)
            for row in invalid['scoreboard']['rows']:
                row['nativeMatchStats']=match_stats(**{key:1});row['teamIndex']=1
            with self.subTest(key=key),self.assertRaises(Problem):validate(invalid)

    def test_generic_participants_cannot_spoof_new_native_metrics(self):
        for metric in ('performance.mvps','performance.team_mvps','performance.best_on_team','social.teabags','combat.headshot_kills','combat.quick_swap_kills','combat.portal_kills'):
            invalid=copy.deepcopy(self.base);invalid['participants'][0].setdefault('metrics',{})[metric]=1
            with self.subTest(metric=metric),self.assertRaises(Problem):validate(invalid)

    def test_old_observations_have_no_new_synthetic_zeros(self):
        row=next(p for p in consolidate([self.base,self.value])['participants'] if not p['isBot'])
        self.assertNotIn('social.teabags',row['metrics'])
        self.assertNotIn('performance.mvps',row['metrics'])

if __name__=='__main__':unittest.main()
