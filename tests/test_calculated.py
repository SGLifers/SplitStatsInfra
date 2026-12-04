import copy
import json
import unittest

from splitstats.model import consolidate, digest
from splitstats.player_outcomes import player_outcome
from splitstats.ratios import paired_totals, calculated_boards
from splitstats.service import Service
from splitstats.store import MemoryStore
from test_service import observation
from test_scoreboards import native
from test_native_counters import counters


class CalculatedTests(unittest.TestCase):
    def test_averages_results_and_portal_ratio_require_their_own_evidence(self):
        rows = [{'metrics': {'matches':1, 'combat.kills':8, 'portals.placed':2, 'portals.fired':4}, 'outcome':'win'},
                {'metrics': {'matches':1, 'combat.kills':0, 'portals.placed':0, 'portals.fired':0}, 'outcome':'draw'},
                {'metrics': {'matches':1, 'combat.deaths':9}, 'outcome':'loss'},
                {'metrics': {'matches':1, 'combat.kills':None, 'portals.placed':100}}]
        r = paired_totals(rows)
        self.assertEqual(r['avgKills'], {'numerator':8, 'denominator':2, 'coveredMatches':2})
        self.assertEqual(r['winRate'], {'numerator':1, 'denominator':3, 'coveredMatches':3})
        self.assertEqual(r['portalAccuracy'], {'numerator':2, 'denominator':4, 'coveredMatches':2})
        self.assertEqual(calculated_boards([{'playerId':'p','displayName':'Player','ratios':r}])['calculated.portalAccuracy'][0]['value'],50)
        self.assertEqual(paired_totals([rows[-1]])['portalAccuracy']['coveredMatches'], 0)

    def test_exact_ranking_ties_infinity_zero_and_unknown_are_json_safe(self):
        def profile(pid,n,d):
            return {'playerId':pid,'displayName':pid,'ratios':{'kdr':{'numerator':n,'denominator':d,'coveredMatches':1}}}
        rows = calculated_boards([profile('zero',0,2),profile('unknown',0,0),profile('inf',3,0),
                                  profile('b',2,3),profile('a',4,6),profile('near',667,1000)])['calculated.kdr']
        self.assertEqual([r['playerId'] for r in rows], ['inf','near','a','b','zero'])
        self.assertEqual([r['rank'] for r in rows], [1,2,3,3,5])
        self.assertEqual(rows[0]['valueKind'], 'infinity'); self.assertIsNone(rows[0]['value'])
        json.dumps(rows,allow_nan=False)

    def test_outcomes_require_native_team_identity_or_unique_original_ffa_name(self):
        b=observation();v=native(b)
        for row,tid,name in zip(v['scoreboard']['rows'],[1,0],['Bravo','Alpha']):
            row.update(gameTeamId=tid,teamName=name)
        m=consolidate([b,v])
        self.assertEqual(player_outcome(m,m['participants'][0]),'loss')
        self.assertIsNone(player_outcome(m,m['participants'][1]))  # bot
        unmatched=copy.deepcopy(m['participants'][0]);unmatched.pop('teamIndex')
        self.assertIsNone(player_outcome(m,unmatched))  # a log team label alone cannot identify its native team
        del m['scoreboardTeamNames']; self.assertIsNone(player_outcome(m,m['participants'][0]))
        b['mode']['family']='ffa'; b['participants'][0]['displayName']='Cass - Discord.gg/SGLifers'
        b['rounds'][0].update(winners=[b['participants'][0]['displayName']],scores=[{'kind':'player','label':b['participants'][0]['displayName'],'value':25}])
        m=consolidate([b]);self.assertEqual(player_outcome(m,m['participants'][0]),'win')
        m['participants'][0]['ambiguousName']=True;self.assertIsNone(player_outcome(m,m['participants'][0]))
        m['rounds'][0].update(outcome='Experience.Outcome.Draw',winners=[])
        self.assertEqual(player_outcome(m,m['participants'][0]),'draw')

    def test_takedown_uses_series_not_final_round(self):
        b=observation();b['mode']['family']='takedown'
        b['rounds']=[{**copy.deepcopy(b['rounds'][0]),'ordinal':i+1,'winners':['Team_'+str(team)]} for i,team in enumerate([0,0,1])]
        v=native(b)
        for row,tid,name in zip(v['scoreboard']['rows'],[0,1],['Alpha','Bravo']): row.update(gameTeamId=tid,teamName=name)
        m=consolidate([b,v]);self.assertEqual(player_outcome(m,m['participants'][0]),'win')
        m['rounds'][0]['ordinal']=9;self.assertIsNone(player_outcome(m,m['participants'][0]))

    def test_publication_revision_refresh_and_historical_result_backfill(self):
        store=MemoryStore();queue=[];s=Service(store,'guild',queue.append,clock=lambda:1795694400)
        def add(value):
            s.receive(value,'host')
            while queue:s.process(queue.pop(0))
        b=observation();v=native(b)
        for row,tid,name in zip(v['scoreboard']['rows'],[0,1],['Alpha','Bravo']): row.update(gameTeamId=tid,teamName=name)
        v['scoreboard']['rows'][0]['nativeCounters']=counters()
        add(b);add(v)
        s.submit_admin({'action':'link','gameName':'Alice','discordId':'123456'},'admin','calc-link')
        while queue:s.process(queue.pop(0))
        pid=digest(['guild','123456'])[:32]
        for query in ({},{'season':'initial'},{'mode':'community~domination~unknown'}):
            rows=s.public('leaderboards',{**query,'metric':'calculated.winRate'})['rows']
            self.assertEqual(rows[0]['value'],100);self.assertEqual(rows[0]['coveredMatches'],1)
            self.assertEqual(len(rows),1)
            self.assertEqual(s.public('leaderboards',{**query,'metric':'calculated.shotAccuracy'})['rows'][0]['value'],100)
        metrics=s.public('metrics')['metrics']
        self.assertTrue(next(m for m in metrics if m['key']=='calculated.winRate')['available'])
        self.assertTrue(next(m for m in metrics if m['key']=='calculated.portalAccuracy')['available'])
        self.assertEqual(s.public('leaderboards',{'metric':'calculated.portalAccuracy'})['rows'][0]['value'],100)
        profile=s.public('players/'+pid);before=copy.deepcopy(store.items)
        # An older contribution has no result field, even though canonical native evidence exists.
        key='CONTRIB#guild#'+pid+'#community'
        for mid,row in store.query(key):
            row.pop('outcome');store.put(key,mid,row)
        old=store.get('PUBLICPLAYER#guild#'+pid,'community');old['ratios'].pop('winRate');store.put('PUBLICPLAYER#guild#'+pid,'community',old)
        backups=[]
        s.refresh_player_ratios(apply=True,backup=lambda *args:backups.append(args))
        after=s.public('players/'+pid)
        self.assertEqual(after['ratios']['winRate']['numerator'],1)
        self.assertEqual(after['totals'],profile['totals']);self.assertEqual(len(backups),1)
        self.assertNotIn('outcome',store.query(key)[0][1])  # refresh never changes contributions
        for k,value in before.items():
            if k[0].startswith(('MATCHES#','MATCHOBS#','ALIAS#','TOTALS#')): self.assertEqual(store.items[k],value)
        # The board refresh replaces calculated rows while retaining raw boards and history.
        ref=store.get('PUBLICMODES#guild','community');doc=json.loads(store.read_archive(ref['path']))
        del doc['leaderboards']['calculated.winRate'];store.archive('old-board',json.dumps(doc).encode());store.put('PUBLICMODES#guild','community',{**ref,'path':'old-board'})
        board_backups=[];s.refresh_calculated_board('community',True,lambda *args:board_backups.append(args))
        current=store.get('PUBLICMODES#guild','community');new=json.loads(store.read_archive(current['path']))
        self.assertEqual(new['recent'],doc['recent']);self.assertEqual(new['leaderboards']['combat.kills'],doc['leaderboards']['combat.kills'])
        self.assertEqual(new['leaderboards']['calculated.winRate'][0]['value'],100);self.assertEqual(len(board_backups),1)
        self.assertFalse(s.refresh_calculated_board('community')['changed'])

    def test_targeted_counter_refresh_preserves_existing_result_inputs_and_segment_history(self):
        store=MemoryStore();s=Service(store,'guild')
        old={'displayName':'Test','ratios':{'winRate':{'numerator':3,'denominator':5,'coveredMatches':5},'portalsPlacedEntered':{}},
             'segments':{'arena':{'matchCount':7,'recent':[{'id':'kept'}],'ratios':{'winRate':{'numerator':2,'denominator':3,'coveredMatches':3}}}},'totals':{'totals':{'matches':7}},'recent':[{'id':'global-kept'}]}
        store.put('PUBLICPLAYER#guild#player','community',old);store.put('TOTALS#guild#community','player',{'totals':{'matches':7}})
        store.put('CONTRIB#guild#player#community','m1',{'mode':'tdm','metrics':{'portals.fired':10,'portals.placed':8}})
        store.put('CONTRIB#guild#player#community','m2',{'mode':'arena_royale','metrics':{'portals.fired':4,'portals.placed':0}})
        s.refresh_player_ratios(apply=True,backup=lambda *args:None,calculations=['portalAccuracy'])
        new=store.get('PUBLICPLAYER#guild#player','community')
        self.assertEqual(new['ratios']['winRate'],old['ratios']['winRate']);self.assertNotIn('portalsPlacedEntered',new['ratios'])
        self.assertEqual(new['ratios']['portalAccuracy'],{'numerator':8,'denominator':14,'coveredMatches':2})
        self.assertEqual(new['segments']['arena']['ratios']['portalAccuracy'],{'numerator':8,'denominator':10,'coveredMatches':1})
        self.assertEqual(new['segments']['arena']['ratios']['winRate'],old['segments']['arena']['ratios']['winRate'])
        self.assertEqual(new['segments']['arena']['recent'],old['segments']['arena']['recent']);self.assertEqual(new['recent'],old['recent'])
