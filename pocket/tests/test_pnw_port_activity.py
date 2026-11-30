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

    def test_commute_peaks_are_local_and_overnight_is_quieter(self):
        for x,z,_ in traffic.commute_centers():
            noon=traffic.demand(x,z,12.)
            self.assertGreater(traffic.demand(x,z,8.),noon)
            self.assertGreater(traffic.demand(x,z,17.),noon)
            self.assertLess(traffic.demand(x,z,2.),noon)
        self.assertEqual(traffic.demand(1e6,1e6,8.),traffic.demand(1e6,1e6,12.))


if __name__=='__main__':unittest.main()
