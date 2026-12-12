"""Fictional street geometry and shared weather controls."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

pocket = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(pocket/'graphics'), str(pocket/'tools'), str(pocket/'shell'), str(pocket/'shell/apps/landscape-lab')]
from bake_walkways import row_trees, sidewalk_quads
from pnw.outings import PauseMenu
from pnw.weather import SEASONS, WEATHER


class RegionalWalkwayTests(unittest.TestCase):
    def test_corner_shares_an_edge_and_respects_separately_mapped_side(self):
        points = [(0, 0), (100, 0), (100, 100)]
        tags = {'highway': 'residential', 'sidewalk': 'both', 'sidewalk:right': 'separate'}
        first, second = sidewalk_quads(points, tags)
        self.assertGreater(min(first[0][1], first[1][1]), 0)
        self.assertEqual(first[2:], (second[1], second[0]))
        tags = {'highway': 'footway', 'footway': 'sidewalk'}
        panel, = sidewalk_quads(points[:2], tags)
        self.assertEqual(panel[0][1] + panel[1][1], 0)
        self.assertFalse(list(sidewalk_quads(points, dict(tags, bridge='yes'))))

    def test_pause_menu_persists_lighting_setting(self):
        from unittest.mock import Mock
        context=SimpleNamespace(registry=Mock(),identifier='rainier-walk',
                                preferences={'lighting-quality':'Auto'})
        view=SimpleNamespace(outing='market',glider=None,app_context=context)
        menu=PauseMenu(view)
        menu.selected=menu.rows().index('Scene lighting: Auto')
        menu.activate()
        context.registry.set_setting.assert_called_once_with('rainier-walk','lighting-quality','Low')

    def test_walker_visible_midway_between_distant_path_vertices(self):
        from unittest.mock import patch
        from pnw.foot_traffic import actors,journey,neighborhood_routes
        way=7
        line=((-400.,0.),(400.,0.))
        age=400/(1.15+(way%19)*.025)-(way*2654435761)%65521
        with patch('pnw.foot_traffic.tile',return_value=((way,'path',line),)), patch('pnw.foot_traffic.destination_paths',return_value=()):
            routes=neighborhood_routes('test-straight-path',0,0)
        with patch('pnw.foot_traffic.neighborhood_routes',side_effect=AssertionError('route lookup during draw')):
            walkers=actors(0,0,age,lambda *_:0.,routes=routes)
        self.assertEqual(len(walkers),1)
        self.assertAlmostEqual(walkers[0][1],0.)
        journey.cache_clear()
        neighborhood_routes.cache_clear()

    def test_sidewalk_turn_keeps_the_walker_on_a_continuous_path(self):
        from pnw.foot_traffic import actors
        route=(0,((0,0),(23,0)),(0.,23.))
        def walk(t):return actors(0,0,t,lambda *_:0.,routes=[route])[0]
        before,after=walk(25.99),walk(26.01)
        self.assertAlmostEqual(before[3],after[3],delta=.01)
        self.assertAlmostEqual((before[4]-after[4]+180)%360-180,0.,delta=1.)


    def test_walker_between_two_neighbors_clears_both(self):
        from pnw.foot_contacts import separate
        from math import hypot
        people=[SimpleNamespace(x=x,z=0.,elevation=0.) for x in (-.45,.45)]
        x,z=separate(0.,0.,0.,people)
        for person in people:self.assertGreaterEqual(hypot(x-person.x,z),.64-1e-6)

    def test_tree_spacing_continues_around_a_corner(self):
        self.assertEqual(list(row_trees([(0, 0), (60, 0), (60, 0), (60, 170)])),
                         [(45, 0), (60, 75), (60, 165)])

    def test_pause_menu_cycles_seasons_and_weather_in_both_directions(self):
        for road in (object(), None):
            view = SimpleNamespace(road=road, outing='jet', glider=True, vehicle_damage=True,
                                   weather=0, season=0)
            menu = PauseMenu(view)
            for label, choices in [('Weather', WEATHER), ('Season', SEASONS)]:
                menu.selected = next(i for i, row in enumerate(menu.rows()) if row.startswith(label))
                for choice in choices:
                    self.assertEqual(menu.rows()[menu.selected], f'{label}: {choice}')
                    menu.activate()
                menu.activate(-1)
                self.assertEqual(menu.rows()[menu.selected], f'{label}: {choices[-1]}')
