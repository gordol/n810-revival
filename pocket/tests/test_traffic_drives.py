"""Offline drive regressions on the bundled Puget Sound roads."""
from collections import defaultdict, deque
from itertools import combinations, pairwise
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

pocket = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(pocket/'graphics'), str(pocket/'shell')]
from pnw import traffic
from pnw.road_signals import RED,GREEN
from pnw.seattle_places import BridgeRoads, bridge_spans, freeway_data
from pnw.terrain import location
from pnw.vehicle_impact import contact


def distance_on_route(route, x, z):
    candidates = []
    for (ax, az, dx, dz, start, _, _), end in zip(route[0], route[1]):
        t = max(0, min(end-start, (x-ax)*dx+(z-az)*dz))
        candidates.append((math.hypot(x-ax-t*dx, z-az-t*dz), start+t))
    return min(candidates)[1]


class TrafficDriveTests(unittest.TestCase):
    def test_blocked_green_requires_space_for_the_tail_at_wide_junctions(self):
        signals=[(0.,20.,math.pi/2,(RED,GREEN,10.),0.)]
        def room(gap,z=0.,height=0.):
            return traffic.junction_storage(signals,0.,z,height,0.,2.,gap)
        self.assertEqual(room(25.),8.)
        self.assertEqual(room(40.),40.)
        self.assertEqual(room(25.,z=12.),25.)
        self.assertEqual(room(25.,height=5.),25.)
        red=[(0.,20.,math.pi/2,(GREEN,RED,10.),0.)]
        self.assertEqual(traffic.signal_clearance(red,0.,0.,0.,0.,8.,2.,0.,0.,50.),8.)

    def test_commuter_and_mail_van_wait_for_exit_then_keep_bumper_room(self):
        from pnw import local_drives,municipal
        from pnw.vehicle_impact import Body
        road=traffic.make_route([(0.,0.),(0.,100.)],lane_count=1)
        signals=[(0.,20.,math.pi/2,(RED,GREEN,10.),0.)]
        for cab,length in ((None,2.),(municipal.Chassis(municipal.MAIL),2.8)):
            at,speed=0.,6.
            for distance in (30.,49.):
                other=Body(0.,distance,0.,0.,0.,0.,1500.,2.3,.95,elevation=0.)
                for _ in range(120):
                    result=local_drives.drive(road,at,80.,speed,9.,.1,lambda *_:0.,[],[other],signals,length,cab)
                    if result:at,speed,_=result
                    else:speed=0.
                expected=10. if distance==30. else distance-other.length-2.25
                self.assertAlmostEqual(at+length,expected,delta=.2)

    def test_merge_checks_projected_corners_and_motorcycles_without_blocking_adjacent_lanes(self):
        from pnw import local_drives
        from pnw.vehicle_impact import Body
        road=traffic.make_route([(0.,0.),(0.,100.)],lane_count=1)
        def ground(*_):return 0.
        def run(other):
            car=local_drives.Commute((road,0.,90.),0.,ground)
            for _ in range(100):car.move(.1,ground,[],[other],[])
            return car
        bike=Body(0.,18.,0.,0.,0.,0.,260.,1.02,.5)
        car=run(bike)
        self.assertGreaterEqual(bike.z-bike.length-car.at-car.length,2.24)
        self.assertAlmostEqual(car.body.vz,0.,delta=.02)
        trailer=Body(3.5,22.,0.,0.,0.,0.,10500.,5.83,1.25)
        car=run(trailer)
        self.assertGreater(car.at,40.)
        self.assertAlmostEqual(car.body.vz,9.)
        trailer.heading=-.42
        self.assertLess(run(trailer).at,14.)

    @unittest.skipUnless(traffic._native_point,'native traffic extension unavailable')
    def test_native_lanes_match_reference_through_bends_and_lane_drops(self):
        route=traffic.make_route([(0.,0.),(5.,35.),(6.,55.),(-20.,60.),(-19.,20.),(0.,0.)])
        for i,count in enumerate((4,2,1,0,3)):
            span=route[0][i]
            route[0][i]=(*span[:5],count,span[6])
        def sample():
            return [traffic.point(route,at,lane)
                    for end in route[1] for at in (end-15,end-.001,end,end+.001)
                    for lane in (-9.,-1.8,0.,1.8,7.)]
        actual=sample()
        with patch.object(traffic,'_native_point',None):
            expected=sample()
        for a,b in zip(actual,expected):self.assertLess(math.dist(a,b),1e-10)
        for spans,error in (([],IndexError),([(1,)],ValueError)):
            with self.assertRaises(error):traffic._native_point(spans,0,1.,0.,0.)

    def test_ticks_and_signal_mounts_follow_the_open_scenery_pack(self):
        from types import SimpleNamespace
        from pnw.scene import RainierView
        view=RainierView(SimpleNamespace())
        view.traffic=traffic.Traffic()
        terrain=lambda x,z:0.
        first,second=Path('/first.sqlite'),Path('/second.sqlite')
        view.neighborhood=SimpleNamespace(scenery_path=first,signals=[(1.,2.,False)])
        with (patch.object(traffic,'database_path',side_effect=AssertionError('Unexpected map lookup')),
              patch.object(traffic,'prepare_window',return_value=({}, {}, [], frozenset())) as prepare,
              patch('pnw.road_signals.mount',return_value=(1.,3.,2.,0.,1.,False)) as mount):
            for tick,path in enumerate((first,first,second,second)):
                view.neighborhood.scenery_path=path
                view.step_traffic(0.,0.,0.,tick*.05,400.,terrain,100.,False,None)
                self.assertEqual(view.traffic.window[0],path)
            self.assertEqual([c.args[0] for c in prepare.call_args_list],[first,second])
            self.assertEqual([c.args[0] for c in mount.call_args_list],[first,second])

    def test_lane_cache_tracks_deck_survey_and_bridge_changes(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from pnw.scene import RainierView
        view=RainierView(SimpleNamespace())
        view.traffic=Mock()
        view.traffic.last=0.
        view.traffic_bridges=bridges=Mock()
        bridges.lane_height.side_effect=lambda u,v,h,g,d,survey:survey(u,v)+d
        terrain=lambda u,v:0.
        def height(survey,deck):
            sample=view.step_traffic(0.,0.,0.,0.,400.,survey,100.,False,None)[1]
            return sample(3.,4.,0.,deck)
        self.assertEqual(height(terrain,7),7.)
        self.assertEqual(height(terrain,7),7.)
        self.assertEqual(bridges.lane_height.call_count,1)
        self.assertEqual(height(terrain,3),3.)
        raised=lambda u,v:5.
        self.assertEqual(height(raised,3),8.)
        view.traffic_bridges=Mock()
        view.traffic_bridges.lane_height.return_value=14.
        self.assertEqual(height(raised,3),14.)

    def test_cached_lane_resamples_height_and_expires_on_new_geometry(self):
        from pnw.vehicle_impact import Body
        sim=traffic.Traffic()
        key=(83,0,1)
        sim.cars[key]=(20.,9.,False)
        sim.bodies[key]=Body(0.,20.,0.,0.,9.,0.,1500.,2.,.95)
        def tile(path,i,j):
            x=0. if path.name=='old' else 4.
            route=traffic.make_route([(x,0.),(x,500.)],lane_count=1)
            return [(83,route)]
        def step(path,height):
            sim.update(0.,20.,1.,100.,lane_height=lambda *_:height,scenery_path=Path(path))
            return sim.bodies[key]
        with (patch.object(traffic,'traffic_tile',side_effect=tile),
              patch.object(traffic,'pack_version',return_value=18),
              patch.object(traffic,'demand',return_value=0.)):
            self.assertEqual(step('old',3.).x,0.)
            with patch.object(traffic,'point',wraps=traffic.point) as sample:
                self.assertEqual(step('old',7.).elevation,7.)
                # Adaptive headlamps may still sample a separate point ahead.
                self.assertFalse(any(call.args[1]==20. for call in sample.call_args_list))
            self.assertEqual(step('new',8.).x,4.)

    def test_releasing_world_drops_old_traffic_while_new_roads_stream(self):
        from types import SimpleNamespace
        from pnw.scene import RainierView
        view=RainierView(SimpleNamespace())
        view.traffic.window=Path('/previous.sqlite'),(0,1,0,1)
        view.traffic.network[42]=object()
        view.traffic.wrecks[42,0,1]=object()
        view.traffic.tows[42,0,1]=object()
        view.release()
        self.assertIsNone(view.traffic.window)
        self.assertFalse(view.traffic.network)
        self.assertFalse(view.traffic.wrecks)
        self.assertFalse(view.traffic.tows)
        self.assertEqual(view.traffic.submit,view.submit_asset)

    def test_simultaneous_crossing_traffic_yields_until_the_winner_clears(self):
        from pnw.vehicle_impact import Body
        a,b=(12,0,1),(22,0,1)
        north=Body(0.,-14.,0.,0.,10.,0.,1500.,2.,.95)
        east=Body(-14.,0.,math.pi/2,10.,0.,0.,1500.,2.,.95)
        def clearance(key,car,peer,other):
            cell=(math.floor(other.x/20),math.floor(other.z/20))
            return traffic.Traffic.crossing_clearance({cell:{peer:other}},key,car.x,car.z,0.,
                       car.heading,math.hypot(car.vx,car.vz),car.length,math.inf)
        limits=[clearance(a,north,b,east),clearance(b,east,a,north)]
        self.assertEqual(sum(math.isfinite(value) for value in limits),1)
        north.z,north.vz=0.,0.
        self.assertLess(clearance(b,east,a,north),14.)
        north.z=8.
        self.assertEqual(clearance(b,east,a,north),math.inf)

    def test_player_yields_before_moving_cross_traffic_enters_the_route(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=((0.,-60.),(0.,0.),(0.,90.))
        ride.x,ride.z,ride.heading,ride.speed=1.4,-18.,0.,9.
        ride.toggle_autopilot()
        peer=Body(-16.6,0.,math.pi/2,9.,0.,0.,1500.,2.35,.95)
        sim=traffic.Traffic()
        sim.bodies={(9,0,1):peer}
        self.assertEqual(sim.driving_speed_limit(ride,8.,()),math.inf)
        self.assertLess(sim.driving_speed_limit(ride,0.,()),ride.speed)
        for _ in range(140):
            ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
            peer.x+=peer.vx*.05
            player=Body(ride.x,ride.z,ride.heading,0.,0.,0.,1500.,2.25,.95)
            self.assertIsNone(contact(player,peer))
        self.assertGreater(ride.z,10.)

    def test_left_turn_waits_on_the_approach_for_oncoming_traffic(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        for oncoming_z in (28.,42.,56.,90.):
            with self.subTest(oncoming_z=oncoming_z):
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=((0.,-80.),(0.,0.),(-8.,0.),(-65.,0.))
                ride.x,ride.z,ride.heading,ride.speed=1.4,-28.,0.,9.
                ride.toggle_autopilot()
                pilot=ride.autopilot
                peer=Body(-1.4,oncoming_z,math.pi,0.,-10.,0.,1500.,2.4,.95)
                sim=traffic.Traffic()
                sim.bodies={(5,0,9):peer}
                for _ in range(550):
                    ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
                    peer.z+=peer.vz*.05
                    player=Body(ride.x,ride.z,ride.heading,0.,0.,0.,1500.,2.25,.95)
                    self.assertIsNone(contact(player,peer))
                    if not ride.autopilot:break
                self.assertTrue(pilot.arrived)

    def test_opposing_queue_creeps_only_when_both_bodies_fit(self):
        self.check_stopped_clearance(math.pi, 6., 1.9)

    def test_receiving_gap_does_not_change_spacing_of_arrivals_behind_a_turn(self):
        approach=traffic.make_route([(0.,-400.),(0.,400.)],lane_count=1)
        exit_road=traffic.make_route([(0.,400.),(0.,1000.)],lane_count=1)
        with (patch.object(traffic,'traffic_tile',return_value=[(100,approach),(101,exit_road)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=1.)):
            sim=traffic.Traffic()
            sim.update(0.,0.,0.,400.)
            # The first driver sees an empty exit lane. The infinite
            # clearance there must not displace the next two arrivals.
            self.assertEqual([at for at,_,_ in sim.cars.values()],[704.,392.,80.])

    def test_stopped_cross_queue_does_not_reserve_the_green_turn(self):
        from pnw.vehicle_impact import Body
        from pnw.road_signals import RED,GREEN
        approach=traffic.make_route([(0.,-100.),(0.,0.)],lane_count=1)
        turn=traffic.make_route([(0.,0.),(100.,0.)],lane_count=1)
        cross=traffic.make_route([(-100.,0.),(100.,0.)],lane_count=1)
        with (patch.object(traffic,'traffic_tile',return_value=[(100,approach),(102,turn),(104,cross)]),
              patch.object(traffic,'road_cells',return_value={})):
            sim=traffic.Traffic()
            sim.update(0.,0.,0.,60.)
            sim.turns[100]=(100.,(102,0.),())
            sim.departures.clear()
            lead,peer=(100,0,1),(104,0,1)
            sim.cars={lead:(84.5,0.,True),peer:(91.,0.,True)}
            waiting=Body(-9.,0.,math.pi/2,0.,0.,0.,1500.,2.35,.95)
            sim.bodies={lead:Body(0.,-15.5,0.,0.,0.,0.,1500.,2.35,.95),peer:waiting}
            signal=[(0.,0.,0.,(GREEN,RED),0.)]
            path=[(0.,-12.),(3.,-3.),(12.,0.)]
            self.assertTrue(traffic.clear_of_turn(path,sim.bodies[lead],waiting))
            waiting.x=9.
            self.assertFalse(traffic.clear_of_turn(path,sim.bodies[lead],waiting))
            waiting.x=-9.
            sim.update(0.,0.,.1,60.,signals=signal)
            self.assertGreater(sim.cars[lead][0],84.5)
            self.assertFalse(contact(sim.bodies[lead],sim.bodies[peer]))

    def test_diagonal_approach_sees_far_outer_lane_signal(self):
        angle=math.atan2(4.,3.)
        # Far corner of a wide junction, close to the 85 m cutoff.
        x,z=84.*.8+22.*.6,84.*.6-22.*.8
        signals=[(x,z,angle,True,0.)]
        bar=traffic.signal_clearance(signals,0.,0.,0.,angle,12.,2.,0.,18.,math.inf)
        self.assertAlmostEqual(bar,77.)

    def test_committed_cross_traffic_can_clear_a_stopped_bumper(self):
        self.check_stopped_clearance(math.pi/2, 3.6, 2.25+.95)

    def check_stopped_clearance(self,heading,behind,minimum):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        path=traffic.make_route([(0.,-150.),(0.,150.)])
        key=(100,0,2)
        with (patch.object(traffic,'traffic_tile',return_value=[(100,path)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            for separation in (minimum-.05,minimum+.06):
                with self.subTest(separation=separation):
                    ride=StreetRide('sports-car',planned=True)
                    ride.x,ride.z,ride.heading,ride.speed=1.8-separation,0.,heading,0.
                    sim=traffic.Traffic()
                    sim.update(0.,0.,0.,140.)
                    sim.cars[key]=150.-behind,0.,True
                    sim.bodies[key]=Body(1.8,-behind,0.,0.,0.,0.,1500.,traffic.half_length(102),.95)
                    player=Body(ride.x,0.,heading,0.,0.,0.,1500.,2.25,.95)
                    for i in range(1,81):
                        sim.update(0.,0.,i*.05,140.,ride,driver_height=0.)
                        self.assertIsNone(contact(sim.bodies[key],player))
                    if separation<minimum:self.assertEqual(sim.cars[key][0],150.-behind)
                    else:self.assertGreater(sim.cars[key][0],153.-behind)

    def test_crossing_uses_only_spare_lane_width_to_clear_a_corner(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        path=traffic.make_route([(0.,-150.),(0.,150.)],lane_count=2)
        key=(100,0,2)
        with (patch.object(traffic,'traffic_tile',return_value=[(100,path)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            for separation in (3.17,2.7):
                with self.subTest(separation=separation):
                    ride=StreetRide('sports-car',planned=True)
                    ride.x,ride.z,ride.heading,ride.speed=1.8+separation,0.,-math.pi/2,0.
                    sim=traffic.Traffic()
                    sim.update(0.,0.,0.,140.)
                    sim.cars[key]=146.4,0.,True
                    sim.bodies[key]=Body(1.8,-3.6,0.,0.,0.,0.,1500.,traffic.half_length(102),.95)
                    player=Body(ride.x,0.,ride.heading,0.,0.,0.,1500.,2.25,.95)
                    for i in range(1,201):
                        sim.update(0.,0.,i*.05,140.,ride,driver_height=0.)
                        body=sim.bodies[key]
                        self.assertIsNone(contact(body,player))
                        self.assertGreaterEqual(body.x,1.5-1.e-6)
                    if separation<3.:self.assertAlmostEqual(body.z,-3.6)
                    else:
                        self.assertGreater(body.z,5.)
                        self.assertAlmostEqual(body.x,1.8)

    def test_two_lanes_converging_on_one_connector_clear_a_wedged_pair(self):
        from pnw.vehicle_impact import Body
        approach=traffic.make_route([(0.,-140.),(0.,0.)],lane_count=2)
        exit_road=traffic.make_route([(0.,0.),(-2.6,12.),(-25.,200.)],lane_count=1)
        with (patch.object(traffic,'traffic_tile',return_value=[(100,approach),(101,exit_road)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            sim=traffic.Traffic()
            sim.update(0.,0.,0.,140.)
            for lane,n,remaining in ((0,226,7.24),(1,8,5.95)):
                key=(100,0,n)
                station=approach[1][-1]-remaining
                sim.cars[key]=station,0.,False
                sim.lanes[key]=lane
                offset=sim.offsets[key]=traffic.lane_offset(lane)
                x,z,yaw=traffic.point(approach,station,offset)
                sim.bodies[key]=Body(x,z,yaw,0.,0.,0.,1500.,traffic.half_length(n+100),.95)
            for i in range(1,201):
                sim.update(0.,0.,i*.05,140.)
                self.assertEqual(len(sim.bodies),2)
                self.assertIsNone(contact(*sim.bodies.values()))
            self.assertEqual({key[0] for key in sim.cars},{101})

    def test_committed_turn_clears_when_stopped_driver_has_room_behind(self):
        from pnw.vehicle_impact import Body
        node=(0.,0.)
        through=traffic.make_route([(100.,-100.),node,(-29.5,27.4),(-400.,398.)])
        side=traffic.make_route([(80.,6.5),(16.2,6.5),(8.2,4.8),node])
        main,turn=(100,0,0),(220,0,2)
        roads=[(main[0],through),(turn[0],side)]
        def place(sim,key,route,at):
            x,z,h=traffic.point(route,at,1.8)
            sim.cars[key]=at,0.,True
            sim.bodies[key]=Body(x,z,h,0.,0.,0.,1500.,traffic.half_length(key[0]+key[2]),.95)
        with (patch.object(traffic,'traffic_tile',return_value=roads),patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            for rear_blocked in (False,True):
                with self.subTest(rear_blocked=rear_blocked):
                    sim=traffic.Traffic()
                    place(sim,turn,side,side[1][-1]-4.)
                    sim.crossings[node]=(turn[0]+turn[2],turn[1])
                    sim.update(0.,0.,0.,140.)
                    station=through[1][0]+1.7
                    place(sim,main,through,station)
                    body=sim.bodies[main]
                    tail=body.length+2.6
                    rear=Body(body.x-tail*math.sin(body.heading),body.z-tail*math.cos(body.heading),
                              body.heading,0.,0.,0.,1500.,2.3,.95)
                    minimum=station
                    for i in range(1,121):
                        sim.update(0.,0.,i*.05,140.,parked=[rear] if rear_blocked else ())
                        minimum=min(minimum,sim.cars[main][0])
                        if turn in sim.bodies:self.assertIsNone(contact(sim.bodies[main],sim.bodies[turn]))
                        if rear_blocked:self.assertIsNone(contact(sim.bodies[main],rear))
                    if rear_blocked:self.assertEqual(minimum,station)
                    else:
                        self.assertLess(minimum,station-.1)
                        self.assertGreater(sim.cars[main][0],station+10.)

    def test_stopped_oncoming_vehicle_gives_room_to_return_to_the_right_lane(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        direction=10000040
        route=traffic.make_route([(0.,200.),(0.,-200.)])
        lead=(direction,0,7)
        tail=(direction,0,8)
        for queued in (True,False):
            with self.subTest(rear_occupied=queued):
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=((0.,-200.),(0.,200.))
                ride.x,ride.z,ride.heading,ride.speed=-2.6,0.,.28,0.
                ride.toggle_autopilot()
                sim=traffic.Traffic()
                for key,z in ((lead,5.7),(tail,12.2)) if queued else ((lead,5.7),):
                    sim.cars[key]=(200.-z,0.,True)
                    sim.bodies[key]=Body(-1.8,z,math.pi,0.,0.,0.,1500.,
                                         traffic.half_length(direction+key[2]),.95)
                sim.last=0.
                with (patch.object(traffic,'traffic_tile',return_value=[(direction,route)]),
                      patch.object(traffic,'road_cells',return_value={}),
                      patch.object(traffic,'demand',return_value=0)):
                    for tick in range(1,181):
                        sim.update(ride.x,ride.z,tick*.05,120.,driver=ride,driver_height=0.)
                        ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
                        player=Body(ride.x,ride.z,ride.heading,0.,0.,0.,1500.,2.25,.95)
                        self.assertIsNone(contact(player,sim.bodies[lead]))
                        if queued:self.assertIsNone(contact(sim.bodies[lead],sim.bodies[tail]))
                if queued:
                    self.assertLess(sim.bodies[lead].z,6.7)
                else:
                    self.assertGreater(ride.z,20.)
                    self.assertGreater(ride.x,.8)

    def test_opposing_queue_releases_car_partway_into_offset_through_lane(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        # A new center lane shifts the through path to the right. The
        # opposite queue is still following the previous center stripe.
        start,end=(0.,-120.),(0.,120.)
        inbound=traffic.make_route([end,start])
        outbound=traffic.make_route([start,end])
        inbound.center_buffer=-1.8
        outbound.center_buffer=1.8
        key=(101,0,3)
        with (patch.object(traffic,'traffic_tile',return_value=[(101,inbound),(102,outbound)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            ride=StreetRide('sports-car',planned=True)
            ride.shop_route=(start,end)
            ride.x,ride.z,ride.heading,ride.speed=1.65,0.,.32,0.
            ride.toggle_autopilot()
            pilot=ride.autopilot
            pilot.lane_offset=pilot.lane_target=3.6
            sim=traffic.Traffic()
            sim.update(0.,0.,0.,120.)
            sim.cars[key]=116.5,0.,True
            sim.bodies[key]=Body(0.,3.5,math.pi+.1,0.,0.,0.,1500.,traffic.half_length(104),.95)
            for tick in range(1,181):
                sim.update(ride.x,ride.z,tick*.05,120.,ride,driver_height=0.)
                ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
                player=Body(ride.x,ride.z,ride.heading,0.,0.,0.,1500.,2.25,.95)
                self.assertIsNone(contact(player,sim.bodies[key]))
            self.assertGreater(ride.z,20.)
            self.assertGreater(ride.x,3.)

    def test_stopped_through_car_makes_room_inside_its_lane_at_a_ramp(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        main_id,ramp_id=10000010,10000012
        main=traffic.make_route([(0.,0.),(0.,200.),(0.,600.)],lane_count=3,motorway=True)
        ramp=traffic.make_route([(30.,0.),(0.,200.)],lane_count=1)
        driver=StreetRide('sports-car',planned=True)
        driver.x,driver.z,driver.heading=-2.,184.5,0.
        player=Body(driver.x,driver.z,0.,0.,0.,0.,1500.,2.25,.95)
        for occupied in (False,True):
            with self.subTest(player_beside_queue=occupied):
                sim=traffic.Traffic()
                through,joining=(main_id,0,5),(ramp_id,0,7)
                for key,path,station,offset in ((through,main,184.5,-1.8),(joining,ramp,ramp[1][-1]-12.,1.8)):
                    x,z,h=traffic.point(path,station,offset)
                    sim.cars[key]=station,0.,True
                    sim.bodies[key]=Body(x,z,h,0.,0.,0.,1500.,traffic.half_length(key[0]+key[2]),.95)
                    sim.offsets[key]=offset
                    sim.lanes[key]=0
                with (patch.object(traffic,'traffic_tile',return_value=((main_id,main),(ramp_id,ramp))),
                      patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
                    for tick in range(90):
                        beside=occupied and tick<12
                        sim.update(0.,200.,tick*.1,200.,driver if beside else None,driver_height=0.)
                        if beside:self.assertIsNone(contact(sim.bodies[through],player))
                        self.assertFalse(sim.wrecks)
                        self.assertEqual(len(sim.bodies),2)
                        self.assertIsNone(contact(*sim.bodies.values()))
                        self.assertGreaterEqual(sim.offsets[through],traffic.lane_offset(1)-.65)
                self.assertTrue(all(key[0]==main_id and at>210. for key,(at,_,_) in sim.cars.items()))

    def test_stopped_cars_abandon_mutually_blocked_lane_changes(self):
        from pnw.vehicle_impact import Body
        direction=10000010
        route=traffic.make_route([(0.,0.),(0.,200.),(0.,600.)],lane_count=3,motorway=True)
        sim=traffic.Traffic()
        with (patch.object(traffic,'traffic_tile',return_value=((direction,route),)),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            sim.update(0.,200.,0.,200.)
            keys=((direction,1,5),(direction,1,7))
            for key,lane,offset,station in zip(keys,(1,0),(1.05,-1.15),(200.,198.7)):
                sim.cars[key]=station,0.,True
                sim.lanes[key]=lane
                sim.offsets[key]=offset
                x,z,h=traffic.point(route,station,offset)
                length=traffic.half_length(direction+key[2])
                sim.bodies[key]=Body(x,z,h,0.,0.,0.,1500.,length,.95)
            for tick in range(1,101):
                sim.update(0.,200.,tick*.05,200.)
                self.assertIsNone(contact(*(sim.bodies[k] for k in keys)))
            for key in keys:self.assertGreater(sim.cars[key][0],220.)

    def test_car_on_stripe_pulls_clear_before_resuming_a_blocked_merge(self):
        from pnw.vehicle_impact import Body
        main_id,ramp_id=10000010,10000012
        main=traffic.make_route([(0.,0.),(0.,200.),(0.,600.)],lane_count=2,motorway=True)
        # Exercise a through driver edging into the receiving lane both
        # ahead of and behind the joining vehicle.
        for start, remaining, side, lead in ((30.,7.4,2.1,3.25),
                                             (33.,9.,1.95,-2.), (33.,8.,2.,-4.)):
            with self.subTest(lead=lead):
                ramp=traffic.make_route([(start,0.),(0.,200.)],lane_count=1)
                sim=traffic.Traffic()
                joining,through=(ramp_id,0,7),(main_id,1,5)
                at=ramp[1][-1]-remaining
                x,z,h=traffic.point(ramp,at,1.8)
                sim.cars[joining]=at,0.,True
                sim.bodies[joining]=Body(x,z,h,0.,0.,0.,1500.,traffic.half_length(ramp_id+7),.95)
                with (patch.object(traffic,'traffic_tile',return_value=((main_id,main),(ramp_id,ramp))),
                      patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
                    sim.update(0.,200.,0.,200.)
                    peer=sim.bodies[joining]
                    x,z=peer.x-side,peer.z+lead
                    sim.cars[through]=z,0.,True
                    sim.lanes[through]=0
                    sim.offsets[through]=x
                    sim.bodies[through]=Body(x,z,0.,0.,0.,0.,1500.,traffic.half_length(main_id+5),.95)
                    for tick in range(1,201):
                        sim.update(0.,200.,tick*.05,200.)
                        self.assertEqual(len(sim.bodies),2)
                        self.assertIsNone(contact(*sim.bodies.values()))
                    self.assertTrue(all(key[0]==main_id and at>210. for key,(at,_,_) in sim.cars.items()))

    def test_bus_cancels_a_lane_change_when_a_motorcycle_merges_at_its_rear(self):
        from pnw.vehicle_impact import Body
        main_id,ramp_id=10000010,10000012
        main=traffic.make_route([(0.,0.),(0.,200.),(-50.,570.)],lane_count=2,motorway=True)
        ramp=traffic.make_route([(25.,0.),(0.,200.)],lane_count=1)
        sim=traffic.Traffic()
        bus,bike=(main_id,1,1),(ramp_id,0,12)
        for key,path,station,offset,radius in ((bus,main,200.,-.75,1.2),
                                               (bike,ramp,ramp[1][-1]-8.3,1.8,.36)):
            x,z,h=traffic.point(path,station,offset)
            sim.cars[key]=station,0.,True
            sim.lanes[key]=0
            sim.offsets[key]=offset
            sim.bodies[key]=Body(x,z,h,0.,0.,0.,1500.,traffic.half_length(key[0]+key[2]),radius)
        with (patch.object(traffic,'traffic_tile',return_value=((main_id,main),(ramp_id,ramp))),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            for tick in range(101):
                sim.update(0.,200.,tick*.1,300.)
                self.assertEqual(len(sim.bodies),2)
                self.assertIsNone(contact(*sim.bodies.values()))
            self.assertTrue(all(key[0]==main_id and car[0]>210. for key,car in sim.cars.items()))

    def test_destination_autopilot_stops_for_red_then_turns_and_parks(self):
        from pnw.outings import StreetRide
        from pnw.road_signals import GREEN,RED
        road=StreetRide('sr99-northbound')
        road.x,road.z,road.heading=1.4,0.,0.
        road.shop_route=((0.,0.),(0.,50.),(50.,50.))
        road.toggle_autopilot()
        sim=traffic.Traffic()
        sim.signals=[(0.,35.,0.,(RED,GREEN),0.)]
        def tick():
            road.advance(.05,(0.,0.),sim.driving_speed_limit(road,0.,()) if road.autopilot else math.inf)
        for _ in range(350):tick()
        self.assertTrue(24.<road.z<30.)
        self.assertLess(road.speed,.05)
        sim.signals=[]
        for _ in range(500):tick()
        self.assertIsNone(road.autopilot)
        self.assertEqual(road.speed,0.)
        self.assertLess(math.dist((road.x,road.z),road.shop_route[-1]),3.)

    def test_merge_follows_a_moving_leader_and_brakes_for_a_stopped_one(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        road=StreetRide('sr99-northbound')
        road.x,road.z,road.heading,road.speed=1.4,0.,0.,24.
        road.route=road.shop_route=((0.,0.),(0.,700.))
        road.toggle_autopilot()
        traffic_ahead=traffic.Traffic()
        lead=Body(1.4,12.,0.,0.,24.,0.,1500.,2.3,.95)
        for _ in range(160):
            speed=road.speed
            road.advance(.05,(0.,0.),traffic_ahead.driving_speed_limit(road,0.,(lead,)))
            lead.z+=lead.vz*.05
            self.assertLess((speed-road.speed)/.05,2.)
            self.assertGreater(lead.z-road.z,10.)
        self.assertGreater(lead.z-road.z,18.)
        lead.z,lead.vz=road.z+50.,0.
        for _ in range(350):
            road.advance(.05,(0.,0.),traffic_ahead.driving_speed_limit(road,0.,(lead,)))
            self.assertGreater(lead.z-road.z,4.7)
        self.assertLess(road.speed,.1)

    def test_outside_bend_keeps_the_leader_between_lane_projections(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        for turn in (-1,1):
            road=StreetRide('sports-car',planned=True)
            road.shop_route=road.route=((0.,0.),(0.,45.),(turn*50.,245.))
            road.x,road.z,road.heading,road.speed=1.4,20.,0.,24.
            road.toggle_autopilot()
            road.autopilot.lane_offset=1.4
            road.autopilot.lane_check=.5
            sim=traffic.Traffic()
            # Center projects beyond the incoming leg and behind the outgoing leg.
            peer=Body(1.4-turn*.95,45.08,0.,0.,0.,0.,1500.,2.4,.95)
            self.assertLess(sim.driving_speed_limit(road,0.,(peer,)),road.speed)
            peer.x=1.4-turn*3.6
            self.assertEqual(sim.driving_speed_limit(road,0.,(peer,)),math.inf)
            # Just outside the round join, though within the extended lane strip.
            peer.x,peer.z=1.4-turn*1.92,45.42
            self.assertEqual(sim.driving_speed_limit(road,0.,(peer,)),math.inf)

    def test_autopilot_matches_a_shallow_cut_in_before_the_bumpers_touch(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        road=StreetRide('sports-car',planned=True)
        road.shop_route=road.route=((0.,0.),(0.,250.),(0.,400.))
        road.x,road.z,road.heading,road.speed=1.4,20.,0.,24.
        road.toggle_autopilot()
        sim=traffic.Traffic()
        peer=Body(6.6,44.,0.,0.,11.,0.,1500.,2.4,.95)
        sim.bodies={(2,0,1):peer}
        # A parallel vehicle or one moving away can continue beside us.
        for angle in (0.,.15):
            peer.heading=angle
            peer.vx,peer.vz=11.*math.sin(angle),11.*math.cos(angle)
            self.assertGreater(sim.driving_speed_limit(road,0.,()),road.speed)
        peer.heading=-.15
        peer.vx,peer.vz=11.*math.sin(peer.heading),11.*math.cos(peer.heading)
        self.assertLess(sim.driving_speed_limit(road,0.,()),road.speed)
        for tick in range(140):
            road.advance(.05,(0.,0.),sim.driving_speed_limit(road,0.,()))
            peer.x=max(1.4,peer.x+peer.vx*.05)
            peer.z+=peer.vz*.05
            if peer.x==1.4:peer.heading=peer.vx=0.
            player=Body(road.x,road.z,road.heading,0.,0.,0.,1500.,2.2,.95)
            self.assertIsNone(contact(player,peer))
        self.assertGreater(road.z,80.)

    def test_aggressive_driver_prepares_pass_early_but_checks_fast_rear_traffic(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=((0.,0.),(0.,1200.))
        ride.x,ride.z,ride.heading,ride.speed=1.8,140.,0.,24.
        ride.toggle_autopilot()
        ride.autopilot.limits=[36.]
        sim=traffic.Traffic()
        path=traffic.make_route(ride.shop_route,lane_count=2,motorway=True)
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        sim.bodies={0:Body(1.8,248.,0.,0.,17.,0.,1500.,2.3,.95)}
        sim.choose_passing_lane(ride,0.,(),2.3)
        self.assertFalse(ride.autopilot.passing)
        ride.aggressive=True
        sim.bodies[1]=Body(-1.8,110.,0.,0.,39.,0.,1500.,2.3,.95)
        sim.choose_passing_lane(ride,0.,(),2.3)
        self.assertFalse(ride.autopilot.passing)
        del sim.bodies[1]
        sim.choose_passing_lane(ride,0.,(),2.3)
        self.assertTrue(ride.autopilot.passing)

    def test_aggressive_driver_rolls_clear_red_only_and_never_bypasses_a_crossing(self):
        from pnw.road_signals import RED,GREEN
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=((0.,0.),(0.,240.))
        ride.x,ride.z,ride.heading,ride.speed=1.4,0.,0.,0.
        ride.toggle_autopilot()
        sim=traffic.Traffic()
        sim.signals=[(0.,8.,0.,(RED,GREEN),0.)]
        def limit(walkers=()):
            return sim.driving_speed_limit(ride,0.,(),walkers=walkers)
        self.assertEqual(limit(),0)
        ride.aggressive=True
        self.assertAlmostEqual(limit(),4.)
        cross=Body(-51.,8.,math.pi/2,17.,0.,0.,1500.,2.3,.95)
        sim.bodies[0]=cross
        self.assertEqual(limit(),0)
        sim.bodies.clear()
        self.assertEqual(limit([Body(5.,8.,0.,0.,0.,0.,75.,.32,.32)]),0)
        ride.wetness=.5
        self.assertEqual(limit(),0)
        ride.wetness=0.
        sim.signals.append((0.,10.,0.,None,0.))
        self.assertLess(limit(),4.)
        sim.signals=[(0.,8.,0.,'meter',0.)]
        self.assertEqual(limit(),0)

    def test_autopilot_waits_for_fast_passer_then_overtakes_and_returns(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sr99-northbound')
        ride.shop_route=ride.route=((0.,0.),(0.,350.),(0.,1200.))
        ride.x,ride.z,ride.heading,ride.speed=1.8,170.,0.,22.
        ride.toggle_autopilot()
        sim=traffic.Traffic()
        path=traffic.make_route(ride.route,lane_count=2,motorway=True)
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        leader=Body(1.8,210.,0.,0.,12.,0.,1500.,2.3,.95)
        passer=Body(-1.8,147.,0.,0.,31.,0.,1500.,2.3,.95)
        sim.bodies={0:leader,1:passer}
        passed=False
        returned=False
        for _ in range(650):
            ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
            for vehicle in (leader,passer):
                vehicle.z+=vehicle.vz*.05
                if abs(ride.z-vehicle.z)<4.6:self.assertGreater(abs(ride.x-vehicle.x),1.9)
            if passer.z<ride.z+4.6:self.assertGreater(ride.x,.9)
            if ride.z>leader.z and ride.x<-.9:passed=True
            if passed and ride.x>1.4:returned=True
        self.assertTrue(passed)
        self.assertTrue(returned)
        self.assertGreater(ride.speed,leader.vz+5.)

    def test_queue_near_a_way_boundary_can_use_the_adjacent_lane(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=((.12,0.),(.12,110.))
        ride.x,ride.z,ride.heading=1.56,20.,0.
        ride.toggle_autopilot()
        # The planner and traffic path put this endpoint in neighboring cells.
        path=traffic.make_route([(-.24,0.),(-.24,110.)],lane_count=2,motorway=True)
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        van=Body(1.56,40.,0.,0.,0.,0.,2500.,2.8,1.)
        blocker=Body(-2.04,20.,0.,0.,0.,0.,1500.,2.3,.95)
        sim.choose_passing_lane(ride,0.,(van,blocker),2.3)
        self.assertFalse(ride.autopilot.passing)
        for _ in range(500):
            if ride.z>46.:break
            ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,(van,)))
            self.assertIsNone(contact(Body(ride.x,ride.z,ride.heading,0,0,0,1500.,2.3,.95),van))
        self.assertGreater(ride.z,46.)

    def test_vehicle_max_passes_two_leaders_on_a_three_lane_motorway(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sports-car',planned=True)
        ride.route=ride.shop_route=((0.,0.),(0.,550.),(0.,1800.))
        ride.x,ride.z,ride.heading,ride.speed=3.6,190.,0.,22.
        ride.toggle_autopilot()
        ride.toggle_autopilot_speed()
        path=traffic.make_route(ride.route,lane_count=3,motorway=True,
                                decks={(ride.route[0],ride.route[1]):4})
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        slow=Body(3.6,260.,0.,0.,10.,0.,1500.,2.3,.95)
        middle=Body(0.,310.,0.,0.,13.,0.,1500.,2.3,.95)
        sim.bodies={0:slow,1:middle}
        leftmost=ride.x
        for _ in range(620):
            ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
            player=Body(ride.x,ride.z,ride.heading,0.,0.,0.,1500.,2.25,.95)
            for body in (slow,middle):
                body.z+=body.vz*.05
                self.assertIsNone(contact(player,body))
            leftmost=min(leftmost,ride.x)
        self.assertLess(leftmost,-2.5)
        self.assertGreater(ride.z,middle.z+20.)
        self.assertAlmostEqual(ride.x,3.6,delta=.4)

    def test_vehicle_max_uses_a_gap_with_matching_speed_but_yields_to_closing_traffic(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sr99-northbound')
        ride.route=ride.shop_route=((0.,0.),(0.,900.))
        ride.x,ride.z,ride.heading,ride.speed=1.8,200.,0.,22.
        ride.toggle_autopilot()
        path=traffic.make_route(ride.route,lane_count=2,motorway=True)
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        leader=Body(1.8,240.,0.,0.,15.,0.,1500.,2.3,.95)
        rear=Body(-1.8,174.,0.,0.,22.,0.,1500.,2.3,.95)
        ride.toggle_autopilot_speed()
        rear.vz=31.
        sim.choose_passing_lane(ride,0.,(leader,rear),2.3)
        self.assertEqual(ride.autopilot.lane_target,1.8)
        rear.vz=22.
        sim.choose_passing_lane(ride,0.,(leader,rear),2.3)
        self.assertEqual(ride.autopilot.lane_target,-1.8)

    def test_three_to_two_lanes_only_requires_the_ending_lane_to_move(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        route=((0.,0.),(0.,300.),(0.,650.))
        paths={7:traffic.make_route(route[:2],lane_count=3,motorway=True),
               8:traffic.make_route(route[1:],lane_count=2,motorway=True)}
        for lane in (0,1,2):
            with self.subTest(lane=lane):
                sim=traffic.Traffic()
                sim.network=paths
                sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=route
                ride.x,ride.z,ride.heading,ride.speed=3.6-3.6*lane,140.,0.,16.
                ride.toggle_autopilot()
                # Keep the receiving middle lane occupied until a gap opens.
                adjacent=Body(0.,140.,0.,0.,16.,0.,1500.,2.25,.95)
                if lane==2:
                    sim.bodies={1:adjacent}
                    sim.choose_passing_lane(ride,0.,(),2.25)
                    self.assertEqual(ride.autopilot.lane_target,-3.6)
                    self.assertLess(ride.autopilot.merge_speed,math.inf)
                sim.bodies={}
                sim.choose_passing_lane(ride,0.,(),2.25)
                self.assertEqual(ride.autopilot.lane_target,3.6-3.6*min(lane,1))
                # Through traffic on the right keeps the left through lane in use.
                for _ in range(700):
                    if ride.z>325.:break
                    blocker=Body(3.6 if ride.z<300. else 1.8,ride.z,0.,0.,ride.speed,0.,1500.,2.25,.95)
                    sim.bodies={1:blocker} if lane else {}
                    ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
                    if lane:self.assertIsNone(contact(Body(ride.x,ride.z,ride.heading,0,0,0,1500.,2.25,.95),blocker))
                self.assertGreater(ride.z,325.)
                self.assertAlmostEqual(ride.x,1.8 if lane==0 else -1.8,delta=.6)

    def test_stopped_queue_can_pass_between_surviving_lanes_before_a_drop(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body,contact
        route=((0.,0.),(0.,300.),(0.,650.))
        sim=traffic.Traffic()
        sim.network={7:traffic.make_route(route[:2],lane_count=5,motorway=True),
                     8:traffic.make_route(route[1:],lane_count=4,motorway=True)}
        sim.by_cell={cell:[7,8] for path in sim.network.values() for cell in path[2]}
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=route
        ride.x,ride.z,ride.heading,ride.speed=7.2,242.,0.,0.
        ride.toggle_autopilot()
        leader=Body(6.55,255.5,0.,0.,0.,0.,1500.,2.44,.95)
        sim.bodies={1:leader,2:Body(3.6,219.,0.,0.,18.,0.,1500.,2.25,.95)}
        sim.choose_passing_lane(ride,0.,(),2.25)
        self.assertEqual(ride.autopilot.lane_target,7.2)
        del sim.bodies[2]
        for tick in range(500):
            ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
            self.assertIsNone(contact(Body(ride.x,ride.z,ride.heading,0,0,0,1500.,2.25,.95),leader))
            if ride.z>325.:break
        self.assertGreater(ride.z,325.)

    def test_narrow_bridge_approach_keeps_through_lane_and_clears_rails_after_late_gap(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body,StreetObstacles,vehicle_wall_contacts
        route=((0.,0.),(0.,300.),(0.,650.))
        paths={7:traffic.make_route(route[:2],lane_count=3,motorway=True),
               8:traffic.make_route(route[1:],lane_count=2,motorway=True)}
        rails=StreetObstacles([],0)
        for x in (-4.15,4.15):rails.add_wall(x,300.,x,390.,0.,1.)
        for start,release in ((-3.6,0.),(-3.6,25.),(3.6,150.)):
            with self.subTest(start=start,release=release):
                sim=traffic.Traffic()
                sim.network=paths
                sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=route
                ride.x,ride.z,ride.heading,ride.speed=start,150.,0.,27.
                ride.toggle_autopilot()
                ride.toggle_autopilot_speed()
                ride.wetness=1.
                slowest=ride.speed
                for tick in range(700):
                    if ride.z>324.:break
                    if tick<410 and 300.-ride.z>release:
                        sim.bodies={1:Body(0.,ride.z,0.,0.,ride.speed,0.,1500.,2.25,.95)}
                    else:sim.bodies={}
                    limit=sim.driving_speed_limit(ride,0.,(),walls=(rails,),ground=lambda x,z:0.)
                    ride.advance(.05,(0.,0.),limit)
                    slowest=min(slowest,ride.speed)
                    self.assertIsNone(next(vehicle_wall_contacts(ride.actor_kind,ride.x,ride.z,.75,
                        math.sin(ride.heading),math.cos(ride.heading),(rails,)),None))
                    if start>0:self.assertGreater(ride.x,1.4)
                self.assertGreater(ride.z,324.)
                if not release:self.assertLess(slowest,.1)
                else:self.assertGreater(slowest,1.)

    def test_widening_highway_keeps_inside_lanes_open_from_a_standing_start(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        route=((0.,0.),(0.,200.),(0.,520.))
        paths={7:traffic.make_route(route[:2],lane_count=4,motorway=True),
               8:traffic.make_route(route[1:],lane_count=5,motorway=True)}
        sim=traffic.Traffic()
        sim.network=paths
        sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
        for lane in range(4):
            with self.subTest(lane=lane):
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=route
                ride.x,ride.z,ride.heading,ride.speed=5.4-3.6*lane,192.,0.,0.
                ride.toggle_autopilot()
                follower=Body(ride.x,187.,0.,0.,0.,0.,1500.,2.25,.95)
                sim.bodies={1:follower}
                sim.choose_passing_lane(ride,0.,(),2.25)
                self.assertEqual(ride.autopilot.continuing_lane,(1,lane))
                for _ in range(160):
                    ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
                    if ride.z>225.:break
                self.assertGreater(ride.z,225.)

    def test_wider_mainline_does_not_keep_inside_lanes_open_for_a_shallow_exit(self):
        from pnw.outings import StreetRide
        start,node,mainline,ramp=(0.,0.),(0.,300.),(0.,550.),(18.,550.)
        paths={7:traffic.make_route([start,node],lane_count=4,motorway=True),
               8:traffic.make_route([node,mainline],lane_count=5,motorway=True),
               9:traffic.make_route([node,ramp],lane_count=1)}
        sim=traffic.Traffic()
        sim.network=paths
        sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
        ride=StreetRide('sports-car',planned=True)
        ride.x,ride.z,ride.heading,ride.speed=-5.4,240.,0.,16.
        ride.shop_route=(start,node,ramp)
        ride.toggle_autopilot()
        sim.choose_passing_lane(ride,0.,(),2.25)
        self.assertAlmostEqual(ride.autopilot.lane_target,-1.8)
        self.assertLess(ride.autopilot.merge_speed,math.inf)

    def test_left_fork_keeps_its_lanes_and_approaches_one_lane_at_a_time(self):
        from pnw.outings import StreetRide
        a,node,left,right=(0.,0.),(0.,300.),(-15.,430.),(17.,430.)
        paths={7:traffic.make_route([a,node],lane_count=4,motorway=True),
               8:traffic.make_route([node,left],lane_count=2,motorway=True),
               9:traffic.make_route([node,right],lane_count=2,motorway=True)}
        for side in (left,right):
            for lane in range(4):
                sim=traffic.Traffic()
                sim.network=paths
                sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=(a,node,side)
                ride.x,ride.z,ride.heading,ride.speed=5.4-3.6*lane,165.,0.,16.
                ride.toggle_autopilot()
                sim.choose_passing_lane(ride,0.,(),2.25)
                adjacent=lane
                if side==left and lane<2:adjacent+=1
                if side==right and lane>1:adjacent-=1
                self.assertAlmostEqual(ride.autopilot.lane_target,5.4-3.6*adjacent)

    def test_two_lane_fork_leaves_steering_room_when_the_first_gap_opens(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        a,node,left,right=(0.,0.),(0.,300.),(-15.,430.),(17.,430.)
        paths={7:traffic.make_route([a,node],lane_count=4,motorway=True),
               8:traffic.make_route([node,left],lane_count=2,motorway=True),
               9:traffic.make_route([node,right],lane_count=2,motorway=True)}
        sim=traffic.Traffic()
        sim.network=paths
        sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=(a,node,left)
        ride.x,ride.z,ride.heading,ride.speed=5.4,255.,0.,0.
        ride.toggle_autopilot()
        beside=Body(1.8,255.,0.,0.,0.,0.,1500.,2.25,.95)
        sim.choose_passing_lane(ride,0.,(beside,),2.25)
        pilot=ride.autopilot
        self.assertAlmostEqual(pilot.lane_target,5.4)
        self.assertEqual(pilot.merge_speed,0.)
        sim.choose_passing_lane(ride,0.,(),2.25)
        self.assertAlmostEqual(pilot.lane_target,1.8)
        sim.choose_passing_lane(ride,0.,(),2.25)
        self.assertGreater(pilot.merge_speed,0.)
        self.assertAlmostEqual(pilot.lane_target,1.8)

    def test_stopped_queue_allows_a_mandatory_merge_ahead_of_a_waiting_car(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        a,node,through,ramp=(0.,0.),(0.,300.),(0.,550.),(83.,550.)
        paths={7:traffic.make_route([a,node],lane_count=6,motorway=True),
               8:traffic.make_route([node,through],lane_count=4,motorway=True),
               9:traffic.make_route([node,ramp],lane_count=2)}
        sim=traffic.Traffic()
        sim.network=paths
        sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
        sim.entrances=traffic.fork_entrances(paths,sim.by_cell)
        for gap,speed,expected in ((4.3,0.,1.8),(2.,0.,5.4),(4.3,3.,5.4)):
            with self.subTest(gap=gap,speed=speed):
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=(a,node,through)
                ride.x,ride.z,ride.heading,ride.speed=5.4,292.,0.,0.
                ride.toggle_autopilot()
                rear=Body(1.8,292.-4.5-gap,0.,0.,speed,0.,1500.,2.25,.95)
                sim.choose_passing_lane(ride,0.,(rear,),2.25)
                self.assertAlmostEqual(ride.autopilot.lane_target,expected)

    def test_stopped_car_offset_within_dropping_lane_can_accept_a_gap(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body,StreetObstacles
        a,node,through,ramp=(0.,0.),(0.,300.),(0.,550.),(83.,550.)
        paths={7:traffic.make_route([a,node],lane_count=3,motorway=True),
               8:traffic.make_route([node,through],lane_count=2,motorway=True),
               9:traffic.make_route([node,ramp],lane_count=1)}
        sim=traffic.Traffic()
        sim.network=paths
        sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
        sim.entrances=traffic.fork_entrances(paths,sim.by_cell)
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=(a,node,through)
        ride.x,ride.z,ride.heading,ride.speed=3.6,296.,0.,0.
        ride.toggle_autopilot()
        beside=Body(0.,296.,0.,0.,0.,0.,1500.,2.25,.95)
        sim.choose_passing_lane(ride,0.,(beside,),2.25)
        pilot=ride.autopilot
        ride.x=2.69
        sim.choose_passing_lane(ride,0.,(beside,),2.25)
        self.assertAlmostEqual(pilot.lane_target,3.6)
        self.assertEqual(pilot.merge_speed,0.)
        wall=StreetObstacles([],0)
        wall.add_wall(1.3,296.,1.3,300.,0.,1.)
        sim.choose_passing_lane(ride,0.,(),2.25,walls=(wall,),ground=lambda x,z:0.)
        self.assertAlmostEqual(pilot.lane_target,3.6)
        sim.choose_passing_lane(ride,0.,(),2.25)
        self.assertAlmostEqual(pilot.lane_target,0.)
        sim.choose_passing_lane(ride,0.,(),2.25)
        self.assertGreater(pilot.merge_speed,0.)

    def test_shared_freeway_exit_lane_reaches_either_branch_with_a_car_alongside(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        start,node,through,exit_end=(0.,0.),(0.,300.),(0.,550.),(83.,550.)
        paths={7:traffic.make_route([start,node],lane_count=5,motorway=True),
               8:traffic.make_route([node,through],lane_count=4,motorway=True),
               9:traffic.make_route([node,exit_end],lane_count=2)}
        sim=traffic.Traffic()
        sim.network=paths
        sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
        sim.entrances=traffic.fork_entrances(paths,sim.by_cell)
        self.assertAlmostEqual(sim.entrances[8][0],-1.8)
        self.assertAlmostEqual(sim.entrances[9][0],5.4)
        _,ambient=traffic.road_connections(7,paths[7],paths)
        self.assertEqual(ambient,((9,0),(8,0),(8,1),(8,2),(8,3)))
        for branch,receiving in ((through,0),(exit_end,1)):
            with self.subTest(branch=branch):
                ride=StreetRide('sports-car',planned=True)
                ride.shop_route=(start,node,branch)
                ride.x,ride.z,ride.heading,ride.speed=3.6,274.,0.,16.
                ride.toggle_autopilot()
                beside=Body(7.2,274.,0.,0.,16.,0.,1500.,2.25,.95)
                sim.choose_passing_lane(ride,0.,(beside,),2.25)
                self.assertAlmostEqual(ride.autopilot.lane_target,3.6)
                self.assertEqual(ride.autopilot.continuing_lane,(1,receiving))
                self.assertEqual(ride.autopilot.merge_speed,math.inf)

    def test_lane_added_by_a_parallel_merge_stays_with_its_approach(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        node=(0.,0.)
        right,left,end=(16.,-240.),(-16.,-240.),(0.,300.)
        paths={7:traffic.make_route([right,node],lane_count=2,motorway=True),
               8:traffic.make_route([left,node],lane_count=2,motorway=True),
               9:traffic.make_route([node,end],lane_count=4,motorway=True)}
        sim=traffic.Traffic()
        sim.network=paths
        sim.by_cell={cell:list(paths) for path in paths.values() for cell in path[2]}
        sim.approaches=traffic.merge_approaches(paths,sim.by_cell)
        for direction,start in ((7,right),(8,left)):
            with self.subTest(direction=direction):
                path=paths[direction]
                _,receiving,shift,run=sim.approaches[direction]
                at=path[1][-1]-18.
                x,z,h=traffic.point(path,at,traffic.lane_offset(1))
                offset=shift*(1.-18./run)
                ride=StreetRide('sports-car',planned=True)
                ride.x,ride.z,ride.heading=x+offset*math.cos(h),z-offset*math.sin(h),h
                ride.shop_route=(start,node,end)
                ride.toggle_autopilot()
                neighbor=Body(ride.x+3.6*math.cos(h),ride.z-3.6*math.sin(h),h,0,0,0,1500.,2.25,.95)
                sim.choose_passing_lane(ride,0.,(neighbor,),2.25)
                self.assertEqual(ride.autopilot.continuing_lane,(1,1+receiving))
                self.assertAlmostEqual(ride.autopilot.lane_target,-1.8+offset)
                self.assertEqual(ride.autopilot.merge_speed,math.inf)

    def test_trip_can_end_in_a_through_lane_with_the_right_lane_occupied(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        route=((0.,0.),(0.,200.))
        path=traffic.make_route(route,lane_count=3,motorway=True)
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=route
        ride.x,ride.z,ride.heading,ride.speed=0.,170.,0.,9.
        ride.toggle_autopilot()
        for _ in range(400):
            if ride.autopilot is None:break
            beside=Body(3.6,ride.z,0.,0.,ride.speed,0.,1500.,2.25,.95)
            ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,(beside,)))
            self.assertAlmostEqual(ride.x,0.,delta=.25)
        self.assertIsNone(ride.autopilot)
        self.assertGreater(ride.z,198.)

    def test_traffic_lane_centers_meet_across_an_internal_width_change(self):
        route=traffic.make_route([(0.,0.),(0.,120.),(0.,280.)],lane_count=3,motorway=True)
        route[0][1]=(*route[0][1][:5],2,None)
        for lane in (0,1):
            x=[traffic.point(route,at,traffic.lane_offset(lane))[0] for at in range(65,126)]
            self.assertAlmostEqual(x[0]-x[-1],1.8)
            self.assertLess(max(abs(b-a) for a,b in pairwise(x)),.07)

    def test_npc_in_a_dropping_lane_waits_for_a_gap_before_the_connector(self):
        from pnw.vehicle_impact import Body
        a,b=10000010,10000014
        roads={a:traffic.make_route([(0.,0.),(0.,300.)],lane_count=3,motorway=True),
               b:traffic.make_route([(0.,300.),(0.,800.)],lane_count=2,motorway=True)}
        sim=traffic.Traffic()
        key=(a,1,12)
        sim.cars[key]=(185.,15.,False)
        sim.lanes[key]=2
        sim.bodies[key]=Body(-3.6,185.,0.,0.,15.,0.,1500.,2.25,.95)
        queue=[Body(0.,z,0.,0.,0.,0.,1500.,2.25,.95) for z in range(174,305,8)]
        with (patch.object(traffic,'traffic_tile',return_value=roads.items()),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            for tick in range(700):
                sim.update(0.,280.,tick*.1,190.,parked=queue if tick<250 else ())
                if tick==249:
                    self.assertIn(key,sim.cars)
                    self.assertLess(sim.bodies[key].z,288.)
                    self.assertEqual(sim.lanes[key],2)
                if any(k[0]==b and car.z>325. for k,car in sim.bodies.items()):break
            else:self.fail('The ending lane did not clear after the receiving lane opened')

    def test_advance_signs_distinguish_lane_drops_from_entering_traffic(self):
        def road(points,count):return traffic.make_route(points,lane_count=count,motorway=True)
        paths={7:road([(0.,0.),(0.,400.)],3),8:road([(0.,400.),(0.,650.),(0.,900.)],2),
               9:road([(12.,580.),(0.,650.)],1)}
        cells={cell:list(paths) for route in paths.values() for cell in route[2]}
        signs=traffic.motorway_warnings(paths,cells,{})
        self.assertEqual({s[-1] for s in signs},{0,1})
        for (x,z),cx,cz,yaw,deck,symbol in signs:
            self.assertGreater(x if symbol else -x,3.6 if symbol else 5.4)
            self.assertAlmostEqual(yaw,0.)
            self.assertAlmostEqual(z,(650. if symbol else 400.)-180.)

    def test_shared_node_merge_warns_upstream_on_the_through_road(self):
        def road(points,count):return traffic.make_route(points,lane_count=count,motorway=True)
        for side in (-1,1):
            paths={7:road([(0.,0.),(0.,400.)],2),8:road([(0.,400.),(0.,800.)],2),
                   9:road([(30.*side,300.),(0.,400.)],1)}
            cells={cell:list(paths) for route in paths.values() for cell in route[2]}
            sign,=traffic.motorway_warnings(paths,cells,{})
            self.assertEqual(sign[-1],side)
            self.assertGreater(sign[0][0]*side,3.6)
            self.assertEqual(sign[2],220.)

    def test_return_from_passing_lane_waits_for_end_of_barrier(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import StreetObstacles
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=((0.,0.),(0.,400.))
        ride.x,ride.z,ride.heading,ride.speed=-1.8,200.,0.,20.
        ride.toggle_autopilot()
        path=traffic.make_route(ride.shop_route,lane_count=2,motorway=True)
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        wall=StreetObstacles([],0)
        wall.add_wall(0.,195.,0.,235.,0.,1.1)
        for position,elevation,expected in ((200.,0.,-1.8),(200.,6.,1.8),(240.,0.,1.8)):
            ride.z=position
            ride.autopilot.lane_target=-1.8
            sim.choose_passing_lane(ride,elevation,(),2.3,walls=(wall,),ground=lambda x,z:elevation)
            self.assertEqual(ride.autopilot.lane_target,expected)

    def test_outer_lane_obstruction_before_a_distant_turn_allows_a_safe_pass(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body,StreetObstacles
        route=((0.,0.),(0.,600.),(100.,600.))
        path=traffic.make_route(route[:2],lane_count=2,motorway=True)
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        wall=StreetObstacles([],0)
        wall.add_wall(2.3,290.,2.3,310.,0.,1.)
        closing=Body(-1.8,180.,0.,0.,33.,0.,1500.,2.3,.95)
        for other,expected in (((closing,),1.8),((),-1.8)):
            ride=StreetRide('sports-car',planned=True)
            ride.shop_route=route
            ride.x,ride.z,ride.heading,ride.speed=1.8,200.,0.,30.
            ride.toggle_autopilot()
            ride.toggle_autopilot_speed()
            sim.choose_passing_lane(ride,0.,other,2.3,walls=(wall,),ground=lambda x,z:0.)
            self.assertAlmostEqual(ride.autopilot.lane_target,expected)

    def test_driver_leaves_lane_before_a_protruding_median(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import StreetObstacles
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=((0.,0.),(0.,600.))
        ride.x,ride.z,ride.heading,ride.speed=-1.8,200.,0.,30.
        ride.toggle_autopilot()
        ride.toggle_autopilot_speed()
        path=traffic.make_route(ride.shop_route,lane_count=2,motorway=True)
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        wall=StreetObstacles([],0)
        wall.add_wall(-2.3,290.,-2.3,310.,0.,1.)
        # A slower leader in the right lane would normally keep us passing.
        from pnw.vehicle_impact import Body
        leader=Body(1.8,265.,0.,0.,18.,0.,1500.,2.3,.95)
        for elevation,expected in ((6.,-1.8),(0.,1.8)):
            ride.autopilot.lane_target=-1.8
            sim.choose_passing_lane(ride,0.,(leader,),2.3,walls=(wall,),ground=lambda x,z:elevation)
            self.assertEqual(ride.autopilot.lane_target,expected)

    def test_occupied_right_lane_at_a_way_split_does_not_stop_the_through_lane(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        route=((0.,0.),(0.,100.),(0.,400.))
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=route
        ride.x,ride.z,ride.heading,ride.speed=-1.8,70.,0.,16.
        ride.toggle_autopilot()
        ride.toggle_autopilot_speed()
        sim=traffic.Traffic()
        sim.network={7:traffic.make_route(route[:2],lane_count=2,motorway=True),
                     8:traffic.make_route(route[1:],lane_count=2,motorway=True)}
        sim.by_cell={cell:[7,8] for path in sim.network.values() for cell in path[2]}
        other=Body(1.8,70.,0.,0.,16.,0.,1500.,2.3,.95)
        for _ in range(80):
            other.z=ride.z
            cap=sim.driving_speed_limit(ride,0.,(other,))
            ride.advance(.05,(0.,0.),cap)
            self.assertIsNotNone(ride.autopilot)
            self.assertLess(ride.x,0.)
        self.assertGreater(ride.z,120.)
        self.assertGreater(ride.speed,16.)

    def test_wide_freeway_measures_departure_from_the_selected_lane(self):
        from pnw.outings import StreetRide
        ride=StreetRide('sports-car',planned=True)
        ride.shop_route=((0.,0.),(0.,400.))
        ride.x,ride.z,ride.heading=10.8,100.,0.
        with patch('pnw.regional_roads.nearby',return_value=[(0.,80.,0.,40.,1600.,12.6)]):
            ride.toggle_autopilot()
        pilot=ride.autopilot
        self.assertAlmostEqual(pilot.lane_offset,10.8)
        self.assertIsNotNone(pilot.controls(10.8,100.,0.,20.,math.inf))
        self.assertIsNone(pilot.controls(25.,100.,0.,20.,math.inf))
        ride.toggle_autopilot()
        with patch('pnw.regional_roads.nearby',return_value=[(10.,80.,0.,40.,1600.,12.6)]):
            ride.toggle_autopilot()
        self.assertIsNone(ride.autopilot)

    def test_engaging_in_passing_lane_waits_for_clearance_to_return(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sr99-northbound')
        ride.shop_route=ride.route=((0.,0.),(0.,400.))
        ride.x,ride.z,ride.heading,ride.speed=-1.8,240.,0.,20.
        ride.toggle_autopilot()
        path=traffic.make_route(ride.route,lane_count=2,motorway=True)
        sim=traffic.Traffic()
        sim.network={7:path}
        sim.by_cell={cell:[7] for cell in path[2]}
        alongside=Body(1.8,239.,0.,0.,20.,0.,1500.,2.3,.95)
        sim.choose_passing_lane(ride,0.,(alongside,),2.3)
        self.assertEqual(ride.autopilot.lane_target,-1.8)
        alongside.z=170.
        sim.choose_passing_lane(ride,0.,(alongside,),2.3)
        self.assertEqual(ride.autopilot.lane_target,1.8)

    def test_autopilot_requires_a_continuing_same_direction_through_lane(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        ride=StreetRide('sr99-northbound')
        ride.shop_route=ride.route=((0.,0.),(0.,400.))
        ride.x,ride.z,ride.heading,ride.speed=1.8,175.,0.,20.
        ride.toggle_autopilot()
        sim=traffic.Traffic()
        leader=Body(1.8,205.,0.,0.,9.,0.,1500.,2.3,.95)
        for count,motorway,reverse,station in ((0,True,False,175.),(1,True,False,175.),
                (2,False,False,175.),(2,True,True,175.),(2,True,False,345.)):
            with self.subTest(count=count,motorway=motorway,reverse=reverse,station=station):
                ride.z=station
                leader.z=station+30.
                path=traffic.make_route(ride.route[::-1] if reverse else ride.route,
                                        lane_count=count,motorway=motorway)
                sim.network={7:path}
                sim.by_cell={cell:[7] for cell in path[2]}
                sim.choose_passing_lane(ride,0.,(leader,),2.3)
                self.assertFalse(ride.autopilot.passing)

    def test_vehicle_max_passes_offset_motorcycle_and_checks_receiving_lane(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        for count,offset in ((2,1.68),(3,0.)):
            with self.subTest(lanes=count):
                ride=StreetRide('sports-car',planned=True)
                ride.route=ride.shop_route=((0.,0.),(0.,350.),(0.,1200.))
                ride.x,ride.z,ride.heading,ride.speed=(count-1)*1.8,210.,0.,17.88
                ride.toggle_autopilot()
                ride.toggle_autopilot_speed()
                sim=traffic.Traffic()
                first=traffic.make_route(ride.route[:2],lane_count=count,motorway=True)
                second=traffic.make_route(ride.route[1:],lane_count=2,motorway=True)
                sim.network={7:first,8:second}
                sim.by_cell={cell:[7,8] for path in sim.network.values() for cell in path[2]}
                bike=Body(ride.x+offset,244.,0.,0.,17.88,0.,260.,1.,.36)
                rear=Body(ride.x-3.6,192.,0.,0.,30.,0.,1500.,2.3,.95)
                sim.bodies={0:bike,1:rear}
                sim.choose_passing_lane(ride,0.,(),2.25)
                self.assertFalse(ride.autopilot.passing)
                del sim.bodies[1]
                sim.choose_passing_lane(ride,0.,(),2.25)
                self.assertTrue(ride.autopilot.passing)
                self.assertAlmostEqual(ride.autopilot.lane_target,ride.x-3.6)
                for _ in range(240):
                    ride.advance(.05,(0.,0.),sim.driving_speed_limit(ride,0.,()))
                    bike.z+=bike.vz*.05
                    if count==3:bike.x=3.6+sim.lane_taper(350.-bike.z,17.88,-1.8)
                    self.assertIsNone(contact(Body(ride.x,ride.z,ride.heading,0.,0.,0.,1500.,2.25,.95),bike))
                self.assertGreater(ride.z,bike.z+10.)

    def test_motorcycle_offset_in_the_merge_lane_is_detected_early(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        road=StreetRide('sr99-northbound')
        road.x,road.z,road.heading,road.speed=1.4,0.,0.,23.
        road.route=road.shop_route=((0.,0.),(0.,180.))
        road.toggle_autopilot()
        bike=Body(-.15,54.,0.,0.,10.,0.,260.,1.,.36)
        sim=traffic.Traffic()
        self.assertLess(sim.driving_speed_limit(road,0.,(bike,)),road.speed)
        bike.x=1.4-3.6
        self.assertEqual(sim.driving_speed_limit(road,0.,(bike,)),math.inf)

    def test_obstacles_follow_the_route_around_a_bend(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        road=StreetRide('sr99-northbound')
        road.x,road.z,road.heading,road.speed=1.4,0.,0.,20.
        road.route=road.shop_route=((0.,0.),(0.,20.),(25.,45.),(50.,70.))
        road.toggle_autopilot()
        scene=traffic.Traffic()
        car=Body(1.4,45.,0.,0.,0.,0.,1500.,2.,.95)
        self.assertEqual(scene.driving_speed_limit(road,0.,(car,)),math.inf)
        car.x=26.
        self.assertLess(scene.driving_speed_limit(road,0.,(car,)),road.speed)

    def test_autopilot_stops_behind_surface_traffic_on_a_grade(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        road=StreetRide('sports-car')
        road.x,road.z,road.heading,road.speed=1.4,0.,0.,30.
        road.shop_route=((0.,0.),(0.,500.))
        road.toggle_autopilot()
        road.toggle_autopilot_speed()
        sim=traffic.Traffic()
        leader=Body(1.4,100.,0.,0.,0.,0.,1500.,2.3,.95,elevation=8.)
        leader.deck=44
        self.assertEqual(sim.driving_speed_limit(road,0.,(leader,)),math.inf)
        leader.deck=-1
        for _ in range(250):
            road.advance(.05,(0.,0.),sim.driving_speed_limit(road,.08*road.z,(leader,)))
            self.assertLess(road.z,95.)
        self.assertLess(road.speed,.1)
        self.assertGreater(road.z,85.)

    def test_highway_lane_correction_does_not_trigger_a_brake_step(self):
        from pnw.road_autopilot import RouteDriver
        pilot=RouteDriver(((0.,0.),(0.,600.)),1.4,0.,0.,limit=55*.44704)
        for heading in (.049,.051):
            steer,target=pilot.controls(1.4,100.,heading,55*.44704,math.inf)
            self.assertLess(steer,0.)
            self.assertAlmostEqual(target,55*.44704)

    def test_destination_autopilot_hands_back_manual_control(self):
        from pnw.outings import StreetRide
        road=StreetRide('sr99-southbound')
        road.x=road.z=road.heading=0.
        road.shop_route=((0.,0.),(0.,30.))
        road.toggle_autopilot()
        self.assertIsNotNone(road.autopilot)
        road.advance(.05,(.8,0.))
        self.assertIsNone(road.autopilot)
        self.assertGreater(road.steer,0.)

    def test_tunnel_destinations_do_not_create_or_complete_a_delivery(self):
        from pnw.outings import StreetRide
        for direction in ('northbound','southbound'):
            road=StreetRide('sr99-'+direction)
            road.x,road.z=road.route[-1]
            road.advance(.05,(0.,0.))
            self.assertIsNone(road.delivery_goal)
            self.assertFalse(road.delivered)
        market=StreetRide('car')
        market.x,market.z=market.delivery_goal
        market.advance(.05,(0.,0.))
        self.assertTrue(market.delivered)

    def test_sedan_and_wrecker_keep_parking_lock_and_limit_highway_steering(self):
        from pnw.outings import StreetRide
        for kind in (14,62):
            road=StreetRide('sr99-northbound')
            road.actor_kind=kind
            for speed in (1.,45*.44704):
                road.speed,road.steer,road.heading=speed,1.,0.
                road.advance(.05,(1.,0.))
                yaw_rate=road.heading/.05
                if speed==1.:
                    self.assertGreater(yaw_rate,.15)
                else:self.assertLessEqual(yaw_rate*road.speed,7.51)
            road.speed=0.
            road.advance(.1,(0.,-1.))
            self.assertTrue(0.<road.speed<=.36)

    def test_walker_steps_aside_at_creeping_speed(self):
        from pnw.foot_contacts import FootContacts
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        people=FootContacts()
        person=Body(0.,2.5,0.,0.,0.,0.,75.,.32,.32)
        person.walker_key=(0,123)
        road=StreetRide('sr99-northbound')
        road.x,road.z,road.heading,road.speed=0.,.1,0.,1.
        road.strike_walkers((0.,0.),0.,[person],people.hit)
        self.assertEqual((road.speed,road.z),(1.,.1))
        self.assertIn(person.walker_key,people.dodges)
        self.assertFalse(people.incidents)

    def test_sr99_driver_reaches_limit_and_stops_after_short_final_segment(self):
        from pnw.outings import StreetRide
        road = StreetRide('sr99-northbound')
        road.x, road.z, road.heading = 1.4, 0., 0.
        road.route = road.shop_route = ((0., 0.), (0., 490.), (0., 495.), (0., 500.))
        road.toggle_autopilot()
        speeds = []
        for _ in range(1000):
            road.advance(.05, (0., 0.))
            speeds.append(road.speed)
            if road.autopilot is None:break
        self.assertAlmostEqual(max(speeds) / .44704, 55., places=1)
        self.assertEqual(road.speed, 0.)
        self.assertLess(math.dist((road.x, road.z), road.route[-1]), 2.)

    def test_vehicle_max_mode_can_reach_vehicle_limit_and_switch_back_in_motion(self):
        from pnw.outings import StreetRide
        road=StreetRide('sr99-northbound')
        road.x,road.z,road.heading=1.4,0.,0.
        road.route=road.shop_route=((0.,0.),(0.,1600.))
        road.toggle_autopilot_speed()
        road.toggle_autopilot()
        for _ in range(400):road.advance(.05,(0.,0.))
        self.assertAlmostEqual(road.speed,32.,places=2)
        self.assertAlmostEqual(road.x,1.4)
        road.toggle_autopilot_speed()
        for _ in range(400):road.advance(.05,(0.,0.))
        self.assertAlmostEqual(road.speed/.44704,55.,delta=.5)
        self.assertIsNotNone(road.autopilot)

    def test_mapped_motorway_cruise_brakes_for_surface_street(self):
        from pnw.road_autopilot import RouteDriver,motorway_speeds
        a,b,c,d=(0.,0.),(0.,700.),(0.,710.),(0.,910.)
        lines=[('I 5','motorway',(a,b,c),8.,()),('Main','secondary',(c,d),5.,())]
        ways=[(1,'motorway',{'maxspeed':'60 mph'},()),(2,'secondary',{'maxspeed':'35 mph'},())]
        # Exercise the map lookup without replacing the process-wide cached index.
        with (patch('pnw.seattle_places.freeway_data',return_value={'roads':ways}),
              patch('pnw.seattle_places.freeway_lines',return_value=lines)):
            speeds=motorway_speeds.__wrapped__()
        with patch('pnw.road_autopilot.motorway_speeds',return_value=speeds):
            pilot=RouteDriver((a,b,c,d),1.4,0.,0.)
        def target(z):return pilot.controls(1.4,z,0.,25.,math.inf)[1]
        self.assertAlmostEqual(target(300.)/.44704,70.)
        self.assertLess(target(695.),12.)
        self.assertLess(target(700.),11.)
        self.assertAlmostEqual(target(711.),8.)

    def test_long_frame_advances_traffic_by_one_driving_step(self):
        self.assertAlmostEqual(traffic.traffic_step(.6,0.,object()),.1)
        self.assertAlmostEqual(traffic.traffic_step(.03,0.,object()),.03)
        self.assertEqual(traffic.traffic_step(.6,None,object()),0.)

    def test_steering_during_tow_pickup_cancels_reverse(self):
        from pnw.outings import StreetRide
        from pnw.road_recovery import stage_test_car
        truck = StreetRide('sr99-northbound')
        truck.actor_kind = 62
        truck.route = truck.shop_route = ((truck.x, truck.z), (truck.x, truck.z+200.))
        truck.toggle_autopilot()
        truck.autopilot.pickup = stage_test_car(truck, None, 0.)
        truck.advance(.05, (0., 0.))
        self.assertLess(truck.speed, 0.)
        truck.advance(.05, (.8, 0.))
        self.assertIsNone(truck.autopilot)
        self.assertGreater(truck.steer, 0.)

    def test_merge_clearance_accounts_for_closing_speed(self):
        normal=traffic.merge_clearance(25.,25.,25.)
        self.assertGreater(traffic.merge_clearance(25.,2.,25.)[0],normal[0]+25.)
        self.assertGreater(traffic.merge_clearance(25.,25.,32.)[1],normal[1]+10.)
        self.assertEqual(traffic.merge_clearance(0.,math.inf,0.),(9.,8.))

    def test_adjacent_windows_reuse_start_bins_without_sharing_mutations(self):
        route=traffic.make_route([(-6.,-5.),(-2.,-5.),(1.,-5.)])
        route.direction=12
        old=traffic.RoadCells()
        old.index_route(12,route)
        new=traffic.RoadCells()
        new.index_route(12,route)
        self.assertIs(old.starts[-2,-2],new.starts[-2,-2])
        new.index_route(21,route)
        self.assertEqual(list(new.entries(-6.,-5.)),[(12,0),(21,0)])
        new.index_route(12,route,remove=True)
        self.assertEqual(list(new.entries(-6.,-5.)),[(21,0)])
        self.assertEqual(list(old.entries(-6.,-5.)),[(12,0)])
        self.assertEqual(list(old.entries(-2.,-5.)),[(12,1)])

    def test_junction_index_matches_span_search_across_cell_edges(self):
        for edge in (-256.,0.,4.,256.):
            incoming=traffic.make_route([(edge-20.,0.),(edge-.1,0.)])
            network={10:incoming,
                     11:traffic.make_route([(edge+.1,-10.),(edge+.1,0.),(edge+10.,0.)]),
                     12:traffic.make_route([(edge+.2,0.),(edge+20.,0.)]),
                     13:traffic.make_route([(edge-.1,0.),(edge+20.,0.)],local=True)}
            with (patch.object(traffic,'pack_version',return_value=18),
                  patch.object(traffic,'traffic_tile',return_value=network.items())):
                roads,cells,_,_=traffic.prepare_window(None,(0,0,0,0))
            expected=traffic.road_connections(10,incoming,roads)
            self.assertEqual(expected,((11,10.),()))
            self.assertEqual(traffic.road_connections(10,incoming,roads,by_cell=cells),expected)

    def test_worker_prepares_junctions_and_only_reuses_same_map(self):
        from concurrent.futures import Future
        jobs=[]
        def submit(fn,*args):
            future=Future()
            jobs.append(lambda:future.set_result(fn(*args)))
            return future
        sim=traffic.Traffic(submit)
        with patch.object(traffic,'prepare_window',return_value=({}, {}, [], frozenset())), \
             patch.object(traffic,'motorway_warnings',return_value=()) as signs:
            for x,path,count in ((0.,'a',1),(256.,'a',1),(256.,'b',2)):
                sim.update(x,0.,0.,100.,scenery_path=path)
                jobs.pop()()
                self.assertEqual(signs.call_count,count)
                sim.update(x,0.,.05,100.,scenery_path=path)
                self.assertEqual(signs.call_count,count)

    def test_streaming_keeps_last_window_and_discards_obsolete_requests(self):
        from concurrent.futures import Future
        requests=[]
        def submit(fn,path,extent):
            job=Future()
            requests.append((extent,job))
            return job
        sim=traffic.Traffic(submit)
        empty=({}, {}, [], frozenset()),({}, {}, ())
        sim.update(0,0,0,100)
        sim.update(0,0,.1,100)
        self.assertEqual(len(requests),1)
        self.assertIsNone(sim.window)
        requests[0][1].set_result(empty)
        sim.update(0,0,.2,100)
        original=sim.window
        self.assertEqual(original[1],requests[0][0])
        sim.update(256,0,.3,100)
        sim.update(4096,0,.4,100)
        self.assertEqual(sim.window,original)
        requests[1][1].set_result(empty)
        sim.update(4096,0,.5,100)
        self.assertEqual(sim.window,original)
        self.assertEqual(len(requests),3)
        requests[2][1].set_result(empty)
        sim.update(4096,0,.6,100)
        self.assertEqual(sim.window[1],requests[2][0])

    def test_stored_hairpin_yields_to_a_through_lane_at_the_same_node(self):
        import zlib
        approach,bend=traffic.mapped_paths(17,9,zlib.compress(b'[[0,-100],[0,0],[40,-90]]'))
        network={r.direction:r for r in (approach,bend)}
        self.assertEqual(traffic.next_road(approach.direction,approach,network),(bend.direction,0.))
        network[20000001]=traffic.make_route([(0,0),(0,90)],lane_count=2)
        self.assertEqual(traffic.next_road(approach.direction,approach,network),(20000001,0.))

    def test_ramp_and_mainline_merge_across_a_shared_submetre_stub(self):
        import zlib
        deck={((20,-100),(0,0)):7}
        with patch.object(traffic,'mapped_decks',return_value=deck):
            ramp,=traffic.mapped_paths(301,5,zlib.compress(b'[[20,-100],[0,0],[-0.1,0]]'))
            main,=traffic.mapped_paths(302,273,zlib.compress(b'[[-4,-100],[0,0],[-0.1,0]]'))
            joined,=traffic.mapped_paths(303,277,zlib.compress(b'[[-0.1,0],[0,100]]'))
        self.assertEqual(ramp[0][-1][6],7)
        network={r.direction:r for r in (main,ramp,joined)}
        cells={cell:list(network) for r in network.values() for cell in r[2]}
        for r in (main,ramp):
            self.assertEqual(traffic.next_road(r.direction,r,network),(joined.direction,0.))
        approaches=traffic.merge_approaches(network,cells)
        self.assertEqual(approaches[ramp.direction][:2],(joined.direction,0))
        self.assertEqual(approaches[main.direction][:2],(joined.direction,1))

    def test_motorway_exit_does_not_reserve_parallel_through_lanes(self):
        from pnw.vehicle_impact import Body
        main=traffic.make_route([(0.,-168.),(0.,0.)],lane_count=6,motorway=True)
        ramp=traffic.make_route([(0.,0.),(100.,200.)],lane_count=2)
        straight=traffic.make_route([(0.,0.),(0.,240.)],lane_count=4,motorway=True)
        sim=traffic.Traffic()
        through=(100,1,6)
        for key,lane,at in (((100,1,4),0,147.),(through,2,152.66)):
            x,z,h=traffic.point(main,at,traffic.lane_offset(lane))
            sim.cars[key]=at,0.,True
            sim.lanes[key]=lane
            sim.bodies[key]=Body(x,z,h,0.,0.,0.,1500.,traffic.half_length(key[0]+key[2]),.95)
        roads=((100,main),(102,ramp),(104,straight))
        with (patch.object(traffic,'traffic_tile',return_value=roads),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            for i in range(21):
                sim.update(0.,0.,i*.05,300.)
                self.assertFalse(sim.crossings)
            self.assertGreater(sim.cars[through][1],2.)

    def test_freeway_fork_preserves_four_lanes_across_two_branches(self):
        from pnw.vehicle_impact import Body
        approach=traffic.make_route([(0.,-250.),(0.,0.)],lane_count=4,motorway=True)
        through=traffic.make_route([(0.,0.),(0.,400.)],lane_count=2,motorway=True)
        ramp_points=[(0.,0.),(45.,400.)]
        ramp=traffic.make_route(ramp_points,lane_count=2,decks={tuple(ramp_points):35})
        def height(x,z,yaw,deck):
            # The mapped deck is narrower than the combined fork entrance.
            distance=abs(x*400.-z*45.)/math.hypot(400.,45.)
            return 8. if deck!=35 or distance<2.9 else 0.
        roads=((10000010,approach),(10000012,through),(10000014,ramp))
        sim=traffic.Traffic()
        ids=[]
        for lane in range(4):
            key=(10000010,min(lane,1),lane)
            ids.append(key[0]+key[2])
            x,z,yaw=traffic.point(approach,228.,traffic.lane_offset(lane))
            sim.cars[key]=(228.,12.,False)
            sim.lanes[key]=lane
            sim.bodies[key]=Body(x,z,yaw,0.,12.,0.,1500.,2.,.95)
        with (patch.object(traffic,'traffic_tile',return_value=roads),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            for tick in range(42):
                sim.update(0.,0.,tick*.1,300.,lane_height=height)
                self.assertTrue(all(body.elevation==8. for body in sim.bodies.values()))
            actual={key[0]+key[2]:(key[0],sim.lanes[key]) for key in sim.cars}
            self.assertEqual([actual[i] for i in ids],
                             [(10000014,0),(10000014,1),(10000012,0),(10000012,1)])

    def test_ambiguous_junction_keeps_default_continuation(self):
        through=traffic.make_route([(0.,0.),(0.,100.)],lane_count=2)
        ramp=traffic.make_route([(0.,0.),(10.,100.)],lane_count=2)
        for count,motorway in ((4,False),(3,True)):
            with self.subTest(count=count,motorway=motorway):
                approach=traffic.make_route([(0.,-100.),(0.,0.)],lane_count=count,motorway=motorway)
                roads={101:approach,102:through,103:ramp}
                self.assertEqual(traffic.road_connections(101,approach,roads),((102,0.),()))

    def test_following_across_a_way_join_keeps_speed_and_bumper_clearance(self):
        from pnw.vehicle_impact import Body
        approach,outgoing=10000010,10000012
        routes={approach:traffic.make_route([(0.,-100.),(0.,0.)],lane_count=1),
                outgoing:traffic.make_route([(0.,0.),(0.,180.)],lane_count=1)}
        sim=traffic.Traffic()
        key=(approach,0,17)
        length=traffic.half_length(approach+17)
        sim.cars[key]=(60.,12.,False)
        sim.bodies[key]=Body(0.,-40.,0.,0.,12.,0.,1500.,length,.95)
        stopped=Body(0.,9.,0.,0.,0.,0.,1500.,2.4,.95)
        z=-40.
        with (patch.object(traffic,'traffic_tile',return_value=routes.items()),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            for tick in range(361):
                queue=(stopped,) if tick<200 else ()
                sim.update(0.,0.,tick*.05,160.,parked=queue)
                key,body=next(iter(sim.bodies.items()))
                self.assertLessEqual(body.z-z,body.vz*.05+.001)
                z=body.z
                if queue:self.assertLess(z+length,stopped.z-stopped.length)
                if tick==199:
                    self.assertLess(body.vz,.1)
                    self.assertGreater(z,-8.)
        self.assertEqual(key[0],outgoing)
        self.assertGreater(z,45.)

    def test_approaching_traffic_respects_long_and_angled_player_bodies(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        route=traffic.make_route([(0.,0.),(0.,800.)],lane_count=1,motorway=True)
        key=(10000040,0,7)
        with (patch.object(traffic,'traffic_tile',return_value=[(key[0],route)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0.)):
            for kind,heading,x,height in ((12,0.,0.,0.),(10,math.pi/2,2.2,0.),(12,0.,0.,7.)):
                driver=StreetRide('sports-car',planned=True)
                driver.x,driver.z,driver.heading,driver.actor_kind=x,200.,heading,kind
                player=Body(x,200.,heading,0.,0.,0.,1500.,traffic.BODY_SIZE[kind][0],.95)
                sim=traffic.Traffic()
                sim.last=0.
                sim.cars[key]=155.,16.,False
                sim.bodies[key]=Body(0.,155.,0.,0.,16.,0.,1500.,traffic.half_length(key[0]+key[2]),.95)
                for tick in range(1,111):
                    sim.update(driver.x,driver.z,tick*.05,120.,driver=driver,driver_height=height)
                    if not height:self.assertIsNone(contact(sim.bodies[key],player))
                if height:self.assertGreater(sim.bodies[key].z,215.)
                else:self.assertAlmostEqual(sim.cars[key][1],0.,delta=.1)

    def test_departure_traffic_spawns_clear_of_the_player_on_the_same_level(self):
        from pnw.outings import StreetRide
        route=traffic.make_route([(0.,0.),(0.,2000.)],lane_count=2,motorway=True)
        with (patch.object(traffic,'traffic_tile',return_value=[(37,route)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=2.)):
            scene=traffic.Traffic()
            scene.update(0.,900.,0.,250.)
            key,body=min(scene.bodies.items(),key=lambda item:abs(item[1].z-900.))
            driver=StreetRide('sports-car',planned=True)
            driver.x,driver.z,driver.heading=body.x,body.z,body.heading
            for height,present in ((0.,False),(8.,True)):
                scene=traffic.Traffic()
                scene.update(driver.x,driver.z,0.,250.,driver=driver,driver_height=height)
                self.assertEqual(key in scene.bodies,present)
                self.assertTrue(scene.bodies)

    def test_second_lane_survives_the_junction_on_a_multilane_arterial(self):
        from pnw.vehicle_impact import Body
        first=traffic.make_route([(0.,-100.),(0.,0.)],lane_count=3)
        second=traffic.make_route([(0.,0.),(0.,200.)],lane_count=3)
        network=((10000010,first),(10000012,second))
        sim=traffic.Traffic()
        key=(10000010,1,17)
        sim.cars[key]=(99.,10.,False)
        sim.last=0.
        sim.bodies[key]=Body(0.,11.,0.,0.,10.,0.,1500.,2.,.95)
        with patch.object(traffic,'traffic_tile',return_value=network),patch.object(traffic,'road_cells',return_value={}):
            for tick in range(1,7):sim.update(0.,0.,tick*.1,100)
        new=(10000012,1,15)
        self.assertIn(new,sim.cars)
        self.assertAlmostEqual(sim.bodies[new].x,0.)

    def test_ramp_that_adds_a_lane_keeps_both_approaches_moving(self):
        from pnw.vehicle_impact import Body,contact
        left,right,out=10000010,10000012,10000014
        routes={left:traffic.make_route([(-14.,0.),(0.,100.)],lane_count=1,motorway=True),
                right:traffic.make_route([(14.,0.),(0.,100.)],lane_count=3,motorway=True),
                out:traffic.make_route([(0.,100.),(0.,600.)],lane_count=4,motorway=True)}
        sim=traffic.Traffic()
        for direction,lane in ((left,0),(right,1)):
            route=routes[direction]
            x,z,h=traffic.point(route,50.,traffic.lane_offset(lane))
            key=(direction,lane,0)
            sim.cars[key]=(50.,15.,False)
            sim.bodies[key]=Body(x,z,h,0.,15.,0.,1500.,2.,.95)
        entries={}
        with (patch.object(traffic,'traffic_tile',return_value=routes.items()),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            for i in range(65):
                sim.update(0.,120.,i*.1,400.)
                self.assertEqual(len(sim.bodies),2)
                self.assertIsNone(contact(*sim.bodies.values()))
                for key in sim.bodies:
                    if key[0]==out:entries.setdefault(key[2]+out,sim.offsets[key])
        self.assertAlmostEqual(entries[left],traffic.lane_offset(3),delta=.25)
        self.assertGreater(entries[right]-entries[left],3.)

    def test_four_residential_approaches_can_cross_a_small_circle(self):
        from pnw.vehicle_impact import Body
        ring=[(round(7*math.cos(i*math.pi/8),2),round(7*math.sin(i*math.pi/8),2)) for i in range(16)]
        roads={10000010:traffic.make_route([*ring,ring[0]],lane_count=1,local=True)}
        sim=traffic.Traffic()
        exits={}
        for i,entry in enumerate(ring[::4]):
            far=tuple(v*65 for v in entry)
            approach=10000012+2*i
            roads[approach]=traffic.make_route([far,entry],local=True)
            roads[approach+1]=traffic.make_route([entry,far],local=True)
            for j in range(2):
                identity=10+2*i+j
                key=(approach,0,identity-approach)
                at=roads[approach][1][-1]-24.-11.*j
                x,z,h=traffic.point(roads[approach],at,1.8)
                sim.cars[key]=(at,4.,False)
                sim.bodies[key]=Body(x,z,h,4*math.sin(h),4*math.cos(h),0.,1500.,traffic.half_length(identity),.95)
                exits[identity]=10000013+2*((i+2)%4)
        cleared=set()
        with (patch.object(traffic,'traffic_tile',return_value=roads.items()),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            for tick in range(640):
                sim.update(0.,0.,tick*.1,90.)
                for a,b in combinations(sim.bodies.values(),2):self.assertIsNone(contact(a,b))
                for (d,_,n),(at,_,_) in sim.cars.items():
                    if exits[n+d]==d and at>12.:cleared.add(n+d)
        self.assertEqual(cleared,set(exits))

    def test_semis_spawn_on_through_roads_and_skip_residential_streets(self):
        direction=10000200
        # Force the fleet draw so this checks the spawn policy independently of demand.
        for local in (False,True):
            route=traffic.make_route([(0.,-2000.),(0.,2000.)],lane_count=2,local=local)
            sim=traffic.Traffic()
            with (patch.object(traffic,'traffic_tile',return_value=[(direction,route)]),
                  patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=2.),
                  patch.object(traffic,'vehicle_type',return_value=12)):
                sim.update(0.,0.,0.,600.)
            self.assertEqual(bool(sim.bodies),not local)

    def test_stopped_left_lane_van_can_be_bypassed_in_open_travel_lane(self):
        from pnw.vehicle_impact import Body,contact
        direction=10000200
        route=traffic.make_route([(0.,0.),(0.,900.)],lane_count=2,motorway=True)
        car=(direction,1,4)
        sim=traffic.Traffic()
        sim.cars[car]=(130.,10.,False)
        sim.bodies[car]=Body(-1.8,130.,0.,0.,10.,0.,1500.,2.,.95)
        van=Body(-1.8,158.,0.,0.,0.,0.,2200.,3.,1.)
        with (patch.object(traffic,'traffic_tile',return_value=[(direction,route)]),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            for i in range(100):
                sim.update(0.,180.,i*.1,300.,parked=(van,))
                self.assertIsNone(contact(sim.bodies[car],van))
        self.assertGreater(sim.cars[car][0],van.z+20.)

    def test_faster_driver_passes_and_returns_with_clearance(self):
        from pnw.vehicle_impact import Body
        direction=10000200
        route=traffic.make_route([(0.,0.),(0.,1500.)],lane_count=3)
        for start_lane in (0,1):
            with (self.subTest(start_lane=start_lane),
                  patch.object(traffic,'traffic_tile',return_value=[(direction,route)]),
                  patch.object(traffic,'road_cells',return_value={}),
                  patch.object(traffic,'demand',return_value=0)):
                sim=traffic.Traffic()
                slow=(direction,start_lane,1)
                fast=(direction,start_lane,4)
                for key,at,speed in ((slow,240.,10.),(fast,215.,13.)):
                    offset=traffic.lane_offset(start_lane)
                    x,z,yaw=traffic.point(route,at,offset)
                    sim.cars[key]=(at,speed,False)
                    sim.bodies[key]=Body(x,z,yaw,0.,speed,0.,1500.,traffic.half_length(direction+key[2]),.95)
                used_left=False
                last_x=sim.bodies[fast].x
                for tick in range(200):
                    sim.update(0.,400.,.1*tick,600.)
                    car=sim.bodies[fast]
                    used_left |= sim.offsets[fast]==traffic.lane_offset(start_lane+1)
                    self.assertLessEqual(abs(car.x-last_x),.221)
                    self.assertIsNone(contact(car,sim.bodies[slow]))
                    last_x=car.x
                self.assertTrue(used_left)
                self.assertGreater(sim.cars[fast][0],sim.cars[slow][0]+20.)
                self.assertEqual(sim.offsets[fast],traffic.lane_offset(0))

    def test_through_traffic_follows_the_two_stripes_past_a_taper(self):
        from pnw.vehicle_impact import Body
        from pnw.seattle_places import PASSAGE_HALF_LANE,PASSAGE_SHOULDER
        ids=(10000020,10000022)
        points=[(0.,0.),(0.,100.)]
        approach=traffic.make_route(points,lane_count=3,decks={tuple(points):101},motorway=True)
        tunnel=[points[-1],(0.,800.)]
        bore=traffic.make_route(tunnel,lane_count=2,decks={tuple(tunnel):102},motorway=True)
        spans=[(deck,'tunnel',count*PASSAGE_HALF_LANE+PASSAGE_SHOULDER,a,b,b[1]-a[1],-10.,0.)
               for deck,count,(a,b) in ((101,3,points),(102,2,tunnel))]
        network=tuple(zip(ids,(approach,bore)))
        sim=traffic.Traffic()
        with (patch('pnw.seattle_places.bridge_spans',return_value=spans),
              patch('pnw.seattle_places.passage_stripes',side_effect=lambda deck,count:(count,0,False)),
              patch.object(traffic,'traffic_tile',return_value=network),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            roads=BridgeRoads(lambda x,z:0.)
            for lane,station in ((0,30.),(1,45.)):
                key=(ids[0],lane,lane)
                x=-3.6*lane
                sim.cars[key]=(station,15.,False)
                sim.bodies[key]=Body(x,station,0.,0.,15.,0.,1500.,2.,.95)
            for tick in range(225):
                sim.update(0.,300.,tick*.1,600.,recovery_roads=roads)
                self.assertEqual(len(sim.bodies),2)
                for key,body in sim.bodies.items():
                    if key[0]==ids[0]:
                        # The shoulder is beyond the solid line to the right.
                        self.assertLessEqual(body.x,1.81)
                    else:
                        self.assertAlmostEqual(body.x,sim.offsets[key],delta=.01)
                        self.assertLessEqual(abs(body.x),1.81)
                    self.assertLess(sim.lanes[key],2)
            self.assertTrue(all(key[0]==ids[1] for key in sim.cars))
            self.assertGreater(min(body.z for body in sim.bodies.values()),435.)

    def test_faster_npc_in_right_lane_waits_behind_left_lane_traffic(self):
        from pnw.vehicle_impact import Body
        direction=10000020
        route=traffic.make_route([(0.,0.),(0.,1200.)],lane_count=2,motorway=True)
        sim=traffic.Traffic()
        right,left=(direction,0,4),(direction,1,1)
        for key,station,speed in ((right,100.,22.),(left,121.,12.)):
            sim.cars[key]=(station,speed,False)
            sim.bodies[key]=Body(traffic.lane_offset(key[1]),station,0.,0.,speed,0.,1500.,2.,.95)
        with (patch.object(traffic,'traffic_tile',return_value=[(direction,route)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0),
              patch.object(traffic,'cruise_factor',side_effect=lambda i:.48 if i==direction+1 else 1.)):
            for tick in range(150):
                sim.update(0.,200.,tick*.1,420.)
                self.assertLess(sim.bodies[right].z,sim.bodies[left].z)
            self.assertEqual((sim.lanes[right],sim.lanes[left]),(0,1))
            self.assertAlmostEqual(sim.cars[right][1],sim.cars[left][1],delta=.2)

    def test_right_lane_paces_a_moving_driver_in_the_left_lane(self):
        from pnw.vehicle_impact import Body
        from pnw.outings import StreetRide
        direction=10000020
        route=traffic.make_route([(0.,0.),(0.,1200.)],lane_count=2,motorway=True)
        sim=traffic.Traffic()
        key=(direction,0,5)
        sim.cars[key]=(100.,22.,False)
        sim.bodies[key]=Body(1.8,100.,0.,0.,22.,0.,1500.,2.,.95)
        driver=StreetRide('sr99-northbound')
        driver.x,driver.z,driver.heading,driver.speed=-1.8,138.,0.,12.
        with (patch.object(traffic,'traffic_tile',return_value=[(direction,route)]),
              patch.object(traffic,'road_cells',return_value={}),
              patch.object(traffic,'demand',return_value=0)):
            for tick in range(150):
                driver.z+=driver.speed*.1
                sim.update(0.,200.,tick*.1,420.,driver=driver,driver_height=0.)
                self.assertLess(sim.bodies[key].z,driver.z)
            self.assertAlmostEqual(sim.cars[key][1],driver.speed,delta=.2)
            driver.speed=0.
            for tick in range(150,180):
                sim.update(0.,200.,tick*.1,420.,driver=driver,driver_height=0.)
            self.assertGreater(sim.bodies[key].z,driver.z)

    def test_pass_waits_for_fast_rear_traffic_and_respects_single_lane(self):
        from pnw.vehicle_impact import Body
        direction=10000200
        for count in (1,2):
            route=traffic.make_route([(0.,0.),(0.,900.)],lane_count=count)
            sim=traffic.Traffic()
            fast=(direction,0,4)
            cars=[(fast,210.,13.),((direction,0,1),225.,8.)]
            if count==2:cars.append(((direction,1,7),187.,25.))
            for key,at,speed in cars:
                x,z,yaw=traffic.point(route,at,traffic.lane_offset(key[1]))
                sim.cars[key]=(at,speed,False)
                sim.bodies[key]=Body(x,z,yaw,0.,speed,0.,1500.,traffic.half_length(direction+key[2]),.95)
            with patch.object(traffic,'traffic_tile',return_value=[(direction,route)]),patch.object(traffic,'road_cells',return_value={}):
                sim.update(0.,260.,0.,180.)
                self.assertEqual(sim.lanes[fast],0)

    def test_connected_lane_keeps_vehicle_and_siren_yields_on_its_level(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        north=traffic.make_route([(0.,-100.),(0.,0.)])
        exit_lane=traffic.make_route([(0.,0.),(0.,200.)])
        network=((10000010,north),(10000012,exit_lane))
        cruiser=StreetRide('sports-car')
        cruiser.heading=0.
        cruiser.x,cruiser.z=1.8,-8.
        cruiser.siren=True
        sim=traffic.Traffic()
        key=(10000010,0,17)
        sim.cars[key]=(100.,10.,False)
        sim.last=0.
        sim.bodies[key]=Body(1.8,0.,0.,0.,10.,0.,1500.,2.,.95)
        new=(10000012,0,15)
        with patch.object(traffic,'traffic_tile',return_value=network),patch.object(traffic,'road_cells',return_value={}):
            for tick in range(1,20):
                sim.update(0.,0.,tick*.1,100,driver=cruiser,driver_height=0.)
            self.assertIn(new,sim.bodies)
            self.assertEqual(sim.cars[new][1],0.)
            self.assertGreater(sim.bodies[new].x,2.5)
            for tick in range(20,40):
                sim.update(0.,0.,tick*.1,100,driver=cruiser,driver_height=8.)
            self.assertGreater(sim.cars[new][1],3.)
            self.assertAlmostEqual(sim.bodies[new].x,1.8)

    def test_merge_ignores_spawn_number_of_distant_vehicle(self):
        from pnw.vehicle_impact import Body
        first=traffic.make_route([(0.,-80.),(0.,0.)],lane_count=2)
        second=traffic.make_route([(0.,0.),(0.,500.)],lane_count=1)
        network=((10000010,first),(10000012,second))
        sim=traffic.Traffic()
        sim.last=0.
        key=(10000010,1,17)
        distant=(10000012,0,15)
        for k,station,z in ((key,80.,12.),(distant,200.,200.)):
            sim.cars[k]=(station,10.,False)
            sim.bodies[k]=Body(0.,z,0.,0.,10.,0.,1500.,2.,.95)
        with patch.object(traffic,'traffic_tile',return_value=network),patch.object(traffic,'road_cells',return_value={}):
            sim.update(0.,0.,.1,250)
        self.assertNotIn(key,sim.cars)
        merged=next(k for k in sim.cars if k!=distant and k[0]==distant[0] and k[2]>(1<<32))
        self.assertEqual(traffic.vehicle_type(merged[0]+merged[2]),traffic.vehicle_type(key[0]+key[2]))
        self.assertGreater(sim.cars[merged][1],0.)

    def test_connector_samples_receiving_bridge_before_route_handoff(self):
        from pnw.vehicle_impact import Body
        start=traffic.make_route([(0.,-100.),(0.,0.)],decks={((0.,-100.),(0.,0.)):42})
        end=traffic.make_route([(0.,0.),(0.,100.)],decks={((0.,0.),(0.,100.)):55})
        network=((10000010,start),(10000012,end))
        sim=traffic.Traffic()
        key=(10000010,0,17)
        sim.cars[key]=(98.,6.,False)
        sim.last=0.
        sim.bodies[key]=Body(1.8,8.,0.,0.,6.,0.,1500.,2.,.95,elevation=25.)
        def deck_height(x,z,h,deck):
            return 25. if (deck==42 and z<=0) or (deck==55 and z>=0) else 0.
        with patch.object(traffic,'traffic_tile',return_value=network),patch.object(traffic,'road_cells',return_value={}):
            sim.update(0.,0.,.1,100,lane_height=deck_height)
        self.assertEqual((sim.bodies[key].deck,sim.bodies[key].elevation),(55,25.))

    def test_collision_displacement_cannot_leave_wreck_suspended(self):
        from pnw.vehicle_impact import Body
        sim=traffic.Traffic()
        b=Body(2.1,0.,0.,3.,0.,0.,1500.,2.,1.,elevation=11.)
        b.support_position=(1.8,0.)
        sim.wrecks[(100,0,1)]=b
        sim.last=0.
        with patch.object(traffic,'traffic_tile',return_value=()),patch.object(traffic,'road_cells',return_value={}):
            sim.update(0.,0.,.1,80,lane_height=lambda x,z,h,d:11. if x<=2. else 0.)
        self.assertEqual((b.x,b.z,b.elevation,b.vx),(1.8,0.,11.,0.))

    def test_stopped_wreck_settles_when_terrain_detail_loads(self):
        from pnw.vehicle_impact import Body
        sim=traffic.Traffic()
        body=Body(0.,0.,0.,0.,0.,0.,1500.,2.,.95,elevation=30.)
        body.deck=-1
        sim.wrecks[(100,0,1)]=body
        with patch.object(traffic,'traffic_tile',return_value=()),patch.object(traffic,'road_cells',return_value={}):
            sim.update(0.,0.,.1,80,lane_height=lambda *_:8.)
        self.assertEqual((body.x,body.z,body.elevation),(0.,0.,8.))

    def test_brake_pressure_and_horn_dodge(self):
        from pnw.outings import StreetRide
        from pnw.foot_contacts import FootContacts
        from pnw.vehicle_impact import Body
        def stop(pressure):
            car=StreetRide('sports-car')
            car.speed=20.
            for _ in range(60):car.advance(1/60,(0.,pressure))
            return car.speed,car.tyre_squeal
        feather,quiet=stop(.018)
        self.assertGreater(feather,19.7)
        self.assertEqual(quiet,0.)
        light,quiet=stop(.2)
        hard,squeal=stop(1.)
        self.assertGreater(light-hard,6.)
        self.assertEqual(quiet,0.)
        self.assertGreater(squeal,.5)
        feet=FootContacts()
        for k,y in enumerate((0.,8.)):
            feet.people[(0,k)]=Body(.5,5.,0.,0.,0.,0.,75.,.32,.32,elevation=y)
        feet.horn(0.,0.,0.,0.,1.)
        self.assertEqual(set(feet.dodges),{(0,0)})
        self.assertGreater(feet.dodges[0,0][1],3.)

    def test_impact_dispatches_medics_and_completes_transport(self):
        from pnw.vehicle_impact import Body
        from pnw.street_rescue import Casualty
        x,z=location('sound',47.6088,-122.3403)
        body=Body(x,z,0.,0.,0.,0.,75.,.32,.32)
        case=Casualty(body,15.,0.,0.)
        floor=lambda u,v:0.
        case.advance(3.,floor)
        self.assertGreater(case.joints[0][1],1.)
        self.assertGreaterEqual(min(h for h,_ in case.joints),.08)
        self.assertFalse(case.service(5.,floor)[0])
        responders,_,_=case.service(7.,floor)
        self.assertIn(responders[0][0],(20,60))
        self.assertTrue(case.service(10000.,floor)[2])

    def test_pedestrian_strike_reports_scene_and_completes_medical_response(self):
        from types import SimpleNamespace
        from pnw.foot_contacts import FootContacts
        from pnw.outings import StreetRide
        from pnw.scene import RainierView
        from pnw.vehicle_impact import Body
        floor=lambda x,z:0.
        for speed,fatal in ((10.,False),(25.,True)):
            feet=FootContacts()
            road=StreetRide('sr99-northbound')
            road.x,road.z,road.heading,road.speed=0.,1.,0.,speed
            view=SimpleNamespace(foot_contacts=feet,road=road,age=0.)
            person=Body(0.,2.,0.,0.,0.,0.,75.,.32,.32)
            person.walker_key=(0,10)
            road.strike_walkers((0.,0.),0.,[person],lambda *args:RainierView.pedestrian_hit(view,*args))
            self.assertEqual(road.pursuit,'reported')
            case=feet.incidents[person.walker_key]
            case.advance(3.,floor)
            end=case.position(case.joints[0][1])
            path=((end[0],end[1]-200.),end)
            sim=SimpleNamespace(bodies={},wrecks={},separate_walker=lambda x,z,y:(x,z))
            phases=[]
            with patch('pnw.street_map.road_route',return_value=path):
                for age in range(1,121):
                    road.advance_patrol(1.)
                    poses=[]
                    feet.update(poses,age,end,floor,[],sim,None)
                    if feet.status:
                        phases.append((feet.status,[(p[0],p[6]) for p in poses]))
            self.assertEqual(road.pursuit,'At collision')
            self.assertTrue(any(s=='Ambulance on scene' and (60,1) in actors for s,actors in phases))
            self.assertEqual(any(s=='Coroner on scene' and (60,2) in actors for s,actors in phases),fatal)
            self.assertFalse(feet.incidents)

    def test_driving_map_tracks_motion_zoom_and_reroutes(self):
        from pnw.outings import StreetRide
        ride=StreetRide.__new__(StreetRide)
        ride.shop_route=tuple((i*13.,4.) for i in range(3000))
        for x,radius in [(0.,230.),(27.,300.),(220.,370.),(12000.,235.),(11950.,400.)]:
            expected=[(i,a,b) for i,(a,b) in enumerate(zip(ride.shop_route,ride.shop_route[1:]))
                      if math.dist(a,(x,0.))<radius]
            self.assertEqual(list(ride.nearby_route_segments(x,0.,radius)),expected)
        ride.shop_route=((11950.,0.),(11950.,45.))
        self.assertEqual(list(ride.nearby_route_segments(11950.,0.,400.)),[(0,*ride.shop_route)])

    def test_turn_and_through_traffic_clear_a_nose_to_nose_queue(self):
        from pnw.vehicle_impact import Body
        # A short four-lane approach narrows across a skew intersection.
        # The leading cars have stopped in each other's swept paths.
        through,approach,exit_way=10000010,10000012,10000014
        roads={
            through:traffic.make_route([(30.,-10.2),(-150.,-10.2)],decks={}),
            approach:traffic.make_route([(-7.9,15.1),(3.5,-2.8),(5.2,-5.7),(8.2,-10.2)],lane_count=4,decks={}),
            exit_way:traffic.make_route([(8.2,-10.2),(14.2,-19.7),(90.,-140.)],lane_count=3,decks={})}
        sim=traffic.Traffic()
        for key,at in [((through,0,7),27.8),((approach,0,7),20.9),((through,0,9),16.5)]:
            x,z,h=traffic.point(roads[key[0]],at,1.8)
            sim.cars[key]=at,0.,True
            sim.bodies[key]=Body(x,z,h,0.,0.,0.,1500.,traffic.half_length(key[0]+key[2]),.95)
        with (patch.object(traffic,'traffic_tile',return_value=tuple(roads.items())),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0)):
            for tick in range(301):
                sim.update(0.,0.,tick*.05,400.)
                self.assertEqual(len(sim.bodies),3)
                for a,b in combinations(sim.bodies.values(),2):self.assertIsNone(contact(a,b))
        self.assertEqual(sorted(k[0] for k in sim.cars),[through,through,exit_way])
        self.assertTrue(all(at>45. for at,_,_ in sim.cars.values()))

    def test_boxed_recovery_tracks_the_load_across_retries_and_protects_the_driver(self):
        from pnw.road_recovery import Tow
        from pnw.vehicle_impact import Body
        route=traffic.make_route([(0.,0.),(0.,90.)],lane_count=1,decks={})
        wreck=Body(0.,45.,0.,0.,0.,0.,1500.,2.,.95)
        tow=Tow(route,45.,0,1,{1:route},{},wreck)
        self.assertFalse(tow.stranded(wreck,59.))
        wreck.z+=2.
        self.assertFalse(tow.stranded(wreck,1.))
        wreck.z+=.05
        self.assertFalse(tow.stranded(wreck,59.))
        self.assertTrue(tow.stranded(wreck,1.))
        tow.driver=object()
        self.assertFalse(tow.stranded(wreck,120.))

    def test_two_wrecks_after_merge_release_every_queued_vehicle(self):
        from types import SimpleNamespace
        from pnw.vehicle_impact import Body,StreetObstacles
        # Two highway lanes and a ramp, each with three waiting cars.
        main_id,ramp_id=10000010,10000012
        main=traffic.make_route([(0.,0.),(0.,200.),(0.,700.)],lane_count=2,motorway=True,decks={})
        ramp=traffic.make_route([(32.,0.),(0.,200.)],lane_count=1,decks={})
        sim=traffic.Traffic()

        for direction,route,lane in [(main_id,main,0),(main_id,main,1),(ramp_id,ramp,0)]:
            for n in range(3):
                at=168.-n*12.
                key=direction,lane,2*n+7
                x,z,h=traffic.point(route,at,traffic.lane_offset(lane))
                sim.cars[key]=at,0.,True
                sim.bodies[key]=Body(x,z,h,0.,0.,0.,1500.,traffic.half_length(direction+key[2]),.95)
        for lane in range(2):
            x,z,h=traffic.point(main,207.,traffic.lane_offset(lane))
            wreck=Body(x,z,h,0.,0.,0.,1500.,2.,.95)
            wreck.deck,wreck.parked_at,wreck.crash_station=-1,0.,(207.,lane)
            sim.wrecks[main_id,lane,99]=wreck
        roads=SimpleNamespace(live_height=lambda *_:0.,outgoing_lane_taper=lambda *_:None)
        walls=[StreetObstacles([],0)]
        with (patch.object(traffic,'traffic_tile',return_value=((main_id,main),(ramp_id,ramp))),
              patch.object(traffic,'road_cells',return_value={}),patch.object(traffic,'demand',return_value=0),
              patch('pnw.regional_roads.nearby',return_value=[(0.,0.,0.,700.,490000.,4.5)]),
              patch('pnw.inland_water.wet',return_value=False)):
            dispatched=set()
            for tick in range(751):
                sim.update(0.,200.,tick*.1,550.,lane_height=roads.live_height,
                           recovery_roads=roads,recovery_walls=walls)
                dispatched.update(sim.tows)
                # Demand is zero. Removing anyone from the queue fails the test.
                self.assertEqual(len(sim.bodies),9)
                for a,b in combinations(sim.bodies.values(),2):
                    self.assertIsNone(contact(a,b))
                if not sim.tows and all(key[0]==main_id and at>225 for key,(at,_,_) in sim.cars.items()):
                    break
            else:self.fail('The queue did not discharge after the two recoveries')
            self.assertEqual(dispatched,{(main_id,lane,99) for lane in range(2)})

    def test_first_hill_queue_clears_after_release(self):
        # A controlled signal creates repeatable demand on the actual game route.
        # Keep the same actor IDs through discharge so despawning cannot pass.
        x,z = location('sound',47.6058,-122.3292)
        route = traffic.routes()[0]
        approach = distance_on_route(route,x,z)
        # Place the two-lane queue on the freeway after the one-lane ramp.
        gate = next(start+180 for _,_,_,_,start,lanes,_ in route[0]
                    if start>approach and lanes>=2 and
                    all(route[0][traffic.bisect_left(route[1],start+d)][5]>=2
                        for d in range(0,200,5)))
        x,z,_ = traffic.point(route,gate,0)
        gx,gz,bearing = traffic.point(route,gate,1.8)
        roads = BridgeRoads(lambda x,z:0.)
        def lane_height(x,z,yaw,deck):
            return roads.lane_height(x,z,yaw,0.,deck)
        sim = traffic.Traffic()
        waiting = set()
        pack = pocket/'graphics/assets/seattle/neighborhoods.sqlite'
        with patch('pnw.traffic.database_path',return_value=pack):
            for tick in range(551):
                red = [(gx,gz,bearing,True,0.)] if tick<=200 else []
                sim.update(x,z,tick*.15,260,lane_height=lane_height,signals=red)
                if tick==200:
                    waiting = {k for k,(at,speed,_) in sim.cars.items()
                               if k[0]==0 and gate-190<at<gate and speed<.5}
                    self.assertGreaterEqual(len(waiting),8)
                    self.assertEqual({k[1] for k in waiting},{0,1})
                if tick>=200:
                    for key in waiting:
                        self.assertIn(key,sim.bodies)
                    for a,b in combinations(waiting,2):
                        self.assertIsNone(contact(sim.bodies[a],sim.bodies[b]),(tick,a,b))
                    waiting = {k for k in waiting if sim.cars[k][0]<gate+15}
                    if not waiting:break
        self.assertFalse(waiting, f'Vehicles still upstream after release: {waiting}')

    def test_downtown_access_leg_does_not_spawn_opposing_freeway_traffic(self):
        x,z=location('sound',47.6088,-122.3403)
        sim=traffic.Traffic()
        # This regression targets the bundled itinerary whose first two
        # directions include a downtown access leg.
        pack=pocket/'graphics/assets/seattle/neighborhoods.sqlite'
        with patch('pnw.traffic.database_path',return_value=pack):
            for tick in range(801):
                sim.update(x,z,tick*.15,135,hour=17.)
        self.assertGreater(len(sim.cars),0)
        self.assertFalse(any(key[0]<2 for key in sim.cars))
        self.assertTrue(all(speed>1 for _,speed,_ in sim.cars.values()))

    def test_car_cannot_skip_a_walker_between_frames(self):
        from pnw.outings import StreetRide
        from pnw.vehicle_impact import Body
        car=StreetRide('sports-car')
        car.x,car.z,car.heading,car.speed=0.,10.,0.,30.
        walker=Body(0.,5.,0.,0.,0.,0.,75.,.32,.32,elevation=4.)
        hits=[]
        car.strike_walkers((0.,0.),12.,[walker],lambda *args:hits.append(args))
        self.assertFalse(hits)
        self.assertEqual(car.z,10.)
        car.strike_walkers((0.,0.),4.,[walker],lambda *args:hits.append(args))
        self.assertEqual(hits,[(walker,30.,0.)])
        self.assertGreater(car.speed,25.)

    def test_each_drivable_deck_joins_at_grade_or_touches_ground(self):
        def ground(x,z):
            return 12*math.sin(x/370)+15*math.cos(z/550)
        ends = defaultdict(list)
        previous = {}
        for deck,kind,_,a,b,length,y,grade in bridge_spans(ground):
            if kind=='footway':continue
            top = y+length*grade
            if deck in previous:
                last,level = previous[deck]
                self.assertEqual(a,last,deck)
                self.assertAlmostEqual(y,level,msg=str(deck))
            else:
                ends[a].append((deck,y))
            previous[deck] = b,top
        for deck,(point,level) in previous.items():
            ends[point].append((deck,level))
        self.assertGreater(len(previous),400)
        for point,joins in ends.items():
            levels = [level for _,level in joins]
            if len(levels)==1:
                self.assertAlmostEqual(levels[0],ground(*point)+.055,places=4,msg=str(joins))
            else:
                self.assertLess(max(levels)-min(levels),.01,joins)

    def test_lake_washington_crossings_connect_in_both_directions(self):
        # Cut west of the water and east of Mercer Island. Require a continuous
        # directed road path and at least one actual traffic deck on that path.
        for highway in ('I 90','SR 520'):
            edges = defaultdict(list)
            ground_nodes = set()
            decks=traffic.highway_geometry()[1]
            for _,kind,tags,coords in freeway_data()['roads']:
                if kind=='motorway' and tags.get('ref')==highway:
                    for a,b in pairwise(coords):
                        edges[tuple(a)].append(tuple(b))
                        # Enter from an exposed road. A covered highway or a
                        # bridge approach can extend well beyond its OSM tag.
                        segment=tuple(location('sound',lat/1e7,lon/1e7) for lon,lat in (a,b))
                        if decks.get(segment,(0,None))[1]==-1:
                            ground_nodes.update((tuple(a),tuple(b)))
            for eastward in (True,False):
                def start(p):return p[0]<-1222900000 if eastward else p[0]>-1222000000
                def finish(p):return p[0]>-1222000000 if eastward else p[0]<-1222900000
                queue = deque(p for p in edges if start(p) and p in ground_nodes)
                parents = dict.fromkeys(queue)
                while queue:
                    node = queue.popleft()
                    if finish(node) and node in ground_nodes:break
                    for neighbor in edges[node]:
                        if neighbor not in parents:
                            parents[neighbor] = node
                            queue.append(neighbor)
                else:
                    self.fail(f'Disconnected {highway}, eastward={eastward}')
                path = []
                while node is not None:
                    path.append(location('sound',node[1]/1e7,node[0]/1e7))
                    node = parents[node]
                route = traffic.make_route(path[::-1],highways=True)
                self.assertGreater(route[1][-1],6000)
                decks = [s[6] for s in route[0]]
                self.assertNotIn(None,decks)
                self.assertTrue(any(deck>=0 for deck in decks))
                roads = BridgeRoads(lambda x,z:0.)
                for span,end in zip(route[0],route[1]):
                    ax,az,dx,dz,begin,_,deck = span
                    length = end-begin
                    for i in range(math.ceil(length/2)):
                        t = min(length,i*2.+.01)
                        x,z = ax+t*dx,az+t*dz
                        sampled = roads.sample(x,z,0.,update=True)
                        expected = roads.lane_height(x,z,math.atan2(dx,dz),0.,deck)
                        self.assertLess(abs(sampled-expected),.5,
                                        (highway,eastward,begin+t,deck,roads.deck))

    def test_crosswalk_trip_uses_stopped_phase_and_finishes_at_opposite_curb(self):
        from pnw.crosswalks import pedestrian_trip
        ground=lambda x,z:0.
        row=(0.,0.,0.,1.,8.55,32)
        for bearing,go in ((0.,16.),(math.pi/2,0.)):
            signals=[(0.,0.,bearing,True,0.)]
            start,stop=pedestrian_trip(row,go,signals,ground)
            self.assertIsNotNone(stop)
            end,_=pedestrian_trip(row,go+2+17.1/(1.45+32%5*.06)+.2,signals,ground)
            self.assertAlmostEqual(abs(start[1]-end[1]),17.1)
            self.assertEqual(start[3],end[3])
            departed,stop=pedestrian_trip(row,go+16,signals,ground)
            self.assertEqual(departed[6],start[6])
            self.assertGreater(departed[3],end[3])
            self.assertIsNone(stop)
            before,_=pedestrian_trip(row,go+63.99,signals,ground)
            after,_=pedestrian_trip(row,go+64.01,signals,ground)
            self.assertLess(math.dist(before[1:4],after[1:4]),.05)

    def test_marine_fog_is_local_intermittent_and_low(self):
        from pnw.weather import marine_fog,shoreline_banks
        x,z,_=shoreline_banks()[0]
        self.assertGreater(marine_fog(x,z,0,0,1),.8)
        self.assertLess(marine_fog(x,z,0,165*math.pi,1),.01)
        for point in ((x,z,250,0,1),(x,z,0,0,0),(x+60000,z,0,0,3)):
            self.assertEqual(marine_fog(*point),0.)

    def test_separate_signal_nodes_use_the_same_junction_and_axis(self):
        from pnw.road_signals import junction_site
        junction_site.cache_clear()
        self.addCleanup(junction_site.cache_clear)
        arms=[(0.,3.,4.,0.,3.),(0.,-3.,-4.,0.,3.),(3.,0.,0.,-3.,3.)]
        with patch('pnw.regional_roads.road_joints',return_value=({}, {(0.,0.):arms})):
            main=junction_site(None,0.,-8.)
            self.assertEqual(main,(0.,0.,0.,1.,4.))
            self.assertEqual(main,junction_site(None,9.,0.))
            self.assertIsNone(junction_site(None,-8.,-8.))

    def test_junction_phase_gives_each_direction_clearance(self):
        from pnw.road_signals import GREEN,AMBER,RED,junction_phase
        for offset in (0,32,320):
            observed=[junction_phase(offset+t) for t in (0,12,15,16,28,31)]
            self.assertEqual(observed,[(GREEN,RED),(AMBER,RED),(RED,RED),
                                       (RED,GREEN),(RED,AMBER),(RED,RED)])

    def test_named_junction_sign_requires_a_branch(self):
        from pnw.regional_scenery import named_intersections
        rows=[('2nd Avenue','primary',((0,-12),(0,0),(0,12)),4.,()),
              ('Side Street','residential',((0,0),(12,0),(24,0)),3.,()),
              ('New Name','residential',((24,0),(24,12)),3.,())]
        named_intersections.cache_clear()
        self.addCleanup(named_intersections.cache_clear)
        with patch('pnw.seattle_places.street_lines',return_value=rows):
            signs=[site for sites in named_intersections().values() for site in sites]
        self.assertEqual(len(signs),1)
        x,z,blades=signs[0]
        self.assertGreater(abs(x),4.)
        self.assertGreater(abs(z),3.)
        self.assertEqual({name for name,*_ in blades},{'2nd Avenue','Side Street'})

    def test_downtown_street_signs_stay_within_stream_budget(self):
        from pnw.regional_scenery import street_name_signs
        x,z=location('sound',47.6081,-122.3394)
        i,j=math.floor(x/512),math.floor(z/512)
        cells=[(i+u,j+v) for u in (-1,0,1) for v in (-1,0,1)]
        for budget in (100,16000):
            faces=[]
            street_name_signs(cells,x,z,lambda x,z:0.,lambda vertices,*_:faces.append(len(vertices)),budget)
            self.assertLessEqual(sum(faces),budget)
            if budget==16000:self.assertGreater(sum(faces),0)
