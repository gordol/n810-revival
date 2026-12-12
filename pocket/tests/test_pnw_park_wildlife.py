"""Regional wildlife encounters while arriving, lingering and returning."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.park_wildlife import Encounters, habitat_sites


class ParkWildlifeTests(unittest.TestCase):
    site=[(True,10.,10.,123)]

    def test_empty_and_occupied_visits_persist_until_departure(self):
        rng=Mock()
        rng.random.side_effect=[.99,.01]
        encounters=Encounters(rng)
        for light in (1.,.43,.04):
            self.assertEqual(encounters.approach(self.site,0,0,light),[])
        encounters.approach([],300,10,1.)
        self.assertEqual(encounters.approach(self.site,0,0,.43),[])
        encounters.approach([],400,10,1.)
        for light in (.43,1.):
            self.assertEqual(encounters.approach(self.site,0,0,light),[(0,10.,10.,123)])
        self.assertEqual(rng.random.call_count,2)

    def test_twilight_favors_deer_in_cover(self):
        for cover,light,expect_deer in ((True,1.,False),(True,.04,False),(True,.43,True),(False,.43,False)):
            with self.subTest(cover=cover,light=light):
                rng=Mock()
                rng.random.return_value=.2
                sightings=Encounters(rng).approach([(cover,0,0,123)],0,0,light)
                self.assertEqual(any(kind==0 for kind,*_ in sightings),expect_deer)

    def test_small_mammals_retreat_on_their_own_level(self):
        from pnw.park_wildlife import animals
        for kind in (1,2):
            alerts={}
            ground=Mock(return_value=0.)
            def draw(y):
                animals([(kind,0,0,1)],[(0,1,2,0,1)]*4,0.,0,0,ground,alerts,[(1,y,0)]*40)
            draw(7.)
            self.assertFalse(alerts)
            self.assertEqual(ground.call_count,2)
            draw(0.)
            self.assertIn((0,0),alerts)


    def test_sparse_and_obstructed_canopy_is_excluded(self):
        points=[(i,20) for i in range(20)]
        clear=lambda *_:False
        self.assertEqual(habitat_sites([],points[:3],clear),[])
        self.assertFalse(habitat_sites([],points[:12],clear)[0][0])
        self.assertTrue(habitat_sites([],points,clear)[0][0])
        self.assertTrue(habitat_sites(points[:3],[],clear)[0][0])
        self.assertEqual(habitat_sites(points,[],lambda *_:True),[])
