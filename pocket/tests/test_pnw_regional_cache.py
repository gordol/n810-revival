"""Exercise the cache limit without allocating a city-sized buffer in CI."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import river_scene_cache as cache


class RegionalCacheTests(unittest.TestCase):
    def test_preparation_and_reload_accept_large_whole_triangles(self):
        with patch.object(zipfile,'ZipFile') as archive:
            reader=archive.return_value.__enter__.return_value
            reader.comment=Mock()
            reader.comment.__eq__=Mock(return_value=True)
            build=Mock(side_effect=AssertionError('rebuilt valid scene'))
            for count in (4370067,4374798):
                reader.getinfo.return_value.file_size=count*28
                self.assertIsNone(cache.regional_mesh('hoh',b'',False,build,prepare=True))
                # Empty stream stands in for the already size-checked payload.
                reader.open.return_value.__enter__.return_value.read.return_value=b''
                self.assertIsInstance(cache.regional_mesh('hoh',b'',False,build),cache.RegionalMesh)
            reader.getinfo.return_value.file_size=((1<<24)+2)*28
            with self.assertRaisesRegex(AssertionError,'rebuilt'):
                cache.regional_mesh('hoh',b'',False,build)
