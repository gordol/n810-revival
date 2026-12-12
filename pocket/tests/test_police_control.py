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

    def test_stationary_obstruction_tracks_road_level_and_changes_of_pose(self):
        obstacle=Body(1.8,440.,0.,0.,0.,0.,1500.,2.2,.95)
        with patch.object(self.sim.control,'update') as observe:
            def closures(age,level,bodies):
                self.sim.update(0.,450.,age,550.,parked=bodies,lane_height=lambda *args:level)
                return observe.call_args.args[3]
            lane=(self.north,0)
            self.assertEqual(closures(0.,0.,[obstacle])[lane],[440.])
            self.assertNotIn(lane,closures(.1,6.,[obstacle]))
            self.assertEqual(closures(.2,0.,[obstacle])[lane],[440.])
            obstacle.x=40.
            self.assertNotIn(lane,closures(.3,0.,[obstacle]))
            self.assertEqual(closures(.4,0.,[]),{})
            self.assertFalse(self.sim.parked_projections)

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

    def test_officer_keeps_both_directions_open_until_an_actual_lane_closure(self):
        self.step()
        control=self.sim.control
        control.dispatch(self.sim,self.north,0,440.,0.,None)
        control.car_at=control.parking
        control.update(self.sim,1.,.1,{}, {},None,None,None)
        self.assertTrue(control.arrived)
        self.assertIsNone(control.reverse)
        self.assertEqual(control.phase,'directing')
        control.update(self.sim,2.,.1,{(self.north,0):[440.]},{},None,None,None)
        self.assertEqual(control.reverse[0],self.south)
        control.update(self.sim,3.,.1,{}, {},None,None,None)
        self.assertIsNone(control.reverse)
        self.assertEqual(control.phase,'directing')

    def test_wreck_cluster_dispatches_without_queue_or_delay(self):
        for n in (1,2):
            self.sim.wrecks[self.north,0,n]=Body(1.8,440+9*n,0,0,0,0,1500.,2.2,.95)
        self.step()
        self.assertEqual(self.sim.control.route,self.north)
        self.assertFalse(self.sim.control.arrived)

    def test_incident_merge_requests_space_only_from_immediate_follower(self):
        control=self.sim.control
        control.route,control.lane,control.at,control.arrived=self.north,1,450.,True
        occupied=traffic.LaneTraffic()
        requester=(self.north,1,4)
        follower=(self.north,0,2)
        occupied.reserve(follower,0,309.,12.)
        occupied.reserve((self.north,0,3),0,288.,12.)
        self.assertIsNone(control.open_lane(self.north,1,320.,2,{},occupied,requester,2.,12.))
        self.assertEqual(occupied.courtesy,{(follower,0):10.})
        occupied.courtesy.clear()
        occupied.request_gap(self.north,0,320.,2.,0.)
        occupied.request_gap(self.north,0,310.,2.,12.)
        self.assertFalse(occupied.courtesy)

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

    def test_lone_player_waiting_behind_a_wreck_counts_for_dispatch(self):
        from types import SimpleNamespace
        self.step()
        driver=SimpleNamespace(x=1.8,z=424.,speed=0.,heading=0.)
        body=Body(1.8,445.,0.,0.,0.,0.,1500.,2.,.95)
        def scan(height):
            lane=self.north,0
            return self.sim.control.scan(self.sim,{lane:[445.]},{lane:[(445.,1,body)]},driver,height)
        self.assertIsNone(scan(6.))
        self.assertIsNotNone(scan(0.))
        driver.heading=math.pi
        self.assertIsNone(scan(0.))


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

    def test_open_shoulder_carries_outer_lane_past_wreck_and_back(self):
        from types import SimpleNamespace
        from pnw.incident_control import shoulder_path
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import StreetObstacles
        line=[(0.,0.),(0.,900.)]
        route=traffic.make_route(line,lane_count=1,decks={})
        roads=SimpleNamespace(live_height=lambda *_:0.,outgoing_lane_taper=lambda *_:None)
        wall=StreetObstacles([],0)
        seg=(0.,0.,0.,900.,900.**2,2.8)
        wreck=Body(0.,445.,0.,0.,0.,0.,1500.,2.2,.95)
        wreck.deck=-1
        self.sim.wrecks[self.north,0,99]=wreck
        queued=self.car(self.north,5,409.)
        self.sim.bodies[queued].x=0.
        ride=StreetRide('sports-car',planned=True)
        ride.x,ride.z,ride.heading=0.,428.,0.
        ride.shop_route=tuple(line)
        ride.toggle_autopilot()
        rerouted=False
        with (patch.object(traffic,'traffic_tile',return_value=[(self.north,route)]),
              patch('pnw.regional_roads.nearby',return_value=[seg]),
              patch('pnw.inland_water.wet',return_value=False)):
            self.assertTrue(shoulder_path(route,445.,roads.live_height,[wall]))
            for tick in range(550):
                self.sim.update(0.,445.,tick*.1,550.,recovery_roads=roads,recovery_walls=[wall])
                if self.sim.control.shoulder:
                    self.sim.driving_speed_limit(ride,0.,())
                    rerouted|=ride.autopilot.lane_target>3.
                body=self.sim.bodies[queued]
                if abs(body.z-445.)<2.:self.assertGreater(body.x,3.)
                if body.z>492.:break
            self.assertTrue(rerouted)
            self.assertGreater(body.z,492.)
            self.assertAlmostEqual(body.x,0.,delta=.2)
            wall.contact=lambda x,z,h,r: z>455. and x+r>2.6
            self.assertFalse(shoulder_path(route,445.,roads.live_height,[wall]))
            route[0][0]=(*route[0][0][:6],7)
            self.assertFalse(shoulder_path(route,445.,roads.live_height,[StreetObstacles([],0)]))

    def test_queue_gaps_vary_between_drivers_and_settle(self):
        obstacle=Body(1.8,480.,0,0,0,0,1500.,2.2,.95)
        self.parked=[obstacle]
        keys=[self.car(self.north,n,460.-24.*i) for i,n in enumerate(range(12,20))]
        for _ in range(180):self.step()
        cars=[self.sim.bodies[key] for key in keys]
        gaps=[a.z-b.z-a.length-b.length for a,b in zip(cars,cars[1:])]
        self.assertTrue(all(4.5<gap<9. for gap in gaps),gaps)
        self.assertGreater(max(gaps)-min(gaps),.5)
        for _ in range(35):self.step()
        for key,b in zip(keys,cars):
            self.assertAlmostEqual(self.sim.bodies[key].z,b.z,delta=.10)

    def test_horn_takes_up_only_the_spare_gap_and_never_moves_the_wreck(self):
        obstacle=Body(1.8,440.,0,0,0,0,1500.,2.2,.95)
        self.parked=[obstacle]
        driver=self.car(self.north,7,410.)
        for _ in range(250):self.step()
        before=self.sim.bodies[driver].z
        self.sim.horn_target=driver
        self.sim.horn_until=self.tick*.1+3.
        for _ in range(40):self.step()
        body=self.sim.bodies[driver]
        self.assertGreater(body.z,before+.25)
        self.assertGreater(obstacle.z-body.z-obstacle.length-body.length,2.8)
        self.assertEqual(obstacle.z,440.)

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
