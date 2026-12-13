"""The flight terrain worker must close both sides of a detail change."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from geometry import HeightField,Vec
from pnw.elevation import Elevation
from pnw.terrain_seams import join
from pnw import terrain


def field(half,height):
    return HeightField(3,3,Vec(-half,0,-half),half,half,(height,)*9,'meters')


class FlightEdgeTests(unittest.TestCase):
    def test_join_uses_both_visible_levels_and_follows_replacement(self):
        base=field(300,10)
        for height in (3,24):
            ground=Elevation(base,{109:(0,0,40,field(40,height))})
            faces=[]
            join(ground,0,0,lambda points,*_:faces.append(points))
            self.assertEqual({p[1] for f in faces for p in f},{height,10})
            self.assertTrue(all(max(abs(x),abs(z))==40 for f in faces for x,y,z in f))
            self.assertEqual(ground(0,0),height)
            self.assertEqual(ground(41,0),10)
            faces.clear()
            join(ground.with_tile(109,None),0,0,lambda *args:faces.append(args))
            self.assertFalse(faces)

    def test_no_interior_walls_or_closure_on_matching_mesh(self):
        base=field(300,10)
        ground=Elevation(base,{0:(0,0,100,field(100,10)),109:(0,0,40,field(40,90)),
                               110:(0,0,55,field(55,10))})
        join(ground,0,0,lambda *args:self.fail('invisible edge was drawn'))

    def test_horizon_can_use_cached_dem_without_photograph(self):
        base=field(terrain.HORIZON_WIDTH,10)
        with patch.object(terrain,'flight_patch',side_effect=FileNotFoundError), \
             patch.object(terrain,'flight_relief',return_value=(base,None)) as load:
            rgb,relief=terrain.horizon_patch((0,0),base,1024,terrain.HORIZON_WIDTH)
        load.assert_called_once_with((0,0),base,local_only=True,width=terrain.HORIZON_WIDTH)
        self.assertEqual(len(rgb),512**2*3)
        self.assertGreater(rgb[1],rgb[0])
        self.assertIs(relief[0],base)
