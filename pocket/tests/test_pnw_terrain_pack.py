"""Small fictional rasters exercise offline playback and resumable installs."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'tools'),str(pocket/'shell'),str(pocket/'graphics')]
from pnw import terrain_pack as pack
from pnw import terrain


class TerrainPackTests(unittest.TestCase):
    def test_full_install_prepares_cover_only_for_requested_extent(self):
        from pnw.canopy import block
        with patch.object(pack,'build'), patch('pnw.canopy.prepare_blocks') as prepare:
            with patch.object(sys,'argv',['installer','folder','--area','uw','--base-only']):
                pack.main()
                prepare.assert_not_called()
            with patch.object(sys,'argv',['installer','folder','--area','uw']):
                pack.main()
                left,bottom,right,top=pack.region_bounds('uw')
                self.assertEqual(set(prepare.call_args.args[0]),{block(left,bottom),block(right,top)})

    @unittest.skipUnless(shutil.which('gdal_translate'), 'requires GDAL')
    def test_medium_install_with_deflate_only_driver(self):
        report = ('Format Details:\n<CreationOptionList><Option name="COMPRESS">'
                  '<Value>DEFLATE</Value></Option></CreationOptionList>')
        pack.elevation_options.cache_clear()
        self.addCleanup(pack.elevation_options.cache_clear)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'original.tif'
            Image.new('F',(32,32),23.75).save(source)
            entry = dict(layer='medium',name='example',url='fixture')
            with patch.object(pack.subprocess,'check_output',return_value=report), \
                 patch.object(pack,'download',side_effect=lambda url,path:shutil.copyfile(source,path)) as fetch:
                pack.install(root,entry)
                pack.install(root,entry)
            fetch.assert_called_once()
            with Image.open(root/'medium/example.tif') as im:
                self.assertEqual(im.getpixel((0,0)),23.75)

    @unittest.skipUnless(shutil.which('gdalwarp') and shutil.which('gdalbuildvrt'), 'requires GDAL')
    def test_installed_aerial_reads_offline_after_restart_and_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'original'
            settings=Path(tmp)/'settings'
            root.mkdir()
            # Use the real projection math with fictional north/south colours.
            from urllib.parse import parse_qs,urlsplit
            bounds=parse_qs(urlsplit(terrain.aerial_url((1,1))).query)['bbox'][0].split(',')
            entry=dict(layer='aerial',name='0_0',url='fixture',bounds=bounds)
            (root/'uw-inventory-v2.json').write_text(json.dumps([entry]))
            def source(url,path):
                image=Image.new('RGB',(2048,2048),(0,0,250))
                image.paste((250,0,0),(0,0,2048,1024))
                image.save(path,format='JPEG')

            with patch.object(pack,'rainier_cache',return_value=settings), patch.object(pack,'download',side_effect=source) as fetch:
                pack.build(root,'uw')
                moved=root.rename(Path(tmp)/'moved')
                pack.build(moved,'uw')
                self.assertEqual(fetch.call_count,1)
            with patch.dict(os.environ,POCKET_TERRAIN_OFFLINE='1',TERRAIN_AERIAL=str(moved/'uw-aerial.vrt')), \
                 patch('data_paths.rainier_cache',return_value=settings), \
                 patch.object(terrain,'urlopen',side_effect=AssertionError('network')):
                rgb,_=terrain.flight_patch((1,1),pixels=32)
                self.assertGreater(rgb[2],240)
                self.assertGreater(rgb[-3],240)

    def test_missing_imagery_beyond_the_overview_keeps_ground_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            tile=Image.new('RGBA',(8,8),(0,0,0,0))
            tile.putpixel((0,0),(160,170,180,255))
            tile.save(folder/'aerial.tif')
            for overview in (None, bytes([50])*(terrain.IMAGE_SIZE[0]*terrain.IMAGE_SIZE[1]*3)):
                with patch.object(terrain.subprocess,'run'), patch.object(terrain,'sound_aerial',return_value=overview):
                    rgb=terrain.installed_aerial('fictional-raster',(10000,10000),8,1280,folder)
                self.assertEqual(rgb[:3],bytes((71,99,61)))
                self.assertEqual(rgb[-24:-21],bytes((160,170,180)))

    def test_aerial_miss_preserves_regional_photo_and_drawn_mode(self):
        from geometry import HeightField,Vec
        field=HeightField(2,2,Vec(-8192,0,-8192),16384,16384,(32,)*4,'meters')
        with tempfile.TemporaryDirectory() as tmp, patch('data_paths.rainier_cache',return_value=Path(tmp)), \
             patch.dict(os.environ,POCKET_TERRAIN_OFFLINE='1',TERRAIN_AERIAL='',TERRAIN_MEDIUM_DEM=''), \
             patch.object(terrain,'urlopen',side_effect=AssertionError('network')):
            w,h=terrain.IMAGE_SIZE
            overview=Image.new('RGB',(w,h),(90,80,70))
            overview.paste((30,20,10),(0,h//2,w,h))
            (Path(tmp)/'sound-usgs-1280x1536-v1.rgb').write_bytes(overview.tobytes())
            with patch.object(terrain,'draw_map_patch',side_effect=AssertionError('painted over imagery')):
                rgb,(grid,_)=terrain.load_surface((0,0),field,'Aerial',2048)
            self.assertEqual(len(rgb),512*512*3)
            self.assertEqual(rgb[:3],bytes((90,80,70)))
            self.assertEqual(rgb[-3:],bytes((30,20,10)))
            self.assertEqual(grid.height(0,0),32)
            self.assertIsNone(terrain.overview_image((1000,1000),512,8192))
            with patch.object(terrain,'overview_image',side_effect=AssertionError('unexpected imagery')):
                drawn,_=terrain.load_surface((0,0),field,'Drawn terrain')
            self.assertNotEqual(rgb,drawn)

    def test_survey_reuses_cached_photos_across_both_axes(self):
        from pnw import stream_ground
        with tempfile.TemporaryDirectory() as tmp, patch('data_paths.rainier_cache',return_value=Path(tmp)), \
             patch.dict(os.environ,POCKET_TERRAIN_OFFLINE='1',TERRAIN_AERIAL=''), \
             patch.object(terrain,'urlopen',side_effect=AssertionError('network')), \
             patch('pnw.seattle_places.survey_pavement',side_effect=lambda rgb,*args:rgb):
            folder=Path(tmp)/'flight-imagery-v1'
            folder.mkdir()
            # The window crosses a tile corner west of the origin.
            for x,z,value in [(-2,0,40),(0,0,100),(-2,2,160)]:
                Image.new('RGB',(512,512),(value,)*3).save(folder/f'{x}_{z}-512.jpg')
            (folder/'-2_0-2048.jpg').write_bytes(b'incomplete')
            rgb=stream_ground.survey_image((-1,1),1280)
            photo=Image.frombytes('RGB',(512,512),rgb)
            self.assertEqual([photo.getpixel((x,z))[0] for z in (255,256) for x in (255,256)],
                             [40,100,160,83])
            # A JPEG is north first. Texture memory is south first.
            tile=Image.new('RGB',(1024,1024),(52,)*3)
            tile.paste((192,)*3,(0,512,1024,1024))
            tile.save(folder/'0_0.jpg')
            rgb=stream_ground.survey_image((0,0),1280)
            self.assertEqual((rgb[0],rgb[-1]),(192,52))

    def test_offline_misses_never_request_tiles(self):
        from pnw import stream_ground
        with tempfile.TemporaryDirectory() as tmp, patch('data_paths.rainier_cache',return_value=Path(tmp)), \
             patch.dict(os.environ,POCKET_TERRAIN_OFFLINE='1',TERRAIN_AERIAL='',TERRAIN_MEDIUM_DEM=''), \
             patch.object(terrain,'urlopen',side_effect=AssertionError('network')), \
             patch.object(stream_ground,'fetch_raster',side_effect=AssertionError('network')):
            self.assertIsNone(terrain.sound_aerial())
            self.assertIsNone(terrain.flight_relief((0,0),None))
            with self.assertRaises(FileNotFoundError):terrain.flight_patch((0,0))
            with self.assertRaises(FileNotFoundError):stream_ground.cached_samples((0,0),1280)

    def test_one_survey_download_serves_multiple_windows_and_offline_revisit(self):
        from pnw import stream_ground as ground
        from array import array
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            manifest=root/'sound-inventory-v2.json'
            manifest.write_text(json.dumps([dict(layer='fine',name='survey',url='fixture',
                                                 bounds=[-123,46,-121,48])]))
            def save_tile(root,entry,dest):dest.write_bytes(b'fixture')
            values=array('f',[14.0])*(129**2)
            with patch.dict(os.environ,POCKET_TERRAIN_ON_DEMAND='1'), \
                 patch('data_paths.rainier_cache',return_value=root), \
                 patch.object(pack,'write_tile',side_effect=save_tile) as write, \
                 patch.object(ground,'window_raster',return_value=b''), \
                 patch.object(ground,'raster_samples',return_value=values):
                self.assertEqual(ground.pinned_samples(manifest,(0,0))[0],14.)
                self.assertEqual(ground.pinned_samples(manifest,(1/64,0))[0],14.)
                with patch.dict(os.environ,POCKET_TERRAIN_ON_DEMAND=''):
                    self.assertEqual(ground.pinned_samples(manifest,(2/64,0))[0],14.)
                write.assert_called_once()
