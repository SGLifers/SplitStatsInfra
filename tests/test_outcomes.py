import copy
import unittest
from splitstats.outcomes import match_result
from splitstats.model import consolidate, validate, Problem
import test_scoreboards as fixtures
from test_scoreboards import native
from test_service import observation


class ResultTests(unittest.TestCase):
    def base(self):
        m = observation()
        m['eligible'] = True
        m['scoreboardTeamNames'] = {'Team_0':'Alpha','Team_1':'Bravo'}
        m['rounds'][0]['reason'] = 'Experience.OutcomeReason.ScoreLimitReached'
        return m

    def test_explicit_team_points_and_named_winner(self):
        result = match_result(self.base())
        self.assertEqual(result['scores'],[{'name':'Alpha','value':100},{'name':'Bravo','value':80}])
        self.assertEqual(result['winner'],'Alpha')
        self.assertEqual(result['endedReason'],'Experience.OutcomeReason.ScoreLimitReached')

    def test_legacy_team_ids_never_become_invented_names(self):
        m = self.base(); del m['scoreboardTeamNames']
        r = match_result(m)
        self.assertIsNone(r['winner'])
        self.assertEqual([s['value'] for s in r['scores']],[100,80])

    def test_ffa_uses_player_outcome_and_player_points_not_team_aggregate(self):
        m = self.base(); m['mode']['family']='ffa'
        m['rounds'][0]['winners']=['Alice']
        m['rounds'][0]['scores'].append({'kind':'player','label':'Alice','value':30})
        r=match_result(m)
        self.assertEqual((r['winner'],r['winnerKind'],r['scores']),('Alice','player',[{'name':'Alice','value':30}]))
        m['rounds'][0]['scores'].pop()
        self.assertEqual(match_result(m)['winner'],'Alice')
        self.assertEqual(match_result(m)['scores'],[])

    def test_draw_and_scoreless_arena_preserve_unknowns(self):
        m=self.base(); m['rounds'][0].update(outcome='Experience.Outcome.Draw',winners=[])
        self.assertTrue(match_result(m)['draw']); self.assertIsNone(match_result(m)['winner'])
        m['mode']['family']='arena_royale'; m['rounds'][0].update(outcome='Experience.Outcome.Winner',winners=['Team_1'],scores=[])
        r=match_result(m); self.assertEqual(r['scores'],[]); self.assertEqual(r['winner'],'Bravo')
        m['eligible']=False
        self.assertIsNone(match_result(m)['endedReason'])

    def test_conflicting_points_are_unknown(self):
        m=self.base(); m['rounds'][0]['scores'].append({'kind':'team','label':'Team_0','value':900})
        self.assertEqual(match_result(m)['scores'],[])

    def test_takedown_aggregates_explicit_round_wins(self):
        m=self.base(); m['mode']['family']='takedown'; m['rounds']=[]
        for i,winner in enumerate([0,1,0,0]):
            m['rounds'].append({'ordinal':i+1,'outcome':'Experience.Outcome.Winner','reason':'Experience.OutcomeReason.Takedown.TeamWipe','winners':['Team_'+str(winner)],'scores':[{'kind':'team','label':'Team_'+str(t),'value':int(t==winner)} for t in (0,1)]})
        r=match_result(m)
        self.assertEqual([s['value'] for s in r['scores']],[3,1]); self.assertEqual(r['winner'],'Alpha')
        self.assertEqual(r['scoreKind'],'round_wins')
        m['rounds'][0]['scores'][0]['value']=100
        self.assertEqual([s['value'] for s in match_result(m)['scores']],[3,1])
        m['rounds'][0]['scores'][1]['label']='Team_7'
        self.assertEqual(match_result(m)['scores'],[])

    def test_display_name_does_not_replace_takedown_series_rules_and_rounds_are_exposed(self):
        b=observation();b['mode']['family']='takedown'
        b['rounds']=[{'ordinal':i+1,'outcome':'Experience.Outcome.Winner','reason':'Experience.OutcomeReason.Takedown.TeamWipe',
                      'winners':['Team_0'],'scores':[{'kind':'team','label':'Team_0','value':points[0]},
                                                   {'kind':'team','label':'Team_1','value':points[1]}]}
                     for i,points in enumerate([(7,4),(8,2),(12,6)])]
        v=native(b);v['scoreboard']['modeName']='Takedown Classic'
        for row,tid,name in zip(v['scoreboard']['rows'],[1,0],['Bravo','Alpha']):row.update(gameTeamId=tid,teamName=name)
        merged=consolidate([b,v]);self.assertEqual(merged['mode']['family'],'takedown_classic')
        self.assertEqual(merged['modeFamily'],'takedown')
        result=match_result(merged)
        self.assertEqual((result['winner'],[r['value'] for r in result['scores']]),('Alpha',[3,0]))
        self.assertEqual([r['winner'] for r in result['rounds']],['Alpha']*3)
        self.assertEqual([[s['value'] for s in r['scores']] for r in result['rounds']],[[7,4],[8,2],[12,6]])
        self.assertEqual([r['ordinal'] for r in result['rounds']],[1,2,3])


class ProjectionTests(unittest.TestCase):
    setUp=fixtures.NativeTests.setUp
    drain=fixtures.NativeTests.drain
    add=fixtures.NativeTests.add

    def test_team_ids_are_distinct_from_presentation_order_and_reindex_keeps_totals(self):
        base=observation(); value=native(base)
        for row,game_id,name in zip(value['scoreboard']['rows'],[1,0],['Bravo','Alpha']):
            row.update(gameTeamId=game_id,teamName=name)
        validate(value)
        self.assertEqual(consolidate([base,value])['scoreboardTeamNames'],{'Team_1':'Bravo','Team_0':'Alpha'})
        self.add(base); self.add(value)
        before=self.s.public('players/'+self.pid)['totals']
        recent=self.s.public('matches')['matches'][0]
        self.assertEqual(recent['result']['winner'],'Alpha'); self.assertEqual(recent['playerCount'],1)
        for key,record in self.store.query('MATCHES#guild'):
            self.s._index(key,record['match'],record['receivedAt'])
        self.assertEqual(self.s.public('players/'+self.pid)['totals'],before)
        self.assertEqual(self.s.public('matches')['matches'][0]['result'],recent['result'])

    def test_invalid_duplicate_or_inconsistent_ids_are_rejected(self):
        for invalid in [-1,32,True,1.5,'1',None]:
            v=native(observation());v['scoreboard']['rows'][0]['gameTeamId']=invalid
            with self.assertRaises(Problem): validate(v)
        v=native(observation())
        for row in v['scoreboard']['rows']: row['gameTeamId']=0
        with self.assertRaises(Problem): validate(v)
        v['scoreboard']['rows'][1]['teamIndex']=1;v['scoreboard']['rows'][1]['gameTeamId']=1
        with self.assertRaises(Problem): validate(v)

    def test_ffa_never_retains_team_id_names(self):
        b=observation();b['mode']['family']='ffa';v=native(b,True)
        v['scoreboard']['rows'][0].update(gameTeamId=7,teamName='Not a winner')
        self.assertEqual(consolidate([b,v])['scoreboardTeamNames'],{})
