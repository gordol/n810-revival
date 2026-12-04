"""Regression cases for the SR 99 approaches and roadside recovery."""
import math
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell')]
from pnw.outings import StreetRide
from pnw.portal_terrain import fit_approaches
from pnw.road_recovery import Tow,recover_parked
from pnw.seattle_places import BridgeRoads,bridge_sections
from pnw.traffic import make_route
from pnw.vehicle_impact import Body


class TunnelTests(unittest.TestCase):
    def test_road_beside_retaining_wall_and_missing_survey(self):
        size=41
        raw=[-999999. if x==17 else 23. if x>=22 else 15.+z*.01
             for z in range(size) for x in range(size)]
        values=raw[:]
        fit_approaches(values,size,1.,0.,0.,[((20.,0.),(20.,40.),4.,0.)])
        row=20*size
        self.assertAlmostEqual(values[row+24],15.2)
        self.assertEqual(values[row+26],23.)
        self.assertEqual(values[row+17],raw[row+17])
        self.assertEqual(values[row+20],raw[row+20])

    def test_surface_ramp_connects_to_the_portal_across_road_sources(self):
        from pnw.portal_terrain import approaches
        # The bundled ramp uses full precision. The regional network stores decimetres.
        mouth=(10.,0.)
        ramp=(('Ramp','motorway_link',((10.02,-30.04),(10.01,.01)),4.2,()),)
        with patch('pnw.portal_terrain.portal_cells',return_value={(0,0):[(mouth,(0.,-1.))]}), \
             patch('pnw.seattle_places.road_lines',return_value=ramp), \
             patch('pnw.seattle_places.elevated_street_segments',return_value=set()), \
             patch('pnw.portal_terrain.tile',return_value=()):
            self.assertEqual(approaches(Path('/fixture'),1,0,0),((mouth,(10.,-30.),4.2,0.),))

    def test_walls_meet_at_width_change_and_bay_is_on_one_side(self):
        spans=[(1,'tunnel',6.6,(0.,0.),(0.,20.),20.,0.,0.)]
        for z in range(20,620,8):
            spans.append((2,'tunnel',4.75,(0.,z),(0.,z+8),8.,0.,0.))
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(lambda *_:0.)
        self.assertEqual(roads.driving_width(spans[1],0,-1),6.6)
        self.assertTrue(roads.on_footprint(2,7.,320.))
        self.assertFalse(roads.on_footprint(2,-7.,320.))
        self.assertFalse(roads.on_footprint(2,7.,280.))
        def floor(span):
            faces=[]
            bridge_sections([span],lambda *_:0.,lambda points,*_:faces.append(points),
                            lambda *_,**__:None,{}.get,roads=roads)
            return faces[0]
        self.assertEqual(set(floor(spans[0])[1:3]),{floor(spans[1])[0],floor(spans[1])[-1]})

    def test_pavement_overlap_at_the_portal_does_not_block_the_lane(self):
        from pnw.vehicle_impact import StreetObstacles
        span=(1,'tunnel',4.75,(0.,0.),(0.,8.),8.,0.,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(lambda *_:0.)
        mesh=[]
        def quad(points,color,material):
            for i in (0,1,2,0,2,3):mesh.extend((*points[i],*color,material))
        bridge_sections([span],lambda *_:0.,quad,lambda *a,**k:None,{}.get,roads=roads)
        walls=StreetObstacles(mesh,len(mesh)//7)
        for z in (0.,8.):
            self.assertIsNone(walls.contact(0.,z,-.2,.95))
            self.assertIsNotNone(walls.contact(4.7,z,1.,.95))

    def test_tow_waits_hooks_and_clears_a_disabled_car_on_the_lower_road(self):
        route=make_route([(0,0),(0,100)],lane_count=1,decks={((0,0),(0,100)):4})
        wreck=Body(0,20,0,0,0,0,1500,2,.95,elevation=-19.)
        tow=Tow(route,20,0,50,{50:route},{(0,0):[50]},wreck)
        def height(x,z,heading,deck):
            self.assertEqual(deck,4)
            return -20.+.05*z
        for _ in range(10):self.assertFalse(tow.step(wreck,.1,height,lambda _:True))
        self.assertEqual(wreck.z,20.)
        positions=[]
        for i in range(400):
            done=tow.step(wreck,.1,height,lambda _:False)
            positions.append(wreck.z)
            if tow.truck:self.assertAlmostEqual(tow.truck.elevation,-20.+.05*tow.truck.z)
            if done:break
        self.assertTrue(done)
        self.assertGreater(positions.count(20.),30)
        self.assertGreater(wreck.z,90.)
        self.assertTrue(all(0<=b-a<.61 for a,b in zip(positions,positions[1:])))

    def test_traffic_dispatches_and_releases_the_wreck_and_truck(self):
        from pnw.traffic import Traffic
        route=make_route([(0.,0.),(0.,100.)],lane_count=1,decks={((0.,0.),(0.,100.)):4})
        sim=Traffic()
        key=(50,0,9)
        sim.bodies[key]=Body(0,20,0,0,0,0,1500,2.,.95,elevation=-20.)
        sim.bodies[key].deck=4
        sim.cars[key]=(20.,0.,True)
        sim.last=0.
        driver=SimpleNamespace(x=0.,z=17.,heading=0.,speed=4.,slip=0.,spin=0.,actor_kind=14,damage=0.)
        sim.strike(driver,(0.,16.),-20.)
        self.assertIn(key,sim.wrecks)
        prepared=({50:route},{(0,0):[50]},[],frozenset({50}))
        appeared=hauled=False
        with patch('pnw.traffic.prepare_window',return_value=prepared):
            for i in range(1,500):
                sim.update(0,20,i*.1,160,lane_height=lambda *_:-20.)
                if key in sim.tows:
                    appeared|=sim.tows[key].truck is not None
                    hauled|=sim.wrecks[key].z>30
                if key in sim.taken:break
        self.assertTrue(appeared and hauled)
        self.assertIn(key,sim.taken)
        self.assertFalse(sim.wrecks or sim.tows)

    def test_tow_stages_at_the_wreck_after_a_long_slide(self):
        from pnw.traffic import Traffic
        route=make_route([(0.,0.),(0.,200.)],lane_count=1,decks={((0.,0.),(0.,200.)):4})
        sim=Traffic()
        key=(50,0,9)
        wreck=Body(0.,65.,0.,0.,0.,0.,1500.,2.,.95,elevation=-20.)
        wreck.crash_station=(20.,0)
        wreck.deck=4
        wreck.parked_at=0.
        sim.wrecks[key]=wreck
        prepared=({50:route},{(0,0):[50]},[],frozenset({50}))
        with patch('pnw.traffic.prepare_window',return_value=prepared):
            sim.update(0.,65.,15.,160,lane_height=lambda *_:-20.)
        self.assertAlmostEqual(sim.tows[key].sample(0.)[1],wreck.z)

    def test_board_and_drive_the_wrecker_without_turning_the_load_around(self):
        from geometry import HeightField,Vec
        from pnw.scene import RainierView
        route=make_route([(0.,0.),(0.,200.)],lane_count=1,decks={})
        for outside_view in (False,True):
            view=RainierView(SimpleNamespace())
            view.regional=True
            view.outing='sr99-northbound'
            view.world=(HeightField(2,2,Vec(-50,0,-50),300,300,(0,)*4,'meters'),None)
            view.third_person=outside_view
            wreck=Body(0.,20.,math.pi,0,0,0,1500,2.,.95)
            key=(50,0,9)
            tow=Tow(route,20.,0,50,{50:route},{(0,0):[50]},wreck)
            view.traffic.wrecks[key]=wreck
            view.traffic.tows[key]=tow
            for _ in range(200):
                tow.step(wreck,.1,None,lambda _:False)
                self.assertAlmostEqual(wreck.heading,math.pi)
                if wreck.z>30.:break
            self.assertGreater(wreck.z,30.)
            view.camera=(tow.truck.x+1.4,tow.truck.z,0.,0.)
            with patch.object(view,'walk_height',return_value=10.):
                view.change_car()
                self.assertIsNone(view.road)
            view.change_car()
            self.assertEqual(view.road.actor_kind,62)
            self.assertEqual(view.road.overhead,outside_view)
            self.assertIs(tow.driver,view.road)
            self.assertIsNone(tow.truck)
            start=wreck.z
            for _ in range(25):
                view.road.z+=.4
                tow.step(wreck,.1,None,lambda _:False)
            self.assertAlmostEqual(wreck.z,start+10.)
            self.assertAlmostEqual(wreck.heading,math.pi)
            view.toggle_ground_view()
            view.door_transition=None
            view.change_car()
            self.assertEqual(view.third_person,not outside_view)
            self.assertNotIn(key,view.traffic.tows)
            self.assertIs(view.traffic.wrecks[key],wreck)
            view.camera=view.trip_pose
            view.door_transition=None
            view.change_car()
            self.assertEqual(view.road.actor_kind,62)
            self.assertEqual(view.road.overhead,not outside_view)

    def test_damaged_parked_car_remains_available_off_the_lane(self):
        route=make_route([(0,0),(0,100)],lane_count=1,decks={})
        traffic=SimpleNamespace(by_cell={(0,0):[50]},network={50:route},bodies={},wrecks={})
        car=SimpleNamespace(x=0.,z=20.,heading=0.,bridge_roads=None,parked_at=0.)
        body=Body(0.,20.,0.,0,0,0,1500,2.,.95)
        with patch('pnw.regional_roads.nearby',return_value=[(0.,0.,0.,100.,10000.,4.)]):
            trucks=[recover_parked(car,body,traffic,13.+i*.1,.1,lambda *_:0.,
                                   lambda *_:0.,(),[body],None) for i in range(240)
                    if not getattr(car,'recovered',False)]
        self.assertTrue(any(trucks))
        self.assertTrue(car.recovered)
        self.assertIsNone(car.tow_job)
        self.assertGreater(car.x-body.radius,4.)
        self.assertGreater(car.z,40.)

    def test_collision_patrol_yields_then_stops_short_of_report(self):
        from collections import deque
        car=StreetRide('sports-car')
        car.patrol=(0.,0.)
        car.report=(0.,50.)
        car.collision_report=True
        car.pursuit='responding'
        car.tracks=deque([car.report])
        car.patrol_blocked=lambda *_:True
        for _ in range(30):car.advance_patrol(.1)
        self.assertEqual(car.patrol,(0.,0.))
        car.patrol_blocked=lambda *_:False
        for _ in range(80):car.advance_patrol(.1)
        self.assertEqual(car.pursuit,'At collision')
        self.assertGreater(math.dist(car.patrol,car.report),12.)
