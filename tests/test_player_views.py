import unittest
from splitstats.player_views import profile_views, summarize


def row(n, mode='tdm', metrics=None):
    return {'id':str(n),'sortTime':f'2026-12-{n:02d}', 'mode':mode,
            'metrics':metrics or {'matches':1,'combat.kills':n,'combat.deaths':1,'medals.total':1},
            'medals':{'MD_FirstBlood':1}}


class PlayerViewTests(unittest.TestCase):
    def test_playlist_views_use_full_history_and_leave_unknown_modes_out_of_arena(self):
        rows=[row(n)for n in range(1,13)]+[row(n,'arena_royale')for n in range(13,24)]+[row(24,'unknown'),row(25,'race')]
        views=profile_views(rows)
        self.assertEqual(views['distribution'],{'arena':12,'arena_royale':11,'other':2})
        arena=views['segments']['arena'];royale=views['segments']['arena_royale']
        self.assertEqual(arena['totals']['totals']['combat.kills'],78)
        self.assertEqual(arena['ratios']['kdr']['coveredMatches'],12)
        self.assertEqual(arena['totals']['medals']['MD_FirstBlood'],12)
        self.assertEqual([r['id']for r in arena['recent']],[str(n)for n in range(12,2,-1)])
        self.assertEqual(royale['matchCount'],11)
        self.assertEqual(royale['recent'][0]['id'],'23')

    def test_empty_and_partial_segments_preserve_unknown_vs_zero(self):
        empty=summarize([])
        self.assertEqual(empty['matchCount'],0);self.assertEqual(empty['totals']['totals'],{})
        self.assertEqual(empty['ratios']['kda']['coveredMatches'],0)
        rows=[row(1,metrics={'matches':1,'combat.assists':0}),row(2,metrics={'matches':1,'combat.kills':2})]
        summary=summarize(rows)
        self.assertEqual(summary['totals']['totals']['combat.assists'],0)
        self.assertEqual(summary['totals']['coverage']['combat.assists'],1)
        self.assertNotIn('combat.deaths',summary['totals']['totals'])
        self.assertEqual(summary['ratios']['kda']['coveredMatches'],0)

    def test_custom_recorded_modes_are_arena_without_fabricating_general_wins(self):
        views=profile_views([row(1,'gun_game'),row(2,'multiteam_big_head_snipers'),row(3,'arena_royale',{'matches':1,'royale.wins':1})])
        self.assertEqual(views['distribution']['arena'],2)
        self.assertNotIn('wins',views['segments']['arena']['totals']['totals'])
        self.assertEqual(views['segments']['arena_royale']['totals']['totals']['royale.wins'],1)
