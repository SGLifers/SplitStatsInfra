import copy
import unittest
from splitstats.ratios import paired_totals
from splitstats.service import Service
from splitstats.store import MemoryStore
from splitstats.model import digest
from test_native_counters import counters
from test_scoreboards import native
from test_service import observation


class RatioTests(unittest.TestCase):
    def test_ratio_inputs_are_weighted_and_use_only_matching_counter_sets(self):
        rows = [{'metrics': {'combat.kills': 20, 'combat.deaths': 10}},
                {'metrics': {'combat.kills': 2, 'combat.assists': 3, 'combat.deaths': 1,
                    'combat.hits': 4, 'combat.shots_fired': 5, 'combat.precision_hits': 2}},
                {'metrics': {'combat.kills': 8, 'combat.assists': 0, 'combat.deaths': 3,
                    'combat.hits': 6, 'combat.shots_fired': 20, 'combat.precision_hits': 1}},
                {'metrics': {'combat.hits': 100}}]
        r = paired_totals(rows)
        self.assertEqual(r['kdr'], {'numerator':30,'denominator':14,'coveredMatches':3})
        self.assertEqual(r['kda'], {'numerator':13,'denominator':4,'coveredMatches':2})
        self.assertEqual(r['shotAccuracy'], {'numerator':10,'denominator':25,'coveredMatches':2})
        self.assertEqual(r['headshotAccuracy'], {'numerator':3,'denominator':25,'coveredMatches':2})

    def test_missing_zero_and_zero_denominators_remain_distinct_without_clamping(self):
        r=paired_totals([{'metrics':{'combat.kills':2,'combat.assists':0,'combat.deaths':0,
                                   'combat.hits':8,'combat.shots_fired':2,'combat.precision_hits':0}},
                         {'metrics':{'combat.assists':99,'combat.deaths':None}},
                         {'metrics':{'combat.kills':True,'combat.deaths':1}}])
        self.assertEqual(r['kda'],{'numerator':2,'denominator':0,'coveredMatches':1})
        self.assertEqual(r['shotAccuracy'],{'numerator':8,'denominator':2,'coveredMatches':1})
        self.assertEqual(r['headshotAccuracy']['numerator'],0)
        self.assertEqual(paired_totals([])['kdr']['coveredMatches'],0)

    def test_player_profiles_use_full_history_and_revisions_replace_ratio_inputs(self):
        store=MemoryStore();queue=[];s=Service(store,'guild',queue.append,clock=lambda:1795694400)
        def add(value):
            s.receive(value,'host')
            while queue:s.process(queue.pop(0))
        for n in range(1,13):
            base=observation(n);value=native(base)
            value['scoreboard']['rows'][0]['nativeCounters']=counters()
            add(base);add(value)
        s.submit_admin({'action':'link','gameName':'Alice','discordId':'123456'},'admin','ratio-link')
        while queue:s.process(queue.pop(0))
        pid=digest(['guild','123456'])[:32]
        for query in ({},{'season':'initial'}):
            profile=s.public('players/'+pid,query)
            self.assertEqual(profile['ratios']['shotAccuracy'],{'numerator':60,'denominator':60,'coveredMatches':12})
            self.assertEqual(profile['ratios']['kda'],{'numerator':48,'denominator':24,'coveredMatches':12})
            self.assertEqual(len(s.public('players/'+pid+'/matches',query)['matches']),10)
        revision=copy.deepcopy(value);revision.update(sourceRevision=2,observationId='ratio-revision')
        del revision['scoreboard']['rows'][0]['nativeCounters']['weapons'][0]['counts']['assists']
        add(revision)
        profile=s.public('players/'+pid)
        self.assertEqual(profile['ratios']['kda']['coveredMatches'],11)
        self.assertEqual(profile['ratios']['shotAccuracy']['coveredMatches'],12)

    def test_projection_refresh_is_bounded_backed_up_and_preserves_other_records(self):
        store=MemoryStore();s=Service(store,'guild')
        for i in range(3):
            pid='player'+str(i)
            store.put('TOTALS#guild#community',pid,{'totals':{'matches':1}})
            store.put('PUBLICPLAYER#guild#'+pid,'community',{'displayName':pid,'totals':{'totals':{'matches':1}},'recent':[],'dataRevision':'old'})
            store.put('CONTRIB#guild#'+pid+'#community','match',{'metrics':{'combat.kills':2,'combat.deaths':1}})
        before=copy.deepcopy(store.items);backups=[]
        plan=s.refresh_player_ratios(limit=2)
        self.assertEqual(store.items,before);self.assertEqual(plan['changed'],2)
        result=s.refresh_player_ratios(limit=2,apply=True,backup=lambda pid,scope,old:backups.append(copy.deepcopy(old)))
        self.assertEqual(result['nextCursor'],'player1');self.assertEqual(len(backups),2)
        self.assertEqual(s.refresh_player_ratios(limit=2,apply=True,backup=lambda *args:self.fail('Unchanged profile backed up'))['changed'],0)
        for key,value in before.items():
            current=store.items[key]
            if key[0].startswith('PUBLICPLAYER#')and key[0]!='PUBLICPLAYER#guild#player2':
                self.assertEqual({k:v for k,v in current.items()if k not in ['ratios','segments','distribution','relationships','weaponStats','computedAt','dataRevision']},{k:v for k,v in value.items()if k not in ['computedAt','dataRevision']})
            else:self.assertEqual(current,value)
