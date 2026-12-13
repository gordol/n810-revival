"""Two-way center lane handling in both directions of a mapped street."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw.regional_roads import center_dividers,lane_split
from pnw.traffic import Traffic,mapped_paths,point


class CenterLaneTests(unittest.TestCase):
    def test_odd_two_way_streets_keep_both_drivers_out_of_center(self):
        data=zlib.compress(json.dumps([[10,20],[10,150]]).encode())
        self.addCleanup(mapped_paths.cache_clear)
        for count in (2,3,4,5):
            sim=Traffic()
            with patch('pnw.traffic.mapped_decks',return_value={}):
                paths=mapped_paths(7,count*4+2,data)
            sim.network={r.direction:r for r in paths}
            sim.by_cell={(0,0):tuple(sim.network)}
            self.assertEqual(len(center_dividers(count)),2 if count%2 else 1)
            for sign,route in zip((1,-1),paths):
                a,b=(10,45),(10,100)
                pilot=SimpleNamespace(route=(a,b) if sign==1 else (b,a),leg=0,home_offset=1.4)
                offset=sim.through_lane(pilot)
                self.assertEqual(offset,3.6 if count%2 else 1.4)
                x,_,_=point(route,30,1.8)
                self.assertAlmostEqual((x-10)*sign,3.6 if count%2 else 1.8)
                pilot.route=((14,45),(14,100))
                self.assertEqual(sim.through_lane(pilot),1.4)

    def test_signed_lane_count_moves_divider_with_traffic_in_both_directions(self):
        data=zlib.compress(json.dumps([[10,20],[10,150]]).encode())
        self.addCleanup(mapped_paths.cache_clear)
        for total in (3,5):
            split=lane_split({'lanes:forward':str(total//2+1)},total)
            self.assertEqual(split,total//2)
            self.assertEqual(center_dividers(total,split),{split})
            self.assertEqual(lane_split({'lanes:both_ways':'1','lanes:forward':'1'},total),0)
            with patch('pnw.traffic.mapped_decks',return_value={}):
                forward,reverse=mapped_paths(8,(split<<10)+total*4+2,data)
            self.assertAlmostEqual(point(forward,30,1.8)[0],10.)
            self.assertAlmostEqual(point(reverse,30,1.8)[0],6.4)
