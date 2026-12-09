"""Offline driving destination lookup and keyboard selection."""
from pathlib import Path
from types import SimpleNamespace
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

pocket = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(pocket/'graphics'),str(pocket/'tools'),str(pocket/'shell')]
from build_places_index import entries
from pnw.destination_search import search
from pnw.outings import PauseMenu


class DestinationTests(unittest.TestCase):
    def test_mapped_address_normalization_exact_number_and_city(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'places.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE VIRTUAL TABLE destinations USING fts5(terms,label UNINDEXED,lat UNINDEXED,lon UNINDEXED)')
                for number in ('12','120'):
                    feature = dict(properties={'addr:housenumber':number,'addr:street':'Example Avenue',
                                               'addr:city':'Testville'},
                                   geometry={'type':'Point','coordinates':[5.5555,5.5555]})
                    db.executemany('INSERT INTO destinations VALUES(?,?,?,?)',entries(feature))
            with patch.dict(os.environ,POCKET_PLACES_INDEX=str(path)):
                results = search('12 example ave, testville',(0.,0.),[])
                self.assertEqual([r[2] for r in results],['12 Example Avenue, Testville'])
                self.assertTrue(any(r[2]=='Seattle' for r in search('Seattle',(0.,0.),[])))

    def test_search_selects_coordinates_and_keeps_manual_controls(self):
        from unittest.mock import Mock
        road = SimpleNamespace(x=0.,z=0.,has_car_camera=True,assist=False,at_shop=lambda:False,route_to=Mock(return_value=((0.,0.),(5.,2.))))
        view = SimpleNamespace(age=1.,road=road,neighborhood=SimpleNamespace(places=[(5.,2.,'Test dock')]),
                               resume_game=Mock())
        from pnw.scene import RainierView
        view.outing='car'
        view.vehicle_damage=True
        view.pause_game=lambda:setattr(view,'notebook',PauseMenu(view))
        RainierView.open_places(view,search=True)
        menu=view.notebook
        self.assertEqual(menu.page,'Find destination')
        for key in ('t','e','s','t','space','d','x','backspace','o','c','k'):
            self.assertTrue(menu.edit_query(key))
        with patch.dict(os.environ,POCKET_PLACES_INDEX='/missing-index'):
            menu.activate()
        self.assertEqual(menu.rows()[0],'Test dock')
        with patch('pnw.destination_search.router_available',return_value=False):
            menu.activate()
        road.route_to.assert_called_once_with((5.,2.))
        self.assertEqual(road.poi_target,('Test dock',(5.,2.)))
        self.assertIn('P for autopilot',view.photo_hint)
        view.resume_game.assert_called_once()

    def test_detour_can_recalculate_the_selected_destination(self):
        from unittest.mock import Mock
        from pnw.scene import RainierView
        road=SimpleNamespace(x=12.,z=14.,poi_target=('Test dock',(5.,2.)),shop_target=None,
                             shop_route=((0.,0.),(5.,2.)),at_shop=lambda:False,has_car_camera=True,assist=False)
        view=SimpleNamespace(outing='car',vehicle_damage=True,road=road,age=1.,neighborhood=None,
                             resume_game=Mock())
        view.pause_game=lambda:setattr(view,'notebook',PauseMenu(view))
        for result in ((),((12.,14.),(5.,2.))):
            previous=road.shop_route
            road.route_to=Mock(return_value=result)
            RainierView.open_places(view,search=True)
            menu=view.notebook
            self.assertEqual(menu.rows()[menu.selected],'Recalculate current route')
            with patch('pnw.destination_search.router_available',return_value=False):menu.activate()
            road.route_to.assert_called_once_with((5.,2.))
            self.assertEqual(road.shop_route,result or previous)
            self.assertEqual(road.poi_target,('Test dock',(5.,2.)))

    def test_empty_offline_route_choices_use_local_roads(self):
        from concurrent.futures import Future
        from unittest.mock import Mock
        route = ((0.,0.),(4.,9.))
        road = SimpleNamespace(route_to=Mock(return_value=route),has_car_camera=True,assist=False)
        view = SimpleNamespace(road=road,age=0.,resume_game=Mock())
        menu = PauseMenu(view)
        menu.page='Planning route'
        menu.requested_destination=(4.,9.,'Example park')
        menu.route_job=Future()
        menu.route_job.set_result([])
        menu.poll_route()
        self.assertEqual(road.shop_route,route)
        view.resume_game.assert_called_once()
