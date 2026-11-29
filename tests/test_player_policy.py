import copy
import json
import unittest
from unittest.mock import Mock
from splitstats.player_names import match_only, steam_display_name
from splitstats.admin import review, member_directory, prepare_links
from splitstats.model import Problem, digest
import test_admin
from test_service import observation
from test_scoreboards import native


class NamingTests(unittest.TestCase):
    def test_exact_placeholder_patterns_and_case_insensitive_invite_suffixes(self):
        for name in ['Ace 0','ACE 9','Anonymous 1','Player 268','Unknown Player','unknown PLAYER',' Player 12 ','Ace 1 | DISCORD.GG/SGLifers']:
            self.assertTrue(match_only(name),name)
        for name in ['Ace','Ace 0x','PlayerOne','My Player 2','Unknown Player Two','Anonymous','Player 12 TTV']:
            self.assertFalse(match_only(name),name)
        for full,expected in [('Cass - Discord.gg/SGLifers','Cass'),('cowchaser | discord.gg/sglifers','cowchaser'),('Jogabonito-Discord.gg/sglifers','Jogabonito'),('Name – HTTPS://DISCORD.GG/TEST','Name'),('Player Fan discord.com/invite/TEST','Player Fan'),('Cass - Discord.gg/SGLifers fan','Cass - Discord.gg/SGLifers fan')]:
            self.assertEqual(steam_display_name(full),expected)


class PolicyTests(unittest.TestCase):
    setUp=test_admin.IdentityAndAdmin.setUp
    drain=test_admin.IdentityAndAdmin.drain
    add=test_admin.IdentityAndAdmin.add
    link=test_admin.IdentityAndAdmin.link

    def test_linked_profile_uses_steam_prefix_not_discord_nickname_and_keeps_aliases(self):
        full='Cass - DISCORD.gg/SGLifers'
        self.add(full)
        pid=self.link(full,displayName='Totally different Discord nickname')
        profile=self.store.get('PLAYERS#guild',pid)
        self.assertEqual((profile['displayName'],profile['steamName']),('Cass',full))
        self.assertEqual(self.service.public('players/'+pid)['displayName'],'Cass')
        self.assertEqual(self.service.public('matches')['matches'][0]['players'][0]['displayName'],'Cass')
        self.assertEqual(self.service.public('players')['players'][0]['displayName'],'Cass')
        self.assertEqual(self.service.public('players/'+pid+'/matches')['matches'][0]['displayName'],'Cass')
        self.assertEqual(self.store.query('PLAYERALIASES#guild#'+pid)[0][1]['spelling'],full)

    def test_placeholders_remain_in_matches_but_not_search_standings_or_personal_pages(self):
        for index,name in enumerate(['Ace 0','Anonymous 1','Player 268','Unknown Player'],1):
            base=observation(index);base['mode']['family']='koth';base['participants'][0]['displayName']=name
            self.service.receive(base,'host');self.drain()
            self.service.receive(native(base),'host');self.drain()
        self.assertEqual(self.service.public('players')['players'],[])
        self.assertEqual(self.service.public('leaderboards',{'metric':'matches'})['rows'],[])
        matches=self.service.public('matches')['matches']
        self.assertEqual(len(matches),4)
        for match in matches:
            self.assertEqual(match['playerCount'],1)
            self.assertNotIn('playerId',match['players'][0])
            self.assertEqual(match['players'][0]['metrics']['combat.kills'],3)
        for pid,p in self.store.query('PLAYERS#guild'):
            with self.assertRaises(Problem):self.service.public('players/'+pid)
        # Medal awards still count as match evidence; anonymous names are not leaders.
        medals=self.service.public('medals')['medals']
        self.assertEqual(sum(m['count'] for m in medals),4)
        self.assertTrue(all(not m['leaders'] for m in medals))

    def test_admin_game_filters_and_match_only_readonly_marker(self):
        self.add('Alice');self.add('Other',2);self.add('Ace 0',3);self.link('Alice')
        self.assertEqual({r['gameName'] for r in review(self.service,status='all')['names']},{'Alice','Other','Ace 0'})
        self.assertEqual([r['gameName'] for r in review(self.service,status='linked')['names']],['Alice'])
        self.assertEqual([r['gameName'] for r in review(self.service,status='unlinked')['names']],['Other'])
        self.assertFalse(next(r for r in review(self.service,status='all')['names'] if r['gameName']=='Ace 0')['profileEligible'])
        with self.assertRaises(Problem):review(self.service,status='invalid')

    def test_discord_filters_include_ranked_only_profiles_and_preserve_directory_cursor(self):
        self.link('Alice | DISCORD.GG/Test')
        other=digest(['guild','654321'])[:32]
        self.store.put('PLAYERS#guild',other,{'playerId':other,'discordId':'654321','displayName':'Ranked only'})
        auth=Mock();auth.members.return_value={'members':[{'id':'123456','displayName':'Discord Alice','username':'alice'},{'id':'654321','displayName':'Other Discord','username':'other'},{'id':'987654','displayName':'Unlinked','username':'unlinked'}],'nextCursor':'999999'}
        linked=member_directory(self.service,auth,status='linked')
        self.assertEqual(len(linked['members']),2);self.assertEqual(linked['nextCursor'],'999999')
        self.assertEqual(linked['members'][0]['profileDisplayName'],'Alice')
        self.assertEqual(linked['members'][1]['registeredNames'],[])
        self.assertEqual(member_directory(self.service,auth,status='unlinked')['members'][0]['id'],'987654')
        self.assertEqual(len(member_directory(self.service,auth)['members']),3)
        with self.assertRaises(Problem):member_directory(self.service,auth,status='invalid')

    def test_placeholder_link_attempts_are_rejected_before_membership_calls(self):
        auth=Mock()
        with self.assertRaises(Problem):prepare_links({'links':[{'gameName':'Ace 0','discordId':'123456'}]},auth)
        auth.member.assert_not_called()
