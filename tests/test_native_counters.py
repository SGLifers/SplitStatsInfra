import copy
import unittest

from test_scoreboards import native
from test_service import observation
from splitstats.model import Problem, consolidate, digest, validate
from splitstats.native_counters import PROFILE, metrics
from splitstats.service import Service
from splitstats.store import MemoryStore


def counters():
    return {"profile": PROFILE, "context": {
        "team": "0", "platform": "Steam", "gameMode": "PortalWarsGameVariant:GV_Deathmatch_Team_1round_Default",
        "variantCategory": "VariantCategory.Arena.Deathmatch", "map": "GF1047MapData:MapData_Abyss",
        "mapCategory": "MapCategory.Arena", "faction": "PortalWarsFactionDefinition:Faction_Generic"},
        "weapons": [{"item": "loadoutitem:" + "a"*32, "counts": {
            "assists": 1, "shotsFired": 5, "hits": 5, "precisionHits": 2, "reloads": 1}},
            {"item": "dependentloadoutitem:" + "b"*32, "counts": {"portalsFired": 2, "portalsPlaced": 2}}]}


class CounterTests(unittest.TestCase):
    def gun_game(self):
        base = observation()
        base.update(mode={'family':'unknown','rulesScope':'unknown'},modeEvidence=['GunGame'],medals=[])
        value = native(base, True)
        value['scoreboard'].update(modeName='Gun Game',columns=['XP','Damage','Deaths'])
        for row in value['scoreboard']['rows']:
            row['cells']=['1200','2500','0']
        evidence=counters()
        evidence['context'].update(gameMode='PortalWarsGameVariant:GV_GunGame_FFA_Default',
                                   variantCategory='VariantCategory.Arena.GunGame')
        evidence['weapons']=[{'item':'loadoutitem:'+format(i,'032x'),'counts':{'kills':1}} for i in range(1,26)]
        value['scoreboard']['rows'][0]['nativeCounters']=evidence
        return base,value

    def test_gun_game_native_kills_reach_matches_profiles_and_boards_once(self):
        base,value=self.gun_game()
        validate(value)
        self.add(base);self.add(value);self.add(value)
        match=self.service.public('matches')['matches'][0]
        human=next(p for p in match['players'] if p['displayName']=='Alice')
        self.assertEqual(human['metrics']['combat.kills'],25)
        board=self.service.public('leaderboards',{'metric':'combat.kills'})
        self.assertEqual(board['rows'][0]['value'],25)
        pid=board['rows'][0]['playerId']
        self.assertEqual(self.service.public('players/'+pid)['totals']['totals']['combat.kills'],25)
        revision=copy.deepcopy(value);revision.update(observationId='kills-revision',sourceRevision=2)
        revision['scoreboard']['rows'][0]['nativeCounters']['weapons'][0]['counts']['kills']=2
        self.add(revision)
        self.assertEqual(self.service.public('players/'+pid)['totals']['totals']['combat.kills'],26)

    def test_native_kills_never_replace_displayed_kills_or_invent_missing_zero(self):
        base,value=self.gun_game()
        value['scoreboard']['columns'].append('Kills')
        for row in value['scoreboard']['rows']:row['cells'].append('0')
        human=lambda v:next(p for p in consolidate([base,v])['participants'] if not p['isBot'])
        self.assertEqual(human(value)['metrics']['combat.kills'],0)
        value['scoreboard']['rows'][0]['cells'][-1]='unknown'
        self.assertNotIn('combat.kills',human(value)['metrics'])
        value['scoreboard']['columns'].pop()
        for row in value['scoreboard']['rows']:row['cells'].pop()
        del value['scoreboard']['rows'][0]['nativeCounters']
        self.assertNotIn('combat.kills',human(value)['metrics'])

    def test_kills_require_verified_gun_game_context_and_ffa_scoreboard(self):
        _,value=self.gun_game()
        for change in [lambda v:v['scoreboard'].update(isFreeForAll=False),
                       lambda v:v['scoreboard'].update(modeName='Team Deathmatch'),
                       lambda v:v['scoreboard']['rows'][0]['nativeCounters']['context'].update(gameMode='PortalWarsGameVariant:GV_Deathmatch_Team_1round_Default'),
                       lambda v:v['scoreboard']['rows'][0]['nativeCounters']['context'].update(variantCategory='VariantCategory.Arena.Deathmatch')]:
            invalid=copy.deepcopy(value);change(invalid)
            with self.subTest(change=change),self.assertRaises(Problem):validate(invalid)

    def test_arena_biome_context_reaches_public_stats_without_losing_its_scope(self):
        self.base['mode'] = {'family':'arena_royale','rulesScope':'unknown'}
        self.base['modeEvidence'] = ['Hangman']
        self.base['map'] = '/MAP_HangmanR3/HangmanR3_Main'
        self.value = native(self.base)
        evidence = counters()
        evidence['context'].update(biome='North',gameMode='PortalWarsGameVariant:GV_Hangman_Team_1BiomeVote',
            map='GF1047MapData:MapData_HangmanR3',mapCategory='MapCategory.Hangman',variantCategory='VariantCategory.Hangman')
        self.value['scoreboard']['rows'][0].update(gameTeamId=0,nativeCounters=evidence)
        self.add(self.base);self.add(self.value)
        match = self.service.public('matches')['matches'][0]
        self.assertEqual(match['mode'],'arena_royale')
        self.assertEqual(match['players'][0]['metrics']['combat.shots_fired'],5)
        self.assertEqual(match['players'][0]['metrics']['portals.placed'],2)
        self.assertNotIn('biome',match['players'][0])
        for key,bad in [('biome',''),('gameMode','PortalWarsGameVariant:GV_Deathmatch_Team_1round_Default'),('mapCategory','MapCategory.Arena')]:
            value = copy.deepcopy(self.value);value['scoreboard']['rows'][0]['nativeCounters']['context'][key]=bad
            with self.subTest(key=key),self.assertRaises(Problem):validate(value)

    def setUp(self):
        self.base = observation()
        self.value = native(self.base)
        self.value['scoreboard']['rows'][0]['nativeCounters'] = counters()
        self.store = MemoryStore()
        self.queue = []
        self.service = Service(self.store, 'guild', self.queue.append, clock=lambda: 1795694400)

    def add(self, value):
        self.service.receive(value, 'host')
        while self.queue:
            self.service.process(self.queue.pop(0))

    def test_seven_metrics_flow_through_totals_seasons_matches_and_leaderboards_once(self):
        self.add(self.base)
        self.add(self.value)
        self.service.submit_admin({'action':'link','gameName':'Alice','discordId':'123456'}, 'admin', 'link-counter')
        while self.queue:
            self.service.process(self.queue.pop(0))
        pid = digest(['guild', '123456'])[:32]
        for season in (None, 'initial'):
            query = {'season':season} if season else {}
            profile = self.service.public('players/' + pid, query)
            for key, count in metrics(counters()).items():
                self.assertEqual(profile['totals']['totals'][key], count)
                self.assertEqual(profile['totals']['coverage'][key], 1)
                board = self.service.public('leaderboards', {**query,'metric':key})
                self.assertEqual(board['rows'][0]['value'], count)
            recent = self.service.public('players/' + pid + '/matches', query)['matches']
            self.assertEqual(len(recent), 1)
        before = copy.deepcopy(self.service.public('players/' + pid))
        self.add(self.value)
        self.assertEqual(self.service.public('players/' + pid), before)

    def test_revisions_replace_counts_and_missing_fields_do_not_become_zero(self):
        self.add(self.base)
        self.add(self.value)
        revision = copy.deepcopy(self.value)
        revision.update(observationId='counter-revision', sourceRevision=2)
        counts = revision['scoreboard']['rows'][0]['nativeCounters']['weapons'][0]['counts']
        counts['hits'] = 7
        counts['assists'] = 0
        del counts['precisionHits']
        self.add(revision)
        combined = consolidate([self.base, self.value, revision])
        human = next(p for p in combined['participants'] if not p['isBot'])
        self.assertEqual(human['metrics']['combat.hits'], 7)
        self.assertEqual(human['metrics']['combat.assists'], 0)
        self.assertNotIn('combat.precision_hits', human['metrics'])

    def test_disjoint_weapons_sum_and_bots_remain_excluded_from_public_totals(self):
        self.value['scoreboard']['rows'][0]['nativeCounters']['weapons'].append(
            {'item':'loadoutitem:'+'c'*32,'counts':{'shotsFired':3,'hits':2}})
        self.value['scoreboard']['rows'][1]['nativeCounters'] = counters()
        validate(self.value)
        combined = consolidate([self.base, self.value])
        human = next(p for p in combined['participants'] if not p['isBot'])
        self.assertEqual(human['metrics']['combat.shots_fired'], 8)
        self.assertEqual(human['metrics']['combat.hits'], 7)
        self.add(self.base); self.add(self.value)
        board = self.service.public('leaderboards', {'metric':'combat.assists'})
        self.assertEqual(len(board['rows']), 1)

    def test_rejects_private_fields_overlaps_unknown_values_and_team_mismatches(self):
        changes = [
            lambda c: c.update(address=123456),
            lambda c: c['context'].update(keyIndex=42),
            lambda c: c['context'].update(scope='life'),
            lambda c: c['weapons'].append(copy.deepcopy(c['weapons'][0])),
            lambda c: c['weapons'][0]['counts'].update(hits=True),
            lambda c: c['weapons'][0]['counts'].update(hits=-1),
            lambda c: c['weapons'][0]['counts'].update(hits=1.5),
            lambda c: c['weapons'][0]['counts'].update(hits=10**12+1),
            lambda c: c['weapons'][0]['counts'].update(futureStat=2),
            lambda c: c['context'].update(team='1'),
        ]
        for change in changes:
            with self.subTest(change=change):
                value = copy.deepcopy(self.value)
                value['scoreboard']['rows'][0]['gameTeamId'] = 0
                change(value['scoreboard']['rows'][0]['nativeCounters'])
                with self.assertRaises(Problem):
                    validate(value)
        fake = observation()
        fake['source'] = 'scoreboard'; fake['rounds']=[]; fake['medals']=[]
        fake['participants'][0]['metrics'] = {'combat.assists':5}
        with self.assertRaises(Problem):
            validate(fake)

    def test_natural_team_timeout_ties_remain_draws_without_inventing_winners(self):
        base = observation()
        base['rounds'][0].update(outcome='Experience.Outcome.Tie.AllParticipants',
            reason='Experience.OutcomeReason.Timeout.Normal',winners=['Team_0','Team_1'])
        for score in base['rounds'][0]['scores']:
            score['value'] = 0
        combined = consolidate([base])
        self.assertTrue(combined['eligible'])
        from splitstats.outcomes import match_result
        result = match_result(combined)
        self.assertTrue(result['draw']); self.assertIsNone(result['winner'])
        base['rounds'][0]['scores'][1]['value'] = 1
        self.assertFalse(consolidate([base])['eligible'])


if __name__ == '__main__':
    unittest.main()
