"""Walk through the actual street and ward meshes using analogue stick input."""
import math
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch
import unittest

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/p) for p in ('graphics','shell','shell/apps/surface-renderer','shell/apps/landscape-lab')]
from app import SurfaceRoom
from geometry import HeightField,Vec
from pnw import emergency_room as er,local_news
from pnw.scene import RainierView
from pnw.regional_scenery import Neighborhood
from pnw.shop_rooms import Room
from pnw.vehicle_impact import StreetObstacles


class WalkJobs(unittest.TestCase):
    def setUp(self):
        self.time=0.
        self.view=v=RainierView(SimpleNamespace())
        v.regional=True
        v.outing='market'
        v.world=(HeightField(3,3,Vec(0,0,0),128.,128.,(50.,)*9),Vec(0,0,0))
        v.neighborhood=h=Neighborhood()
        self.addCleanup(h.close)
        v.career.path=v.street.memory.path=None
        self.room=r=Room('Cedar Hospital','health',100.,100.,0.,-1.,4.,(),0.,form='hospital',depth=9.,level=50.)
        h.room=r
        h.doors=[r]
        mesh=[]
        def face(points,color,material=0):
            for point in points:mesh.extend((*point,*color,material))
        r.render(v.terrain_height,face)
        v.nearby_walls=StreetObstacles(mesh,len(mesh)//7)
        owner=self.owner=SimpleNamespace(started=0.,paused_total=0.,clock=lambda:self.time,
            x=100.,z=95.,yaw=0.,pitch=0.,cancel_keys=lambda:None,portal=False,rift=False,
            outdoors=True,movement_bounds=v.movement_bounds)
        owner._translate=lambda f,s,d:SurfaceRoom._translate(owner,f,s,d*v.pace)
        v.pause_owner=owner
        v.poll(owner)
        self.rounds=[]

    def walk(self,point):
        v=self.view
        for _ in range(180):
            x,z=v.camera[:2]
            gap=math.dist((x,z),point)
            if gap<.25:return
            v.pad_sticks=((point[0]-x)/gap,(z-point[1])/gap,0.,0.)
            self.time+=.08
            v.poll(self.owner)
            self.assertLess(math.dist((x,z),v.camera[:2]),.4)
            poses=list(er.actors(v,self.room,v.walk_height,None))
            v.foot_contacts.update(poses,v.age,v.camera[:2],v.walk_height,[v.nearby_walls],v.traffic,None)
            self.rounds.append(poses[0][1:4:2])
        self.fail((v.camera,point))

    def accept(self,name):
        v=self.view
        v.pause_game()
        for choice in ('Missions',name):
            menu=v.notebook
            for _ in menu.rows():
                if menu.rows()[menu.selected].startswith(choice):break
                v.controller_button(12)
            else:self.fail(menu.rows())
            v.controller_button(0)
        self.assertEqual(v.career.mission.name,name)
        return v.career.mission

    def test_porter_walks_from_street_to_triage_and_both_bays(self):
        v,r=self.view,self.room
        before=v.wallet
        m=self.accept('Hospital porter')
        self.walk(r.point(0,1.))
        for i,stop in enumerate(m.route.stops):
            if i==1:self.walk(r.point(0,1.))
            if i==3:self.walk(r.point(0,3.))
            self.walk(stop.point)
            self.assertEqual(m.stage,i)
            self.assertTrue(v.change_car())
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,before+m.pay)
        self.assertFalse(list(er.ward_jobs(v,r)))
        self.assertIn(('Supplies delivered · '+r.name,'Both treatment bays restocked'),
                      list(local_news.briefs(v,[])))
        self.assertEqual(sum(p[0]==73 for p in er.actors(v,r,v.walk_height,None)),2)
        v.age+=181
        self.assertTrue(list(er.ward_jobs(v,r)))
        self.assertFalse(any(p[0]==73 for p in er.actors(v,r,v.walk_height,None)))
        self.assertGreater(len(set(self.rounds)),20)

    def test_return_follows_one_patient_when_the_first_bay_clears(self):
        from dataclasses import replace
        v,r=self.view,self.room
        c=v.foot_contacts
        first,key=(0,861),(0,902)
        other=replace(r,x=r.x+40)
        v.neighborhood.doors.append(other)
        for k in (first,key):
            c.admissions[k]=r.name,900.
            c.destinations[k]=(r.x,r.z)
        c.returned.add(first)
        self.assertFalse(er.patients(v,other))
        self.assertIn(('Emergency admissions · '+r.name,'2 in care · Visits at triage'),
                      list(local_news.briefs(v,[])))
        before=v.wallet
        m=self.accept('Patient belongings')
        self.walk(r.point(0,1.))
        self.walk(m.route.stops[0].point)
        self.assertTrue(v.change_car())
        self.assertIn('02',m.title)
        c.admissions[first]=r.name,v.age+.15
        self.walk(r.point(0,1.))
        self.walk(r.point(0,3.))
        self.assertIn('01',m.title)
        self.walk(m.route.stops[1].point)
        self.assertTrue(v.change_car())
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,before+m.pay)
        self.assertEqual(c.returned,{key})
        self.assertIn(key,c.visited)
        self.assertFalse(any(j.patient for j in er.ward_jobs(v,r)))

    def test_discharge_cancels_before_payment(self):
        v,r=self.view,self.room
        before=v.wallet
        v.foot_contacts.admissions[0,231]=r.name,.5
        self.accept('Patient belongings')
        self.walk(r.point(0,1.))
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,before)

    def test_worker_steps_only_sound_on_a_change_of_stride(self):
        street=self.view.street
        street.last=.5
        with patch('pnw.street_life.submit',return_value=0) as audio:
            def steps(gait):
                audio.reset_mock()
                street.update(None,[(67,1.,0.,1.,0.,gait,1)],(0.,0.,0.,0.),0.,(),None,0,False,True,False)
                return audio.call_args.args[4] if audio.called else (0,0)
            self.assertEqual(steps(7.),(0,0))
            left,right=steps(9.)
            self.assertGreater(right,left)
            self.assertEqual(steps(9.),(0,0))

    def test_foot_crew_uses_unblocked_side_then_leaves(self):
        from pnw import block_power,line_crew
        v,r=self.view,self.room
        event=block_power.trip(v,100.,90.,cause='storm')
        event.clients=r,r.point(0,-2.),None,(130.,98.)
        x,z=line_crew.landing(event)
        fence=SimpleNamespace(contact=lambda a,b,*args:a<x-1.)
        positions=[]
        def tick():
            v.age+=.1
            bodies=[]
            line_crew.advance(v,v.age,.1,v.terrain_height,[fence],bodies,None)
            self.assertFalse(bodies)
            for pose in block_power.actors(v,x,z,v.terrain_height):
                if pose[0]==67:positions.append(pose[1])
        for _ in range(86):tick()
        self.assertTrue(v.crew_runs[event].arrived())
        self.assertGreater(len(set(positions)),40)
        self.assertGreaterEqual(min(positions),x)
        self.assertTrue(block_power.restore(v,event))
        for _ in range(60):tick()
        self.assertFalse(v.crew_runs)
        self.assertGreater(positions[-1],x+7)

    def test_prefetch_only_an_available_door(self):
        v,r=self.view,self.room
        h=v.neighborhood
        h.room=None
        here=r.point(0,-18.)
        self.assertIsNone(h.walk_target(*here)[1])
        self.assertIs(h.walk_target(*here,r)[1],r)
        h.doors=[]
        self.assertIsNone(h.walk_target(*here,r)[1])

    def test_drive_courier_escort_in_moving_traffic(self):
        from pnw import traffic
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        v=self.view
        before=v.wallet
        v.road=ride=StreetRide('sports-car',planned=True)
        ride.route=ride.shop_route=((100.,0.),(100.,800.))
        ride.x,ride.z,ride.heading,ride.speed=101.8,70.,0.,12.
        ride.toggle_autopilot()
        path=traffic.make_route(ride.route)
        sim=v.traffic=traffic.Traffic()
        lead=(101,0,3)
        with (patch.object(traffic,'traffic_tile',return_value=[(101,path)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            sim.update(ride.x,ride.z,0.,150.)
            sim.cars[lead]=100.,12.,True
            sim.bodies[lead]=Body(101.8,100.,0.,0.,12.,0.,1500.,traffic.half_length(104),.95,elevation=50.)
            m=self.accept('Courier escort')
            self.assertEqual(sim.formation,[lead])
            warned=False
            for tick in range(1,1001):
                v.age=tick*.05
                prev=ride.x,ride.z
                sim.update(*prev,v.age,150.,ride,driver_height=50.,lane_height=lambda *_:50.)
                ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,50.,()))
                self.assertLess(math.dist(prev,(ride.x,ride.z)),2.)
                m.update(v,.05)
                if not v.career.mission:break
                if 'Close gap' in m.title and not warned:
                    ride.toggle_autopilot_speed()
                    warned=True
            self.assertTrue(warned)
            self.assertGreaterEqual(m.progress,250.)
            self.assertEqual(v.wallet,before+m.pay)
            self.assertFalse(sim.formation)

    def test_walk_back_to_crew_via_the_corner(self):
        from pnw import block_power
        v=self.view
        before=v.wallet
        event=block_power.trip(v,100.,90.,cause='storm')
        start,turn,end=(100.,95.),(106.,95.),(106.,87.)
        event.clients=None,start,None,end
        m=self.accept('Restore power')
        self.assertTrue(v.change_car())
        self.walk(turn)
        self.walk(end)
        self.assertTrue(v.change_car())
        self.assertEqual(m.target[1:],start)
        self.assertLess(abs(m.guide[1]-turn[0]),.4)
        self.walk(turn)
        self.walk(start)
        self.assertTrue(v.change_car())
        self.assertFalse(v.faults)
        self.assertIsNone(v.career.mission)
        self.assertEqual(v.wallet,before+m.pay)


    def test_follow_marker_around_fence_without_overriding_movement(self):
        from pnw import block_power
        v=self.view
        v.nearby_walls.add_wall(104.,93.,104.,97.,49.,52.)
        event=block_power.trip(v,100.,90.,cause='storm')
        event.clients=None,(100.,95.),None,(109.,95.)
        m=self.accept('Restore power')
        self.assertTrue(v.change_car())
        detours=[]
        for _ in range(180):
            if m.route.ready(m,v):break
            marker=m.guide or m.target
            if m.guide:detours.append(marker[1:])
            x,z=v.camera[:2]
            d=math.dist((x,z),marker[1:])
            v.pad_sticks=((marker[1]-x)/d,(z-marker[2])/d,0.,0.)
            self.time+=.08
            v.poll(self.owner)
            self.assertLess(math.dist((x,z),v.camera[:2]),.4)
            self.assertFalse(v.nearby_walls.contact(*v.camera[:2],50.45,.31))
        self.assertTrue(detours)
        self.assertTrue(v.change_car())
        self.assertEqual(m.stage,2)
