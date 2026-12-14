import copy
import json
import unittest
import test_native_counters as native_tests
from splitstats.model import digest
from splitstats.weapons import summarize
from splitstats.weapon_refresh import refresh, refresh_profiles
from splitstats.api import Api


class WeaponTests(unittest.TestCase):
    setUp = native_tests.CounterTests.setUp
    add = native_tests.CounterTests.add

    def test_matched_native_weapon_kills_reach_tdm_player_and_match_views(self):
        row=self.value['scoreboard']['rows'][0]
        row['nativeCounters']['weapons'][0]['counts']['kills']=2
        row['nativeCounters']['weapons'][1]['counts']['kills']=1
        self.add(self.base);self.add(self.value);self.add(self.value)
        human=next(p for p in self.service.public('matches')['matches'][0]['players'] if p['displayName']=='Alice')
        self.assertEqual(human['metrics']['combat.kills'],3)
        self.assertEqual(sum(w['counts'].get('kills',0) for w in human['weaponStats']['rows']),3)
        pid=self.service.public('players')['players'][0]['playerId']
        for query in ({},{'season':'initial'}):
            profile=self.service.public('players/'+pid,query)
            self.assertEqual(sum(w['counts'].get('kills',0) for w in profile['weaponStats']['rows']),3)

    def test_elimination_style_scoreboards_reconcile_native_kills_plus_assists(self):
        from splitstats.scoreboards import weapon_evidence
        row=copy.deepcopy(self.value['scoreboard']['rows'][0])
        row['nativeCounters']['weapons'][0]['counts'].update(kills=2,assists=1)
        result=weapon_evidence(row,self.value['scoreboard'])['weaponStats']
        self.assertEqual(sum(w['counts'].get('kills',0) for w in result),2)
        row['cells'][1]='4'
        self.assertFalse(any('kills' in w['counts'] for w in weapon_evidence(row,self.value['scoreboard'])['weaponStats']))

    def test_kill_reconciliation_supports_modes_without_fabricating_missing_counts(self):
        from splitstats.scoreboards import weapon_evidence
        from splitstats.native_counters import validate
        for mode in ('Deathmatch','KingOfTheHill','Domination','GunGame','Hangman','Takedown'):
            for ffa in (False,True):
                row=copy.deepcopy(self.value['scoreboard']['rows'][0])
                native=row['nativeCounters']
                native['context']['gameMode']='PortalWarsGameVariant:GV_'+mode+'_Default'
                native['weapons'][0]['counts']['kills']=3
                validate(native)
                board={**self.value['scoreboard'],'isFreeForAll':ffa}
                weapons=weapon_evidence(row,board)['weaponStats']
                self.assertEqual(sum(w['counts'].get('kills',0) for w in weapons),3)
                for text in ('0','2','unknown'):
                    row['cells'][1]=text
                    weapons=weapon_evidence(row,board)['weaponStats']
                    self.assertFalse(any('kills' in w['counts'] for w in weapons))
                    self.assertTrue(any('shotsFired' in w['counts'] for w in weapons))
                row['cells'][1]='3';board['columns']=board['columns']+['Kills'];row['cells'].append('3')
                self.assertFalse(any('kills' in w['counts'] for w in weapon_evidence(row,board)['weaponStats']))

    def test_http_player_playlist_history_and_filter_boundaries(self):
        self.add(self.base);self.add(self.value)
        pid=self.service.public('players')['players'][0]['playerId']
        api=Api(self.service,None)
        def get(suffix,query):
            return api.handle({'rawPath':'/v1/stats/'+suffix,'requestContext':{'http':{'method':'GET'}},'queryStringParameters':query})
        for season in ({},{'season':'initial'}):
            for selected in ('global','arena','arena_royale'):
                query={**season,'playlist':selected}
                response=get('players/'+pid+'/matches',query)
                self.assertEqual(response['statusCode'],200,response['body'])
                self.assertEqual(json.loads(response['body']),self.service.public('players/'+pid+'/matches',query))
        self.assertEqual(get('players/'+pid+'/matches',{'playlist':'invalid'})['statusCode'],400)
        self.assertEqual(get('players/'+pid+'/matches',{'cursor':'next'})['statusCode'],400)
        self.assertEqual(get('modes/tdm/matches',{'playlist':'arena'})['statusCode'],400)

    def test_native_weapon_kills_remain_limited_to_verified_gun_game_without_kill_column(self):
        base,value=native_tests.CounterTests.gun_game(self)
        self.add(base);self.add(value)
        row=self.service.public('matches')['matches'][0]['players'][0]
        self.assertEqual(sum(w['counts']['kills']for w in row['weaponStats']['rows']),25)
        value=copy.deepcopy(value);value.update(observationId='kills-column',sourceRevision=2)
        value['scoreboard']['columns'].append('Kills')
        for r in value['scoreboard']['rows']:r['cells'].append('0')
        self.add(value)
        row=self.service.public('matches')['matches'][0]['players'][0]
        self.assertNotIn('kills',{k for w in row['weaponStats']['rows']for k in w['counts']})
    def test_weapons_reach_match_player_season_and_playlist_without_portal_items(self):
        self.add(self.base);self.add(self.value)
        match=self.service.public('matches')['matches'][0]
        row=next(p for p in match['players']if p['displayName']=='Alice')
        pid=row['playerId']
        self.assertEqual(row['weaponStats']['rows'][0]['counts'],{'assists':1,'shotsFired':5,'hits':5,'precisionHits':2,'reloads':1})
        for query in ({},{'season':'initial'}):
            profile=self.service.public('players/'+pid,query)
            self.assertEqual(len(profile['weaponStats']['rows']),1)
            self.assertEqual(profile['weaponStats']['rows'][0]['ratios']['headshotAccuracy'],{'numerator':2,'denominator':5,'coveredMatches':1})
            self.assertEqual(profile['segments']['arena']['weaponStats'],profile['weaponStats'])
            self.assertEqual(profile['segments']['arena_royale']['weaponStats']['rows'],[])
            recent=self.service.public('players/'+pid+'/matches',query)['matches'][0]
            self.assertEqual(recent['weaponStats'],row['weaponStats'])
            arena_recent=self.service.public('players/'+pid+'/matches',{**query,'playlist':'arena'})['matches']
            self.assertEqual(arena_recent[0]['weaponStats'],row['weaponStats'])
            self.assertEqual(self.service.public('players/'+pid+'/matches',{**query,'playlist':'arena_royale'})['matches'],[])
        raw_profile=self.store.get('PUBLICPLAYER#guild#'+pid,'community')
        self.assertNotIn('weaponStats',raw_profile['recent'][0])
        self.assertNotIn('weaponStats',raw_profile['segments']['arena']['recent'][0])
        previous=copy.deepcopy(profile)
        self.add(self.value)
        self.assertEqual(self.service.public('players/'+pid,{'season':'initial'}),previous)

    def test_large_variant_histories_keep_repeated_recent_weapon_arrays_out_of_profiles(self):
        from splitstats.model import canonical
        from splitstats.player_views import profile_views
        rows=[{'id':str(i),'sortTime':str(i),'mode':'arena_royale'if i%2 else'tdm','metrics':{},'medals':{},
               'weaponStats':[{'item':'dependentloadoutitem:'+format(i*64+j,'032x'),'counts':{'shotsFired':10**12,'hits':10**12,'precisionHits':0,'kills':1,'assists':0,'reloads':1}}for j in range(64)]}
              for i in range(30)]
        profile={'weaponStats':summarize(rows),**profile_views(rows)}
        self.assertLess(len(canonical(profile)),300_000)
        self.assertEqual(len(profile['weaponStats']['rows']),128)
        self.assertNotIn('weaponStats',profile['segments']['arena']['recent'][0])

    def test_correction_replaces_weapon_counts_and_alias_link_moves_the_same_evidence(self):
        self.add(self.base);self.add(self.value)
        pid=self.service.public('players')['players'][0]['playerId']
        revision=copy.deepcopy(self.value);revision.update(observationId='weapon-fix',sourceRevision=2)
        revision['scoreboard']['rows'][0]['nativeCounters']['weapons'][0]['counts']['shotsFired']=10
        self.add(revision)
        self.assertEqual(self.service.public('players/'+pid)['weaponStats']['rows'][0]['counts']['shotsFired'],10)
        self.service.submit_admin({'action':'link','gameName':'Alice','discordId':'123456'},'admin','weapon-link')
        while self.queue:self.service.process(self.queue.pop(0))
        linked=digest(['guild','123456'])[:32]
        self.assertEqual(self.service.public('players/'+linked)['weaponStats']['rows'][0]['counts']['shotsFired'],10)

    def test_paired_ratios_do_not_use_unpaired_matches_or_fill_missing_zero(self):
        rows=[{'weaponStats':[{'item':'loadoutitem:'+'a'*32,'counts':c}]}for c in [
            {'shotsFired':10,'hits':5,'precisionHits':0}, {'hits':50}, {'shotsFired':100}, {'shotsFired':0,'hits':0}]]
        result=summarize(rows)['rows'][0]
        self.assertEqual(result['counts'],{'shotsFired':110,'hits':55,'precisionHits':0})
        self.assertNotIn('reloads',result['counts'])
        self.assertEqual(result['ratios']['shotAccuracy'],{'numerator':5,'denominator':10,'coveredMatches':2})
        self.assertEqual(result['ratios']['headshotAccuracy'],{'numerator':0,'denominator':10,'coveredMatches':1})
        self.assertTrue(result['name'].startswith('Unidentified weapon'))

    def test_known_weapon_names_and_bounded_variant_list(self):
        rows=[{'item':'loadoutitem:706b0e254a33cc7e50d537b0c3c004df','counts':{'shotsFired':1}}]
        rows += [{'item':'dependentloadoutitem:'+format(i,'032x'),'counts':{'shotsFired':1}}for i in range(140)]
        result=summarize([{'weaponStats':rows}])
        self.assertEqual(result['rows'][0]['name'],'Cadence')
        self.assertEqual(len(result['rows']),128);self.assertEqual(result['omittedItems'],13)

    def test_weapon_only_refresh_is_backed_up_idempotent_and_preserves_all_numeric_totals(self):
        self.add(self.base);self.add(self.value)
        # Emulate pre-feature canonical/projection records while retaining original observations.
        for (pk,sk),value in list(self.store.items.items()):
            if pk.startswith('MATCHES#'):
                for p in value['match']['participants']:p.pop('weaponStats',None)
            if pk.startswith('CONTRIB#'):value.pop('weaponStats',None)
            if pk.startswith('MODEMATCHES#'):
                for p in value['players']:p.pop('weaponStats',None)
            self.store.items[(pk,sk)]=value
        before=copy.deepcopy(self.store.items);blobs=copy.deepcopy(self.store.blobs)
        plan=refresh(self.service,limit=5)
        self.assertEqual(plan['changedMatches'],1);self.assertEqual(self.store.items,before)
        backups=[];result=refresh(self.service,limit=5,apply=True,backup=lambda pk,sk,v:backups.append((pk,sk,v)))
        self.assertEqual(len(backups),result['changedDocuments'])
        for key,value in before.items():
            if key[0].startswith(('TOTALS#','RECEIPTS#','MATCHOBS#','PLAYERS#','ALIASES#','PUBLICPLAYER#')):
                self.assertEqual(self.store.items[key],value)
        self.assertEqual(self.store.blobs,blobs)
        self.assertEqual(refresh(self.service,limit=5)['changedMatches'],0)
        pid=self.service.public('players')['players'][0]['playerId']
        old_profile=self.service.public('players/'+pid)
        refresh_profiles(self.service,apply=True,backup=lambda *args:None)
        self.assertEqual(self.service.public('players/'+pid)['weaponStats']['rows'][0]['counts']['shotsFired'],5)
        new_profile=self.service.public('players/'+pid)
        for field in ('totals','ratios','relationships','distribution'):
            self.assertEqual(new_profile[field],old_profile[field])
        self.assertEqual(refresh_profiles(self.service)['changed'],0)

    def test_refresh_refuses_non_weapon_differences_and_requires_backup(self):
        self.add(self.base);self.add(self.value)
        from splitstats.model import Problem
        with self.assertRaises(Problem):refresh(self.service,apply=True)
        for (pk,sk),record in self.store.items.items():
            if pk.startswith('MATCHES#'):record['match']['map']='different'
        report=refresh(self.service)
        self.assertEqual(report['changedMatches'],0);self.assertEqual(len(report['skipped']),1)
