"""Play through the bundled survey and check optional regional milestones."""
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import expeditions as trips,households,neighbors
from pnw.field_trips import FieldRadio,guide_step
from pnw.hiking import SummitClimb
from pnw.river_explore import walk_to
from pnw.river_walk import channel
from pnw.scene import RainierView


class ExpeditionTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.v=v=RainierView(SimpleNamespace())
        v.career.load(v,Path(tmp.name)/'career.json')
        v.camera=(*trips.CAMP,0.,0.)
        v.tent=v.camp_built=True
        self.j=v.career.journal
        v.weather=0

    def choose(self,prefix):
        v=self.v
        v.notebook=FieldRadio(v)
        for label in ('Expeditions',prefix):
            menu=v.notebook
            for _ in menu.lines(80):
                v.controller_button(12)
                if menu.lines(80)[menu.selected_row].startswith(label):break
            else:self.fail((label,menu.lines(80)))
            v.controller_button(0)

    def hike(self):
        v=self.v
        self.choose('Walk to')
        p=SimpleNamespace(x=v.camera[0],z=v.camera[1],yaw=v.camera[2])
        for _ in range(4000):
            guide_step(v,p.x,p.z)
            if v.destination:v.destination=walk_to(p,v.destination,.1)
            if not (v.path_steps or v.path_search or v.destination):
                self.assertFalse(v.photo_hint.startswith('No dry route'))
                return
            step=math.dist((p.x,p.z),v.camera[:2])
            self.assertLess(step,.33)
            self.assertIsNone(channel().water_height(p.x,p.z))
            v.camera=p.x,p.z,p.yaw,0.
            v.age+=.1
            self.j.tick(v,step,.1)
        self.fail('Trail did not finish')

    def test_valley_recording_needs_alignment_and_an_ending(self):
        v=self.v
        self.choose('Three knocks')
        self.j.tick(v,0,.1)
        self.hike()
        self.hike()
        self.hike()
        self.assertTrue(self.j.sighting)
        for _ in range(20):self.j.tick(v,0,.1)
        v.camera=(*v.camera[:2],math.pi,0.)
        self.j.tick(v,0,.1)
        v.camera=(*v.camera[:2],0.,0.)
        for _ in range(25):self.j.tick(v,0,.1)
        self.assertTrue(self.j.sighting)
        for _ in range(6):self.j.tick(v,0,.1)
        self.hike()
        before=v.wallet
        self.choose('Erase location')
        self.assertIsNotNone(v.career.circle.offer)
        self.assertEqual(v.wallet,before)
        v.career.load(v,v.career.path)
        self.assertEqual(v.career.journal.ends,4)
        self.assertFalse(v.career.journal.trip)

    def test_filing_only_pays_once_and_prior_saves_work(self):
        v=self.v
        for _ in range(2):
            self.j.trip,self.j.stage=trips.KNOCKS,4
            self.choose('Send recording')
            from pnw.field_radio import ASSIGNMENTS
            self.assertEqual(v.wallet,20+ASSIGNMENTS[3][1].quote(v).pay)
        self.assertIn('Verify valley knocks',v.scanner.rows(True,v)[2])
        self.assertTrue(self.j.confirm())
        self.assertFalse(self.j.confirm())
        self.assertIn('Bigfoot knocks',v.scanner.rows(True,v)[2])
        self.assertFalse(trips.Journal().trip)
        with self.assertRaises(ValueError):trips.Journal([1,-1,0,0,0])

    def test_forest_survey_needs_uninterrupted_focus_in_both_forests(self):
        from pnw.river_camp import TREE_OCTOPUS,HOH_PERCH,perch_subject
        from pnw.river_explore import sighting
        v=self.v
        v.terrain_height=lambda x,z:0.
        before=v.wallet
        for sites in ((1,2),(2,1)):
            self.choose('Forest field notes')
            for site in sites:
                v.regional=site==2
                v.outing='hoh' if v.regional else None
                v.perch=HOH_PERCH if v.regional else (-10.,12.)
                x,z=v.perch
                v.camera=x+3.8,z,0.,0.
                _,px,py,pz,_=target=perch_subject(v)
                def aim(yaw):
                    pitch=-math.atan2(py-1.25,math.hypot(px-x-3.8,pz-z))
                    return sighting((x+3.8,1.25,z,yaw,pitch),.5,.5,1.5,[target],v.terrain_height,zoom=4.)
                journal=v.career.journal
                v.focus_key=aim(math.atan2(px-x-3.8,pz-z))
                self.assertEqual(v.focus_key,TREE_OCTOPUS)
                v.binoculars=False
                for _ in range(10):journal.tick(v,0,.25)
                self.assertFalse(journal.listen)
                v.binoculars=True
                for _ in range(7):journal.tick(v,0,.25)
                self.assertGreater(journal.listen,1.)
                v.focus_key=aim(0.)
                journal.tick(v,0,.25)
                self.assertFalse(journal.listen)
                v.focus_key=TREE_OCTOPUS
                for _ in range(18):journal.tick(v,0,.25)
                v.career.load(v,v.career.path)
                if site==sites[0]:
                    self.assertEqual(v.career.journal.stage,site)
                    self.assertNotIn('file',[a for _,a,_ in v.career.journal.rows(v)])
            self.assertEqual(v.career.journal.stage,3)
            self.choose('File field notes')
            v.career.load(v,v.career.path)
            self.assertFalse(v.career.journal.trip)
            self.assertEqual(v.career.journal.ends,1<<8)
            if sites[0]==1:
                paid=v.wallet
                self.assertGreater(paid,before)
            else:self.assertEqual(v.wallet,paid)

    def test_walk_out_uses_real_trail_and_finite_rations_in_rain(self):
        v=self.v
        v.weather=2
        self.choose('Walk out')
        self.j.tick(v,0,.1)
        self.hike()
        self.assertEqual(self.j.food,2)
        v.tent=v.camp_built=False
        v.career.load(v,v.career.path)
        self.j=v.career.journal
        self.assertTrue(v.tent and v.camp_built)
        self.assertEqual(self.j.food,2)
        self.hike()
        self.assertEqual(self.j.stage,3)
        self.assertLess(self.j.reserve,25)
        self.choose('Eat berries')
        self.choose('Eat berries')
        self.assertEqual(self.j.food,0)
        self.hike()
        self.assertEqual(self.j.ends,8)

    def test_ridge_pickup_or_running_out_ends_guidance(self):
        from unittest.mock import patch
        v=self.v
        self.j.trip,self.j.stage=trips.OUT,3
        v.camera=(*trips.RIDGE,0.,0.)
        self.j.reserve=.1
        v.path_steps=[trips.CAMP]
        self.j.tick(v,1.,.2)
        self.assertFalse(v.path_steps or self.j.trip or self.j.ends)
        self.j.trip,self.j.stage=trips.OUT,3
        with patch.object(v,'start_outing') as start,patch.object(v,'walk_height',return_value=150):
            self.choose('Call for ridge')
            start.assert_called_once_with('helicopter')
        self.assertEqual(v.radio_ride.spot,trips.RIDGE)
        self.assertEqual(self.j.ends,16)

    def test_crossings_keep_regions_separate(self):
        v=self.v
        self.choose('Sound to desert')
        for i,stop in enumerate(trips.CROSSINGS[trips.DESERT]):
            v.camera=(*trips.waypoint(*stop)[1],0.,0.)
            v.regional=False
            self.j.tick(v,0,.1)
            self.assertEqual(self.j.stage,i)
            v.regional=True
            v.outing='market'
            self.j.tick(v,0,.1)
        self.assertEqual(self.j.ends,64)
        self.choose('Sea to summit')
        v.camera=(*trips.waypoint(*trips.CROSSINGS[trips.SUMMIT][0])[1],0.,0.)
        self.j.tick(v,0,.1)
        v.outing=None
        v.meadow_site=v.camera[:2]
        self.j.tick(v,0,.1)
        self.assertEqual(self.j.stage,2)
        from geometry import HeightField,Vec
        field=HeightField(21,21,Vec(-100,0,-100),10,10,tuple(4000-abs(i-10)-abs(j-10) for j in range(21) for i in range(21)))
        v.climb=SummitClimb(field)
        for _ in range(500):
            v.climb.reach()
            v.climb.advance(.1,field.height)
            self.j.tick(v,0,.1)
            if not self.j.trip:break
        self.assertEqual(self.j.ends,96)


