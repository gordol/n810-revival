"""Career transactions and field objectives on synthetic streets."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw import field_missions as missions,street_jobs
from pnw.outings import PauseMenu,StreetRide
from pnw.scene import RainierView
from pnw.shop_rooms import Room
from pnw.shop_counter import CounterMenu


class CareerTest(unittest.TestCase):
    def setUp(self):
        flags=patch.dict('os.environ',POCKET_OPEN_MODE='0',POCKET_MAYHEM_MODE='0',POCKET_KID_MODE='0')
        flags.start()
        self.addCleanup(flags.stop)
        self.v=v=RainierView(NS())
        v.regional=True
        v.outing='market'
        v.camera=(0.,0.,0.,0.)
        v.walk_height=lambda x,z:0.
        v.resume_game=lambda:None
        v.neighborhood=NS(doors=[Room('Depot','market',0,z,1,0,2,(),2) for z in (0,80,160)],
                          room=None,lamps=[(0,0,z,7) for z in (10,20,30)],
                          foot_routes=[(1,[(0.,0.),(0.,100.)],[0.,100.])])
        self.menu=PauseMenu(v)
        self.c=v.career

    def choose(self,prefix):
        m=self.menu
        m.selected=next(i for i,row in enumerate(m.rows()) if row.startswith(prefix))
        m.button(0)

    def car(self):
        car=self.v.road=StreetRide('sports-car')
        car.x=car.z=car.heading=0.
        car.shop_target=('Shop',(0,0))
        return car

    def test_site_depot_return_crew_and_atomic_reload(self):
        v=self.v
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.json'
            self.c.load(v,path)
            self.choose('Career')
            self.choose('Construction')
            self.choose('Cedar')
            self.assertEqual(street_jobs.offers(v)[0],'Track career job')
            self.choose('Survey')
            self.assertEqual(self.c.target[2],80)
            self.choose('Collect')
            self.assertEqual(self.c.project.stage,1)
            v.camera=(0,80,0,0)
            menu=CounterMenu(v,v.neighborhood.doors[1])
            menu.activate_row(menu.lines(80).index('Collect materials'))
            v.camera=(0,0,0,0)
            self.choose('Begin')
            copy=RainierView(NS())
            copy.career.load(copy,path)
            self.assertEqual(copy.career.project,self.c.project)
            self.c.tick(8.)
            self.choose('Sign')
            self.assertEqual(v.wallet,5020)
            self.assertFalse(self.c.project)
            self.choose('Register')
            self.choose('Your firm')
            v.camera=(0,80,0,0)
            self.choose('Send crew')
            self.c.tick(20.)
            self.choose('Sign')
            self.assertEqual(v.wallet,7320)
            copy.career.load(copy,path)
            self.assertTrue(copy.career.owner)
            self.assertEqual(len(copy.career.built),2)
            self.assertEqual(copy.wallet,v.wallet)

    def test_damage_and_insurance(self):
        self.v.traffic.wrecks[1]=NS(x=8,z=1)
        self.assertEqual(self.c.bids(self.v)[0].company,'Tideworks')
        car=self.car()
        self.v.wallet=700
        self.choose('Career')
        self.choose('Insurance')
        self.choose('Roadside')
        self.choose('File')
        self.assertEqual(self.c.policy,1)
        car.damage=.93
        car.speed=4
        self.choose('File')
        self.assertTrue(car.disabled)
        car.speed=0.
        self.choose('File')
        self.assertEqual((self.v.wallet,car.damage,self.c.policy,self.c.claims),(100,0,0,1))

    def test_paid_services_and_open_mode(self):
        v=self.v
        car=self.car()
        car.damage=.5
        self.c.service(v,'repair')
        self.assertEqual(car.damage,.5)
        v.wallet=5000
        self.c.service(v,'repair')
        self.c.service(v,'paint')
        self.c.service(v,'tune')
        self.assertEqual((v.wallet,car.paint,car.tuned,car.damage),(50,1,True,0))
        fresh=StreetRide('sports-car')
        self.c.restore(fresh)
        self.assertEqual((fresh.paint,fresh.tuned),(1,True))
        with patch.dict('os.environ',POCKET_OPEN_MODE='1'):
            other=RainierView(NS())
            other.road=fresh
            fresh.shop_target='Shop',(fresh.x,fresh.z)
            other.career.service(other,'paint')
            self.assertEqual((fresh.paint,other.wallet),(2,20))
            self.assertEqual(self.c.garage[str(car.actor_kind)][0],1)

    def test_bad_profile_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.json'
            path.write_text('{')
            self.c.load(self.v,path)
            self.c.save(self.v)
            self.assertTrue(self.c.warning)
            self.assertEqual(path.read_text(),'{')

    def test_convoy_needs_moving_traffic_same_level_and_credits_once(self):
        v=self.v
        car=self.car()
        car.speed=20.
        def traffic(z,h):return NS(x=0,z=z,heading=0,vx=0,vz=20,elevation=h)
        v.traffic.bodies={1:traffic(12,0),2:traffic(30,10)}
        self.assertFalse(missions.start(v,'Police convoy'))
        self.assertFalse(v.traffic.formation)
        v.traffic.bodies[2].elevation=0
        self.c.mission.update(v,.5)
        self.assertEqual(v.traffic.formation,[1,2])
        m=self.c.mission
        for i in range(50):
            car.z+=10
            for b in v.traffic.bodies.values():b.z+=10
            m.update(v,.5)
        self.assertIsNone(self.c.mission)
        m.finish(v,True)
        self.assertEqual(v.wallet,6420)

    def test_defense_and_lost_operator(self):
        v=self.v
        self.assertFalse(missions.start(v,'Hold the line'))
        v.camera=(0,30,0,0)
        self.c.mission.update(v,.5)
        v.camera=(0,43,0,0)
        for _ in range(80):
            if self.c.mission:self.c.mission.update(v,.5)
        self.assertEqual(v.wallet,4820)
        self.assertFalse(missions.start(v,'Lost operator'))
        for _ in range(80):
            if not self.c.mission:break
            v.camera=(*self.c.target[1:],0,0)
            self.c.mission.update(v,.5)
        self.assertEqual(v.wallet,10020)

    def test_aim_hold_needs_clear_view_and_mayhem_opt_in(self):
        v=self.v
        self.assertTrue(missions.start(v,'Blackout'))
        self.assertFalse(missions.start(v,'Relay recovery'))
        v.camera=(0,-5,0,0)
        v.street_walls=NS(contact=lambda *a:True)
        for _ in range(5):self.c.mission.update(v,.5)
        self.assertEqual(self.c.mission.hold,0)
        v.street_walls=None
        for z in (-5,25,55):
            v.camera=(0,z,0,0)
            for _ in range(4):self.c.mission.update(v,.5)
        self.assertEqual(v.wallet,4420)
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1'):
            v.time_mode=2
            self.assertFalse(missions.start(v,'Blackout'))
            for _ in range(3):
                v.camera=(0,self.c.target[2]-4,0,0)
                for _ in range(4):self.c.mission.update(v,.5)
            self.assertEqual(v.wallet,11220)

    def test_nested_handset_and_equipment(self):
        self.choose('Pocket')
        m=self.menu
        for _ in range(5):m.button(12)
        m.button(0)
        self.assertEqual(m.phone.depth,1)
        m.button(0)
        self.assertEqual(m.page,'Missions')
        self.assertFalse(any('Blackout' in row for row in m.rows()))
        m.button(1)
        self.v.wallet=3000
        self.choose('Career')
        self.choose('Equipment')
        self.choose('Night')
        self.assertIn('Night vision',self.c.active)
        self.choose('Night')
        self.assertFalse(self.c.active)
        self.assertEqual(self.v.wallet,200)

    def test_no_roadside_work_without_cover_or_on_taken_vehicle(self):
        v=self.v
        car=self.car()
        v.wallet=4000
        car.damage=.8
        self.choose('Career')
        self.choose('Insurance')
        self.choose('Fleet')
        self.assertEqual(self.c.policy,0)
        car.damage=0.
        self.choose('Fleet')
        car.taken_paint=car.paint
        car.damage=1.
        self.choose('File')
        self.assertEqual((self.c.policy,v.wallet,car.damage),(3,3100,1))
        self.c.service(v,'paint')
        self.assertEqual((v.wallet,self.c.garage),(2600,{}))

    def test_crew_convoy_loss_and_stopped_lead(self):
        v=self.v
        car=self.car()
        car.speed=10.
        v.traffic.bodies={i:NS(x=0,z=i*15,heading=0,vx=0,vz=10,elevation=0) for i in (1,2)}
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1'):
            self.assertFalse(missions.start(v,'Crew convoy'))
        m=self.c.mission
        v.traffic.bodies[1].vz=0
        car.z=2
        m.update(v,.2)
        self.assertEqual(m.progress,0.)
        del v.traffic.bodies[1]
        m.update(v,.1)
        self.assertIsNone(self.c.mission)
        self.assertFalse(v.traffic.formation)
        m.finish(v,True)
        self.assertEqual(v.wallet,20)

    def test_unattended_defense_fails_and_duplicate_payout_is_impossible(self):
        v=self.v
        self.assertFalse(missions.start(v,'Hold the line'))
        m=self.c.mission
        v.camera=(0,30,0,0)
        m.update(v,.5)
        v.camera=(0,100,0,0)
        for _ in range(50):
            if self.c.mission:m.update(v,.5)
        self.assertIsNone(self.c.mission)
        self.assertEqual(v.wallet,20)

    def test_shop_and_equipment_persist_after_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.json'
            v=self.v
            self.c.load(v,path)
            self.car()
            v.wallet=9000
            self.choose('Career')
            self.choose('Garage')
            self.choose('Tune')
            self.choose('Paint')
            self.choose('Back')
            self.choose('Equipment')
            self.choose('Scout')
            fresh=RainierView(NS())
            fresh.career.load(fresh,path)
            car=StreetRide('sports-car')
            fresh.career.restore(car)
            self.assertEqual((car.tuned,car.paint,fresh.wallet),(True,1,500))
            self.assertEqual(fresh.career.gear,{'Scout drone'})
            self.assertFalse(fresh.career.active)
