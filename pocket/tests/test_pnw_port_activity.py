"""Port handoffs, shoreline freight and downtown commute demand."""
import math
from pathlib import Path
import sys
import unittest

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell'),str(pocket/'shell/apps/landscape-lab')]
from pnw import freight,port_work,traffic
from pnw.terrain import location


class PortActivityTests(unittest.TestCase):
    def test_airborne_yard_shares_parked_containers_across_tile_boundary(self):
        from unittest.mock import patch
        from pnw import street_furniture as yard
        inventory={'1,0':[['siding',480,0,560,0],['fence',480,0,560,0]]}
        with patch.object(yard,'inventory',return_value=inventory), patch.object(yard,'yard_paving',return_value=()):
            yard.flight_yard_cells.cache_clear()
            self.addCleanup(yard.flight_yard_cells.cache_clear)
            ground_faces=[]
            yard.siding_cells.cache_clear()
            self.addCleanup(yard.siding_cells.cache_clear)
            yard.mesh(512,0,lambda *_:0.,lambda pts,*_:ground_faces.extend(pts))
            flight_faces=[]
            for tx in (0,1):
                yard.flight_yard(tx,0,lambda *_:0.,lambda pts,*_:flight_faces.extend(pts))
            ground_roofs={pt for pt in ground_faces if abs(pt[1]-3.51)<1e-6}
            flight_roofs={pt for pt in flight_faces if abs(pt[1]-3.51)<1e-6}
            self.assertEqual(len(ground_roofs),12)
            self.assertEqual(ground_roofs,flight_roofs)
            # Three ballast strips, plus five quads for each parked container.
            self.assertEqual(len(flight_faces),(3+3*5)*6)

    def test_load_stays_with_spreader_then_trailer(self):
        x,z=location('sound',*port_work.BERTHS[0][:2])
        def actors(t):
            return port_work.actors(x,z,t,lambda *_:0.)
        for time in (5,43,82):
            before=actors(time-.001)[-1]
            after=actors(time+.001)[-1]
            self.assertLess(math.dist(before[1:4],after[1:4]),.001)
        spreader,_,load=actors(28)
        self.assertAlmostEqual(spreader[2]-load[2],2.60)
        _,truck,load=actors(60)
        self.assertEqual((truck[1],truck[3]),(load[1],load[3]))
        self.assertEqual(truck[4],load[4])
        self.assertGreater(actors(88)[-1][2],actors(82)[-1][2])

    def test_local_trains_move_and_fade_with_listener_distance(self):
        for index,route in enumerate(freight.corridors()):
            self.assertTrue(all(a<b for a,b in zip(route[1],route[1][1:])))
            x,z,*_=freight.point(route,175.+index*110)
            actors,loud=freight.nearby(x,0.,z,0.,lambda *_:0.)
            engine=next(a for a in actors if a[0]==30)
            self.assertTrue(any(a[0]==31 for a in actors))
            moved,_=freight.nearby(x,0.,z,1.,lambda *_:0.)
            other=next(a for a in moved if a[0]==30)
            self.assertGreater(math.dist(engine[1:4],other[1:4]),8.)
            _,quiet=freight.nearby(x,600.,z,0.,lambda *_:0.)
            self.assertLess(quiet,loud)
        self.assertEqual(freight.nearby(1e8,0.,1e8,0.,lambda *_:0.),([],0.))

    def test_spawning_ring_overlaps_rush_hour_before_its_center_does(self):
        from unittest.mock import patch
        with patch.object(traffic,'commute_centers',return_value=[(0.,0.,100.)]):
            self.assertEqual(traffic.demand(120.,0.,17.),1.)
            peak=traffic.demand(120.,0.,17.,30.)
            self.assertEqual(peak,traffic.demand(90.,0.,17.))
            self.assertGreater(peak,1.)
            self.assertEqual(traffic.demand(140.,0.,17.,30.),1.)

    def test_commute_peaks_are_local_and_overnight_is_quieter(self):
        for x,z,_ in traffic.commute_centers():
            noon=traffic.demand(x,z,12.)
            self.assertGreater(traffic.demand(x,z,8.),noon)
            self.assertGreater(traffic.demand(x,z,17.),noon)
            self.assertLess(traffic.demand(x,z,2.),noon)
        self.assertEqual(traffic.demand(1e6,1e6,8.),traffic.demand(1e6,1e6,12.))


if __name__=='__main__':unittest.main()
