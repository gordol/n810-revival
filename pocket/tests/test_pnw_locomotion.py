import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.locomotion import FootGait


class FootworkTests(unittest.TestCase):
    def test_diagonal_steps_align_before_pelvis_finishes_turning(self):
        for angle in (-math.pi/4,.31,math.pi/4):
            gait=FootGait()
            for _ in range(100):
                gait.advance(.04*math.sin(angle),.04*math.cos(angle),0.,.025)
            for toe in gait.toes:
                self.assertAlmostEqual(toe,angle,places=3)
            self.assertFalse(gait.reverse)
            self.assertAlmostEqual(gait.look,-angle,places=3)

    def test_backpedal_and_stop(self):
        gait=FootGait()
        gait.advance(0.,-.1,0.,.05)
        self.assertTrue(gait.reverse)
        self.assertGreater(gait.phase,6)
        self.assertEqual(gait.heading,0.)
        for _ in range(100):
            gait.advance(0.,0.,0.,.025)
        self.assertLess(gait.weight,.001)

    def test_turn_across_angle_boundary_and_accelerate(self):
        gait=FootGait(math.pi-.05)
        for _ in range(100):
            gait.advance(-.005,-.1,-math.pi+.05,.025)
        self.assertGreater(gait.run,.99)
        self.assertAlmostEqual(gait.heading,-math.pi+.05,places=3)
        self.assertLess(abs(gait.look),.001)
