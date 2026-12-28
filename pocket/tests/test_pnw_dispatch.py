"""A fictional block with two homes, a right-angle path and a small depot."""
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import repair_bay,civic_dispatch,civic_life,parcel_flight,professions,weather,work_shifts
from pnw.shop_rooms import Room
from pnw.home_interior import Entry
from pnw.storefronts import Frontages,style


def flat(x,z):return 0.


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.homes=[Entry(x,0,0,1,0,0,8,4,0,post=(x,1),bins=(x+2,3),bed=(x-2,2)) for x in (0,24)]
        self.depot=Room('Test depot','warehouse',-20,0,0,1,4,(),0)
        self.hood=SimpleNamespace(entries=self.homes,doors=[self.depot],
                                  foot_routes=[(1,[(0,3),(9,3),(9,6),(24,6)])])
        self.v=SimpleNamespace(age=0,time_mode=0,weather=0,neighborhood=self.hood)

    def test_event_worker_reuses_process_and_discards_late_results(self):
        d=civic_life.Dispatch()
        def shutdown():
            d.close()
            d.pool.shutdown(wait=True)
            if d.child:self.assertIsNotNone(d.child.poll())
        self.addCleanup(shutdown)
        v=self.v
        self.assertEqual(d.poll(v,0,0),{})
        first=d.pending.result(timeout=5)
        self.assertIn('garden',first)
        self.assertIn([9,6],first['mail'])
        self.assertIn('drone',first)
        child=d.child
        v.weather=6
        self.assertEqual(d.poll(v,0,0),{})
        d.pending.result(timeout=5)
        work=d.poll(v,0,0)
        self.assertIs(d.child,child)
        self.assertIn('shovel',work)
        self.assertNotIn('garden',work)
        self.assertIn('plow',work)
        self.assertIs(work,d.poll(v,1,0))
        self.assertIsNone(d.pending)
        v.time_mode=2
        d.poll(v,0,0)
        d.pending.result(timeout=5)
        self.assertEqual(set(d.poll(v,0,0)),{'shovel','plow'})
        v.weather=0
        self.hood.entries=[]
        self.assertFalse(d.poll(v,0,0))
        self.assertIsNone(d.pending)

    def test_gardener_faces_planter_and_saves_water_in_rain(self):
        v=self.v
        v.dispatch=SimpleNamespace(poll=lambda *_:{'garden':((1.,2.),(2.,2.))})
        worker,tool=civic_life.outdoors(v,0,0,flat)
        self.assertAlmostEqual(worker[4],90.)
        self.assertEqual(tool[6],5)
        v.weather=2
        self.assertEqual(list(civic_life.outdoors(v,0,0,flat))[1][6],4)
        v.career=SimpleNamespace(mission=SimpleNamespace(route=SimpleNamespace(home=SimpleNamespace(bed=(2.,2.)))))
        self.assertFalse(list(civic_life.outdoors(v,0,0,flat)))

    def test_shift_and_connected_route(self):
        args=civic_life.snapshot(self.homes,[self.depot],self.hood.foot_routes,0,0,False,6)
        plan=civic_dispatch.plan(*args)
        self.assertEqual(set(plan),{'paper'})
        self.assertEqual(civic_life.commute(plan['paper'],0)[:2],(0,2))
        self.assertAlmostEqual(civic_life.commute(plan['paper'],9)[0],9.)
        self.assertFalse(civic_dispatch.plan(args[0],args[1],[],False,6))
        self.assertIsNone(parcel_flight.offer(self.depot,[Entry(500,0,0,1,0,0,8,4,0)]))

    def test_driveway_connects_setback_home_to_van_and_carrier(self):
        walk=((0.,3.),(0.,15.))
        homes=[((0.,2.),(1.,0.),(),(),walk)]
        plan=civic_dispatch.plan(homes,[],[],False,12)
        self.assertEqual(plan['parcels'],[walk[-1]])
        self.assertEqual(plan['mail'],walk)

    def test_curb_stop_expires_and_ignores_opposite_side(self):
        fleet=civic_life.CurbService()
        work={'bins':[(5,6)],'parcels':[(4,6)],'plow':True}
        def check(z,t,identity=2,kind=5,yaw=0,signals=()):
            fleet.begin(work,t)
            return fleet.approach('truck',identity,kind,0,z,yaw,t,0,signals)
        self.assertEqual(check(6,0,yaw=math.pi),math.inf)
        self.assertEqual(check(6,0,signals=[(3,5)]),math.inf)
        self.assertEqual(check(0,0,3,17),6.)
        self.assertTrue(0<check(0,0)<7)
        self.assertEqual(check(6,1),0)
        self.assertEqual(check(6,5),0)
        self.assertEqual(list(fleet.actors(2,0,6,0,flat))[1][5],1)
        self.assertEqual(check(6,7),math.inf)
        self.assertFalse(fleet.handoff)
        self.assertEqual(check(6,8,3),0)
        self.assertEqual(len(list(fleet.actors(3,0,6,0,flat))),2)
        self.assertEqual(check(6,105),0)
        self.assertEqual(len(fleet.done),1)

    def test_workplaces(self):
        codes=set()
        for k in (*professions.STAFF,'retail'):
            self.assertTrue(professions.pool(k),k)
            codes.update(j.code for j in professions.pool(k))
        for tag in professions.SPECIALTIES:
            self.assertTrue(style(tag),tag)
            jobs=professions.pool(style(tag),tag)
            self.assertTrue(jobs,tag)
            codes.update(j.code for j in jobs)
        self.assertEqual(len(codes),789)
        doors=[]
        sites=Frontages()
        sites.add(5,.1,'Law firm','office=lawyer')
        sites.draw([(0,0),(10,0),(10,12),(0,12)],flat,lambda *a:None,False,doors)
        self.assertEqual(doors[0].category,'office=lawyer')
        self.assertTrue(professions.profession('ca','office',doors[0].category).code.startswith('23-'))
        for kind in ('cafe','clothing','office','factory','farm','school'):
            room=Room('Test',kind,0,0,0,1,4,(),0)
            points={work_shifts.worker(room,i,flat,7)[1:4:2] for i in range(60)}
            self.assertGreater(len(points),4)
            self.assertTrue(all(room.contains(*p) for p in points))

    def test_garage_customer_lift_and_clearance(self):
        for width,bay in ((4,False),(4.8,True)):
            doors=[]
            sites=Frontages()
            sites.add(width,.1,'Repair','shop=car_repair')
            sites.draw([(0,0),(width*2.3,0),(width*2.3,12),(0,12)],flat,lambda *a:None,False,doors)
            room=doors[0]
            self.assertEqual(room.service_bay,bay)
            if not bay:continue
            def poses(t):return list(repair_bay.actors(room,t-round(room.x),flat,room.walker(t,flat),True))
            self.assertEqual([p[0] for p in poses(7)],[79,0,0])
            self.assertGreater(poses(7)[0][5],poses(0)[0][5])
            self.assertNotEqual(poses(7)[1][3],poses(23)[1][3])
            car=poses(0)[0][1:4:2]
            self.assertNotEqual(car,room.aisle_clearance(*car))

    def test_weather_matches_forecast(self):
        v=self.v
        v.season=2
        v.age=119
        weather.cycle_weather(v,-1)
        self.assertTrue(v.auto_weather)
        self.assertEqual(v.weather,3)
        self.assertIn('Snow flurries in 1s',weather.forecast(v))
        self.assertEqual(weather.front(v.season,120),6)
        weather.cycle_weather(v,1)
        self.assertFalse(v.auto_weather)
        self.assertEqual(v.weather,0)
