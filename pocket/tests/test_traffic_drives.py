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
        with patch('pnw.regional_scenery.database_path',return_value=pack):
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
        car.stop_for_walkers((0.,0.),12.,[walker])
        self.assertEqual(car.z,10.)
        car.stop_for_walkers((0.,0.),4.,[walker])
        self.assertLess(car.z,5.)
        self.assertEqual(car.speed,0.)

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
            for _,kind,tags,coords in freeway_data()['roads']:
                if kind=='motorway' and tags.get('ref')==highway:
                    if tags.get('bridge','no')=='no':
                        ground_nodes.update(map(tuple,coords))
                    for a,b in pairwise(coords):
                        edges[tuple(a)].append(tuple(b))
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
