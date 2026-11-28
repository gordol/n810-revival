"""Business footprints, labels and shared frontages in the offline region."""
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tools'),str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from bake_region import build,interior_point
from pnw.storefronts import Frontages


class BusinessTests(unittest.TestCase):
    def test_area_keeps_both_building_and_named_destination(self):
        ring=[[-122,47],[-121.999,47],[-121.999,47.001],[-122,47.001],[-122,47]]
        feature={'geometry':{'type':'Polygon','coordinates':[ring]},
                 'properties':{'building':'yes','shop':'bakery','name':'The Oven'}}
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/'region.sqlite'
            counts=build([BytesIO(json.dumps(feature).encode())],db)
            self.assertEqual(counts,{'building':1,'place':1})
            with sqlite3.connect(db) as conn:
                row=conn.execute("SELECT data FROM features WHERE model='place'").fetchone()
            self.assertEqual(json.loads(zlib.decompress(row[0]))[2:],['The Oven','shop=bakery'])

    def test_area_anchor_excludes_courtyard(self):
        outer=[(0,0),(10,0),(10,10),(0,10),(0,0)]
        hole=[(2,2),(8,2),(8,8),(2,8),(2,2)]
        x,y=interior_point([[outer,hole]])
        self.assertEqual(y,5)
        self.assertFalse(2<=x<=8)

    def test_only_tenants_inside_footprint_receive_frontages(self):
        shops=Frontages()
        shops.add(2,1,'Tea Room','amenity=cafe')
        shops.add(9,1,'Dispensary','amenity=pharmacy')
        shops.add(5,-3,'Across Street','shop=bakery')
        with patch('pnw.storefronts.shopfront') as draw:
            shops.draw([(0,0),(12,0),(12,8),(0,8)],lambda x,z:0,None,True)
        self.assertEqual([(c.args[0],c.args[1]) for c in draw.call_args_list],
                         [('cafe','Tea Room'),('health','Dispensary')])
