import copy
import json
import unittest
from pathlib import Path

import jsonschema
from splitstats.model import Problem, consolidate, validate
import test_scoreboards as native_tests
from test_scoreboards import native
from test_service import observation


def arena_base(n=1):
    base = observation(n)
    base['mode'] = {'family':'arena_royale','rulesScope':'unknown'}
    base['modeEvidence'] = ['Hangman']
    base['map'] = '/MAP_HangmanR3/HangmanR3_Main'
    base['rounds'] = [{'ordinal':1,'outcome':'Experience.Outcome.Winner',
                      'reason':'Experience.OutcomeReason.Takedown.TeamWipe',
                      'winners':['Team_5'],'scores':[]}]
    base['medals'][0]['code'] = 'MD_Hangman_Top3'
    return base


class ArenaTests(unittest.TestCase):
    setUp = native_tests.NativeTests.setUp
    drain = native_tests.NativeTests.drain
    add = native_tests.NativeTests.add

    def evidence(self, base):
        value = native(base)
        value['scoreboard']['arena'] = {'name':'OUTSKIRTS','source':'voted_zone'}
        return value

    def test_explicit_hangman_is_not_takedown_and_scoreless_winner_can_complete(self):
        base = arena_base()
        base['medals'][0]['code'] = 'MD_Takedown_TeamWipe'
        for declared in ['arena_royale', 'takedown', 'unknown']:
            base['mode']['family'] = declared
            merged = consolidate([base])
            self.assertEqual(merged['mode']['family'], 'arena_royale')
            self.assertTrue(merged['eligible'])
        for change in [lambda b:b.pop('modeEvidence'), lambda b:b['modeEvidence'].append('KOTH'),
                       lambda b:b['rounds'][0].update(winners=[]),
                       lambda b:b['rounds'][0].update(winners=['invented']),
                       lambda b:b.update(completion='incomplete'),lambda b:b.update(sourceRole='client'),
                       lambda b:b.update(authorityLost=True)]:
            bad = arena_base()
            change(bad)
            self.assertFalse(consolidate([bad])['eligible'])

    def test_selected_arena_scoreboard_totals_season_and_bot_exclusion(self):
        base = arena_base()
        value = self.evidence(base)
        validate(value)
        schema = json.loads((Path(__file__).resolve().parents[1]/'contracts/observation-v1.schema.json').read_text())
        jsonschema.Draft202012Validator(schema).validate(value)
        self.add(value)
        self.add(base)
        self.add(value)
        profile = self.s.public('players/' + self.pid, {'season':'initial'})
        self.assertEqual(profile['totals']['totals']['matches'], 1)
        self.assertEqual(profile['totals']['totals']['combat.kills'], 3)
        self.assertEqual(profile['totals']['totals']['combat.damage'], 0)
        recent = self.s.public('matches', {'mode':'arena_royale','season':'initial'})['matches']
        self.assertEqual([(m['modeLabel'],m['map']) for m in recent], [('Arena Royale','Outskirts')])
        self.assertEqual(len(recent[0]['players']), 1)
        self.assertEqual(recent[0]['players'][0]['metrics']['experience.xp'], 1200)
        self.assertNotIn('placement', recent[0]['players'][0]['metrics'])
        self.assertEqual(self.s.public('players/' + self.pid + '/matches')['matches'][0]['map'], 'Outskirts')
        revised = copy.deepcopy(value)
        revised.update(observationId='arena-revision', sourceRevision=2)
        revised['scoreboard']['arena']['name'] = 'Glacier'
        self.add(revised)
        self.assertEqual(self.s.public('matches')['matches'][0]['map'], 'Glacier')
        self.assertEqual(self.s.public('players/' + self.pid)['totals']['totals']['matches'],1)

    def test_native_roster_keeps_humans_missing_from_scoreless_log_roster(self):
        base = arena_base()
        value = self.evidence(base)
        row = copy.deepcopy(value['scoreboard']['rows'][0])
        row.update(rowId='extra',gameName='No medals',teamIndex=6)
        value['scoreboard']['rows'].append(row)
        self.add(base)
        self.add(value)
        recent = self.s.public('matches')['matches'][0]
        players = {p['displayName']:p for p in recent['players']}
        self.assertEqual(set(players), {'Alice','No medals'})
        self.assertEqual(players['No medals']['metrics']['combat.kills'], 3)
        self.assertFalse(players['No medals']['medalsKnown'])
        self.assertEqual(players['No medals']['identityStatus'], 'unlinked')
        self.assertEqual(recent['scoreboard']['coveredPlayers'], 2)
        profile = self.s.public('players/' + players['No medals']['playerId'])
        self.assertEqual(profile['totals']['totals']['matches'], 1)
        self.assertEqual(profile['totals']['coverage'].get('medals.total',0), 0)
        self.s.submit_admin({'action':'link','gameName':'No medals','discordId':'777777'},'admin','extra-link')
        self.drain()
        self.assertEqual(len(self.s.public('players')['players']),2)

    def test_ambiguous_new_native_names_stay_separate_without_guessing_discord_identity(self):
        base = arena_base()
        value = self.evidence(base)
        for n in (1,2):
            row=copy.deepcopy(value['scoreboard']['rows'][0])
            row.update(rowId='dup'+str(n),gameName='Same name')
            value['scoreboard']['rows'].append(row)
        self.add(base);self.add(value)
        players = [p for p in self.s.public('matches')['matches'][0]['players'] if p['displayName']=='Same name']
        self.assertEqual(len(players),2)
        self.assertEqual(len({p['playerId'] for p in players}),2)
        self.assertTrue(all(p['identityBasis']=='match_participant' for p in players))

    def test_unknown_arena_preserves_stats_and_invalid_metadata_is_rejected(self):
        base=arena_base();value=native(base)
        self.add(base);self.add(value)
        self.assertEqual(self.s.public('matches')['matches'][0]['map'],'Arena unknown')
        for mutate in [lambda v:v['scoreboard'].update(arena={'name':'Outskirts','source':'guessed'}),
                       lambda v:v['scoreboard'].update(arena={'name':'Bad\nName','source':'current_zone'}),
                       lambda v:v['scoreboard'].update(arena={'name':'Outskirts','source':'voted_zone','rawObject':'private'})]:
            bad=copy.deepcopy(value);mutate(bad)
            with self.assertRaises(Problem):validate(bad)
        wrong = observation()
        wrong['mode']['family']='koth'
        with self.assertRaises(Problem):consolidate([wrong,self.evidence(wrong)])

    def winning_evidence(self, base):
        value = self.evidence(base)
        value['scoreboard']['rows'][0].update(teamIndex=2, gameTeamId=5, teamName='Foxtrot')
        value['scoreboard']['rows'][1].update(teamIndex=9, gameTeamId=0, teamName='Alpha')
        extra = copy.deepcopy(value['scoreboard']['rows'][0])
        extra.update(rowId='teammate', gameName='Winning teammate')
        loser = copy.deepcopy(value['scoreboard']['rows'][1])
        loser.update(rowId='loser', gameName='Losing player', isBot=False)
        value['scoreboard']['rows'].extend([extra, loser])
        return value

    def test_royale_wins_use_game_team_identity_and_survive_retries_and_linking(self):
        base = arena_base()
        value = self.winning_evidence(base)
        self.add(base)
        self.assertNotIn('royale.wins', self.s.public('players/' + self.pid)['totals']['totals'])
        self.add(value)
        self.add(value)
        recent = self.s.public('matches')['matches'][0]
        players = {p['displayName']:p for p in recent['players']}
        self.assertEqual({name:p['metrics']['royale.wins'] for name,p in players.items()},
                         {'Alice':1, 'Winning teammate':1, 'Losing player':0})
        for scope in ({}, {'season':'initial'}):
            profile = self.s.public('players/' + self.pid, scope)
            self.assertEqual(profile['totals']['totals']['royale.wins'], 1)
            self.assertEqual(profile['totals']['coverage']['royale.wins'], 1)
            self.assertEqual(profile['totals']['totals']['matches'], 1)
        board = self.s.public('leaderboards', {'metric':'royale.wins', 'season':'initial'})
        self.assertEqual(sorted(r['value'] for r in board['rows']), [0,1,1])
        self.assertNotIn('Robot', [r['displayName'] for r in board['rows']])
        revised = copy.deepcopy(value)
        revised.update(observationId='wins-revision', sourceRevision=2)
        self.add(revised)
        self.assertEqual(self.s.public('players/' + self.pid)['totals']['totals']['royale.wins'], 1)
        self.s.submit_admin({'action':'link','gameName':'Winning teammate','discordId':'777777'},'admin','win-link')
        self.drain()
        board = self.s.public('leaderboards', {'metric':'royale.wins'})
        self.assertEqual(sorted(r['value'] for r in board['rows']), [0,1,1])

    def test_missing_or_ambiguous_royale_winner_evidence_is_unknown_not_zero(self):
        for change in [lambda b,v:[r.pop('gameTeamId',None) for r in v['scoreboard']['rows']],
                       lambda b,v:b['rounds'][0].update(winners=['Team_4']),
                       lambda b,v:b['rounds'][0].update(winners=['Team_5','Team_0']),
                       lambda b,v:b['rounds'].append(copy.deepcopy(b['rounds'][0])),
                       lambda b,v:b['rounds'][0].update(outcome='Experience.Outcome.Draw'),
                       lambda b,v:b['rounds'][0].update(reason='Experience.OutcomeReason.Timeout.Normal')]:
            base=arena_base();value=self.winning_evidence(base);change(base,value)
            merged=consolidate([base,value])
            self.assertTrue(all('royale.wins' not in p['metrics'] for p in merged['participants']))
        base=arena_base();value=self.winning_evidence(base)
        value['scoreboard']['rows'][1].pop('gameTeamId')
        value['scoreboard']['rows']=[r for r in value['scoreboard']['rows'] if r['rowId']!='loser']
        merged=consolidate([base,value])
        self.assertNotIn('royale.wins', next(p for p in merged['participants'] if p['displayName']=='Robot')['metrics'])
        base['mode']={'family':'takedown','rulesScope':'unknown'};base.pop('modeEvidence')
        base['map']=value['map']='Abyss';value['scoreboard'].pop('arena')
        self.assertTrue(all('royale.wins' not in p['metrics'] for p in consolidate([base,value])['participants']))

    def test_clients_cannot_assert_derived_royale_wins(self):
        base=arena_base();base['participants'][0]['metrics']={'royale.wins':1}
        for source in ['game_log','game_memory']:
            base['source']=source
            with self.assertRaises(Problem):validate(base)


if __name__=='__main__':
    unittest.main()
