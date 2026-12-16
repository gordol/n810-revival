"""Offline land-cover sampling and regional scenery regression checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from unittest.mock import patch
import sys

pocket = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(pocket/'tools'), str(pocket/'graphics'), str(pocket/'shell')]
from pnw import habitats, worldcover
from pnw.regional_scenery import mapped_tree_shape


class VegetationTests(unittest.TestCase):
    def test_flight_refreshes_cached_empty_cells_only_in_published_block(self):
        from pnw import canopy
        from pnw.regional_scenery import Neighborhood,FlightCell,FlightTileCache
        from array import array
        from types import SimpleNamespace
        cell=(0,0,True)
        far=(50,50,True)
        cache=FlightTileCache()
        for tx,tz,_ in (cell,far):
            key=('map',0,tx,tz,True)
            entry=FlightCell(array('f',[0.]*21),512,(),{},{})
            cache.remember(key,entry)
            cache.resident[key]=entry
        hood=SimpleNamespace(cell=cell,flight_tile_meshes=cache,air_snapshots={(cell,()):1,(far,()):2})
        with TemporaryDirectory() as temp, patch.object(canopy,'directory',return_value=Path(temp)), \
             patch.object(canopy,'offline',return_value=False),patch.object(canopy.shutil,'which',return_value='gdal_translate'):
            folder=Path(temp)
            self.assertFalse(worldcover.trees(folder,0,0))
            def plant(folder,i,j):
                (folder/worldcover.filename(i,j)).write_bytes(bytes([10])*worldcover.PIXELS**2)
            stream=canopy.FlightCanopy()
            with patch.object(canopy,'download_block',side_effect=plant):
                try:
                    self.assertIsNone(stream.update(256,256))
                    stream.pending.result(timeout=2)
                    changed=stream.update(256,256)
                    self.assertEqual(changed,canopy.block(256,256))
                finally:
                    stream.pool.shutdown(wait=True,cancel_futures=True)
            Neighborhood.refresh_canopy(hood,changed)
            self.assertTrue(worldcover.trees(folder,0,0))
            self.assertTrue(hood.canopy_dirty)
            self.assertEqual(list(hood.air_snapshots),[(far,())])
            self.assertEqual(list(cache),[key])
            self.assertEqual(list(cache.resident),[key])
            self.assertEqual(cache.bytes,84)

    def test_canopy_respects_offline_and_cached_tiles(self):
        from pnw import canopy
        with TemporaryDirectory() as temp, patch.object(canopy,'directory',return_value=Path(temp)), \
             patch.object(canopy,'download_block') as download:
            with patch.object(canopy,'offline',return_value=True):
                self.assertFalse(canopy.ensure_block((0,0)))
            (Path(temp)/worldcover.filename(0,0)).write_bytes(bytes(worldcover.PIXELS**2))
            with patch.object(canopy,'offline',return_value=False):
                self.assertFalse(canopy.ensure_block((0,0)))
            download.assert_not_called()

    def test_bank_across_negative_longitude_tile_edge(self):
        pixels = worldcover.PIXELS
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            water = bytearray(pixels**2)
            water[42*pixels+pixels-1] = 80
            (folder/worldcover.filename(-2,1)).write_bytes(water)
            wooded = bytearray([10])*pixels**2
            (folder/worldcover.filename(-1,1)).write_bytes(wooded)
            lat = (2-(42.5/pixels))/8
            self.assertEqual(worldcover.cover_and_bank(folder,lat,(-1+.5/pixels)/8), (10,True))
            self.assertEqual(worldcover.cover_and_bank(folder,lat,(-1+1.5/pixels)/8), (10,False))

    def test_habitat_and_clumps_persist_across_mesh_rebuilds(self):
        tile = bytes([habitats.SOUTHERN,50])*63 + bytes([habitats.RIPARIAN_NW,30])
        plants = list(habitats.ground_plants(tile,-4,3))
        self.assertEqual(len(plants),4)
        self.assertEqual(plants,list(habitats.ground_plants(tile,-4,3)))
        for x,z,site,cover,_ in plants:
            self.assertEqual(habitats.at(tile,x,z),(site,cover))
            self.assertEqual((site,cover),(habitats.RIPARIAN_NW,30))
        for cover in (0,40,50,60,70,80):
            self.assertFalse(list(habitats.ground_plants(bytes([habitats.SOUTHERN,cover])*64,0,0)))

    def test_regions_change_mix_and_explicit_osm_leaf_tags_win(self):
        north, south = habitats.profile(77,False), habitats.profile(68,False)
        bank = habitats.profile(77,True)
        def count(site):
            return sum(habitats.hardwood(site,seed) for seed in range(256))
        self.assertLess(count(north),count(south))
        self.assertLess(count(south),count(bank))
        self.assertEqual(habitats.profile(0,True),habitats.GENERIC)
        for site in (north,bank,south):
            self.assertFalse(mapped_tree_shape([13,27,'','needleleaved','evergreen'],site)[1])
            self.assertTrue(mapped_tree_shape([13,27,'','broadleaved','deciduous'],site)[1])

    def test_crown_budgets_and_winter_materials(self):
        for site in (habitats.CASCADE,habitats.SOUTHERN):
            for seed in (0,31,255):
                shape = habitats.crown(site,seed)
                for detailed in (False,True):
                    faces=[]
                    used=habitats.draw_crown(site,seed,4,10,8,shape,detailed,
                                             lambda vertices,color,mat: faces.append((vertices,mat)))
                    self.assertEqual(used,sum(len(vertices) for vertices,_ in faces))
                    self.assertLessEqual(used,48 if detailed else 24)
                    self.assertIn(.515 if shape[0] else .512,{m for _,m in faces})
                    if detailed:self.assertIn(0.,{m for _,m in faces})

    def test_missing_grid_uses_generic_without_sampling_worldcover(self):
        with TemporaryDirectory() as temp, patch.object(worldcover,'cover_and_bank') as sample:
            folder=Path(temp)
            self.assertEqual(habitats.sample_tile(folder,folder/'missing',-1,-2),bytes(128))
            sample.assert_not_called()

    def test_offline_town_pack_contains_riverbank_and_upland_cover(self):
        from pnw.town_walk import ASSETS
        path = ASSETS/'leavenworth/scenery.sqlite'
        with sqlite3.connect(f'{path.as_uri()}?mode=ro',uri=True) as db:
            tiles = [row[0] for row in db.execute('SELECT tile FROM planting')]
        self.assertTrue(tiles)
        self.assertTrue(all(len(tile)==128 for tile in tiles))
        samples = {pair for tile in tiles for pair in zip(tile[::2],tile[1::2])}
        self.assertIn((habitats.RIPARIAN_NW,10),samples)
        self.assertIn((habitats.CASCADE,30),samples)

    def test_epa_lookup_orientation_and_outside_extent(self):
        # Two adjacent bytes west-to-east in the second row from the north.
        grid = bytearray(2*habitats.WIDTH)
        grid[habitats.WIDTH:habitats.WIDTH+2] = bytes([77,2])
        self.assertEqual(habitats.region_at(grid,49.985,-124.995),77)
        self.assertEqual(habitats.region_at(grid,49.985,-124.985),2)
        self.assertEqual(habitats.region_at(grid,51.,-124.995),0)
        self.assertEqual(habitats.region_at(grid,49.985,-125.1),0)
