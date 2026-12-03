"""Offline behavior of the Sound ferry routes."""
from pathlib import Path
import math
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import ferries


class FerryTests(unittest.TestCase):
    def test_board_at_either_end_and_return_on_all_services(self):
        for key,sailing in ferries.SERVICES.items():
            half=sailing.crossing+ferries.DOCK_TIME
            for end in (0,1):
                with self.subTest(service=key,end=end):
                    elapsed=end*half
                    self.assertEqual(sailing.dock(elapsed),end)
                    self.assertIsNone(sailing.dock(elapsed+half/2))
                    self.assertLess(math.dist(sailing.pose(elapsed)[:2],sailing.path[-1 if end else 0]),.001)
                    position=sailing.landside(end)[:2]
                    for kind in ('bicycle','sports-car'):
                        eligible=(key,end) in ferries.nearby(position,SimpleNamespace(kind=kind))
                        self.assertEqual(eligible,kind=='bicycle' or not sailing.fast)
                    self.assertIn((key,end),ferries.nearby(position,None))

    def test_walker_moves_with_ship_through_a_turn_and_stays_on_deck(self):
        for sailing in ferries.SERVICES.values():
            previous=(50,60,0.)
            current=(100,200,math.pi/2)
            with self.subTest(service=sailing.label):
                x,z=sailing.deck_position(previous,current,(52,50))
                self.assertAlmostEqual(x,90.)
                self.assertAlmostEqual(z,198.)
                x,z=sailing.deck_position(previous,current,(5000,5000))
                self.assertLessEqual(math.dist((x,z),current[:2]),34.)
                half=sailing.crossing+ferries.DOCK_TIME
                before=sailing.pose(half-.001)[2]
                after=sailing.pose(half+.001)[2]
                self.assertLess(abs(math.remainder(after-before,math.tau)),.001)

    def test_vehicle_ramp_matches_deck_and_street_height_at_both_ends(self):
        slip=ferries.VehicleSlip('ferry',0,(10.,-12.),7.3,.57,50.,False)
        for along,expected in [(0,7.3),(25,4.8),(50,2.3),(75,2.3)]:
            position=slip.position(along)
            self.assertAlmostEqual(slip.floor(*position),expected)
            self.assertAlmostEqual(slip.offsets(*position)[0],along)
        self.assertIsNone(slip.floor(300.,400.))
        hull,ramp=slip.actors()
        self.assertEqual(hull[0],8)
        self.assertEqual(ramp[0],21)
        self.assertAlmostEqual(ramp[2]+ramp[6],2.3)

    def test_each_car_ferry_overlaps_the_end_of_the_loading_bridge(self):
        for key,sailing in ferries.SERVICES.items():
            if sailing.fast:continue
            with self.subTest(service=key):
                slip=ferries.VehicleSlip(key,0,(0.,0.),3.,.81,50.,False)
                ship,_=slip.actors()
                along,_=slip.offsets(ship[1],ship[3])
                self.assertAlmostEqual(along-ship[5],slip.length-12.)
                self.assertEqual(ship[6],sailing.hull)

    def test_wake_direction_and_layovers(self):
        for sailing in ferries.SERVICES.values():
            half=sailing.crossing+ferries.DOCK_TIME
            with self.subTest(service=sailing.label):
                self.assertEqual(sailing.wake(0),0.)
                self.assertEqual(sailing.wake(half),0.)
                self.assertEqual(sailing.wake(half/2),1.)
                self.assertEqual(sailing.wake(1.5*half),1. if sailing.fast else -1.)

    def test_sound_water_mask_leaves_mercer_island_dry(self):
        import zlib
        mask=zlib.decompress((Path(ferries.__file__).resolve().parents[1]/
                              'assets/seattle/water.mask.zlib').read_bytes())
        self.assertEqual(len(mask),4096**2)
        for lat,lon,water in [(47.60,-122.41,True),(47.60,-122.25,True),
                              (47.62,-122.09,True),(47.59,-122.23,False),
                              (46.852,-121.76,False),(46.86,-121.78,False)]:
            x,z=ferries.location('sound',lat,lon)
            self.assertEqual(bool(mask[int((z+49152)/32)*4096+int((x+65536)/32)]),water)

    def test_tidal_water_owns_a_level_surface_only_in_the_sound(self):
        from pnw.inland_water import water_class
        for lat,lon,classification in [(47.60,-122.41,255),(47.332,-122.38,255),
                                        (47.60,-122.25,160),(47.59,-122.23,0)]:
            self.assertEqual(water_class(*ferries.location('sound',lat,lon)),classification)

    def test_diagonal_shoreline_and_draw_block_coverage(self):
        from pnw.inland_water import contours,inside
        from struct import unpack_from
        self.assertTrue(inside(1,.05,.2))
        self.assertFalse(inside(1,.35,.35))
        self.assertFalse(inside(9,.5,.5))
        self.assertTrue(inside(9,.8,.85))
        self.assertTrue(inside(14,.35,.35))
        # A sea tile touching a draw block boundary must enable both blocks.
        atlas=contours()
        self.assertEqual(len(atlas),16*1024**2)
        for lat,lon in [(47.60,-122.41),(47.332,-122.38)]:
            x,z=ferries.location('sound',lat,lon)
            col,row=int((x+65536)//8192),int((z+49152)//8192)
            self.assertTrue(unpack_from('<H',atlas,2**21+2*row)[0] & 1<<col)

    def test_passenger_can_climb_dine_and_return_to_the_same_car_deck(self):
        walk=ferries.CabinWalk()
        walk.move(-5.,-12.)
        walk.move(-5.,-18.)
        self.assertAlmostEqual(walk.rise,2.05)
        walk.move(-5.,-24.)
        self.assertEqual(walk.level,'cabin')
        walk.move(-1.,-24.)
        walk.move(-1.,0.)
        walk.move(-4.6,0.)
        self.assertGreater(walk.x,-3.)
        standing=walk.x,walk.z
        self.assertIsNotNone(walk.toggle_seat())
        seated=walk.x,walk.z
        self.assertEqual(walk.move(0.,18.),seated)
        walk.toggle_seat()
        self.assertEqual((walk.x,walk.z),standing)
        walk.move(-1.,-24.)
        walk.move(-5.,-24.)
        walk.move(-5.,-12.)
        self.assertEqual((walk.level,walk.rise),('car',0.))
