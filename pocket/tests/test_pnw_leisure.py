"""Offline regressions for neighborhood streaming, practice golf and departures."""
from datetime import datetime
import math
from pathlib import Path
import sys
import unittest

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell'),str(pocket/'shell/apps/landscape-lab')]
from pnw import market_visit,neighborhood_visits,rail,timetables
from pnw.practice_golf import Round
from pnw.inland_water import wet
from pnw.terrain import location

class LeisureTests(unittest.TestCase):
    def test_distant_sites_do_not_sample_terrain(self):
        def unexpected(x,z):self.fail('sampled distant ground')
        self.assertEqual(list(neighborhood_visits.actors(0,0,0,3,unexpected)),[])
        x,z=market_visit.site('uw')
        nearby=list(neighborhood_visits.actors(x,z,42,3,lambda x,z:0))
        self.assertEqual(sum(p[0]==45 for p in nearby),28)
        self.assertTrue(all(p[5]==3 for p in nearby if p[0]==45))

    def test_kayak_launch_on_water(self):
        self.assertTrue(wet(*location('sound',47.651298,-122.314344)))

    def test_glacier_interiors_are_dry_ground(self):
        for lat,lon in [(46.8257685,-121.7633624),(46.8229225,-121.7672696)]:
            with self.subTest(lat=lat,lon=lon):
                self.assertFalse(wet(*location('sound',lat,lon)))

    def test_three_scored_holes(self):
        game=Round((0,0))
        for hole in range(3):
            dx,dz=(a-b for a,b in zip(game.flag,game.ball))
            t=hole*6
            game.swing(t,0.)
            game.swing(t+(math.hypot(dx,dz)-3)/42,math.atan2(dx,dz))
            self.assertGreater(game.position(t+1)[2],0)
            game.position(t+3)
            self.assertEqual(game.hole,hole+1)
        self.assertTrue(game.finished)
        self.assertEqual(game.total,3)

    def test_station_boarding_tracks_the_same_train(self):
        points,_,stations,_=rail.routes()['cascades']
        x,z=points[stations[0][-1]]
        departure,key,index,stops=timetables.next_train(x,z,datetime(2026,12,1,5))
        self.assertEqual((key,index),('cascades',0))
        self.assertGreater(departure,5*3600)
        for station,elapsed in zip(stations,stops):
            self.assertEqual(timetables.scheduled_ride_time(stations,stops,elapsed),station[0])
        self.assertIsNone(timetables.next_train(0,0,datetime(2026,12,1,5)))
