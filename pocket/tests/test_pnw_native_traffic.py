"""Compare the optional CPython traffic accelerator with the simulation rules."""
import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.vehicle_impact import Body, StreetObstacles, _python_contact, native_space
from pnw.traffic import Traffic


def car(x,z,heading=0.,level=0.,length=2.):
    return Body(x,z,heading,10*math.sin(heading),10*math.cos(heading),0.,1500.,length,.95,elevation=level)


@unittest.skipUnless(native_space,'Build the graphical frontend with Python headers')
class NativeTrafficTests(unittest.TestCase):
    def test_oriented_boxes_and_touching_edges(self):
        self.assertIsNone(native_space.contact(car(0,0),car(0,4)))
        randomizer=random.Random(213)
        for _ in range(1500):
            a=car(0,0,randomizer.uniform(-math.pi,math.pi))
            b=car(randomizer.uniform(-6,6),randomizer.uniform(-6,6),randomizer.uniform(-math.pi,math.pi))
            self.assertEqual(native_space.contact(a,b),_python_contact(a,b))

    def test_sweep_covers_middle_long_bodies_and_both_directions(self):
        start=car(30,20)
        traffic={1:car(0,20),2:car(0,100),3:car(-42,20,length=11)}
        wrecks={4:car(-10,20)}
        expected=[(1,traffic[1]),(3,traffic[3]),(4,wrecks[4])]
        self.assertEqual(native_space.sweep(start,-30,20,traffic,wrecks),expected)
        self.assertEqual(native_space.sweep(car(-30,20),30,20,traffic,wrecks),expected)

    def test_reservations_bridge_levels_and_order(self):
        a,b,c=car(-20,-.2),car(-19.9,0),car(-20.1,0,level=2.7)
        space=native_space.index_bodies({1:a,2:b,3:c})
        self.assertEqual(space,{(-1,-1):{1:a},(-1,0):{2:b},(-2,0):{3:c}})
        self.assertEqual(native_space.obstruction(space,1,a),(2,b,_python_contact(a,b)))
        space[-1,0].pop(2)
        self.assertIsNone(native_space.obstruction(space,1,a))
        c.elevation=0.
        native_space.reserve(space,'walker',b)
        self.assertEqual(native_space.obstruction(space,1,a)[0],3)

    def test_arrival_ties_and_crossing_traffic(self):
        for peer in ((1,0),(3,0),('parked',0),'walker'):
            for distance in (0.,9.,10.,11.,25.):
                for level in (0.,2.7,4.):
                    space=native_space.index_bodies({peer:car(-distance,10.,math.pi/2,level)})
                    args=space,(2,0),0.,0.,0.,0.,10.,2.,math.inf
                    self.assertEqual(native_space.clearance(*args),Traffic.crossing_clearance(*args))

    def test_sloped_and_solid_wall_bins(self):
        walls=StreetObstacles([],0)
        walls.add_wall(0,0,10,0,0,8,0,3,8)
        walls.add_wall(0,1,10,1,0,2)
        for x in (0.,.2,3.,7.,9.9):
            for y in (0.,1.,3.,5.,7.,8.1):
                for z in (.1,.5,.95):
                    edges=walls.cells[0,0]
                    expected=walls.contact(x,z,y,.7)
                    self.assertEqual(native_space.wall_contact(tuple(edges),x,z,y,.7),expected)

    def test_bad_cells_raise(self):
        with self.assertRaises(ValueError):
            native_space.index_bodies({1:car(math.nan,0)})
        with self.assertRaises(TypeError):
            native_space.obstruction({(0,0):None},1,car(0,0))
