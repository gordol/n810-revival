"""Compare the optional CPython traffic accelerator with the simulation rules."""
from array import array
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

    def test_streamed_index_matches_eager_bins_and_mutable_fences(self):
        mesh=array('f')
        def triangle(a,b,c,material):
            for point in (a,b,c):mesh.extend((*point,0,0,0,material))
        # Wall across negative cells, repeated quad, and a sloped parapet.
        for _ in range(2):
            triangle((-17,0,0),(-17,4,0),(23,0,0),.35)
            triangle((23,0,0),(23,4,0),(-17,4,0),.35)
        triangle((12,0,1),(12,2,1),(50,9,1),.35)
        triangle((16,2,5),(32,2,5),(32,5,5),.35)
        triangle((20,2,5),(30,2,5),(20,5,5),.35)
        for j,m in enumerate((0,.001,.292,.249,.26,.521,.2495,.25)):
            for i in range(30):
                triangle((-65,j,i),(130,j,i),(-65,j+(m!=0),i+14),m)
        baseline=StreetObstacles(mesh,len(mesh)//7)
        streamed=StreetObstacles(mesh,len(mesh)//7,streamed=True)
        self.assertNotIsInstance(streamed.cells,dict)
        self.assertIsInstance(streamed.cells.bins[-1,0],bytes)
        for index in (baseline,streamed):
            index.add_wall(10,-12,11,14,0,3)
        for name in ('cells','pavement','roofs'):
            self.assertEqual(dict(getattr(streamed,name)),getattr(baseline,name))
        for x in range(-20,60):
            self.assertEqual(streamed.contact(x,.3,1.5,.9),baseline.contact(x,.3,1.5,.9))
            self.assertEqual(streamed.roof_height(x,7),baseline.roof_height(x,7))
        with self.assertRaises(ValueError):native_space.stream_bins(b'x',0.,0.)

    def test_packed_surfaces_keep_layer_and_triangle_edge_rules(self):
        mesh=array('f')
        for y in (0.,8.):
            for x,h,z in ((-4.,y,-4.),(8.,y+2.,-4.),(-4.,y+1.,8.)):
                mesh.extend((x,h,z,.4,.4,.4,.249))
        reference=StreetObstacles(mesh,6)
        streamed=StreetObstacles(mesh,6,streamed=True)
        index=streamed.pavement
        for x in (-4.00002,-4.000001,-4.,0.,2.,4.,4.00001,50.):
            for ceiling in (.5,2.,8.,math.inf):
                self.assertEqual(streamed.top_surface(index,x,0.,-.5,ceiling),
                                 reference.top_surface(reference.pavement,x,0.,-.5,ceiling))
        self.assertIsInstance(index.bins[0,0],bytes)
        streamed.height_offset=lambda x,z:3.
        self.assertEqual(streamed.top_surface(index,0,0),12.)
        streamed.height_offset=None
        index[0,0]=()
        self.assertEqual(streamed.top_surface(index,0,0),-math.inf)
        for bad in (b'x',bytes(88)):
            with self.assertRaises(ValueError):native_space.packed_surface(bad,0.,0.,0.,1.)

    def test_bad_cells_raise(self):
        with self.assertRaises(ValueError):
            native_space.index_bodies({1:car(math.nan,0)})
        with self.assertRaises(TypeError):
            native_space.obstruction({(0,0):None},1,car(0,0))

    def test_flight_join_shares_cold_cells_and_merges_overlap(self):
        def tile(x):
            mesh=array('f')
            for point in ((x,0,2),(x,5,2),(x+6,0,2),(x,4,2),(x+6,4,2),(x,4,8)):
                mesh.extend((*point,0,0,0,0))
            return StreetObstacles(mesh,6,streamed=True)
        area=tile(3)
        incoming=tile(100)
        area.include(incoming)
        self.assertIsInstance(area.cells.bins[6,0],bytes)
        self.assertIs(area.cells.bins[6,0],incoming.cells.bins[6,0])
        self.assertIs(area.roofs.bins[3,0],incoming.roofs.bins[3,0])
        area.include(tile(103))
        self.assertIsNotNone(area.contact(108,2,1,.5))
        self.assertIsNone(incoming.contact(108,2,1,.5))
        self.assertEqual(area.roof_height(107,3),4.)