class HouseholdTests(unittest.TestCase):
    def test_housemates_follow_area_cutoffs_and_old_map_fallback(self):
        home=SimpleNamespace(postcode='98122-1234')
        self.assertEqual(households.areas()['98122'][0],526)
        self.assertEqual(households.areas()['98405'][0],340)
        count=0
        for n in range(1000):
            who=f'{n:06x}'+'0'*18
            role=neighbors.relative(who,home)
            count+=role is None
            if 526<=n<743:self.assertEqual(role[0],'Housemate')
        self.assertEqual(count,526)
        self.assertEqual(neighbors.relative(who,SimpleNamespace(postcode='')),neighbors.relative(who))
        self.assertIsNone(households.background(who,'00000'))

    def test_manufactured_house_keeps_one_floor_and_mapped_roof(self):
        from pnw import building_profile,building_styles,homes
        ring=[(0,0),(160,0),(160,85),(0,85)]
        pts=[(x/10,z/10) for x,z in ring]
        tags={'use':'mobile_home'}
        height,_=building_profile.dimensions({},ring,tags,tags['use'])
        self.assertTrue(building_styles.cottage('building',tags,pts,height))
        self.assertEqual(tags['roof'],'flat')
        entries=[]
        homes.house(pts,[pts[:3],[pts[2],pts[3],pts[0]]],lambda *_:0,lambda *_:None,height,1,tags,True,entries)
        self.assertEqual(entries[0].floors,1)
        self.assertFalse(entries[0].basement)
        tags={'roof':'gabled'}
        self.assertEqual(building_profile.dimensions({'height':'4.2'},ring,tags,'static_caravan'),(4.2,True))
        self.assertEqual(tags['roof'],'gabled')
