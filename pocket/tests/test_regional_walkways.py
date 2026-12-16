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

    def test_walking_links_keep_branch_order_and_reverse_joined_paths(self):
        from unittest.mock import patch
        from pnw.foot_traffic import journey,path_ends
        self.addCleanup(path_ends.cache_clear)
        self.addCleanup(journey.cache_clear)
        a,b,c,d=(1.,1.),(2.,1.),(3.,1.),(2.,2.)
        ways=((2,'rail',(b,c)),(3,'path',(b,c)),(4,'path',(d,b)),(5,'path',(d,a)))
        with patch('pnw.foot_traffic.tile',return_value=ways) as load:
            self.assertEqual(journey('branches',1,(a,b))[0],[a,b,d])
            self.assertEqual(journey('branches',6,(a,b))[0],[d,a,b,c])
            load.assert_called_once()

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

    def test_index_matches_full_walks_at_cell_edges_and_on_long_routes(self):
        from pnw.foot_traffic import WalkingRoutes,actors,OUTDOOR_WALKER
        paths=[(n,((x,-40.),(x,40.)),(0.,80.)) for n,x in enumerate(range(-3000,3001,20))]
        paths.extend(((600,((-9000.,15.),(9000.,15.)),(0.,18000.)),
                      (601,((-470.,0.),(0.,0.),(-470.,80.)),(0.,470.,946.76)),
                      (-4,((5.,0.),(70.,0.)),(0.,65.),())))
        index=WalkingRoutes(paths)
        self.assertLess(len(index.nearby(0.,0.)),len(paths)//4)
        self.assertEqual(len(index.long_routes),1)
        for x in (-192.01,-192.,-.01,0.,191.99,192.,3000.):
            for age in (0.,38.,1000.):
                def draw(routes):return actors(x,0.,age,lambda *_:0.,routes=routes)
                walkers=draw(index)
                self.assertEqual(walkers,draw(paths))
                self.assertTrue(walkers)
                self.assertTrue(all(p[6]&OUTDOOR_WALKER for p in walkers))

    def test_rainwear_is_regional_and_stays_with_the_walker(self):
        from collections import Counter
        from pnw.foot_traffic import OUTDOOR_WALKER,UMBRELLA,RAINCOAT,PONCHO,rainwear
        from pnw.terrain import location
        def gear(lat,lon,weather):
            x,z=location('sound',lat,lon)
            return [rainwear(i|OUTDOOR_WALKER,x,z,WEATHER.index(weather))^(i|OUTDOOR_WALKER)
                    for i in range(1000)]
        light=gear(47.25,-122.44,'Showers')
        heavy=gear(47.25,-122.44,'Downpour')
        self.assertEqual(light,gear(45.52,-122.68,'Showers'))
        self.assertEqual(heavy,gear(47.60,-120.66,'Downpour'))
        for group in (light,heavy):
            totals=Counter(group)
            self.assertGreater(totals[RAINCOAT],500)
            self.assertGreater(totals[PONCHO],100)
            self.assertTrue(0<totals[UMBRELLA]<100)
        self.assertTrue(all(not a or a==b for a,b in zip(light,heavy)))
        for weather,expected in [('Showers',500),('Downpour',750)]:
            other=Counter(gear(33.52,-86.81,weather))
            self.assertAlmostEqual(other[UMBRELLA],expected,delta=10)
            self.assertEqual(set(other),{0,UMBRELLA})
        for weather in ('Clear','Mist','Snow flurries'):
            self.assertFalse(any(gear(47.25,-122.44,weather)))
        self.assertEqual(rainwear(42,0.,0.,WEATHER.index('Downpour')),42)

    def test_sidewalk_turn_keeps_the_walker_on_a_continuous_path(self):
        from pnw.foot_traffic import actors
        route=(0,((0,0),(23,0)),(0.,23.))
        def walk(t):return actors(0,0,t,lambda *_:0.,routes=[route])[0]
        before,after=walk(25.99),walk(26.01)
        self.assertAlmostEqual(before[3],after[3],delta=.01)
        self.assertAlmostEqual((before[4]-after[4]+180)%360-180,0.,delta=1.)


    def test_approach_to_entrance_on_long_segment_stays_local(self):
        from pnw.foot_traffic import approach
        for line in (((0,0),(400,0)),((400,0),(0,0))):
            points,ends=approach(line,0,(80,10))
            self.assertEqual(points,((80,0),(200,0)))
            self.assertEqual(ends,(0.,120.))

    def test_pedestrian_turns_through_a_bend_without_jumping_sideways(self):
        from math import dist
        from pnw.foot_traffic import actors
        route=(0,((0,0),(0,23),(25,23)),(0.,23.,48.))
        def walk(t):return actors(0,0,t,lambda *_:0.,routes=[route])[0]
        before,after=walk(19.99),walk(20.01)
        self.assertLess(dist(before[1:4],after[1:4]),.05)
        self.assertAlmostEqual(before[4],45.,delta=1.)
        self.assertAlmostEqual(after[4],45.,delta=1.)

    def test_shoppers_wait_apart_look_toward_the_store_and_leave(self):
        from pnw.foot_traffic import Visit,actors
        for member in range(3):
            way=-1-member
            inset=member*1.35
            route=(way,((0.,0.),(0.,90.)),(0.,90.),Visit(8.,inset,35.))
            half=(90.-2*inset)/(1.15+(way%19)*.025)+6+way%13
            age=1000*(2*half+35)+2*half-(way*2654435761)%65521
            def walk(t):return actors(0,0,age+t,lambda *_:0.,routes=[route])[0]
            waiting,leaving=walk(20),walk(37)
            self.assertAlmostEqual(waiting[3],inset)
            self.assertAlmostEqual(waiting[4],90.)
            self.assertEqual(waiting[5],12.5)
            self.assertEqual(waiting[6],leaving[6])
            self.assertGreater(leaving[3],waiting[3])
            self.assertAlmostEqual(leaving[4],0.)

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
                                   weather=0, season=0, age=0.)
            menu = PauseMenu(view)
            for label, choices in [('Weather', WEATHER), ('Season', SEASONS)]:
                menu.selected = next(i for i, row in enumerate(menu.rows()) if row.startswith(label))
                for choice in choices:
                    self.assertEqual(menu.rows()[menu.selected], f'{label}: {choice}')
                    menu.activate()
                menu.activate(-1)
                self.assertEqual(menu.rows()[menu.selected], f'{label}: {choices[-1]}')
