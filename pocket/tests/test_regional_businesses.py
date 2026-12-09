"""Business footprints, labels and shared frontages in the offline region."""
from io import BytesIO
import json
import math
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

    def test_mapped_roadside_sites_keep_independent_names_and_brand_paint(self):
        from pnw.roadside_places import venue,lamp
        from pnw.storefronts import fascia
        from pnw.vehicle_impact import StreetObstacles
        from pnw.regional_scenery import mesh_writer
        from array import array
        tags=[{'amenity':'fuel','brand':'Shell','name':'Village Fuel'},
              {'highway':'services','name':'Valley Travel Center'},
              {'highway':'street_lamp','lamp_type':'high_pressure_sodium','height':'8'}]
        features=[{'geometry':{'type':'Point','coordinates':[0,0]},'properties':tag} for tag in tags]
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/'region.sqlite'
            counts=build([BytesIO(b'\n'.join(json.dumps(f).encode() for f in features))],db)
            self.assertEqual(counts,{'place':2,'street_lamp':1})
            with sqlite3.connect(db) as conn:
                rows=[json.loads(zlib.decompress(b))[2:] for b, in conn.execute('select data from features order by rowid')]
        self.assertEqual(rows,[['Village Fuel','amenity=fuel','','Shell'],
                               ['Valley Travel Center','highway=services'],['','high_pressure_sodium','8']])
        mesh=array('f')
        face=mesh_writer(mesh)
        ground=lambda *_:0.
        venue(0,0,'Village Fuel','amenity=fuel','Shell',ground,face)
        canopy=max(mesh[1::7])
        colors=list(zip(mesh[3::7],mesh[4::7],mesh[5::7]))
        self.assertTrue(any(math.dist(c,fascia('fuel','Shell'))<.001 for c in colors))
        walls=StreetObstacles(mesh,len(mesh)//7)
        self.assertIsNone(walls.contact(0,0,.75,.95))
        self.assertTrue(walls.contact(1.86,.55,.75,.3))
        truck=array('f')
        venue(0,0,'Travel Plaza','highway=services','',ground,mesh_writer(truck))
        self.assertGreater(max(truck[1::7]),canopy+1.)
        warm=lamp(5,0,'','high_pressure_sodium','8',ground,face)
        cool=lamp(5,0,'post_top','LED','3',ground,face)
        self.assertGreater(warm[3],0)
        self.assertLess(cool[3],0)
        self.assertGreater(warm[1],cool[1])

    def test_farm_models_stay_in_tagged_plots_and_out_of_holes(self):
        from bake_region import farm_sites
        from pnw.roadside_places import farm_detail
        from pnw.regional_scenery import mesh_writer
        from array import array
        outer=[(0,0),(400,0),(400,400),(0,400),(0,0)]
        hole=[(80,80),(320,80),(320,320),(80,320),(80,80)]
        for kind in ('cattle','sheep','chickens','flowers'):
            sites=list(farm_sites([outer,hole],lambda x,z:(x,z),kind))
            self.assertEqual(len(sites),6)
            self.assertFalse(any(80<x<320 and 80<z<320 for x,z in sites))
            mesh=array('f')
            x,z=sites[0]
            farm_detail(x,z,kind,lambda *_:0.,mesh_writer(mesh))
            self.assertTrue(mesh)
            self.assertLess(max(math.hypot(u-x,v-z) for u,v in zip(mesh[::7],mesh[2::7])),1.8)
