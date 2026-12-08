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
        road = SimpleNamespace(x=0.,z=0.,at_shop=lambda:False,route_to=Mock(return_value=((0.,0.),(5.,2.))))
        view = SimpleNamespace(road=road,neighborhood=SimpleNamespace(places=[(5.,2.,'Test dock')]),
                               resume_game=Mock())
        menu = PauseMenu(view)
        menu.page='Places'
        menu.destinations=view.neighborhood.places
        menu.selected=menu.rows().index('Find destination')
        menu.activate()
        for key in ('t','e','s','t','space','d','x','backspace','o','c','k'):
            self.assertTrue(menu.edit_query(key))
        with patch.dict(os.environ,POCKET_PLACES_INDEX='/missing-index'):
            menu.activate()
        self.assertEqual(menu.rows()[0],'Test dock')
        with patch('pnw.destination_search.router_available',return_value=False):
            menu.activate()
        road.route_to.assert_called_once_with((5.,2.))
        self.assertEqual(road.poi_target,('Test dock',(5.,2.)))
        view.resume_game.assert_called_once()
