"""A fictional apartment, shop and resident through a full working day."""
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import neighbors,domestic,field_missions
from pnw.home_interior import STOREY
from pnw.regional_scenery import Neighborhood
from pnw.scene import RainierView
from pnw.shop_counter import CounterMenu
from pnw.shop_rooms import Room
from pnw.street_memory import StreetMemory


def flat(x,z):return 50.


class NeighborTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'block.sqlite'
        with sqlite3.connect(path) as db:
            db.execute('create table features(tx,tz,model,data)')
            for cx,use in ((100,'apartments'),(160,'office'),(220,'retail')):
                row=[13.,[[-75,-50],[75,-50],[75,50],[-75,50]],cx*10,1000,True,dict(use=use,roof='flat')]
                db.execute("insert into features values(0,0,'building',?)",
                           (zlib.compress(json.dumps(row).encode()),))
        self.hood=hood=Neighborhood(source=path)
        self.addCleanup(hood.close)
        hood.update(100,80,flat,on_foot=True)
        self.e,=hood.entries
        hood.update(*self.e.point(0,-2),flat,on_foot=True)
        self.v=v=RainierView(SimpleNamespace())
        v.neighborhood=hood
        v.regional=True
        v.outing='market'
        v.wallet=80
        v.street.memory.path=Path(tmp.name)/'people.json'
        self.h=v.career.household
        self.place(0,.84)

    def place(self,u,d):
        self.v.camera=(*self.e.point(u,d),0.,0.)

    def press(self,menu,prefix):
        i=next(i for i,s in enumerate(menu.lines(80)) if i and s.startswith(prefix))
        return menu.activate_row(i)

    def test_apartment_and_street_reentry(self):
        e,v=self.e,self.v
        self.assertGreaterEqual(e.floors,3)
        self.assertFalse(e.basement)
        v.change_car()
        first=v.notebook.who
        self.assertFalse(self.press(v.notebook,'Lift · 3'))
        self.assertAlmostEqual(v.walk_height(*v.camera[:2]),e.main+2*STOREY+.025)
        self.assertGreater(e.local(*v.walk_through_doors(v.camera[:2],e.point(0,-1)))[1],0)
        v.change_car()
        self.assertNotEqual(v.notebook.who,first)
        self.press(v.notebook,'Lift · 1')
        self.assertLess(e.local(*v.walk_through_doors(v.camera[:2],e.point(0,-1)))[1],0)
        self.assertTrue(all(e.main+STOREY<y<e.main+2*STOREY for _,y,_ in e.lights(1)))

    def test_commercial_rooms_without_poi(self):
        self.assertEqual({r.kind for r in self.hood.doors},{'office','retail'})
        for door in self.hood.doors:
            self.hood.update(*door.point(0,-1),flat,on_foot=True)
            self.assertEqual(self.hood.room,door)
            self.assertTrue(door.contains(*door.point(0,2)))

    def test_lunch_run_and_evening_recognition(self):
        v,h=self.v,self.h
        self.place(0,self.e.end+.5)
        v.change_car()
        who=v.notebook.who
        self.assertFalse(self.press(v.notebook,'Lunch run'))
        mission=v.career.mission
        job=mission.dinner
        self.assertIsNone(neighbors.actor(v,flat))
        shift=neighbors.actor(v,flat,job.work)
        self.assertEqual(v.street.who(shift[-1]),who)
        self.assertIn('Find groceries',mission.title)
        market=Room('Market','market',111.,90.,0.,-1.,4.,(),0)
        v.neighborhood.doors.append(market)
        mission.update(v,.2)
        self.assertEqual(mission.target,('Market',111.,90.))
        cart=domestic.LifeMenu(v,market)
        for p in job.items:
            cart.page=next(a for a in domestic.GROCERY if p in dict(domestic.AISLES[a]))
            self.press(cart,'* '+p+' ')
        cost=h.total()
        cart.page='Cart'
        self.press(cart,'Pay $')
        v.weather=6
        self.place(self.e.passage,1.66)
        v.change_car()
        self.press(v.notebook,'Kitchen ·')
        self.press(v.notebook,job.dish)
        self.assertEqual(h.servings,2)
        self.assertFalse(any(h.count(p) for p in job.items))
        mission.update(v,.3)
        self.assertEqual(mission.target[0],job.work.name)
        self.assertIn('right counter',neighbors.share(v,who,counter=market))
        v.neighborhood.home=None
        v.neighborhood.room=job.work
        v.camera=(*job.work.point(0.,2.),0.,0.)
        v.time_mode=2
        mission.update(v,.3)
        self.assertIn('Return',mission.title)
        self.assertIn('right counter',neighbors.share(v,who,counter=job.work))
        v.time_mode=0
        self.press(CounterMenu(v,job.work),'Give lunch to')
        self.assertEqual(h.servings,1)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,80-cost+job.pay)
        neighbors.share(v,who,counter=job.work)
        self.assertEqual(h.servings,1)
        v.time_mode=2
        v.street.memory=StreetMemory(v.street.memory.path)
        self.assertIsNone(neighbors.staff(v,job.work))
        v.neighborhood.room=None
        v.neighborhood.home=self.e
        self.place(0,self.e.end+.5)
        pose=neighbors.actor(v,flat)
        self.assertEqual(shift[-1],pose[-1])
        self.assertEqual(v.street.who(pose[-1]),who)
        self.assertIn(job.dish.lower(),v.street.memory.greet(who).text)
        h.stock[domestic.INDEX['Flowers']]=1
        v.change_car()
        self.press(v.notebook,'Give flowers')
        self.assertEqual(neighbors.relation(StreetMemory(v.street.memory.path).locals[who][2]),'Friend')

    def test_delivery_preserves_customer_during_long_trip(self):
        v=self.v
        self.assertEqual(neighbors.start(v),'')
        request=neighbors.meal_job(v)
        v.neighborhood.doors=[]
        for index in range(275):
            neighbors.settle(v,replace(self.e,x=200.+index*12))
        self.assertEqual(len(v.street.memory.locals),256)
        self.assertTrue(neighbors.at_work(v,request.who))
        self.assertEqual(neighbors.staff(v,request.work),request.who)

    def test_supper_checks_floor_recipe_and_presence(self):
        v,h=self.v,self.h
        v.time_mode=2
        v.weather=6
        offers=field_missions.offers(v)
        self.assertIn('Neighbor meal',offers.values())
        self.assertEqual(field_missions.start(v,'Neighbor meal'),'')
        mission=v.career.mission
        job=mission.dinner
        self.assertIn(job.index,(1,5,8,9))
        self.assertIn('Finish',neighbors.start(v))
        self.place(0,self.e.end+.5)
        h.meal,h.servings=4,2
        self.assertIn('requested',neighbors.share(v,job.who))
        h.meal=job.index
        v.apartment=(self.e.x,self.e.z),1
        self.assertIn('living room',neighbors.share(v,job.who))
        self.assertEqual(h.servings,2)
        v.apartment=(self.e.x,self.e.z),0
        v.change_car()
        self.press(v.notebook,'Share with')
        self.assertEqual(v.wallet,80+job.pay)
        self.assertEqual(h.servings,1)
        self.assertIsNone(v.career.mission)
