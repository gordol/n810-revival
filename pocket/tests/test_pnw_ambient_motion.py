"""Continuity across turns, changes of road level and returns to cover."""
import math
from pathlib import Path
import sys
import unittest

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell'),str(pocket/'shell/apps/landscape-lab')]
from pnw import airport_traffic, ferries
from pnw.park_wildlife import animals


class MotionTests(unittest.TestCase):
    def test_whole_airport_cycle_stays_continuous_and_on_ground_at_apron(self):
        sample=airport_traffic.sample
        self.assertEqual(sample(0),sample(445))
        self.assertEqual(sample(0),sample(10))
        points=[sample(i/4) for i in range(1781)]
        for a,b in zip(points,points[1:]):
            self.assertLess(math.dist(a,b),.02)
            self.assertGreaterEqual(a[2],0.)
        self.assertGreater(sample(154)[2],.25)
        self.assertEqual(sample(339)[2],0.)
        for x,z,*_ in airport_traffic.circuits():
            actors=airport_traffic.aircraft_near(x,z,0,lambda *_:23.)
            self.assertTrue(any(kind==28 and y>=23 for kind,_,y,*_ in actors))

    def test_occupied_runway_delays_departure_and_diverts_final(self):
        traffic=airport_traffic.RunwayTraffic()
        self.assertEqual(traffic.advance(0,0.,True),(33.,False))
        traffic.flights[0]=(0.,31.,False)
        self.assertEqual(traffic.advance(0,5.,True),(33.,False))
        self.assertEqual(traffic.advance(0,10.,True),(33.,False))
        self.assertEqual(traffic.advance(0,12.,False),(35.,False))
        traffic.flights[0]=(0.,324.,False)
        self.assertEqual(traffic.advance(0,1.,True),(0.,True))
        self.assertEqual(airport_traffic.sample(0,airport_traffic.MISSED),airport_traffic.sample(325))
        self.assertEqual(traffic.advance(0,41.,False),(87.,False))

    def test_ferry_approach_slows_before_layover(self):
        for sailing in ferries.SERVICES.values():
            end=sailing.crossing+ferries.DOCK_TIME
            def travel(t):
                return math.dist(sailing.pose(t)[:2],sailing.pose(t+1)[:2])
            self.assertLess(travel(end-1),travel(end-4))
            self.assertGreater(travel(end*.5),travel(end-4))
            self.assertEqual(travel(end),0.)

    def test_crow_takes_flight_and_returns_after_vehicle_passes(self):
        sites=[(3,0.,0.,123)]
        spans=[(0,10,3,0,9)]*4
        alerts={}
        def height(t,traffic):
            return animals(sites,spans,t,0,0,lambda *_:0,alerts,traffic)[0].y
        self.assertEqual(height(0,[(3,10,0)]),0.)
        self.assertEqual(height(1,[(3,0,0)]),0.)
        self.assertGreater(height(3,[(3,0,0)]),2.)
        height(6,[])
        self.assertEqual(height(9,[]),0.)
        self.assertFalse(alerts)
