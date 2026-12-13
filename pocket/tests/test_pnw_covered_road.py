"""Overhead structures and the road surface below them."""
from array import array
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import zlib

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw import regional_scenery as scenery
from pnw.vehicle_impact import StreetObstacles


class CoveredRoad(unittest.TestCase):
    def test_yard_respects_blocked_space(self):
        from pnw.homes import front_yard
        lot=[(0,0),(14,0),(14,8),(0,8)]
        mesh=array('f')
        def yard(blocked):
            front_yard(lot,17,lambda x,z:0,scenery.mesh_writer(mesh),blocked,0)
        yard(lambda *_:True)
        self.assertFalse(mesh)
        yard(lambda x,z,r:x>7)
        self.assertTrue(mesh)
        self.assertLess(max(mesh[::7]),6)
        self.assertLess(max(mesh[2::7]),0)

    def test_legacy_shared_nodes_and_unrelated_corner(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'test.sqlite'
            row=[7.,[[-60,-20],[0,-20],[60,-20],[60,20],[0,20],[-60,20]],0,0,True]
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                db.execute('INSERT INTO features VALUES(0,0,"building",?)',(zlib.compress(json.dumps(row).encode()),))
                db.execute('CREATE TABLE passages(kind,points)')
                db.execute('INSERT INTO passages VALUES("tunnel","[[0,-2],[0,2]]")')
            self.assertTrue(scenery.under_building(path,0,(0,-2),(0,2)))
            self.assertFalse(scenery.under_building(path,0,(7,-2),(7,2)))
            tags=scenery.overhead_tags(row,path,0)
            self.assertEqual(tags['clearance'],5.)
            self.assertFalse(scenery.overhead_tags([7.,[[0,20],[70,20],[0,80]],0,0],path,0))
            mesh=array('f')
            ring=[(x/10,z/10) for x,z in row[1]]
            scenery.building_shell('building',7.,0,0,ring,lambda x,z:0,scenery.mesh_writer(mesh),tags)
            walls=StreetObstacles(mesh,len(mesh)//7)
            self.assertFalse(walls.contact(1.,2.1,1.2,.5))
            self.assertTrue(walls.contact(1.,2.1,5.5,.5))
