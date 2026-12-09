"""State-qualified trips select an isolated graph before looking up places."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

pocket = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(pocket/'tools'), str(pocket/'graphics'), str(pocket/'shell')]
from plan_road_trip import trip_pack, version_key
from pnw.destination_search import routing_pack, search_index
from trip_regions import split_stop
from washington_source import cached_state


class TripRegionTests(unittest.TestCase):
    def test_mapped_tunnel_headroom_uses_physical_then_posted_clearance(self):
        from bake_traffic import mapped_clearance
        self.assertAlmostEqual(mapped_clearance({'maxheight': '9\'7"'}), 2.921)
        self.assertEqual(mapped_clearance({'maxheight:physical':'4.2 m','maxheight':'4'}), 4.2)
        self.assertEqual(mapped_clearance({'maxheight:physical':'unknown','maxheight':'3'}), 3.)
        self.assertIsNone(mapped_clearance({'maxheight':'none'}))

    def test_split_only_a_trailing_state(self):
        self.assertEqual(split_stop('Birmingham, AL'), ('Birmingham', 'Alabama'))
        self.assertEqual(split_stop('400 Broad St, Seattle'), ('400 Broad St, Seattle', None))
        self.assertEqual(split_stop('12 Example St, Raleigh, North Carolina 27601'),
                         ('12 Example St, Raleigh', 'North Carolina'))
        self.assertEqual(split_stop('Washington, DC'), ('Washington', 'District of Columbia'))

    def test_state_graph_does_not_replace_default_and_is_reused_offline(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            default = root/'current'
            (default/'tiles').mkdir(parents=True)
            (default/'places.sqlite').touch()
            source = root/'alabama.osm.pbf'
            source.touch()
            with patch('washington_source.cached_state', return_value=source) as fetch, \
                    patch('plan_road_trip.prepare') as build:
                trip_pack(root, {'Alabama'}, None)
                fetch.assert_called_once_with(region='alabama')
                build.assert_called_once_with(source, root/'regions/alabama')
                alabama = root/'regions/alabama/current'
                (alabama/'tiles').mkdir(parents=True)
                (alabama/'places.sqlite').touch()
                self.assertEqual(trip_pack(root, {'Alabama'}, None), alabama)
                self.assertEqual(trip_pack(root, set(), None), default)
                self.assertEqual(fetch.call_count, 1)
                self.assertEqual(build.call_count, 1)

    def test_custom_source_reuses_indexed_graph_across_states(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'multi.osm.pbf'
            source.touch()
            pack = root/version_key(source, source.stat())
            (pack/'tiles').mkdir(parents=True)
            (pack/'places.sqlite').touch()
            states = {'Alabama', 'Tennessee'}
            self.assertEqual(trip_pack(root, states, source), pack)
            with self.assertRaisesRegex(ValueError, 'OSM_PBF'):
                trip_pack(root, states, None)

    def test_game_uses_trip_index_even_with_an_installed_standalone_index(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            other = root/'other.sqlite'
            other.touch()
            (root/'places.sqlite').touch()
            with patch.dict(os.environ, POCKET_ROUTING_PACK=temp, POCKET_PLACES_INDEX=str(other)):
                self.assertEqual(routing_pack(), root)
                self.assertEqual(search_index(), root/'places.sqlite')

    def test_non_washington_region_ignores_washington_source_overrides(self):
        with tempfile.TemporaryDirectory() as temp:
            supplied = Path(temp)/'alabama.osm.pbf'
            supplied.write_bytes(b'cached')
            with patch.dict(os.environ, WASHINGTON_PBF='/unrelated', POCKET_WASHINGTON_PBF_URL='invalid',
                            XDG_CACHE_HOME=temp), patch('washington_source.saved_map_source',
                            return_value=supplied) as saved:
                local = cached_state(region='alabama')
                saved.assert_called_once_with('https://download.geofabrik.de/north-america/us/alabama-latest.osm.pbf')
                self.assertEqual(local.read_bytes(), b'cached')
