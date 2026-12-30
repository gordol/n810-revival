"""Walk the valley routes and exercise the field radio, journal and wildlife."""
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import expeditions,night_watch as night
from pnw.domestic import INDEX
from pnw.field_trips import guide_step,ROWAN,SUPPER,HIKE
from pnw.river_camp import CAMP,RING
from pnw.river_explore import walk_to
from pnw.river_walk import channel
from pnw.scene import RainierView
from pnw.trail_animals import Reactions


class NightWatchTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.v=v=RainierView(SimpleNamespace())
        v.career.load(v,Path(tmp.name)/'career.json')
        v.camera=0.,0.,0.,0.
        v.career.journal.select(v,'start',expeditions.WATCH)
        self.distance=0.

    def choose(self,name):
        v=self.v
        j=v.career.journal
        rows=list(j.rows(v))
        for label,action,value in rows:
            if label.startswith(name):
                j.select(v,action,value)
                break
        else:self.fail((name,rows))
        owner=SimpleNamespace(x=v.camera[0],z=v.camera[1],yaw=0.,pitch=0.)
        for _ in range(3000):
            guide_step(v,owner.x,owner.z,owner)
            if v.destination:v.destination=walk_to(owner,v.destination,.1,speed=3.2*v.pace)
            point=owner.x,owner.z
            self.assertIsNone(channel().water_height(*point))
            if v.camp_built:
                self.assertGreater(math.dist(point,CAMP),1.72)
                self.assertGreater(math.dist(point,RING),.87)
            step=math.dist(v.camera[:2],point)
            self.distance+=step
            self.assertLess(step,.33)
            v.camera=(*point,owner.yaw,owner.pitch)
            v.age+=.1
            j.tick(v,step,.1)
            if not (v.path_steps or v.path_search or v.destination):return
        self.fail('Guide stalled')

    def prepare(self):
        if not self.v.camp_built:self.build()
        self.choose('Walk to trout')
        self.choose('Filter')
        self.choose('Walk to berries')
        self.choose('Gather berries')
        self.choose('Walk to camp')

    def build(self):
        for name in ('stones','sticks','log'):
            self.choose('Walk to '+name)
            self.choose('Gather '+name)
        self.choose('Walk to camp')
        self.choose('Build camp')

    def test_both_routes_and_individual_endings(self):
        v=self.v
        for sites in (('fox',),(night.OTTER,),('fox',night.OTTER),(night.OTTER,'fox')):
            if not v.career.journal.trip:v.career.journal.select(v,'start',expeditions.WATCH)
            before=v.wallet
            self.prepare()
            self.choose('Cook berry')
            j=v.career.journal
            for _ in range(60):j.tick(v,0,.1)
            for key in sites:
                label=night.HIDES[key][0]
                self.choose('Watch · '+label)
                self.choose('Walk to '+label)
                j.watch.photo(v,j,key)
                self.assertNotEqual(j.stage,4)
                for _ in range(21):j.tick(v,0,.1)
                j.watch.photo(v,j,'squirrel')
                self.assertNotEqual(j.stage,4)
                j.watch.photo(v,j,key)
                self.assertEqual(j.stage,4)
                v.career.load(v,v.career.path)
                j=v.career.journal
                self.assertTrue(j.watch.photos&night.BITS[key])
                self.choose('Walk to camp')
            self.choose('Sleep until')
            self.assertFalse(j.trip)
            if sites==(night.OTTER,'fox'):self.assertEqual(v.wallet,before)
            else:self.assertGreater(v.wallet,before)
        self.assertGreater(self.distance,1000)
        self.assertEqual(j.ends,7<<9)
        self.assertTrue(v.career.circle.memories[ROWAN]&HIKE)
        self.assertIsNotNone(v.career.circle.offer)

    def test_weather_fuel_and_bought_goods(self):
        self.prepare()
        v=self.v
        j=v.career.journal
        w=j.watch
        v.weather=5
        self.choose('Drink')
        self.choose('Walk to trout')
        for _ in range(600):j.tick(v,0,.5)
        self.assertLess(w.pace,1.)
        self.assertGreater(w.wet,95.)
        w.select(v,j,'fire',None)
        self.assertEqual(w.fuel,0)
        self.choose('Walk to camp')
        self.choose('Light campfire')
        before=w.warmth
        for _ in range(40):j.tick(v,0,.5)
        self.assertGreater(w.warmth,before)
        self.assertLess(w.wet,50)
        self.assertLess(w.fuel,50)
        self.choose('Douse')
        self.assertEqual(w.fuel,0)
        for action,item in (('Unpack','Dry firewood'),('Eat trail mix','Trail mix')):
            v.career.household.stock[INDEX[item]]=1
            self.choose(action)
            self.assertFalse(v.career.household.count(item))
        self.assertEqual(w.wood,2)

    def test_supper_uses_catch_or_berries_and_can_be_interrupted(self):
        self.prepare()
        v=self.v
        j=v.career.journal
        self.choose('Cook berry')
        v.camera=(0.,0.,0.,0.)
        j.tick(v,1,.1)
        self.assertEqual(j.watch.water,3)
        self.assertFalse(j.watch.cooking)
        self.choose('Walk to camp')
        v.fishing.state='landed'
        v.fishing.target='brook_trout#1'
        v.fishing.keep()
        v.career.circle.invite(ROWAN)
        self.choose('Cook brook trout')
        for _ in range(16):j.tick(v,0,.5)
        self.assertTrue(j.watch.supper and j.watch.trout)
        self.assertTrue(v.career.circle.memories[ROWAN]&SUPPER)
        self.assertEqual(j.watch.water,2)
        self.assertTrue(v.fishing.kept_brook)
        self.assertFalse(v.fishing.brook_available)
        j.select(v,'start',expeditions.WATCH)
        j.watch.water=1
        self.assertFalse(any(label.startswith('Cook brook') for label,_,_ in j.rows(v)))

    def test_legacy_and_invalid_records(self):
        self.assertEqual(expeditions.Journal([0,0,256,100,0]).record(),[0,0,256,100,0])
        for bad in ([],{'fuel':float('nan')},{'water':-1},{'photos':4},{'unknown':1}):
            with self.assertRaises(ValueError):expeditions.Journal([6,1,0,100,0,bad])

    def test_approach_noise_and_recovery(self):
        r=Reactions()
        animals=[('fox',8,0,0,1),(night.OTTER,7,0,0,1)]
        r.update((0,0),0,.1,animals)
        self.assertFalse(r.dive)
        for _ in range(10):r.update((0,0),.4,.1,animals)
        self.assertGreater(r.dive,.5)
        self.assertGreater(r.responses['fox'].dx,0)
        for _ in range(100):r.update((-40,-30),0,.2,animals)
        self.assertEqual((r.dive,r.responses),(0.,{}))
