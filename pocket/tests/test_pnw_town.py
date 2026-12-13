from io import BytesIO
import json
import math
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import zlib

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tools'),str(root/'graphics')]
import bake_region
import build_town
from pnw import building_styles,homes,town
from pnw.regional_scenery import roof_faces
from pnw.terrain import location
from pnw.vehicle_impact import StreetObstacles,flight_contact


class TownTests(unittest.TestCase):
    def test_feature_keys_survive_bake_and_keep_namespaces(self):
        store={'type':'Point','coordinates':[-122.3001,47.501]}
        ring=[[-122.30,47.5],[-122.3002,47.5],[-122.3002,47.5002],[-122.30,47.5002],[-122.30,47.5]]
        def record(geom,kind,tags):
            props={'@type':kind,'@id':12,**tags}
            return b'\x1e'+json.dumps(dict(type='Feature',geometry=geom,properties=props)).encode()+b'\n'
        rows=record(store,'node',dict(name='Counter',shop='bakery'))
        rows+=record(dict(type='Polygon',coordinates=[ring]),'way',dict(building='retail'))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'test.db'
            bake_region.build([BytesIO(rows)],path)
            db=sqlite3.connect(path)
            try:models={k:json.loads(zlib.decompress(data)) for k,data in db.execute('select model,data from features')}
            finally:db.close()
        self.assertEqual(models['place'][-1],'node/12')
        self.assertEqual(models['building'][-1]['osm'],'way/12')
        seed=building_styles.feature_seed
        self.assertEqual(seed({'osm':'way/12'},23),seed({'osm':'way/12'},68))
        self.assertNotEqual(seed({'osm':'way/12'},23),seed({'osm':'relation/12'},23))
        self.assertEqual(seed({},23),23)
        self.assertEqual(town.accent(0,0,'way/31494476')['landmark'],'capitol')

    def test_unnamed_town_still_has_local_evidence(self):
        data=build_town.build([({'shop':'car','name':'Cars'},34.,-86.)],
                              [({'building':'house','roof:shape':'hipped'},34.,-86.)],None)
        self.assertFalse(data['districts'])
        self.assertEqual(data['cells'][0][2],{'buildings':1,'houses':1,'hipped':1})
        self.assertEqual(data['sites'][0][0],'dealer')

    def test_each_district_generates_finite_housing(self):
        pack=town.geography()[0]
        styles=set()
        for seed,(name,lat,lon,metrics) in enumerate(pack['districts']):
            x,z=location('sound',lat,lon)
            styles.add(town.local(x,z)[0])
            points=[(x,z),(x+16,z),(x+16,z+8),(x,z+8)]
            faces=[]
            homes.house(points,roof_faces(points),lambda u,v:5.,lambda vs,*_:faces.extend(vs),
                        7.,seed,{},True)
            self.assertTrue(faces and all(math.isfinite(c) for v in faces for c in v),name)
        self.assertGreaterEqual(len(styles),5)
        self.assertEqual(len(pack['relief']['olympia-capitol']),129**2)

    def test_aircraft_sweep_body_wing_clearance_and_descent(self):
        layer=StreetObstacles((),0)
        layer.add_wall(-3.,0.,3.,0.,0.,12.)
        def hit(a,b):return flight_contact(a,b,0.,0.,lambda x,z:0.,[layer],6.)
        self.assertIsNotNone(hit((0,-45,6),(0,45,6)))
        self.assertIsNotNone(hit((8,-45,6),(8,45,6)))
        self.assertIsNone(hit((0,-45,20),(0,45,20)))
        layer.roofs[0,0]=[(0.,0.,20.,0.,0.,20.,400.,10.,0.,0.)]
        self.assertIsNotNone(hit((5,5,20),(5,5,4)))

    def test_plane_crash_stops_motion_and_resets_to_launch(self):
        from types import SimpleNamespace
        from pnw.outings import SoundVehicle
        def flat(x,z):return 0.
        plane=SoundVehicle('plane',SimpleNamespace(height=flat))
        layer=StreetObstacles((),0)
        layer.add_wall(-3.,0.,3.,0.,0.,12.)
        plane.x,plane.z,plane.altitude,plane.heading=0.,-10.,6.,0.
        def cross(*args):
            plane.z=10.
            return plane.x,plane.z,plane.heading,0.
        plane.move=cross
        plane.advance(.25,flat,None,[layer])
        self.assertEqual(plane.speed,0.)
        self.assertLess(plane.z,0.)
        self.assertFalse(plane.motor)
        plane.advance(3.,flat,None,[layer])
        self.assertEqual((plane.x,plane.z,plane.altitude),plane.launch[:3])
        self.assertTrue(plane.motor)
