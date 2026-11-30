"""All scenery consumers can reuse the same durable Washington extract."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import washington_source as state


class WashingtonCacheTests(unittest.TestCase):
    def test_scenery_adopts_earlier_maps_download_and_survives_its_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp)/'data'
            data.mkdir()
            source=data/'custom.osm.pbf'
            content=b'previous map download'
            source.write_bytes(content)
            (data/'map-area.json').write_text(json.dumps({'source':str(source)}))
            receipt=source.with_suffix('.pbf.source.json')
            receipt.write_text(json.dumps({'url':state.SOURCE,'sha256':hashlib.sha256(content).hexdigest()}))
            with patch.object(state,'MAP_DATA',data),patch.dict(os.environ,{'XDG_CACHE_HOME':tmp,'WASHINGTON_PBF':''}),patch.object(state.subprocess,'run',side_effect=AssertionError('unexpected download')):
                self.assertIsNone(state.saved_map_source('other source'))
                shared=state.cached_state(state.SOURCE)
                source.unlink()
                self.assertEqual(shared,state.cached_state(state.SOURCE))
                self.assertEqual(shared.read_bytes(),content)
