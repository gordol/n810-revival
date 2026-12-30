"""Playable field trips share the career, home pantry and construction stock."""
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from geometry import HeightField,Vec
from pnw import fieldcraft as fc,field_shelter,world_edits
from pnw.pack_outing import TrailField
from pnw.scene import RainierView


class FieldTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.v=v=RainierView(SimpleNamespace())
        v.career.load(v,Path(tmp.name)/'career.json')
        v.camera=(0.,0.,0.,.16)
        v.regional=True
        v.outing='hoh'
        v.world=(HeightField(3,3,Vec(-128,0,-128),128.,128.,(180.,)*9),Vec(0,0,0))

    def play(self,line):
        v=self.v
        b=v.career.fieldbook
        for action in line.split():
            self.assertIn(action,dict((a,label) for label,a in b.rows(v)))
            self.assertFalse(b.select(v,action).startswith(('Face clear','Check your','Bring ')),action)
        return b

    def test_camp_and_friend_survive_reload_then_feed_household(self):
        v=self.v
        b=self.play('mark rowan gather axe dig shelter bed plant rack stack begin tend cook sleep')
        self.assertEqual((b.nights,b.day,b.wood),(1,2,0))
        v.career.circle.invite(None)
        v.career.load(v,v.career.path)
        self.assertEqual(v.career.circle.guest,0)
        self.assertEqual(v.career.fieldbook.record(),b.record())
        b=self.play('gather bundle saw tend sow cook sleep tend cook sleep cut bench harvest')
        self.assertIsNone(b.camp)
        self.assertEqual(b.awards,2)
        self.assertTrue(b.sites[0].flags&fc.STUMP)
        h=v.career.household
        self.assertEqual([h.count(k) for k in ('Dry firewood','Tomato','Bench')],[3,3,1])
        v.career.edits=[world_edits.Edit('lot',0,0,0,6,world_edits.FARM|(1<<8))]
        self.assertIn('4 tomatoes',world_edits.build(v,'garden'))
        self.assertEqual(h.count('Tomato'),7)
        self.play('plant remove')
        self.assertFalse(b.sites)

    def test_focus_and_stillness_required_each_day(self):
        v=self.v
        b=self.play('mark gather axe shelter begin')
        for day in range(3):
            for _ in range(2):
                v.camera=(*b.target(),b.bearing,.16)
                self.play('inspect')
            x,z=b.target()
            v.camera=(x,z,b.bearing,.1)
            u,w=b.point(40)
            b.subject=('deer',u,180.6,w,1.48)
            v.frame_camera=((x,181.25,z,b.bearing+math.pi,.1),1.8)
            for _ in range(25):b.tick(v,0,.1)
            self.assertEqual(b.still,0)
            v.frame_camera=((x,181.25,z,b.bearing,.1),1.8)
            for _ in range(10):b.tick(v,0,.1)
            b.tick(v,.3,.1)
            self.assertEqual(b.still,0)
            for _ in range(25):b.tick(v,0,.1)
            self.assertEqual(b.tracking,day+1)
            v.camera=(*b.point(0),0,.16)
            self.play('cook sleep')
        self.assertEqual(b.awards,1)

    def test_blocked_trail_requires_work_no_free_bed(self):
        with patch.object(fc.Fieldbook,'find_trail',return_value=False):
            b=self.play('mark gather axe shelter begin')
            self.assertEqual(b.camp.flags,fc.SHELTER)
            self.assertNotIn('cook',[a for _,a in b.rows(self.v)])
            self.play('tend cook sleep')
            self.assertEqual(b.growing,0)
        self.play('stop remove')

    def test_return_after_relaunch_checks_short_legs_without_warping(self):
        v=self.v
        self.play('mark gather axe shelter')
        v.career.load(v,v.career.path)
        v.camera=(0.,-120.,0.,.16)
        self.play('nearest')
        self.assertEqual(v.camera[:2],(0.,-120.))
        self.assertEqual(v.destination,(0.,-30.))
        self.assertEqual(v.path_steps,[v.destination])

    def test_map_identity_water_and_mesh_reuse(self):
        v=self.v
        b=self.play('mark gather axe shelter')
        tile=field_shelter.tile(v,0,0,v.world[1])
        self.assertIsNotNone(tile)
        self.assertIs(tile,field_shelter.tile(v,1,1,v.world[1]))
        v.outing='terrain-pack'
        def pack(west,y):
            return TrailField(3,3,Vec(-128,0,-128),128.,128.,(y,)*9,map_key=f'pack:{west},39,{west+1},40'),Vec(0,0,0)
        v.world=pack(-106,0.)
        self.assertFalse(fc.dry(v,0,0))
        v.world=pack(-106,3400.)
        with patch('pnw.worldcover.cover_and_bank',return_value=(80,False)):
            self.assertFalse(fc.dry(v,0,0))
        with patch('pnw.worldcover.cover_and_bank',return_value=(10,False)):
            self.play('mark')
        self.assertEqual(len(b.sites),2)
        v.world=pack(-105,3400.)
        self.assertIsNone(b.nearby(v))
        self.assertIsNone(field_shelter.tile(v,0,0,v.world[1]))
        b.sites[0].yaw=float('nan')
        with self.assertRaises(ValueError):fc.Fieldbook(b.record())
