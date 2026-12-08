"""Free snow travel on a fictional planar hillside."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.winter_gear import WinterGear


def hill(x,z):
    return 120.-z*.25


class WinterGearTests(unittest.TestCase):
    def test_downhill_coasts_and_brakes(self):
        start=(124.,60.)
        for kind in ('Skis','Sled'):
            gear=WinterGear(kind)
            self.assertEqual(gear.advance(start,(0.,0.),0.,.1,hill,True),start)
            gear.braked=False
            x,z=start
            for _ in range(40):
                x,z=gear.advance((x,z),(0.,0.),0.,.1,hill,True)
            self.assertGreater(z,start[1]+8.)
            self.assertEqual(x,start[0])
            self.assertEqual(gear.advance((x,z),(0.,-.2),0.,.1,hill,True),(x,z))
            gear.braked=False
            self.assertEqual(gear.advance((x,z),(0.,0.),math.pi,.1,hill,True),(x,z))
            self.assertEqual(gear.advance((x,z),(0.,0.),0.,.1,hill,False),(x,z))

    def test_snowshoe_stride_on_grade(self):
        gear=WinterGear('Snowshoes')
        self.assertEqual(gear.advance((0.,0.),(0.,1.),0.,1.,hill,True),(0.,.9))
        self.assertAlmostEqual(gear.advance((0.,0.),(0.,-1.),0.,1.,hill,True)[1],-.72)
        self.assertEqual(gear.advance((0.,0.),(0.,0.),0.,1.,hill,True),(0.,0.))
