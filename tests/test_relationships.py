import copy
import unittest

from splitstats.model import consolidate, digest
from splitstats.relationships import match_relationships, relationship_summary
from splitstats.service import Service
from splitstats.store import MemoryStore
from test_service import observation
from test_scoreboards import native


def game(n=1, winner=0, ffa=False):
    base=observation(n)
    template=base['participants'][0]
    base['participants']=[{**template,'id':'p'+str(i+1),'displayName':name,'isBot':False} for i,name in enumerate(['Alice','Bob','Carol','Dave'])]
    if ffa:
        base['mode']['family']='ffa'
        base['rounds'][0].update(winners=['Alice'],scores=[{'kind':'player','label':p['displayName'],'value':10-i}for i,p in enumerate(base['participants'])])
    else:base['rounds'][0]['winners']=['Team_'+str(winner)]
    value=native(base,ffa)
    for i,row in enumerate(value['scoreboard']['rows']):
        row['isBot']=False
        if not ffa:
            tid=int(i>=2);row.update(gameTeamId=tid,teamName=['Alpha','Bravo'][tid],teamIndex=[7,2][tid])
    return base,value


class RelationshipTests(unittest.TestCase):
    def test_team_meetings_use_native_sides_exclude_self_bots_and_placeholders(self):
        b,v=game();m=consolidate([b,v]);roster={p['displayName']:p for p in m['participants']}
        rows=match_relationships(m,roster)
        self.assertNotIn('Alice',rows['Alice'])
        self.assertEqual(rows['Alice']['Bob'],{'opponentMatches':0,'teammateMatches':1,'winsAgainst':0,'lossesAgainst':0,'winsTogether':1})
        self.assertEqual(rows['Alice']['Carol']['winsAgainst'],1);self.assertEqual(rows['Carol']['Alice']['lossesAgainst'],1)
        roster['Dave']['isBot']=True;roster['Bob']['displayName']='Ace 9';roster['Carol'].pop('teamIndex')
        self.assertEqual(match_relationships(m,roster),{'Alice':{}})
        m['eligible']=False;self.assertEqual(match_relationships(m,roster),{})

    def test_ffa_only_winner_beats_losers_and_draws_only_add_meetings(self):
        b,v=game(ffa=True);m=consolidate([b,v]);rows=match_relationships(m,{p['displayName']:p for p in m['participants']})
        self.assertEqual(rows['Alice']['Bob']['winsAgainst'],1)
        self.assertEqual(rows['Bob']['Carol']['opponentMatches'],1)
        self.assertEqual(rows['Bob']['Carol']['winsAgainst'],0);self.assertEqual(rows['Bob']['Carol']['lossesAgainst'],0)
        self.assertEqual(rows['Alice']['Bob']['teammateMatches'],0)
        b,v=game();b['rounds'][0].update(outcome='Experience.Outcome.Draw',winners=[])
        m=consolidate([b,v]);rows=match_relationships(m,{p['displayName']:p for p in m['participants']})
        self.assertEqual(rows['Alice']['Bob']['teammateMatches'],1);self.assertEqual(rows['Alice']['Bob']['winsTogether'],0)
        self.assertEqual(rows['Alice']['Carol']['opponentMatches'],1);self.assertEqual(rows['Alice']['Carol']['lossesAgainst'],0)

    def test_percentage_minimum_exact_ties_and_count_leader_can_differ(self):
        people={key:{'displayName':key} for key in ('a','b','one','more')}
        counts=lambda n,m:{'opponentMatches':m,'lossesAgainst':n}
        rows=[{'relationships':{'a':counts(10,12),'b':counts(5,6),'one':counts(1,1),'more':counts(20,40)}}]
        summary=relationship_summary(rows,people)
        self.assertEqual(summary['enemy']['byCount']['playerId'],'more')
        self.assertEqual(summary['enemy']['byPercentage']['playerId'],'a')
        self.assertIsNone(summary['victim']['byCount']);self.assertIsNone(summary['handHolder']['byPercentage'])
        rows[0]['relationships']['b']=counts(15,18)
        summary=relationship_summary(rows,people)
        self.assertEqual(summary['enemy']['byPercentage']['playerId'],'b')
        self.assertEqual(summary['enemy']['byPercentage']['tiedCount'],1)

    def test_takedown_counts_one_series_and_multiteam_losers_do_not_beat_each_other(self):
        b,v=game();b['mode']['family']='takedown'
        b['rounds']=[{**copy.deepcopy(b['rounds'][0]),'ordinal':i+1,'winners':['Team_'+str(w)]}for i,w in enumerate([0,0,1])]
        m=consolidate([b,v]);rows=match_relationships(m,{p['displayName']:p for p in m['participants']})
        self.assertEqual(rows['Alice']['Bob']['teammateMatches'],1);self.assertEqual(rows['Alice']['Bob']['winsTogether'],1)
        self.assertEqual(rows['Alice']['Carol']['winsAgainst'],1)
        b,v=game()
        for i,row in enumerate(v['scoreboard']['rows']):row.update(gameTeamId=i,teamIndex=8-i,teamName=['Alpha','Bravo','Charlie','Delta'][i])
        m=consolidate([b,v]);rows=match_relationships(m,{p['displayName']:p for p in m['participants']})
        self.assertEqual(rows['Bob']['Carol']['opponentMatches'],1);self.assertEqual(rows['Bob']['Carol']['winsAgainst'],0)
        self.assertEqual(rows['Bob']['Alice']['lossesAgainst'],1)

    def test_full_history_identity_merge_correction_and_scoped_profiles(self):
        store=MemoryStore();queue=[];s=Service(store,'guild',queue.append,clock=lambda:1795694400)
        def add(value):
            s.receive(value,'host')
            while queue:s.process(queue.pop(0))
        def link(name,discord):
            s.submit_admin({'action':'link','gameName':name,'discordId':discord},'admin','link-'+discord)
            while queue:s.process(queue.pop(0))
            return digest(['guild',discord])[:32]
        alice=link('Alice','123456')
        for n in range(1,13):
            b,v=game(n,0 if n<=7 else 1);add(b);add(v)
        for q in ({},{'season':'initial'}):
            p=s.public('players/'+alice,q);r=p['relationships']
            self.assertEqual(r['enemy']['byCount']['count'],5)
            self.assertEqual(r['victim']['byCount']['count'],7)
            self.assertEqual(r['handHolder']['byPercentage']['matches'],12)
            self.assertEqual(r['handHolder']['byCount']['count'],7)
            self.assertEqual(p['segments']['arena']['relationships'],r)
            self.assertIsNone(p['segments']['arena_royale']['relationships']['enemy']['byCount'])
            self.assertEqual(len(s.public('players/'+alice+'/matches',q)['matches']),10)
            self.assertTrue(all('relationships'not in row for row in s.public('players/'+alice+'/matches',q)['matches']))
            self.assertTrue(all('relationships'not in row for row in p['segments']['arena']['recent']))
        bob=link('Bob','123457');p=s.public('players/'+alice)
        self.assertEqual(p['relationships']['handHolder']['byCount']['playerId'],bob)
        self.assertEqual(p['relationships']['handHolder']['byCount']['count'],7)
        revised,_=game(1,1);revised.update(sourceRevision=2,observationId='corrected-result');add(revised)
        p=s.public('players/'+alice)
        self.assertEqual(p['relationships']['victim']['byCount']['count'],6)
        self.assertEqual(p['relationships']['enemy']['byCount']['count'],6)
        self.assertEqual(p['relationships']['handHolder']['byCount']['count'],6)
        before=copy.deepcopy(store.items)
        # Simulate older rows without pair evidence. A refresh derives it read-only.
        for mid,row in store.query('CONTRIB#guild#'+alice+'#community'):
            row.pop('relationships');store.put('CONTRIB#guild#'+alice+'#community',mid,row)
        old=store.get('PUBLICPLAYER#guild#'+alice,'community');old.pop('relationships');store.put('PUBLICPLAYER#guild#'+alice,'community',old)
        backups=[];s.refresh_player_ratios(limit=20,apply=True,backup=lambda *args:backups.append(args))
        self.assertEqual(s.public('players/'+alice)['relationships'],p['relationships'])
        for key,value in before.items():
            if key[0].startswith(('MATCHES#','MATCHOBS#','TOTALS#','ALIAS#')):self.assertEqual(store.items[key],value)
        self.assertTrue(all('relationships'not in row for _,row in store.query('CONTRIB#guild#'+alice+'#community')))
        self.assertEqual(s.refresh_player_ratios(limit=20)['changed'],0)
        _,revision=game(2);revision.update(sourceRevision=2,observationId='corrected-bot');revision['scoreboard']['rows'][1]['isBot']=True;add(revision)
        p=s.public('players/'+alice)
        self.assertEqual(p['relationships']['handHolder']['byCount']['matches'],11)
        self.assertEqual(p['relationships']['handHolder']['byCount']['count'],5)
