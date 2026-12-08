"""Scenery rules shared by urban and residential map tiles."""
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
sys.path[:0]=[str(root/'tools'),str(root/'graphics'),str(root/'shell/apps/landscape-lab')]
from bake_parking import Parking,curb_slots,lot_slots
from bake_region import build
from pnw.foot_traffic import destination_paths
from pnw.regional_scenery import building_shell,surface_parking
from pnw.carriageways import rectangle


def square(x,z,w,h):
    return [(x,z),(x+w,z),(x+w,z+h),(x,z+h),(x,z)]


def pack(row):
    return zlib.compress(json.dumps(row).encode())


class StreetActivityTests(unittest.TestCase):
    def test_only_permitted_side_with_traffic_orientation(self):
        tags={'highway':'residential','parking:both':'lane','parking:left:restriction':'no_stopping'}
        spaces=list(curb_slots([(0,0),(0,1500)],tags))
        self.assertGreater(len(spaces),1)
        self.assertTrue(all(x>0 and h==0 for x,z,h in spaces))
        tags['parking:left:restriction']='free'
        both=list(curb_slots([(0,0),(0,1500)],tags))
        self.assertEqual(len(both),2*len(spaces))
        self.assertTrue(all(h==math.pi for x,z,h in both if x<0))
        self.assertFalse(list(curb_slots([(0,0),(0,1500)],{'highway':'residential'})))

    def test_lot_holes_driveways_and_parent_access(self):
        outer=square(0,0,800,600)
        hole=square(250,120,280,280)
        spaces=list(lot_slots([outer,hole],12))
        self.assertEqual(len(spaces),8)
        self.assertFalse(any(250<=x<=530 and 120<=z<=400 for x,z,h in spaces))
        survey=Parking()
        use=lambda x,z:(x,z)
        survey.observe({'amenity':'parking','access':'private'},'Polygon',[outer],use)
        survey.observe({'amenity':'parking_space'},'Polygon',[square(40,40,30,58)],use)
        survey.observe({'amenity':'parking','kiss_ride':'yes'},'Polygon',[square(900,0,200,200)],use)
        survey.observe({'amenity':'parking'},'Polygon',[square(1200,0,500,500)],use)
        survey.observe({'highway':'service'},'LineString',[(1200,180),(1700,180)],use)
        result=[]
        survey.finish(lambda x,z,kind,data:result.append(data))
        self.assertTrue(result)
        self.assertTrue(all(x>1200 and abs(z-180)>=45 for x,z,*_ in result))

    def test_bumpers_cannot_project_into_a_travel_lane(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'map.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                for x in (55,120):
                    db.execute("INSERT INTO features VALUES(0,0,'parking_slot',?)",(pack([x,0,math.pi/2,'lot']),))
            road=rectangle(0,-12,0,24,4.)
            with patch('pnw.carriageways.footprints',return_value=[road]):
                slots=surface_parking(path,1,0,0)
            self.assertEqual([key for key,_ in slots],[('surface',120,0)])

    def test_destination_adds_people_only_to_nearby_public_walkways(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'map.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                db.execute("INSERT INTO features VALUES(0,0,'place',?)",(pack([120,100,'Cafe','amenity=cafe']),))
            ways=[(1,'sidewalk',((5,10),(30,10))),(2,'rail',((2,10),(28,10))),
                  (3,'crossing',((5,10),(30,10))),(4,'footway',((300,100),(330,100)))]
            with patch('pnw.foot_traffic.tile',return_value=ways):
                trips=destination_paths(path,0,0)
                self.assertFalse(destination_paths(path,5,5))
            self.assertEqual(len(trips),1)
            self.assertEqual(set(trips[0][1]),{(5,10),(30,10)})

    def test_baker_preserves_industrial_use_and_surveyed_colors(self):
        feature={'geometry':{'type':'Polygon','coordinates':[square(-122,47,.0005,.0003)]},
                 'properties':{'building':'yes','building:use':'warehouse','building:colour':'#804010','roof:colour':'white'}}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'map.sqlite'
            build([BytesIO(json.dumps(feature).encode())],path)
            with sqlite3.connect(path) as db:
                row=json.loads(zlib.decompress(db.execute("SELECT data FROM features WHERE model='building'").fetchone()[0]))
        tags=row[5];self.assertEqual(tags['use'],'industrial')
        faces=[]
        building_shell('building',7,0,0,square(0,0,14,7)[:-1],lambda x,z:0,
                       lambda pts,tone,mat:faces.append((tone,mat)),tags)
        self.assertIn(((128/255,64/255,16/255),.283),faces)
        self.assertIn(((1.,1.,1.),0.),faces)
