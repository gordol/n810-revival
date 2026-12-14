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
    def test_minimap_shows_connected_bore_and_exit_ramp(self):
        ride=StreetRide('sr99-northbound')
        def segment(deck,kind,a,b):return deck,kind,4.,a,b,math.dist(a,b),0.,0.
        a,tip,end=(0.,0.),(20.,0.),(50.,0.)
        bore=segment(1,'tunnel',a,tip)
        ramp=segment(2,'cut',tip,end)
        crossing=segment(3,'tunnel',(10.,-10.),(10.,10.))
        ride.bridge_roads=SimpleNamespace(deck=1,is_tunnel=lambda deck:deck==1,
            regional_spans={1:[bore],2:[ramp],3:[crossing]},joins={tip:{1,2}})
        edges=ride.tunnel_map(0,0,6)
        self.assertEqual(edges,{(a,tip),(tip,end)})
        self.assertIs(ride.tunnel_map(0,0,6),edges)
        ride.bridge_roads.deck=None
        self.assertIsNone(ride.tunnel_map(0,0,6))

    def test_shop_directions_follow_occupied_bore_to_surface_join(self):
        from pnw.street_map import route_from_deck
        start,cross,portal,shop=(0.,0.),(20.,0.),(120.,0.),(20.,80.)
        edges={start:{(cross,7)},cross:{(portal,7),(shop,-1)},portal:{(shop,-1)}}
        segments={(a,b,d) for a,links in edges.items() for b,d in links}
        roads=SimpleNamespace(deck=7,entries={7:[(120.02,.01)]})
        with patch('pnw.street_map.directed_tile',return_value=(edges,segments)):
            self.assertEqual(route_from_deck((5.,0.),shop,roads,math.pi/2),
                             ((5.,0.),cross,portal,shop))
            self.assertFalse(route_from_deck((5.,0.),shop,roads,-math.pi/2))
        ride=StreetRide('sr99-northbound')
        ride.shop_target='Garage',(ride.x,ride.z)
        ride.bridge_roads=roads
        self.assertFalse(ride.at_shop())
        roads.deck=None
        self.assertTrue(ride.at_shop())

    def test_footbridge_clearance_over_street_and_covered_road(self):
        from pnw.seattle_places import clear_footbridges
        def walk(bridge,x,z):
            return (bridge,'footway',1.5,(x,z),(x+10.,z),10.,1.,0.)
        spans=[walk(1,0.,0.),walk(1,10.,0.),walk(1,20.,0.),
               walk(2,0.,80.),walk(3,0.,160.)]
        tunnel=(4,'tunnel',4.,(15.,-10.),(15.,10.),20.,3.,0.)
        street=((5.,70.),(5.,90.),3.,())
        with patch('pnw.seattle_places.survey_road_cells',return_value={(0,0):[street]}), \
             patch('pnw.regional_roads.tile',return_value=()):
            result=list(clear_footbridges(spans,[tunnel],lambda *_:2.,None))
        left,crossing,right,surface,untouched=result
        self.assertAlmostEqual(crossing[6]-.8,3.+5.55)
        self.assertAlmostEqual(left[6]+left[7]*left[5],crossing[6])
        self.assertAlmostEqual(crossing[6]+crossing[7]*crossing[5],right[6])
        self.assertAlmostEqual(surface[6]-.8,2.+5.)
        self.assertEqual(untouched,spans[-1])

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

    def test_mouth_grade_comes_from_open_pavement(self):
        size=41
        values=[8.-.06*z+(4. if z>=16 else 0.) for z in range(size) for x in range(size)]
        mouth=(20.,18.)
        fit_approaches(values,size,1.,0.,0.,[(mouth,(20.,0.),4.,0.)],[(mouth,(0.,-1.))])
        for z in range(16,19):
            self.assertAlmostEqual(values[z*size+20],8.-.06*z)
        self.assertAlmostEqual(values[27*size+20],12.-.06*27)

    def test_both_pavement_edges_keep_the_approach_grade_at_an_oblique_portal(self):
        from geometry import HeightField,Vec
        from pnw.elevation import surface
        size=49
        mouth=(24.4,30.9)
        dx,dz=.6,-.8
        width=4.2
        def position(at,offset):
            return mouth[0]+dx*at+dz*offset,mouth[1]+dz*at-dx*offset
        def survey(x,z):
            u,v=x-mouth[0],z-mouth[1]
            at=u*dx+v*dz
            return 9. if at<0. or abs(u*dz-v*dx)>width else 2.+.05*at
        heights=[survey(x,z) for z in range(size) for x in range(size)]
        road=(mouth,position(24.,0.),width,0.)
        fit_approaches(heights,size,1.,0.,0.,[road],[(mouth,(dx,dz))])
        field=HeightField(size,size,Vec(0,0,0),1.,1.,heights)
        for at in (0.,.25,1.,3.,7.):
            level=surface(field,*position(at,0.))
            for side in (-width,width):
                self.assertAlmostEqual(surface(field,*position(at,side)),level,delta=.08)
        self.assertEqual(surface(field,*position(0.,10.)),9.)
        self.assertEqual(surface(field,*position(-10.,0.)),9.)

    def test_surface_ramp_connects_to_the_portal_across_road_sources(self):
        from pnw.portal_terrain import approaches
        # The bundled ramp uses full precision. The regional network stores decimetres.
        mouth=(10.,0.)
        ramp=(('Ramp','motorway_link',((10.02,-30.04),(10.01,.01)),4.2,()),)
        with patch('pnw.portal_terrain.portal_cells',return_value={(0,0):[(mouth,(0.,-1.))]}), \
             patch('pnw.seattle_places.road_lines',return_value=ramp), \
             patch('pnw.seattle_places.elevated_street_segments',return_value=set()), \
             patch('pnw.portal_terrain.neighboring_lanes',return_value=()), \
             patch('pnw.portal_terrain.tile',return_value=()):
            self.assertEqual(approaches(Path('/fixture'),1,0,0),((mouth,(10.,-30.),4.2,0.),))

    def test_adjacent_surface_lane_is_fitted_without_using_the_tunnel_below(self):
        from pnw.portal_terrain import neighboring_lanes
        lanes=make_route([(4.,0.),(4.,40.)],lane_count=2,decks={})
        tunnel=make_route([(7.,0.),(7.,40.)],lane_count=2,decks={((7.,0.),(7.,40.)):3})
        with patch('pnw.traffic.traffic_tile',return_value=((1,lanes),(2,tunnel))):
            surfaces=list(neighboring_lanes(None,0,0,[((0.,0.),(0.,-1.))]))
        self.assertEqual(len(surfaces),1)
        self.assertEqual(surfaces[0][:3],((4.,0.),(4.,40.),4.2))
        heights=[10.+.02*z for z in range(41) for x in range(41)]
        heights[20*41+2]=2.
        heights[20*41+6]=20.
        fit_approaches(heights,41,1.,0.,0.,surfaces)
        for x in (2,4,6):self.assertAlmostEqual(heights[20*41+x],10.4)

    def test_walking_and_driving_hit_a_parked_wrecker_only_on_the_same_deck(self):
        from pnw.traffic import Traffic
        sim=Traffic()
        body=Body(0.,0.,0.,0.,0.,0.,3100.,2.6,1.,elevation=-5.)
        self.assertLess(sim.separate_walker(2.,0.,-5.,[body],(-2.,0.))[0],-1.)
        self.assertEqual(sim.separate_walker(2.,0.,4.,[body],(-2.,0.)),(2.,0.))
        car=StreetRide('sports-car')
        car.x,car.z,car.heading,car.speed=0.,4.,0.,5.
        sim.strike(car,(0.,-9.),-5.,stationary=[body])
        self.assertLess(car.z,-2.6)
        self.assertEqual(car.speed,0.)
        self.assertEqual((body.x,body.z),(0.,0.))

    def test_pedestrian_exclusion_follows_the_bore_and_approach_at_road_level(self):
        rows=[(1,'tunnel',5.,(0.,0.),(0.,60.),60.,-8.,0.),
              (2,'cut',5.,(0.,-30.),(0.,0.),30.,-8.,0.)]
        ground=lambda *_:0.
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(ground)
        for z in (-15.,0.,30.):
            self.assertTrue(roads.on_passage_roadway(1.,-7.9,z,ground))
            self.assertFalse(roads.on_passage_roadway(1.,0.,z,ground))
            self.assertFalse(roads.on_passage_roadway(12.,-7.9,z,ground))

    def test_beams_stay_in_their_bore_and_follow_connected_openings(self):
        rows=[(1,'tunnel',5.,(0.,0.),(0.,900.),900.,-8.,0.),
              (2,'tunnel',5.,(0.,900.),(0.,940.),40.,-8.,0.),
              (3,'tunnel',5.,(1.,0.),(1.,900.),900.,-2.,0.),
              (4,'cut',5.,(0.,-40.),(0.,0.),40.,-8.,0.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        self.assertTrue(roads.shares_light(1,1,0,440,0,500))
        self.assertFalse(roads.shares_light(1,3,0,440,1,445))
        self.assertFalse(roads.shares_light(-1,1,0,440,0,445))
        self.assertTrue(roads.shares_light(1,2,0,875,0,910))
        self.assertTrue(roads.shares_light(4,1,0,-15,0,30))

    def test_bore_snapshot_spans_city_cells_and_yields_at_the_portal(self):
        from concurrent.futures import Future
        from unittest.mock import Mock
        from pnw.regional_scenery import Neighborhood
        scene=Neighborhood.__new__(Neighborhood)
        scene.pending=scene.bore_key=scene.bore_job=scene.bore_active=None
        scene.loader=Mock()
        job=Future()
        scene.loader.submit.return_value=job
        ground,roads=object(),object()
        def sample(z,enclosed):
            return scene.tunnel_interior(0,z,7,ground,roads,enclosed)
        self.assertIsNone(sample(450,True))
        snapshot=(object(),object())
        job.set_result(snapshot)
        self.assertEqual(sample(450,True),snapshot)
        self.assertEqual(sample(1550,True),(None,None))
        self.assertIsNone(sample(1950,False))
        self.assertIsNone(scene.loaded_key)
        scene.loader.submit.assert_called_once()

    def test_tunnel_fixtures_and_two_way_centerlines(self):
        span=(1,'tunnel',4.75,(0.,0.),(0.,30.),30.,0.,0.)
        faces=[]
        with patch('pnw.seattle_places.passage_stripes',return_value=(2,1,False)):
            bridge_sections([span],lambda *_:0.,lambda p,c,m:faces.append((p,c,m)),
                            lambda *a,**k:None,{}.get)
        bulbs=[points for points,_,material in faces if material==.247]
        housings=[ps for ps,color,_ in faces if color==(.42,.43,.40)]
        self.assertEqual(len(housings),len(bulbs))
        self.assertTrue(all(max(y for _,y,_ in ps)-min(y for _,y,_ in ps)>.1 for ps in housings))
        self.assertEqual(len(bulbs),6)
        for points in bulbs:
            self.assertTrue(all(y>4. and abs(x)>3. for x,y,z in points))
            self.assertAlmostEqual(max(p[2] for p in points)-min(p[2] for p in points),3.)
        yellow=[points for points,color,_ in faces if color==(.94,.73,.27)]
        self.assertEqual(len(yellow),2)
        self.assertTrue(all(y<.03 and abs(x)<.25 for pts in yellow for x,y,z in pts))

    def test_tunnel_lane_drop_keeps_both_through_lanes_full_width(self):
        # The Royal Brougham merge feeds a two-lane bore. Bake one span
        # at a time as the regional tile builder can do at the shared node.
        rows=[(1,'tunnel',6.6,(0.,z),(0.,z+4),4.,0.,0.) for z in range(0,124,4)]
        rows += [(2,'tunnel',4.75,(0.,124.),(0.,140.),16.,0.,0.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        def paint_at(span,station):
            faces=[]
            bridge_sections([span],lambda *_:0.,lambda ps,c,m:faces.append(ps),
                            lambda *a:None,{}.get,roads=roads)
            return sorted(round(sum(xs)/len(xs),3) for ps in faces
                          if all(abs(y-.018)<1e-8 for _,y,_ in ps)
                          and (xs:=[x for x,_,z in ps if z==station]))
        with patch('pnw.seattle_places.passage_stripes',side_effect=lambda _,n:(n,0,False)):
            middle=paint_at(rows[24],96.)
            tip=paint_at(rows[-2],124.)
            continued=paint_at(rows[-1],124.)
        self.assertEqual(len(middle),4)
        self.assertAlmostEqual(middle[1]-middle[0],3.7,places=3)
        self.assertAlmostEqual(middle[2]-middle[1],3.7,places=3)
        self.assertTrue(0.<middle[3]-middle[2]<3.7)
        self.assertEqual(tip,[-3.7,0.,3.7,3.7])
        self.assertEqual(continued,[-3.7,0.,3.7])

    def test_emergency_bay_widens_only_the_shoulder(self):
        rows=[(1,'tunnel',4.75,(0.,z),(0.,z+4),4.,0.,0.) for z in range(0,600,4)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        with patch('pnw.seattle_places.passage_stripes',return_value=(2,0,False)):
            for station,width in ((240,4.75),(276,6.25),(300,7.75)):
                faces=[]
                bridge_sections([rows[station//4]],lambda *_:0.,lambda ps,c,m:faces.append(ps),
                                lambda *a:None,{}.get,roads=roads)
                self.assertEqual(max(x for x,y,z in faces[0] if z==station),width)
                paint=[ps for ps in faces if all(abs(y-.018)<1e-8 for _,y,_ in ps)]
                centers=sorted(round(sum(p[0] for p in ps)/4,3) for ps in paint)
                self.assertEqual(centers,[-3.7,0.,3.7])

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

    def test_nearby_tunnel_interiors_leave_concrete_between_their_shoulders(self):
        a=(1,'tunnel',4.75,(0.,0.),(0.,10.),10.,0.,0.)
        for y,expected in ((.15,4.38),(8.,4.75)):
            b=(2,'tunnel',4.75,(9.,10.),(9.,0.),10.,y,0.)
            with patch('pnw.seattle_places.bridge_spans',return_value=[a,b]):
                roads=BridgeRoads(lambda *_:0.)
            for span in (a,b):
                self.assertAlmostEqual(roads.driving_width(span,5.,1),expected)
                self.assertEqual(roads.driving_width(span,5.,-1),4.75)

    def test_chase_camera_stays_inside_lining_at_the_current_level(self):
        from pnw.vehicle_impact import StreetObstacles,passage_camera
        wall=StreetObstacles([],0)
        wall.add_wall(1.,-6.,1.,6.,-8.,-2.9)
        start=(0.,-6.,0.)
        eye=passage_camera(start,(4.,-4.5,-1.),[wall])
        self.assertLess(eye[0],.6)
        self.assertGreaterEqual(eye[0],0.)
        self.assertEqual(passage_camera((0.,1.,0.),(4.,2.,-1.),[wall]),(4.,2.,-1.))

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

    def test_walking_sideways_keeps_the_tunnel_floor_but_allows_a_level_exit(self):
        span=(0,'tunnel',4.75,(0.,0.),(0.,30.),30.,0.,0.)
        base=lambda *_:0.
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(base)
        self.assertTrue(roads.move_supported(0.,0.,0.,.55))
        self.assertTrue(roads.move_supported(4.,12.,9.,.55))
        for _ in range(3):
            self.assertFalse(roads.move_supported(5.5,12.,9.,.55))
            self.assertEqual(roads.last_position,(4.,12.))
            self.assertEqual(roads.deck,0)
        self.assertTrue(roads.move_supported(0.,30.1,0.,.55))
        self.assertIsNone(roads.deck)

    def test_shallow_fork_shares_one_mouth_and_keeps_an_exterior_wall(self):
        rows=[(i,'tunnel',w,a,b,math.dist(a,b),0.,0.) for i,w,a,b in
              ((0,4.75,(-1.,-16.),(0.,0.)),(1,2.9,(1.,-16.),(0.,0.)),
               (2,6.6,(0.,0.),(0.,16.)))]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        walls=[]
        mouths=[]
        for row in rows:
            faces=[]
            bridge_sections([row],lambda *_:0.,lambda points,*_:faces.append(points),
                            lambda *a:None,lambda _:rows,roads=roads)
            mouths.append({(x,z) for x,y,z in faces[0] if abs(z)<.001})
            walls.extend(v for v in faces if max(p[1] for p in v)-min(p[1] for p in v)>4.)
        self.assertEqual(len(mouths[1]),2)
        self.assertTrue(all(abs(x)<3. for x,_ in mouths[1]))
        self.assertEqual(mouths[0],mouths[2])
        for z in (-9.5,-4.5,-.5,.5):
            for side in (-1,1):
                self.assertTrue(any(min(p[2] for p in face)<=z<=max(p[2] for p in face)
                                    and all(p[0]*side>2 for p in face) for face in walls))

    def test_embankment_return_above_a_road_deck_has_a_limited_terrain_cut(self):
        span=(0,'motorway_link',4.,(0.,0.),(0.,12.),12.,8.,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(lambda *_:8.)
        def ground(x,z):
            return 9.3 if 4.<z<8. else 8.
        sections=roads.openings(0,0,ground)
        self.assertEqual(len(sections),1)
        _,_,(_,ceiling,top,_),widths=sections[0]
        self.assertLess(ground(0.,6.)-top,ceiling)
        self.assertLess(ceiling,4.)
        self.assertEqual(widths,(4.,4.,4.,4.))

    def test_paved_ramp_limits_cross_slope_on_a_steep_bank(self):
        span=(0,'motorway_link',4.,(0.,0.),(0.,12.),12.,0.,0.)
        terrain=lambda x,z:.8*x
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(terrain)
        self.assertLessEqual(abs(roads.lane_height(3.,5.,0.,2.4,0)),.151)

    def test_portable_hook_reels_a_second_truck_without_reversing_it(self):
        from pnw.player_winch import PlayerWinch,end_point
        from pnw.traffic import Traffic
        truck,load=(StreetRide('sports-car') for _ in range(2))
        for car in (truck,load):
            car.x=car.z=car.heading=0.
            car.actor_kind=62
        load.z=-14.
        load.heading=math.pi
        body=Body(0.,load.z,math.pi,0.,0.,0.,3100.,2.6,1.)
        view=SimpleNamespace(service_bodies=lambda *_:[(load,body)],traffic=Traffic(),street_walls=None,
                             nearby_walls=None,parked_level=lambda _:0.,terrain_height=lambda *_:0.,age=20.)
        winch=PlayerWinch(truck)
        self.assertFalse(winch.attach(view,*winch.lift,0.,True))
        end=end_point(body,-body.length)
        self.assertFalse(winch.attach(view,*end,8.,False))
        self.assertTrue(winch.attach(view,*end,0.,False))
        self.assertFalse(winch.reeling)
        winch.reeling=True
        for _ in range(140):winch.advance(view,.05)
        self.assertAlmostEqual(load.heading,math.pi)
        self.assertLess(math.dist(winch.lift,end_point(load,winch.offset)),.27)
        winch.release(27.)
        self.assertIsNone(winch.load)
        self.assertEqual(load.parked_at,27.)

    def test_winch_waits_for_traffic_then_pulls_free_of_a_bumper(self):
        from pnw.player_winch import PlayerWinch
        from pnw.traffic import Traffic
        truck, load = (StreetRide('car') for _ in range(2))
        truck.x = load.x = truck.heading = load.heading = truck.z = 0.
        load.z = -14.
        winch = PlayerWinch(truck)
        winch.load, winch.offset, winch.reeling = load, 2., True
        winch.slack = 9.25
        front = Body(0., -10., 0., 0., 0., 0., 1500., 2., .95)
        behind = Body(0., -17.8, 0., 0., 0., 0., 1500., 2., .95)
        view = SimpleNamespace(service_bodies=lambda *_: (), traffic=Traffic(), street_walls=None,
                               nearby_walls=None, parked_level=lambda _:0., terrain_height=lambda *_:0., age=1.)
        view.traffic.bodies = {1: front, 2: behind}
        for _ in range(40):
            winch.advance(view, .05)
        self.assertEqual(load.z, -14.)
        self.assertEqual(winch.slack, 9.25)
        self.assertTrue(winch.reeling)
        del view.traffic.bodies[1]
        for _ in range(100):
            winch.advance(view, .05)
        self.assertAlmostEqual(load.z, -5., places=2)

    def test_tow_waits_hooks_and_clears_a_disabled_car_on_the_lower_road(self):
        route=make_route([(0,0),(0,100)],lane_count=1,decks={((0,0),(0,100)):4})
        wreck=Body(0,20,0,0,0,0,1500,2,.95,elevation=-19.)
        tow=Tow(route,20,0,50,{50:route},{(0,0):[50]},wreck)
        def height(x,z,heading,deck):
            self.assertEqual(deck,4)
            return -20.+.05*z
        for _ in range(10):self.assertFalse(tow.step(wreck,.1,height,lambda *_:True))
        self.assertEqual(wreck.z,20.)
        positions=[]
        for i in range(400):
            done=tow.step(wreck,.1,height,lambda *_:False)
            positions.append(wreck.z)
            if tow.truck:self.assertAlmostEqual(tow.truck.elevation,-20.+.05*tow.truck.z)
            if done:break
        self.assertTrue(done)
        self.assertGreater(positions.count(20.),30)
        self.assertGreater(wreck.z,90.)
        self.assertTrue(all(0<=b-a<.61 for a,b in zip(positions,positions[1:])))

    def test_assigned_drop_does_not_swerve_the_truck_before_pickup(self):
        route=make_route([(0.,0.),(0.,200.)],lane_count=2)
        wreck=Body(1.8,65.,0.,0.,0.,0.,1500.,2.,.95)
        tow=Tow(route,65.,0,50,{50:route},{(0,0):[50]},wreck)
        tow.step(wreck,.1,None,lambda *_:False)
        tow.drop=(28.,7.5)
        tow.length=tow.drop[0]+tow.hitch
        lane=tow.truck.x
        for _ in range(400):
            # Adjacent traffic occupies the shoulder-side lane at the pickup.
            finished=tow.step(wreck,.1,None,lambda b,*_: b.x>lane+2. and b.x<lane+4. and b.z<80.)
            if not tow.hauling:self.assertAlmostEqual(tow.truck.x,lane)
            if finished:break
        self.assertTrue(finished)
        self.assertAlmostEqual(wreck.x,lane+7.5)

    def test_tow_recovers_wreck_pushed_past_the_last_station(self):
        route=make_route([(0,0),(0,100)],lane_count=1)
        wreck=Body(0,100.15,0,0,0,0,1500,2,.95)
        tow=Tow(route,100.15,0,50,{50:route},{(0,0):[50]},wreck)
        for _ in range(600):
            if tow.step(wreck,.1,None,lambda truck,*_:False):break
        else:self.fail('Tow never cleared the dead end')
        self.assertLess(wreck.z,15.)

    def test_traffic_dispatches_and_releases_the_wreck_and_truck(self):
        from pnw.traffic import Traffic
        route=make_route([(0.,0.),(0.,100.)],lane_count=1,decks={((0.,0.),(0.,100.)):4})
        sim=Traffic()
        key=(50,0,9)
        sim.bodies[key]=Body(0,20,0,0,0,0,1500,2.,.95,elevation=-20.)
        sim.bodies[key].deck=4
        sim.cars[key]=(20.,0.,True)
        sim.last=0.
        driver=SimpleNamespace(x=0.,z=17.,heading=0.,speed=10.,slip=0.,spin=0.,actor_kind=14,damage=0.)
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

    def test_wrecked_bus_gets_hooked_and_cleared(self):
        from pnw.traffic import BODY_SIZE,Traffic,vehicle_type
        route=make_route([(0.,0.),(0.,160.)],lane_count=1)
        sim=Traffic()
        number=next(n for n in range(10000) if vehicle_type(50+n)==11)
        key=(50,0,number)
        bus=Body(0.,65.,0.,0.,0.,0.,10500.,BODY_SIZE[11][0],1.2)
        bus.crash_station=(65.,0)
        bus.deck=-1
        bus.parked_at=0.
        sim.wrecks[key]=bus
        prepared=({50:route},{(0,0):[50]},[],frozenset({50}))
        hauled=False
        with patch('pnw.traffic.prepare_window',return_value=prepared):
            for tick in range(1,1001):
                sim.update(0.,65.,tick*.1,160,lane_height=lambda *_:0.)
                if key in sim.tows:hauled|=sim.tows[key].hauling and bus.z>72.
                if key in sim.taken:break
        self.assertTrue(hauled)
        self.assertIn(key,sim.taken)
        self.assertNotIn(key,sim.wrecks)

    def test_opposing_npc_crash_dispatches_police_and_both_tows_clear(self):
        from pnw.traffic import Traffic,half_length,point
        sim=Traffic()
        routes=((10000010,make_route([(0.,-100.),(0.,150.)],lane_count=1)),
                (10000012,make_route([(3.,150.),(-3.,-100.)],lane_count=1)))
        keys=set()
        for (direction,route),number,at,speed in zip(routes,(17,21),(97.,147.),(32.,20.)):
            key=(direction,0,number)
            keys.add(key)
            x,z,h=point(route,at,1.8)
            body=Body(x,z,h,speed*math.sin(h),speed*math.cos(h),0.,1500.,half_length(direction+number),.95)
            body.deck,body.lane_heading=-1,h
            sim.bodies[key]=body
            sim.cars[key]=(at,speed,False)
        sim.last=0.
        hauled=set()
        police=False
        with patch('pnw.traffic.traffic_tile',return_value=routes),patch('pnw.traffic.road_cells',return_value={}):
            for tick in range(1,1001):
                sim.update(0.,0.,tick*.1,100,lane_height=lambda *_:0.)
                if tick==1:self.assertEqual(set(sim.wrecks),keys)
                police|=sim.control.arrived
                hauled.update(key for key,tow in sim.tows.items() if tow.hauling)
                if keys.issubset(sim.taken):break
        self.assertTrue(police)
        self.assertEqual(hauled,keys)
        self.assertTrue(keys.issubset(sim.taken))
        self.assertFalse(sim.wrecks or sim.tows)

    def test_second_wrecker_waits_for_a_moving_haul_to_clear(self):
        from pnw.traffic import Traffic
        sim=Traffic()
        route=make_route([(0.,0.),(0.,220.)],lane_count=2,decks={})
        network={50:route}
        by_cell={(0,0):[50]}
        for lane,x in enumerate((1.8,-1.8)):
            key=(50,lane,9)
            body=Body(x,60.,0.,0.,0.,0.,1500.,2.,.95)
            body.deck,body.parked_at,body.crash_station=-1,0.,(60.,lane)
            sim.wrecks[key]=body
            sim.tows[key]=Tow(route,60.,lane,50,network,by_cell,body)
        first,second=sim.tows.values()
        prepared=(network,by_cell,[],frozenset(network))
        with patch('pnw.traffic.prepare_window',return_value=prepared):
            for tick in range(400):
                sim.update(0.,60.,15.+tick*.1,300,lane_height=lambda *_:0.)
                if first.hauling and first.truck.z<85.:
                    self.assertIsNone(second.truck)
                if second.truck:break
            self.assertTrue(first.hauling)
            self.assertIsNotNone(second.truck)
            self.assertGreater(first.truck.z,90.)

    def test_cross_traffic_yields_until_the_tow_has_backed_through_its_gap(self):
        from pnw.outings import StreetRide
        from pnw.traffic import Traffic
        route=make_route([(0.,0.),(0.,200.)],lane_count=1)
        sim=Traffic()
        key=(50,0,9)
        wreck=Body(0.,65.,0.,0.,0.,0.,1500.,2.,.95)
        wreck.crash_station=(65.,0)
        wreck.deck=None
        wreck.parked_at=0.
        sim.wrecks[key]=wreck
        prepared=({50:route},{(0,0):[50]},[],frozenset({50}))
        ride=StreetRide('sports-car',planned=True)
        ride.x,ride.z,ride.heading=-9.,73.,math.pi/2
        ride.route=ride.shop_route=((-40.,73.),(60.,73.))
        ride.toggle_autopilot()
        with patch('pnw.traffic.prepare_window',return_value=prepared):
            sim.update(0.,65.,15.,160,lane_height=lambda *_:0.)
            tow=sim.tows[key]
            self.assertTrue(sim.pickup_space)
            self.assertFalse(tow.hauling)
            waiting=sim.driving_speed_limit(ride,0.,())
            for tick in range(1,300):
                sim.update(0.,65.,15.+tick*.1,160,lane_height=lambda *_:0.)
                if tow.hauling and wreck.z>85.:break
            self.assertTrue(tow.hauling)
            self.assertFalse(sim.pickup_space)
            self.assertLess(waiting,sim.driving_speed_limit(ride,0.,()))

    def test_boxed_in_tow_winches_to_a_verified_shoulder(self):
        from pnw.road_recovery import roadside_winch
        from pnw.vehicle_impact import StreetObstacles
        route=make_route([(0.,0.),(0.,200.)],lane_count=1,decks={})
        wreck=Body(0.,65.,0.,0.,0.,0.,1500.,2.,.95)
        wreck.deck=-1
        tow=Tow(route,65.,0,50,{50:route},{(0,0):[50]},wreck)
        tow.truck=Body(0.,71.,0.,0.,0.,0.,3100.,2.6,1.05)
        tow.hauling=True
        wall=StreetObstacles([],0)
        ground=lambda *_:0.
        with (patch('pnw.regional_roads.nearby',return_value=[(0.,0.,0.,200.,40000.,3.)]),
              patch('pnw.inland_water.wet',return_value=False)):
            self.assertFalse(roadside_winch(tow,wreck,8.,.1,ground,[wall],lambda *_:True))
            self.assertIsNone(tow.winch_anchor)
            wreck.deck=1
            self.assertFalse(roadside_winch(tow,wreck,15.,.1,ground,[wall],lambda *_:False))
            self.assertIsNone(tow.winch_anchor)
            # A mapped ramp with an elevated outer wheel still cannot use
            # the ground beside it. A flush abutment can use that same verge.
            def raised_edge(x,z,h,deck):return .8 if x>.8 else 0.
            self.assertFalse(roadside_winch(tow,wreck,19.,.1,ground,[wall],lambda *_:False,
                                            lane_height=raised_edge))
            self.assertIsNone(tow.winch_anchor)
            for tick in range(200):
                before=wreck.x,wreck.z
                # A late pedestrian can interrupt an active pull.
                held=50<tick<75
                done=roadside_winch(tow,wreck,24.+tick*.1,.1,ground,[wall],lambda *_:held,lane_height=ground)
                self.assertLessEqual(math.dist(before,(wreck.x,wreck.z)),.086)
                if held:self.assertEqual(before,(wreck.x,wreck.z))
                if done:break
            self.assertTrue(done)
            self.assertGreater(abs(wreck.x)-wreck.radius,3.)
            self.assertEqual(wreck.deck,-1)
            self.assertEqual((tow.truck.x,tow.truck.z),(0.,71.))

    def test_winch_recovers_a_diagonal_wreck_straddling_the_edge_line(self):
        from pnw.road_recovery import point_on_road,roadside_winch
        from pnw.vehicle_impact import StreetObstacles
        route=make_route([(0.,0.),(0.,200.)],lane_count=1,decks={})
        road=(0.,0.,0.,200.,40000.,3.)
        with (patch('pnw.regional_roads.nearby',return_value=[road]),
              patch('pnw.inland_water.wet',return_value=False)):
            for side in (-1,1):
                with self.subTest(side=side):
                    wreck=Body(side*3.7,65.,.65,0.,0.,0.,1500.,2.6,.95)
                    wreck.lane_heading=0.
                    self.assertTrue(any(point_on_road(x,z,wreck.radius) for x,z in wreck.discs()))
                    tow=Tow(route,65.,0,50,{50:route},{(0,0):[50]},wreck)
                    walls=[StreetObstacles([],0)]
                    for tick in range(150):
                        if roadside_winch(tow,wreck,tick*.1,.1,lambda *_:0.,walls,lambda *_:False):break
                    else:self.fail("the road-edge wreck was never cleared")
                    self.assertGreater(wreck.x*side,3.7)
                    self.assertFalse(any(point_on_road(x,z,wreck.radius) for x,z in wreck.discs()))

    def test_winch_pulls_diagonally_away_from_existing_bumper_contact(self):
        from pnw.road_recovery import roadside_winch
        from pnw.vehicle_impact import StreetObstacles,blocks_pull,contact
        route=make_route([(0.,0.),(0.,200.)],lane_count=1,decks={})
        wreck=Body(0.,65.,0.,0.,0.,0.,1500.,2.,.95)
        bumper=Body(0.,61.1,0.,0.,0.,0.,1500.,2.,.95)
        tow=Tow(route,65.,0,50,{50:route},{(0,0):[50]},wreck)
        depth=contact(wreck,bumper)[0]
        def blocked(probe,previous=None):
            return blocks_pull(previous,probe,bumper)
        crossroads=[(0.,0.,0.,200.,40000.,3.),(-40.,65.,80.,0.,6400.,2.8)]
        with (patch('pnw.regional_roads.nearby',return_value=crossroads),
              patch('pnw.inland_water.wet',return_value=False)):
            walls=[StreetObstacles([],0)]
            for tick in range(200):
                before=wreck.x,wreck.z
                done=roadside_winch(tow,wreck,tick*.1,.1,lambda *_:0.,walls,blocked)
                if before!=(wreck.x,wreck.z):
                    hit=contact(wreck,bumper)
                    if hit:self.assertLess(hit[0],depth)
                    depth=hit[0] if hit else 0.
                if done:break
        self.assertTrue(done)
        self.assertGreater(wreck.z-wreck.length,65.+2.8)
        self.assertGreater(abs(wreck.x)-wreck.radius,3.)
        self.assertIsNone(contact(wreck,bumper))

    def test_blocked_tows_clear_adjacent_lanes_after_a_pileup(self):
        from pnw.traffic import Traffic,lane_offset,point
        from pnw.vehicle_impact import StreetObstacles,contact
        for count,width in ((1,3.),(2,4.5)):
            with self.subTest(lanes=count):
                route=make_route([(0.,0.),(0.,200.)],lane_count=count,decks={})
                sim=Traffic()
                barriers=[]
                jobs=[]
                for lane in range(count):
                    key=(50,lane,9)
                    x,z,_=point(route,65.,lane_offset(lane))
                    wreck=Body(x,z,0.,0.,0.,0.,1500.,2.,.95)
                    wreck.deck,wreck.parked_at,wreck.crash_station=-1,0.,(65.,lane)
                    sim.wrecks[key]=wreck
                    tow=Tow(route,65.,lane,50,{50:route},{(0,0):[50]},wreck)
                    tow.station=tow.hitch+1.
                    tow.truck=Body(x,z+tow.station,0.,0.,0.,0.,3100.,2.6,1.05)
                    tow.hauling,tow.hook_angle=True,0.
                    sim.tows[key]=tow
                    jobs.append((key,tow,wreck))
                    # The queue has closed onto the rear bumper. A second vehicle
                    # keeps the towing rig from pulling ahead in either lane.
                    barriers.extend(Body(x,bz,0.,0.,0.,0.,1500.,2.,.95) for bz in (61.1,75.6))
                roads=SimpleNamespace(live_height=lambda *_:0.,outgoing_lane_taper=lambda *_:None)
                walls=[StreetObstacles([],0)]
                staged=set()
                with (patch('pnw.traffic.prepare_window',return_value=({50:route},{(0,0):[50]},[],frozenset({50}))),
                      patch('pnw.traffic.demand',return_value=0.),
                      patch('pnw.regional_roads.nearby',return_value=[(0.,0.,0.,200.,40000.,width)]),
                      patch('pnw.inland_water.wet',return_value=False)):
                    for tick in range(400):
                        sim.update(0.,65.,tick*.1,160,parked=barriers,lane_height=roads.live_height,
                                   recovery_roads=roads,recovery_walls=walls)
                        for key,tow,wreck in jobs:
                            if tow.winch_anchor:
                                staged.add(key)
                                self.assertIsNotNone(tow.truck)
                        if count>1:self.assertIsNone(contact(jobs[0][2],jobs[1][2]))
                        if not sim.tows:break
                self.assertFalse(sim.tows)
                self.assertFalse(sim.pickup_space)
                for key,tow,wreck in jobs:
                    self.assertIn(key,staged)
                    self.assertIs(sim.wrecks[key],wreck)
                    self.assertTrue(wreck.recovered)
                    self.assertGreater(abs(wreck.x)-wreck.radius,width)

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
                tow.step(wreck,.1,None,lambda *_:False)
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
                tow.step(wreck,.1,None,lambda *_:False)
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

    def test_undamaged_van_on_a_deck_requests_recovery_only_for_its_own_queue(self):
        from pnw.road_recovery import clear_lane
        van=SimpleNamespace(x=0.,z=20.,heading=0.,bridge_roads=SimpleNamespace(deck=4),parked_at=0.)
        driver=Body(0.,12.,0.,0.,0.,0.,1500.,2.,.95,elevation=0.)
        clear_lane(van,3.,26.,.1,lambda *_:0.,(driver,),(),elevation=6.)
        self.assertFalse(getattr(van,'needs_tow',False))
        driver.elevation=6.
        clear_lane(van,3.,27.,.1,lambda *_:0.,(driver,),(),elevation=6.)
        self.assertTrue(van.needs_tow)

    def test_parking_requires_a_sustained_same_road_queue(self):
        from pnw.traffic import Traffic,vehicle_type
        from pnw.road_recovery import blocking_lane,parking_label
        traffic=Traffic()
        car=StreetRide('car')
        car.x,car.z,car.heading,car.damage,car.parked_at=3.,20.,0.,.4,0.
        parked=Body(3.,20.,0.,0.,0.,0.,1500.,2.,1.)
        route=make_route([(0.,0.),(0.,120.)],lane_count=1)
        direction=10000010
        def height(*_):return 0.
        def project(t):
            with patch('pnw.traffic.traffic_tile',return_value=[(direction,route)]),patch('pnw.traffic.road_cells',return_value={}):
                traffic.update(0.,0.,t,100,lane_height=height,parked=[parked])
        def check(t):return blocking_lane(car,parked,traffic,t,height)
        driver=Body(3.,12.,0.,0.,0.,0.,1500.,2.,1.)
        civilian=next(n for n in range(50) if vehicle_type(direction+n)!=9)
        queue={(direction,0,civilian):driver}
        project(0.)
        traffic.bodies=queue
        self.assertFalse(check(3600.))
        self.assertIn('no tow',parking_label(car,3600.))
        car.x=parked.x=driver.x=0.
        project(1.)
        traffic.bodies=queue
        driver.elevation=6.
        self.assertFalse(check(3601.))
        self.assertIsNone(car.parking_watch)
        driver.elevation=0.
        self.assertFalse(check(3602.))
        self.assertIn('90s',parking_label(car,3602.))
        self.assertFalse(check(3800.)) # streamed out
        self.assertIn('90s',parking_label(car,3800.))
        driver.vz=2.
        self.assertFalse(check(3801.))
        self.assertIsNone(car.parking_watch)
        driver.vz=0.
        for t in range(90):self.assertFalse(check(3900.+t))
        self.assertTrue(check(3990.))
        # An actual passing patrol confirms the report even after it leaves.
        cop=next(n for n in range(3000) if vehicle_type(direction+n)==9)
        cruiser=Body(3.,15.,0.,0.,6.,0.,1800.,2.,1.)
        traffic.bodies[direction,1,cop]=cruiser
        self.assertFalse(check(4000.))
        self.assertIn('Police notice',parking_label(car,4000.))
        del traffic.bodies[direction,1,cop]
        for t in range(1,45):self.assertFalse(check(4000.+t))
        self.assertTrue(check(4045.))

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
