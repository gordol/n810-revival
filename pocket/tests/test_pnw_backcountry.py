"""Source-only checks for backcountry trips and rainforest discoveries."""
from array import array
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/d) for d in ('graphics','shell','tools')]
import elevation_pipeline
from geometry import Vec
from pnw import backcountry,river_camp,river_notebook,terrain
from pnw.hiking import SummitClimb,TrailBike
from pnw.pack_outing import add_canopy,TrailField
from pnw.scene import RainierView


class FieldTests(unittest.TestCase):
    def test_sightings_unlock_second_clue_and_shared_ending(self):
        with TemporaryDirectory() as tmp,patch('data_paths.rainier_cache',return_value=Path(tmp)), \
                patch('pnw.river_explore.photo_paths',return_value=[]):
            def entry():
                return dict((key,info) for _,key,info in river_notebook.DiscoveryBook(None).entries)
            self.assertNotIn('octopus',entry())
            river_notebook.record_legend('hoh')
            self.assertIn('Ohanapecosh',entry()['octopus'])
            river_notebook.record_legend('valley')
            self.assertIn('Sixteen',entry()['octopus'])

    def test_support_arms_wrap_below_limb_and_animation_is_per_arm(self):
        for side in (-1,1):
            for pair in (0,2):
                path=[river_camp.arm_point(pair,side,n/32) for n in range(33)]
                self.assertGreater(path[0].y,0)
                self.assertLess(path[-1].y,0)
                self.assertTrue(all(.14<math.hypot(p.x,p.y)<.28 for p in path))
                self.assertLess(path[12].x*path[-1].x,0)
        ids=set()
        needles=set()
        def face(a,b,c,color,material=0.,*,across=None):
            if across is not None:
                needles.update(material)
            elif isinstance(material,tuple):
                ids.update(math.floor((m-.102)*1000+.0001) for m in material)
        river_camp.tree_octopus(0,0,0,face)
        self.assertEqual(ids,set(range(8)))
        self.assertEqual(needles,{.113,.1155,.118})

    def test_summit_builder_joins_reversed_ways_but_not_crossings(self):
        from prepare_summit_trail import route
        a,b,c=(0.,0.),(.001,0.),(.001,.001)
        self.assertEqual(route([[a,b],[c,b]],a,c),[a,b,c])
        with self.assertRaisesRegex(ValueError,'disconnected'):
            route([[a,(.002,0.)],[(.001,-.001),c]],a,c)

    def test_incomplete_download_uses_offline_trail(self):
        with TemporaryDirectory() as tmp,patch.object(backcountry,'rainier_cache',return_value=Path(tmp)):
            path=Path(tmp)/'cleaver.tsv'
            path.write_text('46.7901 -121.7373\n46.7902 -121.7373\n')
            trail,peak=backcountry.paradise.__wrapped__()
            self.assertGreater(math.dist(trail[0],peak),5000.)

    def test_global_pack_plan_crosses_equator_without_writing(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            report=elevation_pipeline.skadi((-.1,-.1,.1,.1),root,root,plan_only=True)
            self.assertEqual(report['downloads'],4)
            self.assertFalse(list(root.iterdir()))
            with self.assertRaisesRegex(ValueError,'S01W001'):
                elevation_pipeline.skadi((-.1,-.1,.1,.1),root,root,offline=True)
            with self.assertRaises(ValueError):
                elevation_pipeline.skadi((-30,-10,30,10),root,root,plan_only=True)

    def test_pack_track_follows_pixel_centres_and_rejects_gaps(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'trail.tsv'
            path.write_text('0 0\n0 0\n0.5 0.5\n1 1\n')
            bounds=(0,0,1,1,100,100,10,10)
            points=backcountry.track(path,bounds)
            self.assertEqual(points,((-45,-45),(0,0),(45,45)))
            with self.assertRaises(ValueError):backcountry.track(path,(*bounds[:4],9000,100,10,10))
            bad=Path(tmp)/'bad'
            bad.write_text('0 0\nnan 1\n')
            with self.assertRaises(ValueError):backcountry.track(bad,bounds)
            bike=TrailBike(points)
            for _ in range(1400):bike.advance(.05,lambda x,z:1)
            self.assertEqual(bike.position(bike.angle),points[-1])
            self.assertEqual(bike.speed,0.)

    def test_canopy_uses_cached_tree_class_and_repeats(self):
        field=TrailField(3,3,Vec(-20,0,-20),20,20,(22,)*9,'meters')
        def stand(cover):
            mesh=array('f')
            with patch('pnw.worldcover.directory',return_value=ROOT), \
                    patch('pnw.worldcover.cover_and_bank',return_value=(cover,False)):
                add_canopy(mesh,field,(0,0,.001,.001))
            return mesh
        self.assertFalse(stand(80))
        self.assertTrue(stand(10))
        self.assertEqual(stand(10),stand(10))

    def test_final_pitch_begins_at_last_station(self):
        line,peak=backcountry.paradise()
        climb=SummitClimb.approach(line[-1],peak,lambda x,z:4400)
        self.assertLess(math.dist(line[-1],climb.advance(0,lambda x,z:4400)[:2]),1e-6)
        for _ in range(300):
            climb.reach()
            x,z,*_=climb.advance(.1,lambda x,z:4400)
        self.assertEqual((x,z),peak)
        self.assertTrue(climb.raised)

    def test_drop_requires_low_hover_and_lands_with_momentum(self):
        v=RainierView(SimpleNamespace())
        v.outing='helicopter'
        v.terrain_height=lambda x,z:3000.
        v.glider=SimpleNamespace(clearance=8.,speed=4.,side_speed=0.,heading=0.,x=0.,z=0.,
                                 altitude=3008.,cancel_input=lambda:None)
        self.assertFalse(v.can_drop())
        v.glider.clearance=2.
        v.glider.altitude=3002.
        v.snow_drop('Snowboard')
        self.assertIsNone(v.glider)
        gear=v.winter_gear
        pos=(0.,0.)
        for _ in range(20):pos=gear.advance(pos,(0.,0.),0.,.05,lambda x,z:3000-z*.3,True)
        self.assertEqual(gear.landings,1)
        self.assertGreater(pos[1],3)
        self.assertFalse(gear.lift)
        gear.recovery=0
        gear.hop()
        self.assertGreater(gear.lift,0)
        bearing=gear.bearing
        gear.advance(pos,(0.,0.),math.pi/2,.05,lambda x,z:0.,True)
        self.assertEqual(bearing,gear.bearing)

    def test_horizon_prefetch_only_beyond_base(self):
        field=SimpleNamespace(nx=241,nz=289,dx=500,dz=500)
        self.assertFalse(terrain.flight_backdrop(field,0,0,(54,0),True))
        self.assertTrue(terrain.flight_backdrop(field,59000,0,(54,0),True))
