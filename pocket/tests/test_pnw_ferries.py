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
