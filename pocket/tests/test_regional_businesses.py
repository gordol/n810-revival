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
    def test_supermarket_side_door_and_inferred_pair(self):
        footprint=[(0,0),(60,0),(60,25),(0,25)]
        shops=Frontages()
        shops.add(30,1,'Market','shop=supermarket')
        def doors():
            rooms=[]
            shops.draw(footprint,lambda *_:0.,lambda *_:None,True,rooms,use='retail')
            return rooms
        left,right=doors()
        self.assertLess(left.x,right.x)
        self.assertTrue(left.sales_floor and right.sales_floor)
        self.assertEqual(left.depth,11.)
        self.assertEqual(len(shops.lamps),6)
        shops.entrances.extend([(0.,10.),(0.,10.2),(61.,12.)])
        side,=doors()
        self.assertEqual(side.x,0.)
        self.assertIn(side.z,(10.,10.2))

    def test_lot_preserves_islands_and_service_roads(self):
        from pnw import carriageways,retail
        rings=[[(0,0),(100,0),(100,100),(0,100),(0,0)],
               [(20,20),(20,60),(60,60),(60,20),(20,20)]]
        area=sum(abs(sum(x*v-z*u for (x,z),(u,v) in zip(p,p[1:]+p[:1])))/2
                 for p in carriageways.lot_strips(rings))
        self.assertAlmostEqual(area,84.)
        service=carriageways.rectangle(-40,6,80,0,2.4)
        street=carriageways.rectangle(-40,32,80,0,4.)
        faces=[]
        parked={}
        with patch.object(carriageways,'footprints',return_value=[street,service]):
            retail.apron((0,0),(0,1),24,48,lambda *_:0.,lambda vs,*_:faces.extend(vs),
                         None,lambda *_:False,set(),parked)
        self.assertEqual(max(z for x,y,z in faces),28.)
        self.assertTrue(parked)
        self.assertTrue(all(8.4<z<28 for x,z,*_ in parked.values()))
        self.assertFalse(any(3.6<z<8.4 for x,y,z in faces))

    def test_rotated_canopy_ignores_extra_collinear_nodes_and_lights_both_rows(self):
        from pnw.roadside_places import canopy,layout
        pts=[(.8*x-.6*z,.6*x+.8*z) for x,z in ((0,0),(16,0),(22,0),(22,12),(9,12),(0,12))]
        dx,dz,posts,islands,pad=layout(pts)
        self.assertEqual((len(posts),len(islands)),(4,8))
        self.assertTrue(all(min(math.dist(c,p) for p in posts)<1. for c in (pts[0],pts[2],pts[3],pts[5])))
        self.assertAlmostEqual(min(math.dist(p,q) for p in islands for q in islands if p!=q),5.5)
        self.assertEqual(len(layout(pts[::-1])[3]),8)
        lights=[]
        faces=[]
        station=(0,0,'Shell','amenity=fuel','Shell')
        pumps,_=canopy(pts,[pts[:3]],lambda *_:2.,lambda vs,c,m:faces.extend(vs) if m==.247 else None,4.8,station,lights)
        self.assertEqual(len(pumps),len(lights))
        self.assertTrue(all(h<0 for *_,h in lights))
        # Each face starts on the viewer’s left, with the two sides mirrored in world space.
        from pnw.roadside_places import display
        bars=[]
        display(0,0,1,0,lambda *_:0.,lambda vs,*_:bars.append(vs))(0,0,.3,1.)
        self.assertLess(bars[0][0][0],0.)
        self.assertEqual(bars[0][0][0],-bars[len(bars)//2][0][0])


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
