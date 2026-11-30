import copy
import unittest
from splitstats.model import METRICS, Problem, consolidate, validate
from splitstats.outcomes import match_result
from splitstats.service import Service
from splitstats.store import MemoryStore
from test_service import observation
from test_scoreboards import native


class MemoryLabelTests(unittest.TestCase):
    def pair(self, mode='King of the Hill', family='koth'):
        base=observation();base['mode']['family']=family
        value=native(base);value['scoreboard']['modeName']=mode
        value['scoreboard']['customMap']={'name':'PORTALTOWN','author':'CXG PLAYS',
            'fileId':'eeabb1c1-7bbc-4c1d-aad3-03bbbe10030f','saveId':'06ddbb6c-95e3-4541-80c4-ae059e31641c',
            'source':'host_lobby_map_file_ids'}
        return base,value

    def test_new_fields_are_optional_and_malformed_or_private_fields_are_rejected(self):
        base,value=self.pair();validate(value)
        legacy=native(base);validate(legacy)
        for field,bad in [('fileId','bad'),('saveId','00000000-0000-0000-0000-000000000000'),('source','cached_title')]:
            invalid=copy.deepcopy(value);invalid['scoreboard']['customMap'][field]=bad
            with self.subTest(field=field),self.assertRaises(Problem):validate(invalid)
        invalid=copy.deepcopy(value);invalid['scoreboard']['customMap']['world']='private object'
        with self.assertRaises(Problem):validate(invalid)

    def test_custom_map_and_base_mode_reach_match_summaries_and_keep_original_asset(self):
        base,value=self.pair();merged=consolidate([base,value])
        self.assertEqual(merged['map'],base['map'])
        self.assertEqual(merged['mode'],{'family':'koth','rulesScope':'unknown'})
        self.assertEqual(merged['customMap']['name'],'PORTALTOWN')
        store=MemoryStore();queue=[];service=Service(store,'guild',queue.append)
        for item in (base,value):
            service.receive(item,'host')
            while queue:service.process(queue.pop(0))
        match=service.public('matches')['matches'][0]
        self.assertEqual((match['map'],match['modeLabel']),('PORTALTOWN','King of the Hill'))
        self.assertEqual(match['customMap']['author'],'CXG PLAYS')

    def test_displayed_modes_have_distinct_filters_and_keep_mode_specific_captures(self):
        base,value=self.pair('Multi-Team Big Head Snipers','deathmatch')
        merged=consolidate([base,value])
        self.assertEqual(merged['mode']['family'],'multiteam_big_head_snipers')
        self.assertEqual(merged['modeName'],'Multi-Team Big Head Snipers')
        self.assertEqual(merged['participants'][0]['metrics']['combat.kills'],3)
        store=MemoryStore();queue=[];service=Service(store,'guild',queue.append)
        for item in (base,value):
            service.receive(item,'host')
            while queue:service.process(queue.pop(0))
        mode=service.public('modes')['modes'][0]
        self.assertEqual(mode['modeLabel'],'Multi-Team Big Head Snipers')
        self.assertEqual(service.public('matches',{'mode':'multiteam_big_head_snipers'})['matches'][0]['modeLabel'],mode['modeLabel'])
        base,value=self.pair('FFA One in the Chamber','deathmatch');value['scoreboard']['isFreeForAll']=True
        self.assertEqual(consolidate([base,value])['mode']['family'],'ffa_one_in_the_chamber')
        base['rounds'][0]['winners']=['Alice']
        base['rounds'][0]['scores'].append({'kind':'player','label':'Alice','value':30})
        self.assertEqual(match_result(consolidate([base,value]))['winnerKind'],'player')

    def test_multiteam_domination_retains_the_complete_mode_name(self):
        base,value=self.pair('Domination','domination')
        value['scoreboard']['rows'].append({**copy.deepcopy(value['scoreboard']['rows'][0]),'rowId':'extra','gameName':'Charlie','teamIndex':3})
        merged=consolidate([base,value])
        self.assertEqual((merged['mode']['family'],merged['modeName']),('multiteam_domination','Multi-team Domination'))

    def test_team_mapping_uses_real_ids_and_preserves_log_points_without_array_order_guessing(self):
        base,value=self.pair('Multi-Team Big Head Snipers','deathmatch')
        rows=value['scoreboard']['rows']
        rows[0].update(gameTeamId=1,teamName='Bravo',teamIndex=1)
        rows[1].update(gameTeamId=0,teamName='Alpha',teamIndex=2)
        result=match_result(consolidate([base,value]))
        self.assertEqual(result['winner'],'Alpha')
        self.assertEqual(result['scores'],[{'name':'Alpha','value':100},{'name':'Bravo','value':80}])
        self.assertEqual(METRICS['objective.hill_time'],('Hill time (seconds)','seconds'))
