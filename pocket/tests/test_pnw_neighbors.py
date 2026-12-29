"""A fictional apartment, shop and resident through a full working day."""
from dataclasses import replace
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
            wires=[['pole',118,82,9],['wire',80,82,9,118,82,9],
                   ['wire',118,82,9,235,82,9],['wire',90,64,9,135,64,9]]
            db.execute("insert into features values(0,0,'utilities',?)",(zlib.compress(json.dumps(wires).encode()),))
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

    def test_closed_counter_still_accepts_an_existing_delivery(self):
        v=self.v
        room=replace(self.hood.doors[0],hours='Mo-Fr 08:00-16:00')
        v.time_mode=2
        v.food_order=(room.name,room.x,room.z)
        v.delivery_pay=12
        menu=CounterMenu(v,room)
        self.assertEqual(menu.lines(80)[1:],('Leave order','Back'))
        self.assertFalse(menu.activate_row(1))
        self.assertEqual(v.wallet,92)
        self.assertIsNone(v.food_order)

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

    def test_yard_lighting_varies_by_lot_and_keeps_street_slots(self):
        from pnw import postal
        def fitted(e):
            return postal.furnish(e,flat,lambda *a:None,lambda *a:False,())
        entries=[fitted(replace(self.e,x=x)) for x in range(30)]
        self.assertEqual(entries[2].fixtures,fitted(entries[2]).fixtures)
        for kind in (postal.UPLIGHT,postal.MOTION,postal.PATH):
            n=sum(any(f[3]==kind for f in e.fixtures) for e in entries)
            self.assertTrue(0<n<len(entries))
        hood=self.hood
        hood.entries=entries
        hood.lamps=[(x,57,self.e.z,7) for x in (15,16,17)]
        lights=postal.exterior_lights(self.v,15,self.e.z,6,{(15,self.e.z)})
        self.assertEqual(len(lights),6)
        self.assertEqual([row[1] for row in lights if row[4]==7],[16,17])

    def test_motion_light_holds_fades_and_waits_for_new_movement(self):
        from pnw import postal
        e,v=self.e,self.v
        self.hood.entries=[replace(e,fixtures=((e.x,52,e.z,postal.MOTION),))]
        def at(t,depth):
            v.age=t
            return [r[-1] for r in postal.exterior_lights(v,*e.point(0,depth),8,())]
        self.assertEqual(at(0,2),[])
        self.assertEqual(at(1,-9),[])
        self.assertEqual(at(2,-6),[postal.MOTION])
        self.assertEqual(at(7,-9),[postal.MOTION])
        self.assertTrue(.51<at(15,-9)[0]<postal.MOTION)
        self.assertEqual(at(17,-9),[])
        self.assertEqual(at(18,-4),[postal.MOTION])
        self.assertEqual(at(33,-4),[])
        self.assertEqual(at(34,-4),[])
        self.assertEqual(at(35,-3),[postal.MOTION])

    def test_delivery_round_from_mailbox_to_counter_and_correct_floor(self):
        v,e=self.v,self.e
        self.assertTrue(e.label.startswith('Lot '))
        v.camera=(*e.post,0.,0.)
        v.change_car()
        self.assertEqual(v.notebook.lines(80)[0],e.label)
        self.press(v.notebook,'Parcel for')
        m=v.career.mission
        start,end=m.route.stops
        self.assertIn('Finish',field_missions.start(v,m.route))
        v.camera=(*start.point,0.,0.)
        self.assertFalse(m.route.work(m,v))  # Counter unloaded.
        self.assertFalse(list(m.actors(start.site.x,start.site.z,flat)))
        self.assertEqual(len(list(m.actors(start.site.x,start.site.z,flat,start.site))),1)
        v.neighborhood.room=start.site
        self.assertTrue(v.change_car())
        self.assertEqual(m.stage,1)
        v.neighborhood.room=None
        v.camera=(*end.point,0.,0.)
        v.apartment=(e.x,e.z),(end.level+1)%e.floors
        self.assertFalse(m.route.work(m,v))
        v.apartment=(e.x,e.z),end.level
        self.assertTrue(v.change_car())
        self.assertFalse(m.route.work(m,v))
        self.assertEqual(v.wallet,80+m.pay)
        self.assertEqual(v.street.memory.locals[neighbors.address(e,end.level)][2],1)

    def test_collection_and_garden_work_require_the_right_fixture(self):
        from pnw import block_jobs
        v,e=self.v,self.e
        self.assertTrue(e.bins and e.bed)
        for weather in (0,5):
            v.weather=weather
            routes={r.name:r for r in block_jobs.offers(v)}
            route=routes['Recycling collection']
            field_missions.start(v,route)
            m=v.career.mission
            self.assertEqual(len(list(m.actors(e.x,e.z,flat))),1)
            v.camera=(*routes['Trash collection'].stops[0].point,0.,0.)
            self.assertFalse(route.work(m,v))
            v.camera=(*route.stops[0].point,0.,0.)
            self.assertTrue(route.work(m,v))
            garden=routes['Garden care']
            self.assertIn('Prune' if weather else 'Water',garden.stops[0].action)
            field_missions.start(v,garden)
            m=v.career.mission
            v.camera=(*e.bed,0.,0.)
            self.assertTrue(garden.work(m,v))
            self.assertEqual(len(list(v.career.actors(e.x,e.z,flat))),1)

    def test_letters_and_outbound_shipping(self):
        from pnw import block_jobs
        v,e=self.v,self.e
        other=replace(e,x=120,number='123',street='Example Lane',post=(120,90))
        self.hood.entries.append(other)
        for kind in ('Mail route','Ship a return'):
            route=next(r for r in block_jobs.offers(v,e) if r.name==kind)
            field_missions.start(v,route)
            m=v.career.mission
            v.camera=(*other.post,0.,0.)
            self.assertFalse(route.work(m,v))
            v.camera=(*e.post,0.,0.)
            self.assertTrue(route.work(m,v))
            self.assertFalse(route.work(m,v))
            end=route.stops[-1]
            if kind=='Mail route':self.assertEqual(m.target[0],'123 Example Lane')
            else:v.neighborhood.room=end.site
            v.camera=(*end.point,0.,0.)
            self.assertTrue(route.work(m,v))
            self.assertIsNone(v.career.mission)

    def test_unmet_resident_commutes_around_fence_and_clocks_in(self):
        from pnw import routines
        from pnw.vehicle_impact import StreetObstacles
        v,e=self.v,self.e
        x,z=e.point(0,-2)
        office=Room('Office','office',x+40,z+1,0,-1,3,(),0)
        self.hood.doors=[office]
        self.hood.foot_routes=((9,((x,z),(x+40,z)),(0.,40.)),)
        self.hood.home=None
        walls=StreetObstacles([],0)
        walls.add_wall(x+18,z-2,x+18,z+2,49.,54.)
        v.nearby_walls=walls
        v.walk_height=flat
        v.street.memory.locals.clear()
        v.time_mode=3
        for i in range(200):routines.populate(v)
        who=neighbors.address(e,0)
        self.assertEqual(v.street.memory.locals[who][0],neighbors.business(office))
        line,ends,a,b,room=routines.links(v)[who]
        self.assertEqual((line[0],line[-1]),(e.point(0,-.7),office.point(0,-.7)))
        self.assertGreater(b,40.)
        track=[]
        for i in range(400):
            v.age=560+i*.1
            for key,pose in routines.transit(v):
                self.assertEqual(key,who)
                track.append(pose[:2])
                self.assertFalse(walls.contact(*pose[:2],50.45,.32))
        self.assertGreater(len(track),200)
        self.assertLess(max(map(math.dist,track,track[1:])),.16)
        v.age=600
        self.assertEqual(neighbors.actor(v,flat,room)[-1],neighbors.actor_key(who))
        self.assertFalse(neighbors.home_now(v,who))

    def test_shop_orders_validate_product_and_leave_personal_basket_alone(self):
        from pnw.shop_orders import Shopping
        v=self.v
        r=Room('Shop','market',100,110,0,-1,7,(),0,form='grocery',depth=11.,level=50.)
        self.hood.room=r
        self.hood.home=None
        for ticket in range(4):
            route=Shopping(r,ticket)
            self.assertEqual(field_missions.start(v,route),'')
            m=v.career.mission
            for i,stop in enumerate(route.stops):
                if i==0:
                    v.camera=(*stop.point,math.pi/2,-.12)
                    self.assertFalse(route.ready(m,v))
                    self.assertTrue(route.work(m,v))
                    self.assertEqual(m.stage,0)
                v.camera=(*stop.point,(-math.pi/2,math.pi/2,0.,0.)[i],-.12)
                self.assertTrue(route.ready(m,v),(i,ticket,m.title))
                self.assertTrue(route.work(m,v))
            self.assertFalse(self.h.basket)
            self.assertIsNone(v.career.mission)

    def test_mall_stalls_leave_passage_and_have_matching_pickup_stops(self):
        from pnw import mall,storefronts
        self.assertEqual(storefronts.style('shop=mall'),'retail')
        r=Room('Shops','retail',80.,80.,0,-1,5.,(),0,form='mall',depth=9.,level=50.)
        faces=[]
        r.render(flat,lambda *args:faces.append(args))
        self.assertGreater(len(faces),100)
        for i in range(1,60):
            p=r.point(0.,i/10)
            self.assertLess(math.dist(p,r.aisle_clearance(*p)),.001)
        self.hood.room=r
        self.finish_shift(mall.pickup(r))

    def test_front_yard_jobs_survive_reload_and_feed_a_recipe(self):
        from pnw import trades,postal,yard_state
        from unittest.mock import patch
        v=self.v
        self.hood.home=self.hood.room=None
        def fitted(x):
            return postal.furnish(replace(self.e,x=x,floors=1),flat,lambda *a:None,lambda *a:False,())
        e=next(entry for entry in map(fitted,range(30)) if len(entry.stakes)==2)
        self.hood.entries=[e]
        def tasks():
            return {r.name:r for r in trades.yard_jobs(v,[e])}
        def finish(route):
            before=v.wallet
            self.assertEqual(field_missions.start(v,route),'')
            m=v.career.mission
            for i,s in enumerate(route.stops):
                a,b=s.point
                v.camera=a,b-1,math.pi,0.
                self.assertFalse(route.ready(m,v))
                v.camera=a,b-1,0.,0.
                self.assertTrue(route.work(m,v))
                v.age+=2.5
                m.update(v,.1)
                self.assertEqual(m.stage,i+1)
            self.assertEqual(v.wallet,before+route.pay)
            self.assertIsNone(v.career.mission)
        path=v.street.memory.path.parent/'career.json'
        v.career.load(v,path)
        self.assertEqual(set(tasks()),{'Garden carpenter','Solar installer'})
        carpenter=tasks()['Garden carpenter']
        finish(carpenter)
        self.assertFalse(carpenter.available(v))
        finish(tasks()['Solar installer'])
        with patch('time.time',return_value=1000):finish(tasks()['Nursery gardener'])
        v.career.frontages.clear()
        v.career.load(v,path)
        self.assertFalse(v.career.warning)
        self.assertTrue(yard_state.get(v,replace(e,main=e.main+1)).trellis)
        self.assertFalse(yard_state.get(v,replace(e,x=e.x+1)).trellis)
        from pnw.local_news import briefs
        with patch('time.time',return_value=1090):
            self.assertIn('Tomatoes ready in 1:30',dict(briefs(v,[])).values())
            self.assertFalse(tasks())
            props=list(yard_state.actors(v,e.x,e.z,flat,True))
            self.assertEqual([p[5] for p in props],[20,21,21])
            self.assertEqual(props[0][6],50)
            dark={(a,b) for a,y,b in e.stakes}
            lamps=postal.exterior_lights(v,e.x,e.z,8,dark)
            self.assertEqual({(a,b) for _,a,y,b,kind in lamps if kind==postal.PATH},dark)
        with patch('time.time',return_value=1180):
            self.assertTrue(any('Ripe tomatoes' in title for title,_ in briefs(v,list(tasks().values()))))
            finish(tasks()['Produce picker'])
            self.assertEqual(v.career.household.count('Tomato'),1)
            self.assertEqual(set(tasks()),{'Nursery gardener'})
            self.assertFalse(yard_state.get(v,e).planted)

    def test_yard_service_outage_and_profile_validation(self):
        from pnw import yard_state
        from unittest.mock import patch
        v=self.v
        e=replace(self.e,floors=1)
        self.hood.entries=[e]
        yard_state.install(v,e,condenser=1,cable=2)
        def props():return list(yard_state.actors(v,e.x,e.z,flat,False))
        self.assertEqual([p[6] for p in props()],[2,2])
        with patch('pnw.block_power.offline',return_value=True):
            self.assertEqual([p[6] for p in props()],[2,0])
        with patch('pnw.block_power.dark',return_value=True):
            self.assertEqual([p[6] for p in props()],[0,0])
        self.assertFalse(list(yard_state.actors(v,e.x+100,e.z,flat,True)))
        for row in ([True,0,False,1,1],[False,44,False,0,0],[True,0,False,-1,0],[]):
            with self.assertRaises(ValueError):yard_state.decode({neighbors.address(e,0):row})

    def test_power_cut_interrupts_condenser_sign_off(self):
        from pnw import trades
        from unittest.mock import patch
        v=self.v
        self.hood.home=self.hood.room=None
        e=replace(self.e,floors=1)
        job=next(trades.calls(v,[e]))
        self.assertEqual(job.name,'HVAC service')
        field_missions.start(v,job)
        m=v.career.mission
        m.stage=2
        v.camera=(*job.stops[2].point,0.,0.)
        self.assertTrue(job.work(m,v))
        with patch('pnw.block_power.dark',return_value=True):
            v.age+=3
            m.update(v,.1)
            self.assertIn('power',m.title)
            self.assertFalse(job.ready(m,v))
            self.assertIsNone(job.started)
            self.assertFalse(v.career.frontages)
        self.assertTrue(job.ready(m,v))

    def test_house_calls_stop_when_leaving_and_pay_once(self):
        from pnw import trades
        v=self.v
        self.hood.home=self.hood.room=None
        e=replace(self.e,floors=1)
        jobs=list(trades.calls(v,[e]))
        self.assertEqual(len(jobs),5)
        for route in jobs:
            before=v.wallet
            self.assertEqual(field_missions.start(v,route),'')
            m=v.career.mission
            v.camera=(*route.stops[0].point,0.,0.)
            self.assertTrue(route.work(m,v))
            v.camera=(*e.point(0,-12),0.,0.)
            v.age+=3
            m.update(v,.1)
            self.assertEqual(m.stage,0)
            self.assertIsNone(route.started)
            for i,stop in enumerate(route.stops):
                v.camera=(*stop.point,0.,0.)
                self.assertTrue(route.work(m,v))
                self.assertFalse(route.ready(m,v))
                self.assertEqual(next(m.actors(e.x,e.z,flat))[5],route.model)
                v.age+=2.5
                m.update(v,.1)
                self.assertEqual(m.stage,i+1)
            self.assertEqual(v.wallet,before+route.pay)
            self.assertIsNone(v.career.mission)
            self.assertFalse(route.work(m,v))

        from pnw import yard_state
        site=yard_state.get(v,e)
        self.assertTrue(site.railing and site.painted)
        self.assertFalse({6,7}.intersection(j.model for j in trades.calls(v,[e])))
        self.hood.entries=[e]
        self.assertEqual([a[5] for a in yard_state.actors(v,e.x,e.z,flat,False)][:3],[16,16,27])
        key=neighbors.address(e,0)
        self.assertEqual(yard_state.decode({key:[False,0,False,0,0]})[key],yard_state.EMPTY)

    def test_brake_lift_needs_power_and_follows_work_order(self):
        from pnw import repair_bay
        from unittest.mock import patch
        v=self.v
        r=self.hood.room=Room('Bay','garage',100,80,0,1,4.8,(),0,form='bay',depth=8.)
        self.hood.home=None
        job=repair_bay.LiftShift(r)
        self.assertEqual(field_missions.start(v,job),'')
        m=v.career.mission
        def lift():
            poses=list(repair_bay.actors(r,v.age,flat,r.walker(v.age,flat),True,m))
            self.assertEqual(len(poses),2)
            return poses[0][5]
        for i,stop in enumerate(job.stops):
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(job.work(m,v))
            v.age+=1.2
            if i==1:
                self.assertAlmostEqual(lift(),.445)
                with patch('pnw.block_power.dark',return_value=True):
                    m.update(v,.1)
                    self.assertEqual(m.title,'Lift needs power')
                    self.assertIsNone(job.started)
                self.assertTrue(job.work(m,v))
            if i in (2,3):self.assertAlmostEqual(lift(),.89)
            if i==4:self.assertAlmostEqual(lift(),.445)
            v.age+=2.5
            m.update(v,.1)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,80+job.pay)

    def test_moving_takeover_calls_patrol_only_in_mayhem(self):
        from pnw import municipal
        from unittest.mock import patch
        v=self.v
        run=self.municipal_route(municipal.SWEEPER)
        c=run.truck
        c.speed=3
        v.camera=c.x,c.z-2.,0.,0.
        with patch('pnw.street_jobs.mayhem_mode',return_value=True),patch.object(c,'alert_patrol') as alert:
            self.assertTrue(v.change_car())
            self.assertIs(v.road,c)
            self.assertIs(v.career.mission.route,run)
            self.assertTrue(alert.call_args.kwargs['theft'])
        v.career.mission.finish(v,False)
        self.assertTrue(run.finished)
        self.assertFalse(c.working)
        self.assertEqual(v.wallet,80)

    def test_commuter_drives_between_home_and_work_on_same_street(self):
        from pnw import local_drives,traffic
        v=self.v
        e=replace(self.e,x=100,z=100,post=(100.,103.),floors=1)
        room=Room('Parts','garage',300,100,0,1,4.,(),0)
        self.hood.entries=[e]
        self.hood.doors=[room]
        who=neighbors.settle(v,e,workplace=room)
        v.time_mode=3
        roads=[traffic.make_route([(a,112.),(b,112.)]) for a,b in ((80,320),(320,80))]
        v.traffic.network={1:roads[0],2:roads[1]}
        v.traffic.by_cell={(0,0):[1,2],(1,0):[1,2]}
        for inbound,departure in [(True,575.),(False,(4+int(who[0],16)%3)*30)]:
            v.next_commute=0.
            xs=[]
            for i in range(320):
                v.age=departure+i*.1
                bodies=[]
                local_drives.advance(v,200,120,v.age,.1,flat,[],bodies,None,[])
                if bodies:
                    self.assertIn(who,v.commuters)
                    self.assertFalse(neighbors.home_now(v,who))
                    self.assertIsNone(neighbors.staff(v,room))
                    xs.append(bodies[0].x)
            self.assertGreater(len(xs),200)
            self.assertTrue(all(0<(b-a)*(1 if inbound else -1)<1 for a,b in zip(xs,xs[1:])))
            self.assertFalse(v.commuters)
            self.assertEqual(neighbors.home_now(v,who),not inbound)
            self.assertEqual(neighbors.staff(v,room),who if inbound else None)

    def parcel_circuit(self):
        from pnw import parcel_routes as parcels,traffic
        road=traffic.make_route([(0,0),(50,0),(100,0),(100,100),(0,100),(0,0)])
        graph=parcels.Streets({2:road})
        sender=replace(self.e,x=65.,z=-10.,nx=0.,nz=1.,post=(65.,-6.),postcode='01234-5678')
        office=Room('Postal depot','warehouse',18.,-10.,0.,1.,4.,(),0,category='amenity=post_depot')
        near=replace(self.e,x=110.,z=35.,nx=-1.,nz=0.,postcode='01235',floors=3)
        local=replace(self.e,x=55.,z=110.,nx=0.,nz=-1.,postcode='01234',floors=3)
        args=graph,(road,18.),[sender]
        self.assertIsNone(parcels.circuit(*args,[replace(local,nx=0.,nz=1.)],0))
        run=parcels.circuit(*args,[near,local],1)
        self.assertEqual(run[-1][0],(local,2))
        self.assertEqual(len(run[-1]),2)
        job=parcels.ParcelRun(office,*run)
        job.spawn(self.v)
        return job

    def test_postal_loop_collects_reloads_visits_correct_units_and_returns(self):
        v=self.v
        job=self.parcel_circuit()
        self.assertEqual(job.destination(job.stops[0]),'Postal depot')
        self.assertIn('F3 · 01234',job.destination(job.stops[3]))
        truck=job.truck
        start=truck.x,truck.z
        loads=[]
        boxes=set()
        for _ in range(5000):
            if job.finished:break
            prev=truck.x,truck.z
            stage=job.index
            job.move(.1,flat,[],[],[])
            self.assertLess(math.dist(prev,(truck.x,truck.z)),1.)
            if truck.working:boxes.add(job.boxes())
            if stage!=job.index:loads.append(truck.chassis.payload)
            if job.index<3:self.assertFalse(v.street.memory.parcels)
        self.assertEqual(loads,[4.,6.,4.,2.,0.,0.])
        self.assertEqual(boxes,{0,1,2})
        self.assertAlmostEqual(math.dist(start,(truck.x,truck.z)),0.)
        who,other=(neighbors.address(e,i) for e,i in job.targets)
        self.assertEqual(list(v.street.memory.parcels),[who,other])
        self.assertEqual(v.street.memory.parcels[who],[job.sender,False])
        v.commuters[who]=object()
        for t in (0,27):v.post.parcels.receive(v,[],t)
        self.assertTrue(v.street.memory.parcels[other][1])
        self.assertFalse(v.street.memory.parcels[who][1])
        del v.commuters[who]
        for t in (28,55):v.post.parcels.receive(v,[],t)
        v.street.memory.save()
        self.assertEqual(StreetMemory(v.street.memory.path).parcels[who],[job.sender,True])
        self.assertEqual(v.wallet,80)

    def test_parcel_van_only_redispatches_after_intact_unclaimed_return(self):
        from concurrent.futures import Future
        from pnw.parcel_routes import PARCEL
        job=self.parcel_circuit()
        job.infer(1000)
        v=self.v
        c=job.truck
        c.parked_at=1.
        self.hood.doors=[job.branch]
        dispatch=v.post.parcels
        future=Future()
        future.set_result((job.road,[d for d,_ in job.rows[1:]],job.rows[1][1],job.targets))
        dispatch.pending=job.branch,future
        who=neighbors.address(*job.targets[0])
        v.commuters[who]=object()
        for t,claimed,damage in [(20,False,0.),(50,True,0.),(51,False,1.),(52,False,0.)]:
            job.claimed=claimed
            c.damage=damage
            dispatch.update(v,c.x,c.z,t,[])
            self.assertIs(v.municipal[PARCEL],job)
        del v.commuters[who]
        dispatch.update(v,c.x,c.z,65,[])
        dispatch.pending=job.branch,future
        dispatch.update(v,c.x,c.z,120,[])
        new=v.municipal[PARCEL]
        self.assertIsNot(new,job)
        self.assertIs(new.truck,c)
        self.assertEqual((new.index,len(v.parked_cars)),(0,1))
        self.assertFalse(hasattr(c,'parked_at'))

    def test_parcel_only_appears_in_the_delivered_unit(self):
        v,e=self.v,self.e
        who=neighbors.address(e,2)
        v.street.memory.parcels[who]=[neighbors.address(e,1),False]
        self.assertFalse(list(v.post.parcels.actors(v,{})))
        v.apartment=(e.x,e.z),2
        parcel,=v.post.parcels.actors(v,{})
        self.assertAlmostEqual(parcel[2],e.main+2*STOREY+.01)
        v.street.memory.parcels[who][1]=True
        self.assertFalse(list(v.post.parcels.actors(v,{})))

    def test_carrier_waits_at_the_door_after_the_last_stride(self):
        from pnw.parcel_routes import porter
        path=[(0.,0.),(1.6,0.),(1.6,1.6)]
        for t in (2.,2.2,2.85,4.):
            pose,=porter(path,t,flat,7)
            self.assertEqual(pose[1:4],(1.6,50.,1.6))
            self.assertEqual(pose[5],12.5)

    def test_postal_inference_and_interrupted_delivery(self):
        job=self.parcel_circuit()
        job.infer(1000)
        self.assertEqual(job.index,6)
        self.assertEqual(len(self.v.street.memory.parcels),2)
        self.v.street.memory.parcels.clear()
        job=self.parcel_circuit()
        job.truck.damage=1.
        job.infer(1000)
        self.assertTrue(job.finished)
        self.assertFalse(self.v.street.memory.parcels)

    def test_dispatch_uses_the_rendered_apartment_address(self):
        from pnw.parcel_routes import mapped_homes
        # Older packs can contain footprints without roof or address data.
        with sqlite3.connect(self.hood.scenery_path) as db:
            db.execute("insert into features values(0,0,'building',?)",
                       (zlib.compress(b'[8,[],300,200]'),))
        home,=mapped_homes(self.hood.scenery_path,[(0,0)])
        self.assertEqual(home.floors,self.e.floors)
        self.assertEqual(neighbors.address(home,2),neighbors.address(self.e,2))

    def test_turning_truck_backs_only_into_free_space_and_resumes(self):
        from pnw import municipal,traffic
        from pnw.vehicle_impact import Body,contact
        road=traffic.make_route([(0.,0.),(0.,180.)],lane_count=1)
        job=municipal.Beat(municipal.REFUSE,road,[(10.,self.e),(160.,self.e)])
        job.spawn(self.v)
        job.at=job.truck.z=30.
        job.index=1
        front=Body(0.,35.16,math.pi,0.,0.,0.,1500.,2.35,.95,elevation=50.)
        rear=Body(0.,24.8,0.,0.,0.,0.,1500.,2.35,.95,elevation=50.)
        for _ in range(40):job.move(.1,flat,[],[front,rear],[])
        self.assertGreater(job.at,29.95)
        for _ in range(50):
            job.move(.1,flat,[],[front],[])
            self.assertIsNone(contact(municipal.pose(road,job.at,flat),front))
        self.assertAlmostEqual(job.at,26.01,delta=.03)
        for _ in range(60):job.move(.1,flat,[],[],[])
        self.assertGreater(job.at,30.)

    def test_service_truck_leaves_a_crossing_car_room_to_clear(self):
        from pnw import municipal,traffic,local_drives
        from pnw.vehicle_impact import Body
        road=traffic.make_route([(0.,0.),(0.,100.)],lane_count=1)
        other=Body(2.,20.,-math.pi/2,0.,0.,0.,1500.,2.35,.95,elevation=50.)
        cab=municipal.Chassis(municipal.MAIL)
        at,speed=10.,3.
        for _ in range(50):
            result=local_drives.drive(road,at,80.,speed,6.,.1,flat,[],[other],[],chassis=cab)
            if result:at,speed,b=result
        self.assertTrue(cab.queued)
        self.assertGreaterEqual(other.z-at-b.length-other.radius,1.2)
        other.x=-6.
        self.assertTrue(local_drives.drive(road,at,80.,0.,6.,.1,flat,[],[other],[],chassis=cab))

    def test_service_truck_yields_to_oncoming_nose_without_crossing_a_wall(self):
        from pnw import municipal,traffic,local_drives
        from pnw.vehicle_impact import Body,contact
        road=traffic.make_route([(0.,0.),(0.,100.)],lane_count=1)
        other=Body(-1.4,17.5,math.pi+.2,0,0,0,1500,2.25,.95,elevation=50.)
        cab=municipal.Chassis(municipal.MAIL)
        wall=SimpleNamespace(contact=lambda x,z,y,r:x+r>1.03)
        args=road,10.,80.,0.,6.,.1,flat
        local_drives.drive(*args,[wall],[other],[],chassis=cab)
        self.assertEqual(cab.offset,0.)
        at,speed=10.,0.
        peak=0.
        for _ in range(65):
            result=local_drives.drive(road,at,80.,speed,6.,.1,flat,[],[other],[],chassis=cab)
            if result:
                at,speed,b=result
                self.assertFalse(contact(b,other))
            peak=max(peak,cab.offset)
        self.assertGreater(at,25.)
        self.assertGreater(peak,0.)
        self.assertAlmostEqual(cab.offset,0.)

    def test_letter_from_household_to_truck_and_recipient(self):
        from pnw import mail_service as mail,municipal,traffic
        v=self.v
        v.time_mode=0
        v.terrain_height=v.walk_height=flat
        v.camera=90.,100.,0.,0.
        road=traffic.make_route([(80.,111.8),(170.,111.8)],local=True)
        v.traffic.network={1:road}
        v.traffic.by_cell={(0,0):[1]}
        self.hood.room=self.hood.home=None
        self.hood.entries[:]=[replace(self.e,x=x,z=95.,nx=0.,nz=1.,floors=1,post=(x,106.))
                              for x in (100.,130.)]
        letters=v.street.memory.letters
        states=set()
        for tick in range(250):
            v.age=tick*.5
            v.post.update(v,*v.camera[:2],v.age)
            states.update(row[1] for row in letters.values())
            if municipal.MAIL in v.municipal:break
        self.assertEqual(states,{mail.POSTED,mail.BRANCH,mail.SORTED})
        job=v.municipal[municipal.MAIL]
        self.assertEqual(len(job.rows),2)
        first,second=job.letters
        self.assertEqual(letters[first],[second,mail.SORTED])
        for _ in range(300):
            job.move(.1,flat,[],[],[])
            if job.truck.working:break
        person,envelope=job.props(0,100.,100.,flat,None)
        self.assertEqual((person[0],envelope[5]),(0,37))
        self.assertEqual(letters[first][1],mail.SORTED)
        job.move(job.dwell(),flat,[],[],[])
        self.assertEqual(letters[first][1],mail.DELIVERED)
        v.commuters[first]=object()
        for _ in range(15):
            v.age+=1
            v.post.update(v,*v.camera[:2],v.age)
        self.assertNotIn(first,v.post.walks)
        del v.commuters[first]
        v.age+=1
        v.post.update(v,*v.camera[:2],v.age)
        self.assertIn(first,v.post.walks)
        v.age+=10
        v.post.update(v,*v.camera[:2],v.age)
        self.assertEqual(letters[first][1],mail.READ)
        self.assertEqual(letters[second][1],mail.SORTED)
        job.infer(80.)
        self.assertTrue(job.finished)
        self.assertEqual(letters[second][1],mail.DELIVERED)
        v.street.memory.save()
        self.assertEqual(StreetMemory(v.street.memory.path).letters,letters)
        self.assertFalse(mail.advance(v.street.memory,first,mail.SORTED))
        self.assertEqual(v.wallet,80)

    def test_mailroom_pickup_and_player_sort_share_the_same_letter(self):
        from pnw import mail_service as mail,work_shifts,workrooms
        v=self.v
        v.time_mode=0
        r=Room('Test branch','post_office',160,80,.6,-.8,4.8,(),0,depth=11.)
        self.hood.room=self.hood.home=None
        self.hood.doors=[r]
        a=replace(self.e,post=self.e.point(0,-3.),floors=1)
        b=replace(a,x=120.,post=(120.,90.))
        self.hood.entries[:]=[a,b]
        sender,to=neighbors.address(a,0),neighbors.address(b,0)
        self.assertTrue(mail.send(v.street.memory,sender,to))
        self.assertFalse(mail.send(v.street.memory,sender,to))
        row=v.street.memory.letters[to]
        def start(name):
            job=next(j for j in work_shifts.offers(v,[r],[a,b]) if j.name==name)
            self.assertEqual(field_missions.start(v,job),'')
            return job,v.career.mission
        v.camera=(*a.post,0.,0.)
        job,m=start('Collect outgoing mail')
        self.assertTrue(job.work(m,v))
        self.assertEqual(row[1],mail.POSTED)
        self.hood.room=r
        v.camera=(*workrooms.stand(r,'Scale'),0.,0.)
        self.assertTrue(job.work(m,v))
        self.assertEqual(row[1],mail.BRANCH)
        job,m=start('Letter sorter')
        for key in ('Scale','Heavy','Local'):
            x,z=workrooms.stand(r,key)
            u,w=r.point(*workrooms.fixtures(r)[key])
            v.camera=x,z,math.atan2(u-x,w-z),0.
            v.age+=20.
            v.post.update(v,x,z,v.age)
            self.assertEqual(row[1],mail.BRANCH)
            self.assertTrue(job.work(m,v))
        self.assertEqual(row,[sender,mail.SORTED])
        self.assertIsNone(v.career.mission)

    def test_visible_branch_clerk_files_a_letter_only_after_the_walk(self):
        from pnw import mail_service as mail,workrooms
        v=self.v
        v.time_mode=0
        room=self.hood.room=Room('Branch','post_office',110,80,.6,-.8,4.8,(),0,depth=11.)
        v.camera=(*room.point(0,1.),0.,0.)
        self.hood.doors=[room]
        key=neighbors.address(self.e,0)
        self.assertTrue(mail.send(v.street.memory,'a'*24,key))
        for age in (0.,9.,10.,13.):
            v.post.update(v,*v.camera[:2],age)
        self.assertEqual(v.street.memory.letters[key][1],mail.BRANCH)
        self.assertEqual(v.post.sorting[:2],(room,key))
        clerk,item=workrooms.sort_letter(room,3.,flat,101)
        self.assertEqual(item[5],37)
        self.assertLess(math.dist((item[1],item[3]),(clerk[1],clerk[3])),.5)
        v.post.update(v,*v.camera[:2],16.)
        self.assertEqual(v.street.memory.letters[key][1],mail.SORTED)

    def test_counter_customer_posts_once_and_carrier_keeps_a_clear_stop(self):
        from pnw import mail_service as mail,municipal
        from pnw.market_life import shopper
        v=self.v
        v.time_mode=0
        room=Room('Branch','post_office',110,80,.6,-.8,4.8,(),0,depth=11.)
        v.post.homes={neighbors.address(self.e,n):self.e for n in (0,1)}
        age=19-shopper(room.name,3)%13
        for t in (age,age+.3):v.post.branch(v,room,t,None,set())
        self.assertEqual(len(v.street.memory.letters),1)
        row,=v.street.memory.letters.values()
        self.assertEqual(row[1],mail.BRANCH)
        job=self.municipal_route(municipal.REFUSE)
        end=job.rows[-1][0]
        for _ in range(500):
            job.move(.1,flat,[],[],[])
            if job.finished and job.departure is None:break
        self.assertGreater(job.at,end+6)
        self.assertEqual(job.index,2)
        self.assertEqual(job.truck.speed,0)

    def test_library_hold_requires_pickup_and_apartment_delivery(self):
        from pnw import workrooms,work_shifts
        v=self.v
        v.time_mode=0
        self.hood.home=None
        r=self.hood.room=Room('Library','library',160,80,.6,-.8,4.8,(),0,depth=11.)
        self.hood.doors=[r]
        v.camera=(*workrooms.stand(r,'Returns'),0.,0.)
        job=next(j for j in work_shifts.offers(v,[r],[self.e]) if j.name.startswith('Book delivery'))
        self.assertEqual(field_missions.start(v,job),'')
        m=v.career.mission
        book,=job.props(0,*v.camera[:2],flat,r)
        self.assertEqual(book[5],33)
        self.assertTrue(job.work(m,v))
        self.assertFalse(job.work(m,v))
        self.hood.home,self.hood.room=self.e,None
        self.place(0,.82)
        v.apartment=(self.e.x,self.e.z),1
        self.assertFalse(job.work(m,v))
        v.apartment=(self.e.x,self.e.z),0
        self.assertTrue(job.work(m,v))
        self.assertEqual(v.wallet,80+job.pay)
        self.assertFalse(job.work(m,v))

    def municipal_route(self,kind):
        from pnw import municipal,traffic
        road=traffic.make_route([(80.,111.8),(170.,111.8)],local=True)
        v=self.v
        v.walk_height=v.terrain_height=flat
        a=replace(self.e,post=(100.,102.))
        b=replace(self.e,post=(130.,102.))
        v.traffic.network={1:road}
        v.traffic.by_cell={(0,0):[1]}
        _,path,rows=municipal.beats(v.traffic,[b,a],(92.,105.))[0]
        self.assertEqual([e for _,e in rows],[a,b])
        job=municipal.Beat(kind,path,rows)
        job.spawn(v)
        return job

    def test_help_wanted_stages_one_truck_and_rejects_duplicate_reservation(self):
        from pnw import municipal,classifieds
        v=self.v
        r=self.municipal_route(municipal.REFUSE)
        v.parked_cars.clear()
        v.municipal.clear()
        self.hood.entries=[e for _,e in r.rows]
        self.hood.home=self.hood.room=None
        v.camera=94.,104.,0.,0.
        paper=classifieds.Classifieds(v)
        self.assertFalse(v.parked_cars)
        duplicate=next(municipal.offers(v))
        paper.activate_row(1)
        for _ in range(len(paper.ads)):
            rows=paper.lines(80)
            if any(label.startswith('Garbage truck') for label in rows):break
            paper.activate_row(rows.index('Next page'))
        self.assertFalse(paper.activate_row(next(i for i,s in enumerate(rows) if s.startswith('Garbage truck'))))
        self.assertEqual(v.career.mission.target[0],'Assigned truck')
        self.assertEqual(len(v.parked_cars),1)
        self.assertIs(v.municipal[municipal.REFUSE].truck,v.parked_cars[0])
        self.assertFalse(duplicate.available(v))

    def test_cab_over_load_and_gearing(self):
        from pnw import municipal
        trucks=[self.municipal_route(k).truck for k in (municipal.REFUSE,municipal.SWEEPER)]
        refuse,sweeper=trucks
        for car in trucks:
            car.advance(.1,(0.,-1.,0.,0.))
            self.assertGreater(car.speed,0)
            self.assertLess(car.speed,.22)
            self.assertLess(car.rpm,2700)
            self.assertLess(car.steering_geometry(12)[1],car.steering_geometry(0)[1])
            mass=car.chassis.mass
            stop=car.chassis.brakes()
            car.chassis.load()
            self.assertGreater(car.chassis.mass,mass)
            self.assertLess(car.chassis.brakes(),stop)
            self.v.parked_level=lambda c:0.
            self.assertEqual(self.v.parked_body(car).mass,car.chassis.mass)
            car.working=True
            car.driveline(.1,0.,0.)
            self.assertGreaterEqual(car.rpm,1350.)
        self.assertGreater(refuse.chassis.mass,sweeper.chassis.mass)
        self.assertLess(refuse.speed,sweeper.speed)
        self.assertNotEqual(refuse.cabin_camera(0,0,0,0,0),sweeper.cabin_camera(0,0,0,0,0))

    def test_timetable_compiles_once_and_reconstructs_both_directions(self):
        from pnw import city_shifts,city_timetable
        path=self.hood.scenery_path
        target=path.with_name('shifts.sqlite')
        def pack(value):return zlib.compress(json.dumps(value).encode())
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE traffic_cells(tx,tz,way)')
            db.execute('CREATE TABLE traffic_paths(way,directions,points)')
            db.execute('INSERT INTO traffic_cells VALUES(0,0,1)')
            db.execute('INSERT INTO traffic_paths VALUES(1,10,?)',
                       (pack([(10,100),(200,100),(400,100),(480,100)]),))
            db.execute("INSERT INTO features VALUES(0,0,'place',?)",(pack([4380,900,'Work','shop=clothes']),))
            for x in (500,750):
                row=[7,[],x,900,True,{'street':'Main','number':str(x)}]
                db.execute("INSERT INTO features VALUES(0,0,'house',?)",(pack(row),))
        for _ in range(2):city_timetable.build(path,target,(50,100))
        with sqlite3.connect(target) as db:
            self.assertEqual(db.execute('SELECT kind,count(*) FROM trips GROUP BY kind').fetchall(),
                             [(0,2),(4,1),(5,1)])
            who,when,length=db.execute('SELECT who,phase,length FROM trips WHERE kind=0 LIMIT 1').fetchone()
        window=city_shifts.Window(target)
        for back,start in [(False,when-length/9),(True,when+240)]:
            age=(start+1)%city_timetable.DAY
            matches=[row for row in window.sample(50,100,age,True,set()) if row[1][0]==who]
            (_,key,_,name),=matches
            self.assertEqual((key[2],name),(back,'Work'))
            self.assertFalse(any(row[1]==key for row in window.sample(50,100,age,True,{key})))
            self.assertFalse(any(not row[1][1] for row in window.sample(50,100,age,False,set())))

    def test_stagger_weekly_pickups_and_biweekly_sweeping(self):
        from pnw import city_shifts,municipal
        day=city_shifts.DAY
        for kind,period in ((municipal.REFUSE,7),(municipal.SWEEPER,14)):
            start=period*day-5
            self.assertEqual(city_shifts.phase(kind,start,100.,2),(False,7))
            for offset in range(1,period):
                self.assertIsNone(city_shifts.phase(kind,start,100.,offset*day+2))
            self.assertEqual(city_shifts.phase(kind,start,100.,period*day+2),(False,7))

    def test_distant_shifts_free_slots_but_keep_assigned_truck(self):
        from pnw import city_shifts,municipal,local_drives
        v=self.v
        job=self.municipal_route(municipal.REFUSE)
        schedule=city_shifts.Schedule(self.hood.scenery_path)
        self.addCleanup(schedule.close)
        for i in (1,2):
            other=municipal.Beat(job.kind,job.road,job.rows)
            other.spawn(v,('run',i))
            self.assertTrue(other.available(v))
            other.claimed=i==2
        trip=v.commuters['abc']=local_drives.Commute((job.road,10.,60.),0,flat)
        trip.timetable_key=('abc',0,False,0)
        schedule.used={trip.timetable_key:700,('run',1):700}
        schedule.release_distant(v,1000,0)
        self.assertEqual(set(v.municipal),{municipal.REFUSE,('run',2)})
        self.assertEqual(v.parked_cars,[job.truck,other.truck])
        self.assertFalse(v.commuters)
        self.assertFalse(schedule.used)

    def test_cart_lift_tracks_real_dwell_and_returns_to_curb(self):
        from pnw import municipal
        job=self.municipal_route(municipal.REFUSE)
        def carts():return list(job.props(job.index,110,110,flat,None))
        before=carts()
        self.assertEqual([row[5:] for row in before],[(30.,0),(30.,0)])
        job.infer(10/6+2.25)
        self.assertAlmostEqual(carts()[0][5],31.5)
        self.assertEqual(carts()[1],before[1])
        job.infer(2.26)
        self.assertEqual(carts()[0],(*before[0][:-1],1))
        self.assertEqual(job.index,1)

    def test_commuter_signals_turns_and_brakes_before_stopping(self):
        from pnw import local_drives,traffic
        for side,bit in [(80,8),(-80,4)]:
            road=traffic.make_route([(0,0),(0,50),(side,50)],lane_count=1)
            trip=local_drives.Commute((road,40.,130.),0.,flat)
            trip.speed=9.
            self.assertEqual(trip.lamps(.01,True),bit|2)
            self.assertEqual(trip.lamps(.5,False),0)
            trip.at=126.
            trip.move(.1,flat,[],[],[])
            self.assertGreater(trip.speed,0.)
            self.assertEqual(trip.lamps(.5,True),3)

    def test_remote_collection_skips_terrain_keeps_dwell_and_flushes_on_approach(self):
        from pnw import municipal
        v=self.v
        run=self.municipal_route(municipal.REFUSE)
        before=v.wallet
        v.next_dispatch=1e5
        def distant(i):
            municipal.advance(v,1500.,0.,i/10,.1,lambda *_:self.fail('distant terrain'),[],[],None,[])
        start=run.at
        for i in range(1,10):distant(i)
        self.assertEqual(run.at,start)
        municipal.advance(v,450.,110.,1.,.1,flat,[],[],None,[])
        self.assertIsNone(run.remote_since)
        self.assertGreater(run.at,start+5.)
        for i in range(11,41):distant(i)
        self.assertGreater(run.hold,0.)
        self.assertEqual(run.index,0)
        distant(180)  # No intervening frames. The capped physics dt is still .1.
        self.assertTrue(run.finished)
        self.assertEqual(run.index,2)
        self.assertEqual(run.truck.chassis.payload,116.)
        self.assertEqual(v.wallet,before)

    def test_leaf_scatter_stays_put_and_clears_progressively(self):
        from pnw import municipal,traffic
        run=self.municipal_route(municipal.SWEEPER)
        def visible():return list(run.props(0,100,110,flat,None))
        patches=visible()
        self.assertEqual(visible(),patches)
        self.assertEqual(len(set(p[6] for p in patches)),len(run.strips))
        self.assertFalse(list(run.props(0,500,500,flat,None)))
        c=run.truck
        c.x,c.z,c.heading=traffic.point(run.road,run.strips[0],1.8)
        c.working=True
        partial=visible()[0][6]
        self.assertEqual(partial&65535,patches[0][6])
        self.assertTrue(0<partial>>16<200)
        c.working=False
        run.cleaned=run.strips[-1]
        self.assertFalse(visible())

    def test_connected_neighborhoods_keep_stops_off_the_transfer(self):
        from pnw import municipal,traffic,district_drives as dd
        a=traffic.make_route([(0,0),(150,0)])
        b=traffic.make_route([(150,0),(150,800)])
        c=traffic.make_route([(150,800),(350,800)])
        start=[(25,self.e),(60,self.e)]
        finish=[(60,dd.Address('East',(210,790))),(90,dd.Address('West',(240,790)))]
        for broken in (traffic.make_route([(150,-5),(150,805)]),
                       traffic.make_route([(150,0),(150,800)],motorway=True),
                       traffic.make_route([(150,800),(150,0)]),
                       traffic.make_route([(150,0),(150,800)],decks={((150,0),(150,800)):1})):
            graph=dd.Streets({1:a,2:broken,3:c})
            self.assertIsNone(dd.extend(graph,a,start,[(0,c,finish)]))
        graph=dd.Streets({1:a,2:b,3:c})
        road,rows=dd.extend(graph,a,start,[(0,c,finish)])
        self.assertEqual(len(road.bends),2)
        self.assertGreater(rows[2][0]-rows[1][0],800)
        for kind in (municipal.REFUSE,municipal.SWEEPER):
            job=municipal.Beat(kind,road,rows)
            self.assertFalse(any(60<p<800 for p in job.strips))
            job.spawn(self.v)
            old=job.truck.x,job.truck.z
            for _ in range(2600):
                job.move(.1,flat,[],[],[])
                new=job.truck.x,job.truck.z
                self.assertLess(math.dist(old,new),.9)
                old=new
                if 60<job.at<800:self.assertFalse(job.truck.working)
                if job.finished:break
            self.assertTrue(job.finished)
            self.assertEqual(job.index,4)
            self.assertAlmostEqual(job.truck.x,240.)
            self.assertAlmostEqual(job.truck.z,798.2)
            self.assertEqual(self.v.wallet,80)

    def test_cross_town_worker_arrives_after_leaving_visible_area(self):
        from pnw import district_drives as dd,local_drives
        v=self.v
        room=Room('Parts','garage',900,121,0,1,4.,(),0)
        self.hood.doors=[room]
        who=neighbors.settle(v,self.e,0,room)
        road=dd.lane([(100,100),(400,100),(400,125),(900,125)])
        back=dd.lane([(900,125),(400,125),(400,100),(100,100)])
        end=road[1][-1]
        self.hood.city_routes={who:(room,(road,0,end),(back,0,back[1][-1]))}
        v.time_mode=3
        start=600-(end/9+len(road.bends)*1.7+2.25)
        seen=False
        for i in range(1350):
            v.age=start+i*.1
            cars=[]
            local_drives.advance(v,100,100,v.age,.1,flat,[],cars,None,[])
            if who in v.commuters:
                trip=v.commuters[who]
                self.assertIsNone(neighbors.staff(v,room))
                if trip.at>600:
                    self.assertFalse(cars)
                    seen=True
        self.assertTrue(seen)
        self.assertEqual(trip.at,end)
        self.assertEqual(neighbors.staff(v,room),who)

    def test_wheel_and_oil_jobs_use_the_bay_and_pay_only_after_cleanup(self):
        from pnw import repair_bay
        v=self.v
        r=self.hood.room=Room('Bay','garage',100,80,0,1,4.8,(),0,form='bay',depth=8.)
        self.hood.home=None
        for name,prop in [('Tire rotation',28),('Oil service',29)]:
            shift=repair_bay.LiftShift(r,name)
            self.assertEqual(shift.pay,10 if prop==28 else 15)
            self.assertIn(f'Technician pay +${shift.pay}',shift.label())
            self.assertEqual(field_missions.start(v,shift),'')
            before=v.wallet
            m=v.career.mission
            for i,stop in enumerate(shift.stops):
                self.assertEqual(v.wallet,before)
                v.camera=(*stop.point,0.,0.)
                if i:
                    tool,=shift.props(i,0,0,flat,r)
                    self.assertEqual(tool[5],prop)
                self.assertTrue(shift.work(m,v))
                v.age+=2.5
                m.update(v,.1)
            self.assertIsNone(v.career.mission)
            self.assertEqual(v.wallet,before+shift.pay)

    def test_sweep_requires_assigned_truck_correct_lane_and_speed(self):
        from pnw import municipal
        v=self.v
        run=self.municipal_route(municipal.SWEEPER)
        self.assertEqual(field_missions.start(v,run),'')
        m=v.career.mission
        before=v.wallet
        car=run.truck
        v.road=SimpleNamespace(x=100.,z=110.,actor_kind=17,speed=2.,disabled=False,crossing=False)
        m.update(v,.08)
        self.assertEqual(m.stage,0)
        v.road=car
        v.parked_cars.remove(car)
        car.x=100.
        for car.speed,car.z in ((14.,110.),(-2.,110.),(2.,113.6)):
            m.update(v,.08)
            self.assertEqual(m.stage,0)
        car.z=110.
        for i in range(255):
            car.x=90.+.16*i
            m.update(v,.08)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,before+run.pay)
        self.assertFalse(car.working)
        self.assertIsNone(car.drive_guidance())
        self.assertNotIn('Flowers',car.hint())

    def test_refuse_relief_inherits_remaining_stops_and_restarts_lift(self):
        from pnw import municipal
        v=self.v
        run=self.municipal_route(municipal.REFUSE)
        car=run.truck
        before=v.wallet
        for i in range(200):
            run.move(.1,flat,[],[],[])
            if run.index:break
        self.assertEqual(run.index,1)
        self.assertEqual(v.wallet,before)
        v.camera=car.x,car.z-2.,0.,0.
        self.assertTrue(v.change_car())
        self.assertIs(v.road,car)
        m=v.career.mission
        self.assertEqual((m.stage,m.pay),(1,2))
        car.x=130.
        for i in range(18):
            v.age+=.1
            m.update(v,.1)
        self.assertTrue(car.working)
        car.speed=1.
        m.update(v,.1)
        self.assertFalse(car.working)
        car.speed=0.
        for i in range(32):
            v.age+=.1
            m.update(v,.1)
            if i==20:self.assertTrue(car.working)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,before+2)
        self.assertFalse(run.available(v))

    def test_municipal_driver_waits_and_resumes_without_paying_player(self):
        from pnw import municipal
        job=self.municipal_route(municipal.SWEEPER)
        obstacle=municipal.pose(job.road,job.at+7,flat)
        for i in range(1100):job.move(.1,flat,[],[obstacle],[])
        self.assertFalse(job.finished)
        self.assertEqual(job.index,0)
        self.assertGreater(job.blocked,0)
        for i in range(200):
            job.move(.1,flat,[],[],[])
            if job.finished:break
        self.assertTrue(job.finished)
        self.assertEqual(job.index,2)
        self.assertEqual(self.v.wallet,80)

    def test_commute_changes_paths_only_at_a_shared_vertex(self):
        from pnw.routines import sidewalk
        walks=[(7,[(0,0),(30,0)],[0,30]),(8,[(30,32),(30,0)],[0,32]),
               (9,[(30,32),(65,32)],[0,35])]
        line,ends,start,end=sidewalk(walks,(2,1),(60,34))
        self.assertEqual(line,[(2,0),(30,0),(30,32),(60,32)])
        self.assertEqual((start,end),(0,90))
        walks[1]=8,[(30,32),(30,1)],[0,31]
        self.assertIsNone(sidewalk(walks,(2,1),(60,34)))

    def test_resident_walks_mapped_bend_in_both_directions(self):
        from pnw import routines
        v,e=self.v,self.e
        v.neighborhood.doors=[Room('Office','office',e.x+40,e.z-12,0,-1,3,(),0)]
        who=neighbors.settle(v,e)
        x,z=e.point(0,-2)
        line=((x,z),(x+20,z),(x+20,z-11),(x+40,z-11))
        v.neighborhood.foot_routes=((9,line,(0,20,31,51)),)
        v.time_mode=3
        for seconds in (17,18):
            v.age=600-seconds
            pose,=routines.walkers(v,flat)
            self.assertEqual(v.street.who(pose[-1]),who)
            self.assertIsNone(neighbors.actor(v,flat))
            self.assertAlmostEqual(pose[1],x+20)
        v.age=600
        self.assertFalse(list(routines.walkers(v,flat)))
        self.assertTrue(neighbors.at_work(v,who))
        v.age=(4+int(who[0],16)%3)*30+10
        back,=routines.walkers(v,flat)
        self.assertGreater(back[1],x+20)
        self.assertFalse(neighbors.home_now(v,who))
        v.age+=40
        self.assertTrue(neighbors.home_now(v,who))
        self.assertIsNone(routines.sidewalk(v.neighborhood.foot_routes,(x,z),(x+90,z)))

    def test_family_recognition_and_game_invite(self):
        from pnw import routines
        v,e=self.v,self.e
        self.place(0,e.end+.55)
        v.time_mode=2
        level=next(i for i in range(e.floors) if neighbors.relative(neighbors.address(e,i)))
        v.apartment=(e.x,e.z),level
        who=neighbors.settle(v,e)
        role,other=neighbors.relative(who)
        self.assertNotEqual(neighbors.actor_key(who),neighbors.actor_key(other))
        self.assertNotEqual(neighbors.resident(who).name,neighbors.resident(other).name)
        for t in range(68):
            v.age=t
            pose=routines.family_actor(v)
            self.assertEqual(v.street.who(pose[-1]),other)
            self.assertAlmostEqual(pose[2],e.main+level*STOREY)
            self.assertIn(e.room(pose[1],pose[3],False),('Living room','Kitchen'))
        neighbors.bond(v,who)
        v.change_car()
        self.assertIn(role,' '.join(v.notebook.lines(80)))
        self.assertIn('Shoot hoops outside',' '.join(v.notebook.lines(80)))
        v.terrain_height=flat
        v.notebook.selected_row=next(i for i,row in enumerate(v.notebook.lines(80))
                                     if row.startswith(neighbors.resident(who).name+' invites'))
        v.controller_button(0)
        self.assertIsNone(v.notebook)
        g=v.hoops
        self.assertEqual(g.host,who)
        v.camera,v.trip_pose=v.trip_pose,None
        self.assertIsNone(v.visiting())
        self.assertEqual(g.floor,50.)
        self.assertEqual(neighbors.unit(v,e),0)
        host=g.partner_pose(v)
        self.assertEqual(v.street.who(host[6]),who)
        self.assertFalse(e.contains(host[1],host[3]))
        self.assertAlmostEqual(host[2],flat(host[1],host[3]))
        for shot in range(3):
            x,z=g.point(.38*shot,-3.)
            v.camera=x,z,math.atan2(g.x-x,g.z-z),0.
            v.change_car()
            self.assertIsNotNone(g.ball)
            board,ball=g.actors(v)
            self.assertEqual((board[0],ball[0]),(74,75))
            self.assertFalse(e.contains(board[1],board[3]))
            self.assertAlmostEqual(board[2]-board[6],50.)
            self.assertAlmostEqual(ball[6],g.radius)
            g.update(v,.32)
            self.assertGreater(g.ball[1],1.8)
            g.update(v,1.45)
            self.assertEqual(g.scores[0],shot+1)
            self.assertEqual(g.turn,1)
            v.change_car()
            self.assertIsNone(g.ball)
            g.update(v,.82)
            self.assertIsNotNone(g.ball)
            g.update(v,1.8)
        self.assertIsNone(v.hoops)
        self.assertEqual(StreetMemory(v.street.memory.path).locals[who][2],2)

    def test_no_space_and_leaving_the_yard(self):
        from pnw.hoops import invite
        from unittest.mock import patch
        v,e=self.v,self.e
        self.place(.3,e.end+.44)
        v.time_mode=2
        who=neighbors.settle(v,e)
        v.terrain_height=flat
        with patch('pnw.seattle_places.nearby_driving_segments',return_value=[(0,0,1,0,1,500)]):
            self.assertIn('No level space',invite(v,e,who))
            self.assertIsNone(v.hoops)
            self.assertIsNone(v.trip_pose)
        for end in (-15.,e.end+.4):
            self.assertIsNone(invite(v,e,who))
            self.place(0,end)
            v.hoops.update(v,.2)
            self.assertIsNone(v.hoops)
        self.assertEqual(v.street.memory.locals[who][2],0)

    def test_locker_delivery_from_store_to_ground_floor(self):
        v,e=self.v,self.e
        room=Room('Corner fuel','fuel',150,90,0,-1,3.4,(),0)
        self.assertTrue(room.locker())
        self.assertFalse(replace(room,kind='office').locker())
        self.assertFalse(replace(room,width=1.9).locker())
        self.assertIsNone(room.shelf(*room.locker()))
        room.render(flat,lambda *a:None)
        self.hood.doors=[room]
        self.hood.room=room
        v.camera=(*room.locker(),0.,0.)
        self.assertFalse(self.press(CounterMenu(v,room),'Locker transfer'))
        m=v.career.mission
        v.camera=(*room.point(0,2.85),0.,0.)
        self.assertFalse(m.route.work(m,v))
        v.camera=(*room.locker(),0.,0.)
        v.change_car()
        self.assertEqual(m.stage,1)
        self.hood.room=None
        v.camera=(*e.post,0.,0.)
        v.apartment=((e.x,e.z),1)
        self.assertFalse(m.route.work(m,v))
        v.apartment=((e.x,e.z),0)
        v.change_car()
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,80+m.pay)

    def test_public_counters_and_staff_access(self):
        from pnw import workrooms as wr,branch_layout as layout
        for kind,depth in [('bank',7.),('post_office',9.),('library',9.),('library',13.)]:
            for width in (3.65,4.8):
                r=Room('Branch',kind,100,80,.6,-.8,width,(),0,depth=depth)
                for key,(u,d) in wr.fixtures(r).items():
                    x,z=wr.stand(r,key)
                    self.assertLess(math.dist((x,z),r.aisle_clearance(x,z)),.001,(kind,key))
                    a,b=r.point(u,d)
                    self.assertEqual(wr.focus(r,(x,z,math.atan2(a-x,b-z),0.)),key)
                if kind=='library':
                    for i in (-1,1):
                        for d in range(3,int(depth-3)):
                            p=r.point(i*width*.28,d)
                            self.assertLess(math.dist(p,r.aisle_clearance(*p)),.001)
                    self.assertEqual(len(list(layout.visitors(r,2,flat))),3)
                    continue
                u,d,_,_=layout.desk(r)
                self.assertGreater(math.dist(r.point(u,d),r.aisle_clearance(*r.point(u,d))),.6)
                self.assertIsNone(wr.focus(r,(*r.point(u,d-1.),math.atan2(-r.nx,-r.nz),0.)))
                path=r.point(layout.passage(r),d)
                self.assertLess(math.dist(path,r.aisle_clearance(*path)),.001)
                line=list(layout.visitors(r,0,flat))
                self.assertGreaterEqual(len(line),3)
                for age in range(26):
                    for person in layout.visitors(r,age,flat):
                        self.assertLess(r.local(person[1],person[3])[1],d-.8)
                self.assertNotEqual(line[0][-1],next(layout.visitors(r,13,flat))[-1])
                self.assertEqual(list(layout.visitors(r,0,flat,1)),list(layout.visitors(r,30,flat,1)))

    def test_mailbox_approach_stays_outside_side_rooms(self):
        from pnw import block_jobs
        v=self.v
        v.walk_height=flat
        e=self.hood.home=replace(self.e,width=5.35,depth=9.,floors=1,post=self.e.point(1.08,-.17))
        start=e.point(e.width+.04,.55)
        self.assertEqual(v.walk_through_doors(start,e.point(e.width-.04,.55)),start)
        self.assertTrue(e.contains(*v.walk_through_doors(e.point(0,-.06),e.point(0,.06))))
        self.hood.home=None
        v.camera=(*e.point(1.,-4.),0.,0.)
        v.nearby_walls=SimpleNamespace(contact=lambda *a:None)
        route=block_jobs.Round('Mail route',[block_jobs.Stop(e,'Deliver letters',e.post)],None)
        m=SimpleNamespace(stage=0)
        route.update(m,v)
        self.assertEqual(m.target[1:],e.post)
        self.assertAlmostEqual(e.local(*m.guide[1:])[1],-1.24)

    def test_lookup_and_mailroom(self):
        from pnw import workrooms as wr,work_shifts
        v=self.v
        v.time_mode=0
        self.hood.home=None
        r=self.hood.room=Room('Reading','library',100,80,.6,-.8,4.8,(),0,depth=13.)
        self.hood.doors=[r]
        v.camera=(*r.point(-.47*r.width,r.depth-2.32),math.atan2(-r.nx,-r.nz),0.)
        self.assertTrue(wr.catalog_at(r,v.camera))
        self.assertTrue(v.change_car())
        self.assertIn('500-699',v.photo_hint)
        self.assertIn('800-999',wr.catalog_lookup(v,r,('Poetry',811)))
        r=self.hood.room=replace(r,kind='post_office',depth=11.)
        self.hood.doors=[r]
        v.camera=(*r.point(0,1.),0.,0.)
        job=next(j for j in work_shifts.offers(v,[r],[]) if isinstance(j,wr.BoxClerk))
        self.assertEqual(field_missions.start(v,job),'')
        m=v.career.mission
        wallet=v.wallet
        def use(key,public=False):
            u,d=wr.fixtures(r)[key]
            a,b=r.point(u,d)
            x,z=r.point(u,d-1) if public else wr.stand(r,key)
            v.camera=(x,z,math.atan2(a-x,b-z),0.)
            m.update(v,.1)
            self.assertTrue(v.change_car())
        use('Scale')
        self.assertTrue(job.collected)
        use(job.mail[-1],True)
        use(job.mail[0])
        self.assertEqual(len(job.mail),3)
        for key in reversed(job.mail.copy()):
            self.assertEqual(v.wallet,wallet)
            use(key)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,wallet+job.pay)

    def test_post_office_to_residential_mailboxes(self):
        from pnw import block_jobs,workrooms
        v=self.v
        v.time_mode=0
        self.hood.home=None
        r=self.hood.room=Room('Post','post_office',160,80,.6,-.8,4.8,(),0,depth=11.)
        self.hood.doors=[r]
        v.camera=(*r.point(0,1.),0.,0.)
        homes=[self.e,replace(self.e,x=120,number='123',street='Example Lane',post=(120,90))]
        self.hood.entries[:]=homes
        self.assertIsNone(block_jobs.carrier(r,homes[:1]))
        job=next(j for j in block_jobs.offers(v) if j.name=='Postal carrier')
        self.assertEqual(job.stops[0].point,workrooms.stand(r,'Scale'))
        self.assertEqual(job.stops[1].point,homes[1].post)
        self.assertEqual(field_missions.start(v,job),'')
        m=v.career.mission
        wallet=v.wallet
        self.assertFalse(job.work(m,v))
        for i,stop in enumerate(job.stops):
            if i:
                self.hood.room=None
                self.hood.home=stop.site if stop.site.contains(*stop.point) else None
            self.assertEqual(v.wallet,wallet)
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(job.work(m,v))
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,wallet+job.pay)

    def test_branch_clearance_and_customer_queue(self):
        from pnw import workrooms
        for kind in workrooms.JOBS:
            for width in (2.1,3.6,4.8):
                room=Room('Test',kind,100,80,.6,-.8,width,(),0)
                for key,(u,d) in workrooms.fixtures(room).items():
                    x,z=workrooms.stand(room,key)
                    self.assertLess(math.dist((x,z),room.aisle_clearance(x,z)),.001)
                    a,b=room.point(u,d)
                    self.assertEqual(workrooms.focus(room,(x,z,math.atan2(a-x,b-z),0.)),key)
                if kind!='bank':
                    for t in range(60):
                        customer=room.customer(t,flat)
                        # Visitors never queue against the middle chute or bookcase.
                        self.assertLess(room.local(customer[1],customer[3])[1],1.2)

    def test_branch_jobs_require_correct_items_and_equipment(self):
        from pnw import workrooms,work_shifts
        v=self.v
        v.time_mode=0
        self.hood.home=None
        v.career.earnings=2
        for kind,role in workrooms.JOBS.items():
            with self.subTest(kind=kind):
                r=self.hood.room=Room('Test '+kind,kind,100,80,.6,-.8,4.8,(),0)
                self.hood.doors=[r]
                v.camera=(*r.point(0,1),0.,0.)
                job=next(j for j in work_shifts.offers(v,[r],[]) if isinstance(j,role))
                self.assertEqual(field_missions.start(v,job),'')
                m=v.career.mission
                wallet=v.wallet
                def use(key):
                    self.assertEqual(v.wallet,wallet)
                    x,z=workrooms.stand(r,key)
                    a,b=r.point(*workrooms.fixtures(r)[key])
                    v.camera=(x,z,math.atan2(a-x,b-z),0.)
                    m.update(v,.1)
                    self.assertEqual(workrooms.focus(r,v.camera),key)
                    self.assertTrue(v.change_car())
                if kind=='bank':
                    use('Pay client')
                    use('5')
                    use('Undo')
                    if job.small:use('20')
                    self.assertFalse(job.notes)
                    for _ in range(job.amount//5):use('5')
                    use('Pay client')
                elif kind=='library':
                    for i in range(3):
                        use('Returns')
                        self.assertTrue(job.carrying)
                        n=job.stack[-1][1]
                        correct=next(k for k in workrooms.SECTIONS if int(k[:3])<=n<=int(k[-3:]))
                        use(next(k for k in workrooms.SECTIONS if k!=correct))
                        self.assertTrue(job.carrying)
                        use(correct)
                else:
                    use('Local')
                    for i in range(3):
                        use('Scale')
                        route,pounds=job.parcel()
                        correct='Heavy' if pounds>20 else route
                        use(next(k for k in workrooms.BINS if k!=correct))
                        self.assertEqual(job.batch,i)
                        use(correct)
                self.assertEqual(v.wallet,wallet+job.pay)
                self.assertIsNone(v.career.mission)
                self.assertFalse(job.work(m,v))
                self.assertEqual(job.pay,job.labor._replace(multiplier=2).pay)
                self.assertNotEqual(role(v,r).serial,job.serial)
                for t in range(36):
                    pose=work_shifts.worker(r,t,flat,0)
                    self.assertTrue(r.contains(pose[1],pose[3]))

    def test_desk_shift_requires_attendance_and_clocking_back_in(self):
        from pnw import placements
        v=self.v
        self.hood.home=None
        r=self.hood.room=next(d for d in self.hood.doors if d.kind=='office')
        v.time_mode=0
        job=next(placements.openings(v,r))
        v.camera=(*job.stops[0].point,0.,0.)
        self.assertEqual(field_missions.start(v,job),'')
        m=v.career.mission
        self.assertTrue(v.change_car())
        v.age+=10
        m.update(v,.1)
        v.camera=(*r.point(0,-2),0.,0.)
        v.age+=50
        m.update(v,.1)
        v.camera=(*job.stops[0].point,0.,0.)
        m.update(v,.1)
        self.assertEqual(job.credit,10)
        self.assertTrue(v.change_car())
        v.age+=20
        m.update(v,.1)
        self.assertIsNone(v.career.mission)

    def finish_shift(self,route):
        v=self.v
        self.assertEqual(field_missions.start(v,route),'')
        m=v.career.mission
        wallet=v.wallet
        for stop in route.stops:
            self.assertEqual(v.wallet,wallet)
            self.assertTrue(stop.site.contains(*stop.point))
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(v.change_car())
            if hasattr(route,'activities'):
                v.age+=15
                m.update(v,.1)
                self.assertEqual(v.wallet,wallet)
                v.age+=15
                m.update(v,.1)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,wallet+route.pay)
        self.assertFalse(route.work(m,v))

    def test_street_light_dispatch_on_a_shared_walk_without_doors(self):
        from pnw import block_power,utility_calls,line_crew
        h,v=self.hood,self.v
        h.home=h.room=None
        h.entries=h.doors=[]
        h.lamps=[(100.,0.,82.,7.),(134.,0.,82.,7.)]
        h.foot_routes=[(7,[(90.,85.),(150.,85.)],[0.,60.])]
        v.camera=(118.,83.,0.,0.)
        v.weather=5
        h.solar_lamps={(134.,82.)}
        for v.age in (0,8):utility_calls.storm(v)
        self.assertFalse(block_power.active(v))
        h.solar_lamps.clear()
        v.age=13
        utility_calls.storm(v)
        job=utility_calls.offer(v)
        self.assertEqual(job.stops[1].action,'Check street lighting')
        self.assertEqual(line_crew.landing(job.event),job.stops[0].point)
        self.assertFalse(field_missions.start(v,job))
        m=v.career.mission
        self.assertTrue(list(block_power.actors(v,118.,83.,flat)))
        self.assertFalse(list(m.actors(118.,83.,flat)))
        for stop in job.stops:
            self.assertEqual(stop.point[1],85.)
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(v.change_car())
        self.assertFalse(block_power.active(v))
        self.assertEqual(v.wallet,80+job.pay)
        self.assertFalse(v.street.memory.locals)

    def test_restore_acknowledged_by_checked_household_and_abandon_releases_crew(self):
        from pnw import block_power,utility_calls
        h,v=self.hood,self.v
        h.room=h.home=None
        v.camera=(145.,83.,0.,0.)
        v.age=0
        fault=block_power.trip(v,145.,82.)
        job=utility_calls.offer(v)
        self.assertEqual(job.stops[1].site,self.e)
        self.assertFalse(field_missions.start(v,job))
        v.career.mission.finish(v,False)
        self.assertEqual(fault.remaining(30),90)
        self.assertFalse(v.street.memory.favors)
        self.assertFalse(field_missions.start(v,job))
        for stop in job.stops:
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(v.change_car())
        memory=StreetMemory(v.street.memory.path)
        who=neighbors.address(self.e,0)
        self.assertEqual(memory.locals[who][2],1)
        self.assertIn('line crew',memory.greet(who).text)
        self.assertEqual(v.wallet,80+job.pay)

    def test_storm_dispatch_matches_grid_and_repairs_once(self):
        from pnw import block_power,local_news,utility_calls
        from unittest.mock import patch
        h,v=self.hood,self.v
        h.home=h.room=None
        v.camera=(118.,83.,0.,0.)
        v.age=1
        v.weather=5
        utility_calls.storm(v)
        self.assertFalse(block_power.zone(v)[2])
        v.age=10
        utility_calls.storm(v)
        self.assertTrue(block_power.dark(v,100,100))
        self.assertTrue(block_power.dark(v,160,100))
        self.assertTrue(block_power.dark(v,220,100))  # > 65 m, same line
        self.assertFalse(block_power.dark(v,118,64))  # independent nearby line
        self.assertEqual(next(block_power.actors(v,118,83,flat))[0],80)
        def dispatch():
            return next(job for label,job in field_missions.offers(v).items() if label.startswith('Restore power'))
        call=dispatch()
        from pnw.career import Office
        menu=Office(v)
        menu.missions={call.label():call}
        self.assertIn('3 buildings affected',menu.footer('Missions',0))
        self.assertIn('Storm',str(list(local_news.briefs(v,[call]))))
        self.assertEqual(field_missions.start(v,call),'')
        m=v.career.mission
        pay=v.wallet
        for stop in call.stops:
            self.assertEqual(m.target[1:],stop.point)
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(v.change_car())
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,pay+call.pay)
        self.assertIn('Dispatch closed',menu.footer('Missions',0))
        self.assertFalse(call.work(m,v))
        self.assertIn('Power restored',str(list(local_news.briefs(v,[]))))
        utility_calls.storm(v)
        self.assertFalse(block_power.dark(v,100,100))
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1',POCKET_KID_MODE='1'):
            self.assertFalse(block_power.damage(v,(118,82)))
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1',POCKET_KID_MODE='0'):
            self.assertTrue(block_power.damage(v,(118,82)))
        self.assertTrue(block_power.dark(v,220,100))
        self.assertEqual(field_missions.start(v,call),'Dispatch closed')
        second=dispatch()
        self.assertEqual(field_missions.start(v,second),'')
        v.age+=121
        self.assertTrue(block_power.dark(v,118,82))
        v.age+=180
        v.career.mission.update(v,.1)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,pay+call.pay)
        self.assertFalse(block_power.dark(v,118,82))

    def test_mayhem_mission_uses_same_dispatch_and_skips_solar(self):
        from unittest.mock import patch
        from pnw import utility_calls
        h,v=self.hood,self.v
        v.camera=(118.,83.,0.,0.)
        v.time_mode=2
        h.home=h.room=None
        v.walk_height=flat
        h.utility_sites.extend([(136,82),(148,82)])
        h.lamps=[(119,0,83,8)]
        h.solar_lamps={(119,83)}
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1',POCKET_KID_MODE='1'):
            self.assertEqual(field_missions.start(v,'Blackout'),'Mission unavailable')
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1',POCKET_KID_MODE='0'):
            self.assertEqual(field_missions.start(v,'Blackout'),'')
            m=v.career.mission
            self.assertEqual(set(m.lamps),set(h.utility_sites))
            for point in m.lamps:
                v.camera=(*point,0.,0.)
                m.update(v,2.1)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.outage_cause,'damage')
        self.assertTrue(utility_calls.offer(v).available(v))

    def test_concurrent_dispatches_keep_independent_tickets_and_pay(self):
        from pnw import block_power,utility_calls
        h,v=self.hood,self.v
        h.home=h.room=None
        v.camera=(118.,83.,0.,0.)
        v.age=1
        first=block_power.trip(v,118,82,cause='storm')
        second=block_power.trip(v,144,82,cause='damage')
        self.assertIs(block_power.trip(v,144,82),second)
        self.assertNotEqual(first.crew,second.crew)
        calls=list(utility_calls.offers(v))
        self.assertEqual(len({c.label() for c in calls}),2)
        self.assertEqual(field_missions.start(v,calls[0]),'')
        self.assertTrue(first.circuit.assigned)
        self.assertFalse(second.circuit.assigned)
        v.age+=12
        self.assertEqual(sum(a[0]==67 for a in block_power.actors(v,118,83,flat)),2)
        pay=v.wallet
        for stop in calls[0].stops:
            v.camera=(*stop.point,0.,0.)
            self.assertTrue(v.change_car())
        self.assertEqual(v.wallet,pay+calls[0].pay)
        self.assertFalse(calls[0].available(v))
        self.assertTrue(calls[1].available(v))
        self.assertTrue(block_power.dark(v,100,100))
        v.age=121
        self.assertFalse(block_power.dark(v,100,100))
        self.assertFalse(calls[1].available(v))

    def test_line_crew_drives_pulls_over_walks_and_leaves_after_repair(self):
        from pnw import block_power,line_crew,traffic,utility_calls
        from unittest.mock import patch
        from pnw.vehicle_impact import Body
        h,v=self.hood,self.v
        v.age=0.
        h.home=h.room=None
        v.camera=(118.,83.,0.,0.)
        event=block_power.trip(v,118,82,cause='storm')
        job=utility_calls.offer(v)
        self.assertEqual(field_missions.start(v,job),'')
        m=v.career.mission
        v.camera=(*job.stops[0].point,0,0)
        x,z=line_crew.landing(event)
        route=traffic.make_route([(x-86,z+10),(x+95,z+10)],local=True)
        v.traffic.network={8:route}
        v.traffic.by_cell={cell:[8] for cell in route[2]}
        def tick(observer=None):
            v.age+=.1
            bodies=[]
            line_crew.advance(v,v.age,.1,flat,(),bodies,observer)
            return bodies
        with patch('pnw.inland_water.wet',return_value=False):
            truck,=tick()
        self.assertFalse(job.work(m,v))
        self.assertIn(truck,[b for _,b in v.service_bodies(truck.x,truck.z,3)])
        self.assertTrue(any(a[0]==5 for a in block_power.actors(v,truck.x,truck.z,flat)))
        blocker=Body(truck.x+4,truck.z,truck.heading,0,0,0,1200,2.,1.,elevation=50.)
        self.assertEqual(tick(blocker)[0],truck)
        crew=v.crew_runs[event]
        steps=set()
        for i in range(180):
            tick()
            if crew.worker():steps.add(crew.worker()[:2])
        self.assertGreater(len(steps),12)
        self.assertTrue(crew.arrived())
        self.assertAlmostEqual(crew.truck.x,x)
        self.assertGreater(abs(crew.truck.z-truck.z),3)
        self.assertTrue(job.work(m,v))
        block_power.restore(v,event)
        tick()
        self.assertTrue(crew.departing)
        for i in range(200):tick()
        self.assertFalse(v.crew_runs)

    def test_dispatch_lights_follow_stop_and_beacon_without_switching_off_headlights(self):
        from pnw import block_power,line_crew,traffic
        road=traffic.make_route([(0.,100.),(180.,100.)],local=True)
        run=line_crew.Visit(road,120.,20.,(120.,90.))
        self.v.crew_runs[object()]=run
        def frame(age,lights=True):
            self.v.age=age
            run.truck=run.pose(run.at,flat)
            x,z=run.truck.x,run.truck.z
            actor=next(block_power.actors(self.v,x,z,flat,lights))
            beams,fixtures=[],[]
            line_crew.truck_lights([*actor,.1,0.],x,z,beams,fixtures)
            return beams,fixtures
        self.assertEqual(frame(.75,False),([],[]))
        approach,lights=frame(.25)
        self.assertEqual(lights[3::4],[-.875,-.9375])
        self.assertAlmostEqual(approach[0],run.truck.x+2.18)
        self.assertAlmostEqual(approach[6],.1)
        run.at=run.stop
        beam,flash=frame(.25)
        self.assertEqual(flash[3::4],[.75,-.875,-.9375])
        self.assertLess(flash[2],run.truck.z)  # curb side heading east
        steady,lights=frame(.75)
        self.assertEqual(beam,steady)
        self.assertEqual(lights[3::4],[.75,-.9375])

    def test_dispatch_shares_light_limits_and_skips_unrelated_vans(self):
        from pnw.line_crew import truck_lights
        player=[0.]*8
        beams=player+[55.]*24
        fixtures=[1.]*28
        def van(service,z):return [5,0,0,z,0,(service<<14)|8192|14,2,0,0]
        truck_lights(van(1,1)+van(2,2)+van(3,150),0,0,beams,fixtures)
        self.assertEqual(beams,player+[55.]*24)
        self.assertEqual(fixtures,[1.]*28)
        truck_lights(van(3,25)+van(3,10),0,0,beams,fixtures)
        self.assertEqual(len(beams),32)
        self.assertEqual(beams[:24],player+[55.]*16)
        self.assertAlmostEqual(beams[-6],12.18)
        self.assertEqual(len(fixtures),32)
        self.assertEqual(fixtures[-1],.75)

    def test_crew_keeps_up_with_batched_walking_without_skipping_obstacles(self):
        from pnw import block_power,line_crew,traffic
        from pnw.vehicle_impact import Body
        v=self.v
        v.age=0.
        event=block_power.trip(v,118,82,cause='storm')
        road=traffic.make_route([(0.,100.),(180.,100.)],local=True)
        run=line_crew.Visit(road,120.,20.,(120.,90.),last=0.)
        run.truck=run.pose(run.at,flat)
        v.crew_runs[event]=run
        v.age=1.5
        line_crew.advance(v,v.age,.15,flat,(),[],None)
        self.assertAlmostEqual(run.at,32.)
        walker=Body(38.,run.truck.z,0.,0,0,0,75,.32,.32,elevation=50.)
        v.age=3.
        line_crew.advance(v,v.age,.15,flat,(),[],walker)
        self.assertGreater(run.at,32.)
        self.assertLess(run.at,35.)
        self.assertGreater(run.blocked,0.)

    def test_no_crew_truck_on_motorway_or_bridge(self):
        from pnw import line_crew,traffic
        for motorway in (True,False):
            points=[(0.,40.),(180.,40.)]
            road=traffic.make_route(points,motorway=motorway,decks=None if motorway else {tuple(points):4})
            roads=SimpleNamespace(network={1:road},by_cell={(0,0):[1]})
            self.assertIsNone(line_crew.approach(roads,(96.,30.),flat,(),[]))

    def test_generator_loss_disables_district_kiosk_but_preserves_staffed_lane(self):
        from pnw import block_power,shop_floor,local_news
        h,v=self.hood,self.v
        v.age=0
        exchange=Room('Exchange','office',160,95,0,-1,4,(),0,category='telecom=exchange')
        h.doors=[exchange,replace(exchange,x=220,form='hospital',category='amenity=hospital')]
        market=Room('Grocer','market',360,370,0,-1,6,(),0,form='grocery',depth=9)
        lane,_,kiosk,_=shop_floor.lanes(market)
        event=block_power.trip(v,118,82,cause='storm')
        self.assertTrue(block_power.dark(v,100,100))
        self.assertTrue(event.circuit.dark(160,100))
        self.assertFalse(block_power.dark(v,160,100))
        self.assertFalse(block_power.dark(v,220,100))
        self.assertIn('Generator on',str(list(local_news.briefs(v,[]))))
        h.doors=[]
        v.camera=(*market.point(kiosk[0],1.52),0,0)
        self.assertEqual(market.register(v),'Self checkout')
        v.age=block_power.RESERVE
        self.assertTrue(block_power.dark(v,160,100))
        self.assertFalse(block_power.dark(v,360,370))
        self.assertTrue(block_power.offline(v,360,370))
        self.assertFalse(block_power.offline(v,550,370))
        self.assertEqual(market.register(v),'Lane closed')
        v.camera=(*market.point(lane[0],1.52),0,0)
        self.assertEqual(market.register(v),'Checkout 1')
        block_power.restore(v,event)
        v.camera=(*market.point(kiosk[0],1.52),0,0)
        self.assertEqual(market.register(v),'Self checkout')

    def test_storm_visits_independent_sections_with_separate_deadlines(self):
        from pnw import block_power,utility_calls
        h,v=self.hood,self.v
        h.home=h.room=None
        h.wires.append(((80,158),(235,158)))
        h.utility_sites.append((118,158))
        h.premises.extend([(x,z+700,ring) for x,z,ring in h.premises])
        h.doors.extend([Room('Store','retail',x,170,0,-1,4,(),0) for x in (100,160)])
        v.camera=(118.,83.,0.,0.)
        v.weather=5
        for age in (0,8,43):
            v.age=age
            utility_calls.storm(v)
        one,two=block_power.active(v)
        self.assertFalse(one.circuit.cut & two.circuit.cut)
        self.assertTrue(block_power.dark(v,100,170))
        v.age=130
        utility_calls.storm(v)
        self.assertEqual(block_power.active(v),(two,))
        self.assertFalse(block_power.dark(v,100,100))
        self.assertTrue(block_power.dark(v,100,170))

    def test_crossing_wires_and_independent_lighting(self):
        from pnw import service_grid,postal
        from types import SimpleNamespace
        hood=SimpleNamespace(wires=[((0,0),(90,0)),((90,0),(120,0)),((60,-24),(60,24))],
                             lamps=[(117,0,0,7),(60,0,10,7),(30,0,0,7)],solar_lamps={(30,0)})
        c=service_grid.Circuit(hood,(0,0))
        self.assertTrue(c.dark(117,0))
        self.assertFalse(c.dark(60,10))
        self.assertFalse(c.dark(30,0))
        e=self.e
        f=[(e.x+i,52,e.z,k) for i,k in enumerate((postal.PORCH,postal.MOTION,postal.PATH,postal.UPLIGHT))]
        self.hood.entries=[replace(e,fixtures=f)]
        lights=postal.exterior_lights(self.v,e.x,e.z,8,{(x,z) for x,_,z,_ in f})
        self.assertEqual([r[-1] for r in lights],[postal.PATH,postal.UPLIGHT])

    def test_utility_job_edition_and_recovery(self):
        from unittest.mock import patch
        from pnw import block_power,local_news,work_shifts
        from pnw.street_memory import Report
        room=Room('Test depot','warehouse',102,82,0,-1,4,(),0)
        v=self.v
        self.hood.room=room
        self.hood.home=None
        v.camera=(*room.point(0,1),0.,0.)
        def offers():
            return {j.name:j for j in work_shifts.offers(v,[room],[])}
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1',POCKET_KID_MODE='1'):
            self.assertNotIn('AI blackout',offers())
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1',POCKET_KID_MODE='0'):
            self.finish_shift(offers()['AI blackout'])
            self.assertNotIn('AI blackout',offers())
        self.assertTrue(block_power.dark(v,102,82))
        v.street.memory.news['a']=Report('wreck',(103,0,82),v.age)
        v.street.memory.news['b']=Report('tow',(103,0,82),v.age,False)
        v.street.memory.news['c']=Report('tow',(103,0,882),v.age)
        def issue():return str(list(local_news.briefs(v,offers().values())))
        self.assertIn('collision',issue())
        self.assertNotIn('Tow truck',issue())
        self.assertIn('offline',issue())
        self.finish_shift(offers()['Utility shift'])
        self.assertFalse(block_power.dark(v,102,82))
        block_power.trip(v,102,82)
        self.assertIn('Block without power',issue())
        self.assertNotIn('offline',issue())
        v.age+=200
        self.assertNotIn('collision',issue())
        self.assertNotIn('offline',issue())

    def test_parcel_hover_requires_pilot_and_pays_once(self):
        from pnw import parcel_flight
        room=Room('Test depot','warehouse',129,82,0,-1,4,(),0)
        v=self.v
        self.hood.room=room
        self.hood.home=None
        v.walk_height=flat
        v.terrain_height=flat
        v.camera=(*room.point(0,1),0.,0.)
        route=parcel_flight.offer(room,[self.e])
        self.assertEqual(field_missions.start(v,route),'')
        m=v.career.mission
        v.camera=(*route.stops[0].point,0.,0.)
        self.assertTrue(route.work(m,v))
        v.camera=(*route.stops[1].point,0.,0.)
        self.assertTrue(route.work(m,v))
        self.assertTrue(v.scout)
        v.scout.action(v,'recall')
        route.update(m,v)
        self.assertEqual(m.stage,1)
        self.assertTrue(route.work(m,v))
        self.assertFalse(route.work(m,v))
        v.scout.x,v.scout.z=route.stops[2].point
        v.scout.y=54
        v.scout.pitch=1.5
        route.update(m,v)
        self.assertEqual(v.wallet,80)
        v.age+=1.5
        route.update(m,v)
        self.assertIsNone(v.scout)
        self.assertEqual(v.wallet,80+route.pay)
        self.assertEqual(v.street.memory.deliveries(room),1)
        self.assertIsNone(v.career.mission)
        self.assertFalse(route.work(m,v))

    def test_newspaper_counter_and_local_shift_progression(self):
        from pnw import classifieds,service_work
        v=self.v
        v.career.open_mode=False
        v.time_mode=0
        cafe=Room('Harbor Coffee','cafe',142,82,0,-1,3,(),0)
        self.hood.room=cafe
        self.hood.home=None
        self.hood.doors=[cafe]
        v.camera=(*cafe.point(classifieds.rack(cafe),-1.1),0.,0.)
        self.assertTrue(v.change_car())
        paper=v.notebook
        v.wallet=0
        self.assertTrue(self.press(paper,'Buy newspaper'))
        self.assertFalse(v.newspaper)
        v.wallet=8
        self.assertTrue(self.press(paper,'Buy newspaper'))
        self.assertEqual(v.wallet,7)
        self.assertTrue(v.newspaper)
        self.assertTrue(self.press(paper,'Help wanted'))
        self.assertFalse(self.press(paper,'Barista'))
        m=v.career.mission
        self.assertFalse(m.route.work(m,v))
        m.finish(v,False)
        self.assertEqual(service_work.standing(v,cafe),(0,None))
        v.notebook=None
        v.change_car()
        self.assertEqual(v.notebook.lines(80)[0],'Neighborhood Post')
        self.assertEqual(v.wallet,7)
        v.camera=(*cafe.point(0,1),0.,0.)
        who=neighbors.settle(v,self.e,0)
        neighbors.bond(v,who)
        menu=CounterMenu(v,cafe)
        self.assertTrue(self.press(menu,'Ask about work'))
        self.assertTrue(v.notebook.lines(80)[1].startswith('Barista'))
        v.notebook=None
        route,=service_work.offers(v,cafe)
        self.finish_shift(route)
        v.street.memory=StreetMemory(v.street.memory.path)
        self.assertEqual(service_work.standing(v,cafe),(1,who))
        _,cover=service_work.offers(v,cafe)
        self.assertIn(neighbors.resident(who).name,cover.name)
        v.time_mode=2
        self.assertEqual(len(list(service_work.offers(v,cafe))),1)
        v.time_mode=0
        for i in range(3):self.finish_shift(cover)
        base,cover,lead=service_work.offers(v,cafe)
        self.assertGreater(lead.pay,cover.pay)
        self.assertGreater(cover.pay,base.pay)
        self.assertEqual(service_work.standing(v,replace(cafe,x=161)),(0,None))

    def test_all_catalog_roles_bind_to_reachable_stations(self):
        from pnw import service_work,occupations
        v=self.v
        v.career.open_mode=True
        self.hood.home=None
        seen=set()
        for kind in sorted(service_work.PLACES):
            r=Room('Test',kind,146,85,.6,-.8,2.1,(),0)
            self.assertFalse(list(service_work.offers(v,replace(r,width=1.8))))
            self.hood.room=r
            for job in service_work.offers(v,r):
                seen.add((job.occupation,job.name,kind))
                for i,stop in enumerate(job.stops):
                    self.assertLess(math.dist(stop.point,r.constrain(*stop.point)),.01)
                    self.assertFalse(list(job.props(i,r.x,r.z,flat,None)))
                    list(job.props(i,r.x,r.z,flat,r))
                self.finish_shift(job)
        for code,name,places,keys in occupations.ROLES:
            self.assertTrue(set(keys)<=service_work.ACTIONS.keys())
            for kind in places:self.assertIn((code,name,kind),seen)

    def test_pay_is_for_labor_minutes_once_per_job(self):
        from pnw import block_jobs
        from pnw.professions import Labor
        rate=Labor('41-2011.00',30)
        self.assertEqual(rate.label(),'$15.81/h · 30 min')
        self.assertEqual(rate.pay,8)
        self.assertEqual(Labor(rate.code,60).pay,16)
        stops=[block_jobs.Stop(None,'Scan',(0.,i*400.)) for i in range(8)]
        for count in (1,8):
            self.assertEqual(block_jobs.Round('Checkout',stops[:count],rate).pay,8)
        self.assertEqual(block_jobs.Round('Training',stops,None).pay,0)

    def test_counter_shifts_match_employee_stations_and_pay_once(self):
        from pnw import counter_trades,work_shifts
        v=self.v
        self.hood.home=None
        v.time_mode=0
        for n,(kind,job) in enumerate(counter_trades.TICKETS.items()):
            with self.subTest(kind=kind):
                room=self.hood.room=Room('Test '+kind,kind,100+n*10,80,0,1,4.8,(),0)
                self.hood.doors=[room]
                v.camera=(*room.point(0,1),0.,0.)
                route=next(r for r in work_shifts.offers(v,[room],[]) if isinstance(r,counter_trades.CounterShift))
                self.assertEqual(field_missions.start(v,route),'')
                m=v.career.mission
                wallet=v.wallet
                for i,stop in enumerate(route.stops):
                    pose=work_shifts.worker(room,i*10,flat,0)
                    prop=counter_trades.item(room,flat,work_shifts.station_index(i*10,0,len(job.steps)))
                    self.assertAlmostEqual(room.local(prop[1],prop[3])[0],room.local(*stop.point)[0])
                    self.assertEqual((pose[1],pose[3]),stop.point)
                    self.assertEqual(pose[5],12.5)
                    self.assertEqual(tuple(route.props(i,0,0,flat,room)),(prop,))
                    self.assertEqual(v.wallet,wallet)
                    v.camera=(*stop.point,0.,0.)
                    self.assertTrue(v.change_car())
                    v.age+=2.5
                    m.update(v,.1)
                self.assertIsNone(v.career.mission)
                self.assertFalse(route.work(m,v))
                self.assertEqual(v.wallet,wallet+job.labor.quote(v).pay)
                self.assertEqual(v.street.memory.shifts[neighbors.business(room)],1)

    def test_clocking_out_mid_task_pauses_counter_shift_until_reopened(self):
        from pnw.counter_trades import CounterShift
        v=self.v
        self.hood.home=None
        room=self.hood.room=Room('Branch','gallery',100,80,0,1,4.8,(),0,hours='Mo 11:00-15:00')
        route=CounterShift(room)
        v.camera=(*route.stops[0].point,0.,0.)
        v.time_mode=1
        self.assertEqual(field_missions.start(v,route),'Dispatch closed')
        v.time_mode=0
        self.assertEqual(field_missions.start(v,route),'')
        m=v.career.mission
        self.assertTrue(route.work(m,v))
        v.time_mode=1
        v.age+=3
        m.update(v,.1)
        self.assertEqual(m.stage,0)
        self.assertIsNone(route.started)
        self.assertFalse(route.work(m,v))
        v.time_mode=0
        self.assertTrue(route.work(m,v))
        v.age+=3
        m.update(v,.1)
        self.assertEqual(m.stage,1)

    def test_office_all_occupations_have_completable_shifts(self):
        from pnw import placements,professions
        v=self.v
        v.career.open_mode=False
        path=v.street.memory.path
        v.street.memory.path=None
        v.career.path=None
        self.hood.home=None
        room=self.hood.room=Room('Staffing','office',140,85,.6,-.8,2.1,(),0)
        jobs=professions.catalog()
        self.assertEqual(len(jobs),1016)
        self.assertEqual(len(placements.fields()),23)
        self.assertEqual({j.code for group in placements.fields().values() for j in group},jobs.keys())
        self.assertEqual(jobs['41-2011.00'].cents,(1381,1581,1747))
        self.assertEqual(jobs['11-1031.00'].source,'11-0000')
        self.assertEqual(jobs['55-1011.00'].source,'00-0000')
        series=set()
        for job in jobs.values():
            self.assertTrue(0<job.cents[0]<=job.cents[1]<=job.cents[2])
            shift=placements.Placement(v,room,job)
            self.assertEqual(shift.tier,0)
            series.add(shift.activities)
            for stop in shift.stops:
                self.assertLess(math.dist(stop.point,room.constrain(*stop.point)),.01)
            self.finish_shift(shift)
        self.assertGreater(len(series),100)
        v.street.memory.path=path
        v.street.memory.save()
        self.assertEqual(StreetMemory(path).experience,dict.fromkeys(jobs,1))

    def test_office_browser_assignment_and_pay_tiers(self):
        from pnw import placements,professions
        from pnw.street_dialogue import prompt,LOCAL
        v=self.v
        v.time_mode=0
        v.career.open_mode=False
        room=next(d for d in self.hood.doors if d.kind=='office')
        self.hood.doors=[room]
        who=neighbors.settle(v,self.e,0)
        code=v.street.memory.professions[who]
        self.assertIn(professions.catalog()[code],professions.pool('office'))
        self.assertEqual(next(placements.openings(v,room)).occupation,code)
        person=neighbors.resident(who,code)
        self.assertIn(person.work,prompt(who,LOCAL['workday'],0,False,'work',None,'',code=code))
        self.assertGreater(len({neighbors.resident(f'{i:024x}').work for i in range(100)}),40)
        self.hood.home=None
        self.hood.room=room
        v.camera=(*room.point(0,1),0.,0.)
        self.press(CounterMenu(v,room),'Ask about work')
        paper=v.notebook
        self.press(paper,'Browse all fields')
        self.press(paper,'Next page')
        self.press(paper,'Science')
        self.assertFalse(paper.activate_row(1))
        m=v.career.mission
        job=professions.catalog()[m.route.occupation]
        self.assertEqual(job.code[:2],'19')
        v.age+=900
        v.camera=(*room.point(0,2.9),0.,0.)
        self.hood.room=replace(room,name='Other office',x=room.x+60)
        self.assertFalse(m.route.work(m,v))
        m.finish(v,False)
        self.assertNotIn(job.code,v.street.memory.experience)
        self.hood.room=room
        v.notebook=None
        for tier in (0,0,1,1,2):
            shift=placements.Placement(v,room,job)
            self.assertEqual(shift.tier,tier)
            self.finish_shift(shift)
            v.street.memory=StreetMemory(v.street.memory.path)
            self.assertEqual(v.street.memory.professions[who],code)
        self.assertGreater(shift.pay,m.pay)
        v.career.open_mode=True
        self.assertEqual(placements.Placement(v,room,professions.catalog()[code]).tier,2)

    def test_training_certificate_and_open_mode(self):
        from pnw import work_shifts
        from pnw.career import Career
        from pnw.storefronts import style
        v=self.v
        v.career.open_mode=False
        v.career.path=v.street.memory.path.with_name('career.json')
        self.hood.home=None
        school=Room('College',style('amenity=college'),120,80,0,-1,3,(),0)
        depot=replace(school,x=134,kind='warehouse',name='Depot')
        clothes=replace(school,x=170,kind=style('shop=clothes'),name='Denim')
        def jobs(room):
            return {job.name:job for job in work_shifts.offers(v,[room],[])}
        self.assertNotIn('Robot technician',jobs(depot))
        trainee=jobs(depot)['Robot technician · trainee']
        self.hood.room=school
        self.finish_shift(jobs(school)['Repair class'])
        v.career=Career()
        v.career.load(v,v.street.memory.path.with_name('career.json'))
        self.assertTrue(v.career.repair_certificate)
        self.assertGreater(jobs(depot)['Robot technician'].pay,trainee.pay)
        self.assertFalse(jobs(school))
        v.career.repair_certificate=False
        v.career.open_mode=True
        self.assertIn('Robot technician',jobs(depot))
        self.assertIn('Shift lead',jobs(clothes))
        self.assertFalse(v.career.repair_certificate)
        self.hood.room=clothes
        self.finish_shift(jobs(clothes)['Clothing assistant'])
        self.hood.room=depot
        self.finish_shift(trainee)
        self.assertTrue(v.career.repair_certificate)

    def test_warehouse_counter_shifts_and_driver(self):
        from pnw import work_shifts
        from pnw.outings import StreetRide
        v,e=self.v,self.e
        with sqlite3.connect(self.hood.scenery_path) as db:
            row=[7.,[[-120,-60],[120,-60],[120,60],[-120,60]],1840,980,True,dict(use='warehouse')]
            db.execute("insert into features values(0,0,'building',?)",(zlib.compress(json.dumps(row).encode()),))
        self.hood.loaded_key=None
        self.hood.update(184,91,flat,on_foot=True)
        room=next(r for r in self.hood.doors if r.kind=='warehouse')
        self.hood.update(*room.point(0,-1),flat,on_foot=True)
        self.assertEqual(self.hood.room,room)
        self.assertEqual(len(work_shifts.shifts(room)),3)
        positions={work_shifts.worker(room,i,flat,0)[1:4:2] for i in range(40)}
        self.assertTrue(all(room.contains(*p) for p in positions))
        self.assertTrue(all(work_shifts.station(room,i) in positions for i in (-1,0,1)))
        v.camera=(*room.point(0,1),0.,0.)
        for role in ('Robot technician','Parcel sorter','Parcel driver'):
            menu=CounterMenu(v,room)
            self.assertFalse(self.press(menu,role))
            m=v.career.mission
            for stop in m.route.stops:
                if stop.outside:break
                v.camera=(*room.point(0,.9),0.,0.)
                self.assertFalse(m.route.work(m,v))
                v.camera=(*stop.point,0.,0.)
                self.assertTrue(v.change_car())
        self.assertEqual(v.street.memory.deliveries(room),0)
        self.hood.room=None
        v.terrain_height=v.walk_height=flat
        v.camera=(*room.point(0,-3),0.,0.)
        self.assertFalse(m.route.work(m,v))
        car=StreetRide('car')
        car.x,car.z=v.camera[:2]
        car.parked_at=1.
        v.parked_cars.append(car)
        self.assertTrue(m.route.work(m,v))
        self.hood.update(*e.point(0,-1),flat,on_foot=True)
        self.place(0,.82)
        v.apartment=((e.x,e.z),m.route.stops[-1].level)
        self.assertFalse(m.route.work(m,v))
        car.x,car.z=e.point(0,-6)
        self.assertFalse(m.route.work(m,v))
        car.parked_at=12.
        self.assertTrue(m.route.work(m,v))
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.street.memory.deliveries(room),1)

    def test_generated_path_jobs_and_cleaning_shift(self):
        from pnw import block_jobs
        v,e=self.v,self.e
        self.hood.doors=[Room('Laundry','cleaners',145,81,0,-1,3,(),0)]
        before={r.name for r in block_jobs.offers(v)}
        self.assertIn('Dry cleaning delivery',before)
        self.assertNotIn('Dog walking',before)
        a,b=e.point(0,-6)
        line=((a,b),(a+20,b),(a+20,b-40))
        self.hood.foot_routes=((9,line,(0,20,60)),)
        routes={r.name:r for r in block_jobs.offers(v)}
        for name in ('Sidewalk cleanup','Dog walking'):
            route=routes[name]
            self.assertEqual(field_missions.start(v,route),'')
            m=v.career.mission
            for i,stop in enumerate(route.stops):
                v.camera=(*stop.point,0.,0.)
                if i and name=='Dog walking':self.assertEqual(route.dog(m,v,flat)[0],7)
                if name=='Sidewalk cleanup':
                    self.assertEqual(len(list(m.actors(a,b,flat))),3-i)
                self.assertTrue(m.route.work(m,v))
            self.assertIsNone(v.career.mission)
