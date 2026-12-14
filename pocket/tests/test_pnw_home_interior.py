import json
import math
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.home_interior import FOYER, STOREY
from pnw.regional_scenery import Neighborhood
from pnw.scene import RainierView
from pnw.vehicle_impact import StreetObstacles


def ground(x,z):
    return 100.+.02*(x-100)


class MappedBasementTests(unittest.TestCase):
    def block(self,split=True,ring=None,basement='yes'):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'houses.sqlite'
        with sqlite3.connect(path) as db:
            db.execute('create table features(tx,tz,model,data)')
            # The longest wall isn't the first edge in the ring.
            outline=ring or [[-60,40],[-60,-40],[60,-40],[60,40]]
            tags=dict(home='house',year='1965',basement=basement,split_entry=split)
            row=[6.3,outline,1000,1000,True,tags]
            db.execute("insert into features values(0,0,'building',?)",
                       (zlib.compress(json.dumps(row).encode()),))
        hood=Neighborhood(source=path)
        self.addCleanup(hood.close)
        hood.update(100,82,ground,on_foot=True)
        self.assertIsNone(hood.home)
        return hood

    def test_round_trip_from_sidewalk_through_both_floors(self):
        for split in (True,False):
            with self.subTest(split=split):
                hood=self.block(split)
                entry,=hood.entries
                self.assertEqual(entry.landing,STOREY/2 if split else 0)
                p=entry.point(0,-4.)
                mesh=hood.update(*p,ground,on_foot=True)
                self.assertEqual(hood.home,entry)
                self.assertIsNone(hood.room)
                view=RainierView(SimpleNamespace())
                view.regional=True
                view.outing='market'
                view.neighborhood=hood
                view.surface_walk_height=ground
                view.nearby_walls=StreetObstacles(mesh,len(mesh)//7,streamed=True)
                def walk(u,d):
                    nonlocal p
                    target=entry.point(u,d)
                    for _ in range(80):
                        if math.dist(p,target)<.001:break
                        goal=tuple(a+max(-.15,min(.15,b-a)) for a,b in zip(p,target))
                        q=view.walk_through_doors(p,goal)
                        self.assertLess(abs(view.walk_height(*q)-view.walk_height(*p)),.21)
                        p=q
                    self.assertLess(math.dist(p,target),.001,(entry.local(*p),u,d))
                walk(0,.85)
                rear=entry.end+1.1
                for side in (-.8,.8):
                    walk(side,.85)
                    walk(side,rear)
                    walk(-side,rear)
                    self.assertIs(hood.downstairs,side<0)
                    self.assertAlmostEqual(view.walk_height(*p),entry.main+.025-(STOREY if side<0 else 0))
                    self.assertEqual(hood.walk_target(*p)[1],entry)
                    blocked=view.walk_through_doors(p,entry.point(-side,FOYER))
                    self.assertGreater(entry.local(*blocked)[1],entry.end)
                    walk(side,rear)
                    walk(side,.85)
                    self.assertFalse(hood.downstairs)
                walk(0,.85)
                walk(0,-4.)
                hood.update(100,82,ground,on_foot=True)
                self.assertIsNone(hood.home)

    def test_stair_divider_and_terrain_cut_follow_reversed_wall(self):
        hood=self.block(ring=[[40,-60],[-40,-60],[-40,60],[40,60]])
        e,=hood.entries
        self.assertEqual(e.nx,-1)
        _,frame,section,widths=e.opening()
        self.assertEqual(frame[:2],e.point(0,.1))
        self.assertEqual(frame[2:],(1,0))
        self.assertAlmostEqual(section[0]+.2,e.depth)
        self.assertLess(section[2],e.main-STOREY)
        self.assertEqual(widths,(e.width,)*4)
        for side in (-.8,.8):
            p=e.point(side,FOYER+.7)
            x,z,down=e.move(p,e.point(-side,FOYER+.7),side<0)
            self.assertGreater(side*e.local(x,z)[0],0)
            self.assertEqual(down,side<0)
            self.assertAlmostEqual(e.height(*p,down),e.height(x,z,down))

    def test_no_cut_when_excluded_or_wall_crosses_room(self):
        self.assertFalse(self.block(basement='no').entries[0].basement)
        self.assertFalse(self.block(ring=[[-60,-20],[60,-20],[60,20],[-60,20]]).entries)
        self.assertFalse(self.block(ring=[[-60,-40],[60,-40],[60,40],[10,40],
                                          [10,5],[-10,5],[-10,40],[-60,40]]).entries)

    def test_background_snapshot_uses_refined_ground_at_same_door(self):
        hood=self.block()
        entry,=hood.entries
        x,z=entry.point(0,-3)
        cell,target=hood.walk_target(x,z)
        _,_,state=hood.prepare_drive(x,z,lambda u,v:ground(u,v)+.4,None,None,
                                     walk=(hood.scenery_path,cell,target))
        self.assertAlmostEqual(state['home'].main,entry.main+.4)
        self.assertEqual(state['entries'],[state['home']])
        self.assertIsNone(hood.home)

    def test_both_wings_return_to_same_storey_through_open_door(self):
        for length in (120,90):
            half=length//2
            hood=self.block(ring=[[-half,-40],[half,-40],[half,40],[-half,40]])
            e,=hood.entries
            self.assertTrue(e.wings)
            for downstairs,names in ((True,('Laundry','Bathroom')),(False,('Bedroom','Kitchen'))):
                for sign,name in zip((-1,1),names):
                    u=e.passage*sign
                    p=e.point(u,e.end+.65)
                    x,z,level=e.move(p,e.point(u,1.6),downstairs)
                    self.assertEqual(e.room(x,z,level),name)
                    self.assertEqual(level,downstairs)
                    self.assertAlmostEqual(e.height(x,z,level),e.main-STOREY*downstairs)
                    x,z,level=e.move((x,z),e.point(0,1.6),level)
                    self.assertEqual(e.room(x,z,level),name)
                    x,z,level=e.move((x,z),e.point(u,1.6),level)
                    x,z,level=e.move((x,z),p,level)
                    self.assertGreater(e.local(x,z)[1],e.end)
                    self.assertEqual(level,downstairs)

    def test_walkout_access_from_yard_and_den_only_when_grade_permits(self):
        hood=self.block()
        self.assertFalse(hood.entries[0].rear)
        def slope(x,z):return 100.-.1075*(z-96)
        hood.loaded_key=None
        hood.update(100,108,slope,on_foot=True)
        e,=hood.entries
        self.assertTrue(e.rear)
        yard=e.point(0,e.depth+1.4)
        self.assertEqual(hood.walk_target(*yard)[1],e)
        mesh=hood.update(*yard,slope,on_foot=True)
        v=RainierView(SimpleNamespace())
        v.regional=True
        v.outing='market'
        v.neighborhood=hood
        v.surface_walk_height=slope
        v.nearby_walls=StreetObstacles(mesh,len(mesh)//7,streamed=True)
        p=yard
        den=e.point(0,e.depth-1)
        for goal in (den,yard):
            for _ in range(28):
                q=v.walk_through_doors(p,(100,p[1]+max(-.12,min(.12,goal[1]-p[1]))))
                self.assertLess(abs(v.walk_height(*p)-v.walk_height(*q)),.16)
                p=q
            self.assertLess(math.dist(p,goal),.005)
            self.assertTrue(hood.downstairs)
        hood.downstairs=False
        self.assertTrue(e.contains(*v.walk_through_doors(den,yard)))

    def test_single_storey_hall_and_bath_keep_one_floor(self):
        hood=self.block(basement='no')
        e,=hood.entries
        hood.update(e.x,e.z-2,ground,on_foot=True)
        self.assertEqual(hood.home,e)
        p=e.point(0,.72)
        for u,d,name in ((.77,.72,'Hall'),(.77,5.,'Living room'),(-.6,5.,'Living room'),
                         (-.6,2.77,'Bathroom'),(-.6,5.,'Living room'),
                         (e.passage,5.,'Living room'),(e.passage,2.,'Kitchen')):
            x,z,down=e.move(p,e.point(u,d),False)
            self.assertFalse(down)
            self.assertEqual(e.room(x,z,down),name)
            self.assertEqual(e.height(x,z,down),e.main)
            p=x,z
