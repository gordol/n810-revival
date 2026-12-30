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
from pnw import fieldcraft as fc,field_shelter,homestead as yard,world_edits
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

    def woodlot(self):
        b=self.play('mark rowan gather axe dig shelter saw')
        legacy=b.record()
        del legacy[6][0][9:]
        self.assertIsNone(fc.Fieldbook(legacy).sites[0].yard)
        self.assertIn('planted',yard.select(self.v,'start'))
        self.play('rest rest rest')
        return b.sites[0]

    def test_excavation_follows_ground_then_cabin_has_door_and_floor(self):
        v=self.v
        p=self.woodlot()
        for cut in (1,2):
            yard.select(v,'dig')
            self.assertAlmostEqual(v.walk_height(0,4),180-.35*cut)
            self.assertEqual(v.walk_height(0,6),180)
            self.assertIsNotNone(field_shelter.tile(v,0,0,v.world[1]))
        yard.select(v,'fill')
        self.assertAlmostEqual(v.walk_height(0,4),179.65)
        p.yard.stage=yard.SHOP
        self.assertAlmostEqual(v.walk_height(0,4),180.23)
        self.assertTrue(yard.blocked(v,1.,2.84))
        self.assertFalse(yard.blocked(v,0,2.84))
        self.assertTrue(yard.blocked(v,1.4,4))

    def test_carry_saved_and_cannot_duplicate_timber(self):
        v=self.v
        p=self.woodlot()
        self.assertNotIn('cut0',dict((a,l) for l,a in yard.rows(v)))
        v.camera=(*p.yard.station(p,'tree0'),0.,0.)
        for act in ('cut0','load0','load0'):yard.select(v,act)
        v.career.load(v,v.career.path)
        y=v.career.fieldbook.sites[0].yard
        self.assertEqual((y.trees[0],y.load),(-1,1))
        v.camera=(0.,0.,0.,0.)
        for act in ('unload','unload','mill','mill'):yard.select(v,act)
        self.assertEqual((y.logs,y.boards,y.load),(0,4,0))
        y.trees[1]=-3
        with self.assertRaises(ValueError):fc.Fieldbook(v.career.fieldbook.record())

    def test_friend_reserves_logs_and_completes_every_stage(self):
        v=self.v
        p=self.woodlot()
        b=v.career.fieldbook
        v.career.circle.last=(1.72,0.)
        yard.select(v,'help')
        seen=set()
        stages=set()
        interrupted=False
        for _ in range(1800):
            if not b.crew:break
            seen.add(b.crew.duty)
            stages.add(p.yard.stage)
            if b.crew.carry>=0 and not interrupted:
                yard.select(v,'cancel')
                self.assertEqual(p.yard.trees[0],-2)
                yard.select(v,'help')
                interrupted=True
            b.crew.step(v,.1)
        self.assertIsNone(b.crew)
        self.assertEqual(stages,set(range(yard.SHOP+1)))
        self.assertTrue(set(range(10,16))<=seen)
        self.assertIn(17,seen)  # Lowering at the sawbuck
        self.assertEqual((p.yard.trees,p.yard.logs,p.yard.boards),([0,0,0],0,0))
        self.assertEqual(fc.Fieldbook(b.record()).record(),b.record())

    def test_garden_needs_water_and_rotates_into_pantry(self):
        v=self.v
        v.weather=0
        b=self.play('mark rowan gather axe dig shelter bed begin tend stop seed1 rest')
        self.assertEqual(b.sites[0].plot.growth,0)
        self.assertNotIn('sow',[a for _,a in b.rows(v)])
        self.play('irrigate')
        v.career.circle.last=(1.72,0.)
        for _ in range(80):
            if b.crew:b.crew.step(v,.1)
        self.assertIsNone(b.crew)
        self.assertEqual(b.sites[0].plot.wet,1)
        v.career.load(v,v.career.path)
        b=self.play('rest')
        self.assertEqual(b.sites[0].plot.growth,1)
        v.weather=2
        self.play('rest pick seed2 rest')
        self.assertEqual(v.career.household.count('Greens'),3)
        v.weather=0
        self.play('water rest water rest')
        self.assertIsNotNone(field_shelter.tile(v,0,0,v.world[1]))
        self.play('pick')
        self.assertEqual(v.career.household.count('Potato'),4)
        self.assertNotIn('pick',[a for _,a in b.rows(v)])
        self.play('sow')
        self.assertNotIn('seed1',[a for _,a in b.rows(v)])
