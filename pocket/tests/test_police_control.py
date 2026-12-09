import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import traffic
from pnw.vehicle_impact import Body


class IncidentTests(unittest.TestCase):
    def setUp(self):
        self.sim=traffic.Traffic()
        self.north,self.south=10000010,10000011
        line=[(0.,0.),(0.,900.)]
        roads=[(self.north,traffic.make_route(line)),(self.south,traffic.make_route(line[::-1]))]
        for name,value in [('traffic_tile',roads),('road_cells',{}),('pack_version',21),('demand',0)]:
            mocker=patch.object(traffic,name,return_value=value)
            mocker.start()
            self.addCleanup(mocker.stop)
        self.parked=[]
        self.tick=0

    def step(self):
        self.sim.update(0.,450.,self.tick*.1,550.,parked=self.parked)
        self.tick+=1

    def car(self,direction,number,at):
        key=direction,0,number
        north=direction==self.north
        self.sim.cars[key]=at,0.,False
        self.sim.bodies[key]=Body(1.8 if north else -1.8,at if north else 900-at,
                                  0. if north else math.pi,0,0,0,1500.,traffic.half_length(direction+number),.95)
        return key

    def test_dispatch_alternates_directions_and_releases_scene(self):
        obstacle=Body(1.8,440,0,0,0,0,1500.,2.2,.95)
        self.parked=[obstacle]
        drivers=[self.car(self.north,n,432-13*n) for n in range(7)]
        control=self.sim.control
        for _ in range(230):self.step()
        self.assertIsNone(control.route)
        for _ in range(180):self.step()
        self.assertTrue(control.arrived)
        self.assertEqual(control.reverse[0],self.south)
        kinds=[p[0] for p in control.actors(self.sim,self.tick*.1,None)]
        self.assertTrue({9,65,66,67}<=set(kinds))
        oncoming=self.car(self.south,16,340)
        crossed=set()
        phases=set()
        for _ in range(1400):
            self.step()
            phases.add(control.phase)
            for key in drivers:
                body=self.sim.bodies.get(key)
                if body and body.z>452:crossed.add(key)
                if body and abs(body.z-440)<4:self.assertLess(body.x,-1.5)
            if len(crossed)==len(drivers) and self.sim.cars.get(oncoming,(901,))[0]>505:break
        self.assertEqual(crossed,set(drivers))
        self.assertIn('opposing',phases)
        self.assertGreater(self.sim.cars.get(oncoming,(901,))[0],505)
        self.parked=[]
        for _ in range(450):self.step()
        self.assertIsNone(control.route)

    def test_wreck_cluster_dispatches_without_queue_or_delay(self):
        for n in (1,2):
            self.sim.wrecks[self.north,0,n]=Body(1.8,440+9*n,0,0,0,0,1500.,2.2,.95)
        self.step()
        self.assertEqual(self.sim.control.route,self.north)
        self.assertFalse(self.sim.control.arrived)

    def test_officer_directs_a_middle_lane_queue_around_a_second_blocked_lane(self):
        control=self.sim.control
        control.route,control.lane,control.at,control.arrived=self.north,1,450.,True
        key=(self.north,1,4)
        occupied=traffic.LaneTraffic()
        closures={(self.north,2):[442.]}
        self.assertEqual(control.open_lane(self.north,1,320.,3,closures,occupied,key,2.,12.),0)
        # The officer still yields to an overtaking car in that lane.
        occupied.reserve((self.north,0,8),0,310.,25.)
        self.assertIsNone(control.open_lane(self.north,1,320.,3,closures,occupied,key,2.,12.))

    def test_single_blocking_wreck_calls_police_when_a_driver_is_queued(self):
        self.sim.wrecks[self.north,0,9]=Body(1.8,445.,0.,0.,0.,0.,1500.,2.2,.95)
        self.step()
        self.assertIsNone(self.sim.control.route)
        self.car(self.north,5,439.)
        for _ in range(12):self.step()
        self.assertEqual(self.sim.control.route,self.north)

    def test_parked_cars_alone_do_not_call_police(self):
        self.parked=[Body(1.8,z,0,0,0,0,1500.,2.2,.95) for z in (440,455)]
        for _ in range(310):self.step()
        self.assertIsNone(self.sim.control.route)

    def test_opposing_lane_must_share_pavement_through_entire_diversion(self):
        from pnw.incident_control import opposite_lane
        line=[(0.,0.),(0.,900.)]
        north=traffic.make_route(line)
        for reverse in (traffic.make_route([(6.,900.),(6.,0.)]),
                        traffic.make_route(line[::-1],decks={tuple(line[::-1]):4}),
                        traffic.make_route(line[::-1],lane_count=2),
                        traffic.make_route([(0.,900.),(0.,445.),(-18.,423.),(0.,390.),(0.,0.)])):
            with self.subTest(reverse=reverse):
                network={self.north:north,self.south:reverse}
                self.assertIsNone(opposite_lane(network,{(0,1):network},self.north,440.))

    def test_oncoming_vehicle_inside_section_clears_before_first_wave(self):
        key=self.car(self.south,5,340.)
        self.step()
        for n in (1,2):
            self.sim.wrecks[self.north,0,n]=Body(1.8,440.+9*n,0,0,0,0,1500.,2.2,.95)
        waited=False
        for _ in range(400):
            self.step()
            control=self.sim.control
            if control.phase=='drain opposing':
                waited=True
                self.assertFalse(control.borrowers)
            if control.phase=='bypass':
                self.assertGreater(self.sim.cars[key][0]-control.reverse[1],50.)
                break
        else:self.fail('Opposing traffic never cleared the controlled section')
        self.assertTrue(waited)
