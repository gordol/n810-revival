import unittest
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.fleet_meshes import wheel_travel


class WheelTravelTests(unittest.TestCase):
    def test_motion_follows_vehicle_through_reordering_stops_and_reverse(self):
        state={}
        def frame(*cars):
            nonlocal state
            poses=[(14,x,0.,z,yaw,0.,0) for owner,x,z,yaw in cars]
            owners={(14,x,z):owner for owner,x,z,yaw in cars}
            state,meters=wheel_travel(poses,owners,state)
            return list(meters)

        parked=('parked',3.,4.,0.)
        self.assertEqual(frame(('driver',0.,0.,0.),parked),[0.,0.])
        self.assertEqual(frame(parked,('driver',0.,2.,0.)),[0.,2.])
        self.assertEqual(frame(('driver',0.,2.,0.),parked),[2.,0.])
        self.assertEqual(frame(('driver',0.,1.,0.)),[1.])
        self.assertEqual(frame(('driver',.3,1.,0.)),[1.])
        self.assertEqual(frame(('driver',80.,60.,0.)),[0.])
        self.assertNotIn('parked',state)

    def test_corner_crossing_heading_wrap_uses_signed_forward_distance(self):
        owner={(17,7.,13.):'pickup'}
        state={'pickup':(7.,10.,355.,2.)}
        _,distance=wheel_travel([(17,7.,0.,13.,5.,0.,0.)],owner,state)
        self.assertAlmostEqual(distance[0],5.)
