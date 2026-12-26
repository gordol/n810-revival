import unittest
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.fleet_meshes import wheel_travel


class WheelTravelTests(unittest.TestCase):
    def test_motion_follows_vehicle_through_reordering_stops_and_reverse(self):
        state={}
        def frame(*cars):
            nonlocal state
            poses=[(14,x,0.,z,yaw,0.,0) for owner,x,z,yaw in cars]
            owners={(14,x,z):owner for owner,x,z,yaw in cars}
            state,meters=wheel_travel(poses,owners,state)
            return list(meters)

        parked=('parked',3.,4.,0.)
        self.assertEqual(frame(('driver',0.,0.,0.),parked),[0.,0.])
        self.assertEqual(frame(parked,('driver',0.,2.,0.)),[0.,2.])
        self.assertEqual(frame(('driver',0.,2.,0.),parked),[2.,0.])
        self.assertEqual(frame(('driver',0.,1.,0.)),[1.])
        self.assertEqual(frame(('driver',.3,1.,0.)),[1.])
        self.assertEqual(frame(('driver',80.,60.,0.)),[0.])
        self.assertNotIn('parked',state)

    def test_coupe_front_wheels_roll_true_on_the_shared_axle(self):
        import math
        import struct
        from pnw.fleet_meshes import load_vehicle_mesh

        groups,payload=load_vehicle_mesh('coupe')
        # Tire tread, in the same local coordinates as fleet_wheels[0].
        tread=payload[24*sum(groups[:19]):24*sum(groups[:20])]
        vertices=list(struct.iter_unpack('<6f',tread))
        for side in (-1,1):
            with self.subTest(side=side):
                front=[(x,y-.3967,z-1.28884) for x,y,z,*_ in vertices if x*side>0 and z>0]
                self.assertTrue(front)
                # A posed tire sweeps across the fender even while parked.
                xs=[x for x,_,_ in front]
                self.assertAlmostEqual(max(xs)-min(xs),.275,delta=.002)
                for degrees in range(0,360,5):
                    angle=math.radians(degrees)
                    c,s=math.cos(angle),math.sin(angle)
                    heights=[c*y-s*z for _,y,z in front]
                    self.assertAlmostEqual(max(heights),.3967,delta=.002)
                    self.assertAlmostEqual(max(heights)+min(heights),0.,delta=.0005)

    def test_corner_crossing_heading_wrap_uses_signed_forward_distance(self):
        owner={(17,7.,13.):'pickup'}
        state={'pickup':(7.,10.,355.,2.)}
        _,distance=wheel_travel([(17,7.,0.,13.,5.,0.,0.)],owner,state)
        self.assertAlmostEqual(distance[0],5.)


class FleetStreamingTests(unittest.TestCase):
    def test_only_one_ready_mesh_uploads_and_slots_are_shared(self):
        from concurrent.futures import Future
        from types import SimpleNamespace
        from unittest.mock import Mock
        from pnw.fleet_meshes import upload_visible,MODELS
        requests=[]
        def submit(load,name):
            requests.append(name)
            return Future()
        upload=Mock(return_value=0)
        ctx=SimpleNamespace(lib=SimpleNamespace(pocket_scene_vehicle_mesh=upload),
                            handle=1,check=lambda code:self.assertEqual(code,0))
        jobs={}
        loaded=set()
        def frame():
            upload_visible(ctx,[(62,),(17,),(14,),(10,)],loaded,jobs,submit,10)

        frame()
        frame()  # no worker has finished yet
        self.assertEqual(requests,['coupe','pickup'])
        upload.assert_not_called()
        for job in jobs.values():job.set_result(('groups',bytes(72)))
        frame()
        self.assertEqual(loaded,{MODELS[10][0]})
        upload.assert_called_once_with(1,MODELS[10][0],'groups',bytes(72),3)
        self.assertEqual(requests,['coupe','pickup','sedan'])
        frame()
        self.assertEqual(loaded,{MODELS[10][0],MODELS[17][0]})
        self.assertEqual(upload.call_count,2)
        self.assertEqual(list(jobs),[MODELS[14][0]])

    def test_fleet_material_counts_match_payloads(self):
        from pnw.fleet_meshes import load_vehicle_mesh,MODELS
        for slot,name in set(MODELS.values()):
            with self.subTest(model=name):
                groups,payload=load_vehicle_mesh(name)
                self.assertEqual(len(payload),24*sum(groups))


class DriverAwarenessTests(unittest.TestCase):
    def test_blind_spots_follow_heading_and_closing_speed(self):
        from types import SimpleNamespace
        import math
        from pnw.traffic import mirror_alerts,vehicle_type
        road=SimpleNamespace(x=80.,z=-20.,speed=15.,heading=math.pi/2,actor_kind=10)
        def car(along,right,*,speed=15.,yaw=0.,y=5.,kind=14,incident=0):
            identity=next(n for n in range(10000) if vehicle_type(n)==kind)
            return (math.hypot(along,right),road.x+along,road.z-right,
                    road.heading+yaw,identity,False,incident,y,0.,speed)
        def alerts(*cars):return mirror_alerts(road,5.,sorted(cars))
        self.assertEqual(alerts(car(-3,-3.6)),1)
        self.assertEqual(alerts(car(-16,3.6)),0)
        self.assertEqual(alerts(car(-16,3.6,speed=25.)),2)
        self.assertEqual(alerts(car(-11,-3.6,kind=12),car(0,3.6)),3)
        self.assertEqual(alerts(car(7,3.6),car(-2,-3.6,y=11.),car(-1,-3.6,yaw=math.pi),
                                car(0,3.6,yaw=math.pi/2),car(-1,0),car(-2,7.2),
                                car(-3,3.6,incident=2)),0)

    def test_lamps_hold_braking_but_release_at_steady_speed(self):
        from pnw.traffic import brake_lights,spray_flags
        hold=brake_lights(24.,23.5,.1,10.,0.)
        self.assertGreater(hold,10.1)
        self.assertEqual(brake_lights(23.5,23.5,.1,10.1,hold),hold)
        self.assertLess(brake_lights(10.,10.1,.1,11.,hold),11.)
        self.assertGreater(brake_lights(0.,0.,.1,12.,hold),12.)
        self.assertEqual(spray_flags(4.),0)
        self.assertLess(spray_flags(6.),spray_flags(25.))
        self.assertEqual(spray_flags(100.),64|(15<<9))
