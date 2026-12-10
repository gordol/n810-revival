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
    def test_baked_bridge_extension_leaves_surface_junction_open(self):
        import json,sqlite3,zlib
        from bake_bridge_approaches import bake_approaches
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'crossing.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE regional_bridges(way,kind,points)')
                db.execute('CREATE TABLE traffic_cells(tx,tz,way)')
                db.execute('CREATE TABLE traffic_paths(way,points)')
                db.execute('INSERT INTO regional_bridges VALUES(1,?,?)',
                           ('trunk',json.dumps([[2,10],[12,10]])))
                # A surface road crosses underneath the middle of the bridge.
                # At x=32 the approach meets a side street at the same level.
                for way,line in enumerate(([(12,10),(22,10),(32,10),(122,10)],[(32,10),(32,30)])):
                    db.execute('INSERT INTO traffic_paths VALUES(?,?)',(way,zlib.compress(json.dumps(line).encode())))
                    db.execute('INSERT INTO traffic_cells VALUES(0,0,?)',(way,))
            with (patch('bake_bridge_approaches.freeway_data',return_value={'roads':[]}),
                  patch('bake_bridge_approaches.freeway_lines',return_value=[]),
                  patch('pnw.regional_roads.tile',return_value=[(7.,0.,0.,20.,400.,2.5)])):
                bake_approaches(path)
            with sqlite3.connect(path) as db:
                after,=db.execute('SELECT after FROM bridge_approaches WHERE way=1').fetchone()
            self.assertEqual(json.loads(after),[[22,10]])

    def test_mapped_tunnel_headroom_uses_physical_then_posted_clearance(self):
        from bake_traffic import mapped_clearance
        self.assertAlmostEqual(mapped_clearance({'maxheight': '9\'7"'}), 2.921)
        self.assertEqual(mapped_clearance({'maxheight:physical':'4.2 m','maxheight':'4'}), 4.2)
        self.assertEqual(mapped_clearance({'maxheight:physical':'unknown','maxheight':'3'}), 3.)
        self.assertIsNone(mapped_clearance({'maxheight':'none'}))

    def test_location_label_uses_the_active_state_pack_away_from_localities(self):
        from pnw.street_map import neighborhood
        from pnw.terrain import location
        x,z=location('sound',33.5564,-86.8310)
        self.addCleanup(neighborhood.cache_clear)
        for pack,label in (('/maps/regions/alabama/current','Alabama'),('/custom/graph','Regional map')):
            with patch.dict(os.environ,POCKET_ROUTING_PACK=pack):
                neighborhood.cache_clear()
                self.assertEqual(neighborhood(int(x//32),int(z//32)),label)

    def test_canopy_class_and_north_down_raster_match_scene_coordinates(self):
        from pnw.terrain import location
        from pnw.worldcover import BLOCKS_PER_DEGREE,PIXELS,filename,trees
        i,j=-675,233
        col,row=42,77
        lon=(i+(col+.5)/PIXELS)/BLOCKS_PER_DEGREE
        lat=(j+1-(row+.5)/PIXELS)/BLOCKS_PER_DEGREE
        x,z=location('sound',lat,lon)
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            data=bytearray([50])*PIXELS**2
            data[row*PIXELS+col]=10
            (folder/filename(i,j)).write_bytes(data)
            self.assertEqual(trees(folder,int(x//512),int(z//512)),[(round(x),round(z))])

    def test_canopy_publishes_only_complete_blocks_and_reuses_them(self):
        from trip_canopy import prepare_canopy
        from pnw.worldcover import PIXELS,filename
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            path=folder/filename(1,-2)
            header=f'P5\n{PIXELS} {PIXELS}\n255\n'.encode()
            data=b'\x0a'*(PIXELS**2)
            payload=header+data[:-1]
            def translate(args,**kwargs):
                Path(args[-1]).write_bytes(payload)
            with (patch('trip_canopy.directory',return_value=folder),
                  patch('trip_canopy.route_blocks',return_value={(1,-2)}),
                  patch('trip_canopy.offline',return_value=False),
                  patch('trip_canopy.shutil.which',return_value='gdal_translate'),
                  patch('trip_canopy.subprocess.run',side_effect=translate) as fetch):
                prepare_canopy([])
                self.assertFalse(path.exists())
                payload=header+data
                prepare_canopy([])
                self.assertEqual(path.read_bytes(),data)
                prepare_canopy([])
                self.assertEqual(fetch.call_count,2)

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
