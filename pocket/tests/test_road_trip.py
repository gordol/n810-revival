"""Replay speed and stopping at the end of a multi-segment route."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.trip_replay import TripReplay


class TripTests(unittest.TestCase):
    def test_speed_change_and_arrival(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'trip.json'
            path.write_text(json.dumps(dict(destination='Test park',points=[
                [0,0,0],[12,0,120],[12,0,120],[36,240,120]])))
            replay = TripReplay(path,.5)
            self.assertEqual(replay.advance(12)[:2],(0,60))
            replay.rate = 12
            self.assertEqual(replay.advance(1)[:2],(60,120))
            x,z,_,speed = replay.advance(100)
            self.assertEqual((x,z,speed),(240,120,0))
