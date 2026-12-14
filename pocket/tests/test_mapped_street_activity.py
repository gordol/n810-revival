"""Scenery rules shared by urban and residential map tiles."""
from io import BytesIO
import json
import math
import os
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

    def test_inventory_reused_offline_and_preserved_on_failed_refresh(self):
        from seattle_curbs import cached_inventory
        rows=pack([['E',5,[[0,0],[0,420]]]])
        with tempfile.TemporaryDirectory() as cache, patch.dict(os.environ,XDG_CACHE_HOME=cache):
            with patch('seattle_curbs.download',return_value=rows) as download:
                target=cached_inventory()
                self.assertTrue(target.is_relative_to(cache))
                self.assertEqual(cached_inventory(),target)
                download.assert_called_once_with()
            with patch('seattle_curbs.download',side_effect=OSError('offline')):
                with self.assertRaises(OSError):
                    cached_inventory(refresh=True)
                self.assertEqual(cached_inventory().read_bytes(),rows)

    def test_city_curb_capacity_respects_obstructions_and_osm_signs(self):
        from curb_inventory import CurbInventory
        inventory=[[side,5,[[x,0],[x,420]]] for x,side in ((48,'E'),(-48,'W'))]
        with tempfile.TemporaryDirectory() as directory:
            asset=Path(directory)/'curbs'
            asset.write_bytes(pack(inventory))
            curbs=CurbInventory(lambda x,z:(round(x*1e7),round(z*1e7)),asset)
        def parked(tags):
            p=Parking(curbs)
            p.observe(dict(highway='residential',**tags),'LineString',[(0,0),(0,420)],lambda x,z:(x,z))
            p.protect_curb(square(30,120,36,45))
            p.observe({'highway':'service'},'LineString',[(-200,210),(0,210)],lambda x,z:(x,z))
            out=[]
            p.finish(lambda x,z,k,data:out.append(data))
            return out
        out=parked({})
        self.assertTrue(any(x>0 and h==0 for x,z,h,_ in out))
        self.assertTrue(any(x<0 and abs(h-math.pi)<.001 for x,z,h,_ in out))
        self.assertFalse(any(x>0 and z==126 or x<0 and z==210 for x,z,h,_ in out))
        self.assertFalse(parked({'parking:both':'no_stopping'}))

    def test_adjacent_stalls_fit_side_by_side_and_duplicate_is_removed(self):
        survey=Parking()
        for x in (0,32,32):
            survey.observe({'amenity':'parking_space'},'Polygon',[square(x,0,30,56)],lambda x,z:(x,z))
        out=[]
        survey.finish(lambda x,z,k,data:out.append((x,z)))
        self.assertEqual(out,[(15,28),(47,28)])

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
                for place in ([120,100,'Cafe','amenity=cafe'], [3100,1000,'Legacy place']):
                    db.execute("INSERT INTO features VALUES(0,0,'place',?)",(pack(place),))
            ways=[(1,'sidewalk',((5,10),(30,10),(32,15))),(2,'rail',((2,10),(28,10))),
                  (3,'crossing',((5,10),(30,10))),(4,'footway',((300,100),(330,100)))]
            with patch('pnw.foot_traffic.tile',return_value=ways):
                trips=destination_paths(path,0,0)
                self.assertFalse(destination_paths(path,5,5))
            self.assertEqual(len(trips),1)
            self.assertEqual(trips[0][1],((12,10),(30,10),(32,15)))
            self.assertEqual(trips[0][3][:4],(12.,10.,12,'food'))

    def test_facility_and_structure_are_independent(self):
        feature={'geometry':{'type':'Polygon','coordinates':[square(-122,47,.0005,.0003)]},
                 'properties':{'building':'industrial','building:use':'warehouse','office':'it',
                               'telecom':'data_center','building:levels':'2'}}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'map.sqlite'
            build([BytesIO(json.dumps(feature).encode())],path)
            with sqlite3.connect(path) as db:
                rows={k:json.loads(zlib.decompress(blob)) for k,blob in db.execute('SELECT model,data FROM features')}
        self.assertEqual(rows['place'][3],'telecom=data_center')
        info=rows['building'][5]
        self.assertEqual(info['facility'],rows['place'][3])
        self.assertEqual(info['structure'],'industrial')
        self.assertEqual(info['workplace'],'warehouse')
        self.assertEqual(info['levels'],'2')
        self.assertNotIn('inferred',info)

    def test_inventory_counts_overlaps_without_exporting_labels(self):
        from io import StringIO
        from osm_inventory import inventory,write,write_keys,write_attributes
        counts,attrs,keys=inventory(['n1 v1 Tbuilding=industrial,telecom=data_center,name=Test x0 y0',
                                     'w1 v1 Tbuilding=industrial,roof:shape=flat Nn1'])
        self.assertEqual(keys['building'],2)
        self.assertEqual(counts['telecom','data_center'],1)
        self.assertEqual(attrs['building','industrial']['roof:shape'],1)
        out=StringIO()
        write_keys(out,keys)
        write_attributes(out,counts,attrs)
        self.assertIn("building,industrial,2,roof:shape,1",out.getvalue())
        write(out,counts,attrs)
        self.assertNotIn('Test',out.getvalue())
        self.assertIn('roof:shape,1,no',out.getvalue())

    def test_baker_preserves_industrial_use_and_surveyed_colors(self):
        feature={'geometry':{'type':'Polygon','coordinates':[square(-122,47,.0005,.0003)]},
                 'properties':{'building':'yes','building:use':'warehouse','building:colour':'#804010','roof:colour':'white'}}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'map.sqlite'
            build([BytesIO(json.dumps(feature).encode())],path)
            with sqlite3.connect(path) as db:
                row=json.loads(zlib.decompress(db.execute("SELECT data FROM features WHERE model='building'").fetchone()[0]))
        tags=row[5];self.assertEqual(tags['use'],'industrial')
        self.assertEqual(tags['workplace'],'warehouse')
        faces=[]
        building_shell('building',7,0,0,square(0,0,14,7)[:-1],lambda x,z:0,
                       lambda pts,tone,mat:faces.append((tone,mat)),tags)
        self.assertIn(((128/255,64/255,16/255),.283),faces)
        self.assertIn(((1.,1.,1.),0.),faces)
