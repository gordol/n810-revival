"""Career transactions and field objectives on synthetic streets."""
from pathlib import Path
import json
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
        locations=[('dmv','Title desk',0.,0.),('driver','Drivers only',200.,0.),
                   ('garage','Bays',100.,0.),('dealer','Auto row',300.,0.),('dealer','Annex',500.,0.)]
        for fixture in (patch('pnw.town.catalog',return_value=(locations,{})),
                        patch('pnw.seattle_places.service_frontage',side_effect=lambda point:(point,(1.,0.)))):
            fixture.start()
            self.addCleanup(fixture.stop)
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

    def test_local_rates_and_saved_job_settings(self):
        from pnw.professions import Labor
        from pnw.terrain import location
        v=self.v
        seattle=location('sound',47.606,-122.333)
        v.camera=(*seattle,0.,0.)
        cashier=Labor('41-2011.00',60,0)
        self.assertEqual(cashier.quote(v).hourly,2130)
        self.assertEqual(cashier.quote(v,location('sound',47.25,-122.44)).hourly,1713)
        self.assertEqual(cashier.quote(v,location('sound',33.51,-86.80)).hourly,1381)
        self.choose('Career')
        self.choose('Job earnings')
        self.assertEqual(cashier.quote(v).pay,32)
        self.choose('Wage floor')
        self.assertEqual(cashier.quote(v).hourly,1381)
        v.food_order=('Test',0,0)
        self.choose('Job earnings')
        self.assertEqual(self.c.earnings,1.5)
        with tempfile.TemporaryDirectory() as tmp:
            self.c.path=Path(tmp)/'career.json'
            self.c.save(v)
            copy=RainierView(NS())
            copy.career.load(copy,self.c.path)
            self.assertEqual(copy.career.earnings,1.5)
            self.assertEqual(copy.career.wage_region,'National')

    def test_trade_parts_run(self):
        v=self.v
        v.neighborhood.doors.extend(Room(kind,kind,60.,z,1.,0.,2.,(),2) for kind,z in
                                    (('garage',0.),('dealer',80.),('hardware',160.),('garden',240.)))
        self.choose('Career')
        self.choose('Construction')
        self.choose('Motor Works')
        job=self.c.project
        self.assertEqual(job.trade,'garage')
        self.assertEqual(job.depot[0],'dealer')
        v.camera=(*job.client[1:],0.,0.)
        self.choose('Inspect')
        v.camera=(*job.depot[1:],0.,0.)
        self.choose('Pick up Wheel')
        self.assertEqual(job.stage,1)
        self.choose('Pick up Battery')
        self.assertEqual(job.stage,2)
        v.camera=(*job.client[1:],0.,0.)
        self.choose('Replace battery')
        cash=v.wallet
        self.c.tick(10)
        self.choose('Check work')
        self.assertEqual(v.wallet,cash+job.pay)
        bids=self.c.bids(v)
        self.assertFalse(any(p.client==job.client for p in bids))
        self.assertTrue(any(p.trade=='hardware' for p in bids))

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
            self.assertEqual(v.wallet,136)
            self.assertFalse(self.c.project)
            v.wallet+=4500  # Registration capital
            self.choose('Register')
            self.choose('Your firm')
            v.camera=(0,80,0,0)
            self.choose('Send crew')
            self.c.tick(20.)
            self.choose('Sign')
            self.assertEqual(v.wallet,219)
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
        self.assertEqual(v.wallet,75)

    def test_defense_and_lost_operator(self):
        v=self.v
        self.assertFalse(missions.start(v,'Hold the line'))
        v.camera=(0,30,0,0)
        self.c.mission.update(v,.5)
        v.camera=(0,43,0,0)
        for _ in range(80):
            if self.c.mission:self.c.mission.update(v,.5)
        self.assertEqual(v.wallet,38)
        self.assertFalse(missions.start(v,'Lost operator'))
        for _ in range(80):
            if not self.c.mission:break
            v.camera=(*self.c.target[1:],0,0)
            self.c.mission.update(v,.5)
        self.assertEqual(v.wallet,95)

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
        self.assertEqual(v.wallet,66)
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1'):
            v.time_mode=2
            self.assertFalse(missions.start(v,'Blackout'))
            for _ in range(3):
                v.camera=(0,self.c.target[2]-4,0,0)
                for _ in range(4):self.c.mission.update(v,.5)
            self.assertEqual(v.wallet,6866)

    def test_mission_list_touch_and_dpad_on_small_display(self):
        labels=[]
        ink=NS(fill=lambda *args:None,label=lambda x,y,text,color:labels.append((x,y,text)))
        m=self.menu
        self.v.notebook=m
        self.choose('Missions')
        m.office.missions={'Job '+str(i):'Relay recovery' for i in range(38)}
        m.draw(ink,80,24)
        self.assertIn('Next',labels[1][2])
        self.assertEqual([t for x,y,t in labels if t.startswith('Job ')],['Job '+str(i) for i in range(8)])
        m.office.missions['Job 1']=NS(occupation='43-5111.00',employer=NS(name='Lakewood'),name='Checker',pay=79)
        m.office.missions['Job 2']=NS(occupation='43-6011.00',employer=NS(name='A'*50),name='Assistant',pay=123)
        labels.clear()
        m.draw(ink,80,24)
        self.assertIn('Checker · Lakewood   +$79',[t for x,y,t in labels])
        self.assertTrue(any(t.startswith('Assistant') and t.endswith('+$123') for x,y,t in labels))
        m.tap_xy(48,1)
        self.assertEqual(m.selected,8)
        m.button(11)
        self.assertEqual(m.selected,7)
        m.button(12)
        m.draw(ink,80,24)
        m.tap_xy(40,21)
        self.assertIsNone(self.c.mission)
        m.office.missions['Job 9']='Lost operator'
        m.tap_xy(3,5)
        self.assertEqual(self.c.mission.name,'Lost operator')

    def test_blackout_counts_rotated_lamp_once_and_requires_new_fault(self):
        from pnw import block_power
        v=self.v
        h=v.neighborhood
        h.utility_sites=[(0.,10.)]
        h.lamps=[(0.,0.,8.85,7.),(0.,0.,20.,7.),(0.,0.,30.,7.)]
        v.time_mode=2
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='1'):
            self.assertFalse(missions.start(v,'Blackout'))
            m=self.c.mission
            self.assertEqual(m.lamps,[(0.,10.),(0.,20.),(0.,30.)])
            v.camera=(0.,10.,0.,0.)
            m.update(v,2.)
            self.assertEqual(m.down,{(0.,8.85)})
            for i in range(block_power.MAX_CALLS):block_power.trip(v,500+i*25.,0.)
            for z in (20.,30.):
                v.camera=(0.,z,0.,0.)
                m.update(v,2.)
            self.assertIsNone(self.c.mission)
            self.assertEqual(v.wallet,20)
            self.assertIn('Dispatch full',missions.start(v,'Blackout'))
            v.faults=()
            v.camera=(0.,0.,0.,0.)
            block_power.trip(v,0.,30.)
            self.assertIn('already out',missions.start(v,'Blackout'))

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

    def test_individual_bays_roundtrip_and_swap(self):
        v=self.v
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'garage.json'
            self.c.load(v,path)
            first=self.car()
            first.paint,first.fuel_use,first.fuel=4,True,.7
            self.choose('Career')
            self.choose('Garage')
            self.choose('Bay 1')
            self.choose('Register car')
            first.damage,first.fuel=.37,.44
            self.choose('Bay 2')
            self.assertEqual(self.menu.page,'Garage')
            second=self.car()
            second.paint,second.tuned=8,True
            self.choose('Bay 2')
            self.choose('Register')
            second.x=100.
            self.choose('Bay 1')
            self.choose('Drive')
            self.assertEqual((second.paint,second.fuel,second.damage,second.tuned),(4,.44,.37,False))
            self.assertTrue(second.fuel_use)
            self.assertEqual(second.x,100.)
            self.assertEqual(v.wallet,20)
            fresh=RainierView(NS())
            fresh.career.load(fresh,path)
            bays=fresh.career.bays
            self.assertFalse(bays.out)
            self.assertEqual(bays.cars[0].damage,.37)
            self.assertEqual((bays.cars[1].paint,bays.cars[1].tuned),(8,True))
            self.assertIsNone(bays.cars[2])
            self.choose('Bay 1')
            self.choose('Store and exit')
            self.assertIsNone(v.road)
            self.assertNotIn(second,v.parked_cars)
            self.assertIsNotNone(self.c.bays.cars[0])
            v.camera=(100.,0.,0.,0.)
            self.choose('Bay 1')
            self.choose('Drive')
            self.assertEqual((v.road.paint,v.road.damage),(4,.37))

    def test_bay_checks_location_ownership_and_clearance(self):
        v=self.v
        car=self.car()
        bays=self.c.bays
        car.actor_kind=17
        car.taken_paint=0
        self.assertIsNone(bays.prepare(v,0)[0])
        car.taken_paint=None
        car.speed=3
        self.assertIsNone(bays.prepare(v,0)[0])
        car.speed=0
        bays.confirm(v,0)
        v.parked_cars.append(car)
        other=self.car()
        other.x=100.
        self.assertIsNone(bays.prepare(v,0)[0])
        v.parked_cars.clear()
        v.road=None
        v.camera=(100.,0.,0.,0.)
        v.street_walls=NS(contact=lambda *args:True)
        self.assertIn('blocked',bays.confirm(v,0))
        self.assertEqual(other.actor_kind,10)
        v.street_walls=None
        bays.confirm(v,0)
        self.assertEqual(v.road.actor_kind,17)

    def launch(self):
        v=self.v
        v.terrain_height=v.walk_height
        v.movement_bounds=lambda:(-100,100,-100,100)
        v.pad_sticks=(0.,)*4
        v.wallet=5000
        self.choose('Career')
        self.choose('Equipment')
        self.choose('Scout')
        self.assertEqual(v.wallet,200)
        self.assertIsNotNone(v.scout)
        return v.scout

    def test_scout_keys_sticks_touch_collision_tether_and_recall(self):
        v=self.v
        d=self.launch()
        d.key(v,'w',True)
        v.street_walls=NS(contact=lambda x,z,y,r:z>2,roof_height=lambda *a:float('-inf'))
        for _ in range(8):d.advance(v,.1)
        self.assertTrue(1<=d.z<=2)
        v.street_walls=None
        for _ in range(100):d.advance(v,.1)
        self.assertAlmostEqual(d.z,d.radius)
        d.key(v,'w',False)
        v.pad_sticks=(0.,1.,1.,1.)
        d.advance(v,.1)
        self.assertLess(d.z,d.radius)
        self.assertGreater(d.yaw,0)
        d.touch(v,1,89,5,98,27,0,False)
        self.assertEqual(d.height,16)
        self.assertEqual(v.camera,(0,0,0,0))
        v.controller_button(1)
        self.assertFalse(v.scout)
        self.assertFalse(self.c.active)
        self.choose('Scout')
        self.assertEqual(v.wallet,200)
        self.assertTrue(v.scout)

    def test_scout_relay_requires_aim_and_clear_view(self):
        v=self.v
        d=self.launch()
        self.assertFalse(missions.start(v,'Relay recovery'))
        m=self.c.mission
        d.pitch=0.
        m.update(v,.5)
        self.assertEqual(m.hold,0)
        d.pitch=1.52
        v.street_walls=NS(contact=lambda *a:True)
        m.update(v,.5)
        self.assertEqual(m.hold,0)
        v.street_walls=None
        for z in (0.,30.,60.):
            d.z=z
            for _ in range(4):m.update(v,.5)
        self.assertEqual(v.wallet,246)
        self.assertIsNone(self.c.mission)
        self.assertEqual(v.camera[:2],(0.,0.))

    def test_pre_bay_profile_and_invalid_records(self):
        v=self.v
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'garage.json'
            self.c.load(v,path)
            self.c.garage={'10':[3,True]}
            self.c.save(v)
            profile=json.loads(path.read_text())
            del profile['bays']
            path.write_text(json.dumps(profile))
            fresh=RainierView(NS())
            fresh.career.load(fresh,path)
            self.assertEqual(fresh.career.bays.cars,[None]*3)
            self.assertEqual(fresh.career.garage,self.c.garage)
            self.car()
            self.c.bays.confirm(v,0)
            profile=json.loads(path.read_text())
            profile['bays'][0]['fuel']=1.5
            original=json.dumps(profile)
            path.write_text(original)
            fresh.career.load(fresh,path)
            self.assertTrue(fresh.career.warning)
            fresh.career.save(fresh)
            self.assertEqual(path.read_text(),original)

    def test_scout_two_thumb_controls_and_roof_clearance(self):
        v=self.v
        d=self.launch()
        v.street_walls=NS(contact=lambda *a:False,roof_height=lambda *a:9.)
        for slot,x,y in ((0,10,14),(1,55,14),(0,10,10),(1,63,14)):
            d.touch(v,slot,x,y,98,27,0,False)
        d.advance(v,.1)
        self.assertGreater(d.z,0)
        self.assertGreater(d.yaw,0)
        for slot in (0,1):d.touch(v,slot,-1,-1,98,27,0,True)
        self.assertFalse(d.contacts)
        d.key(v,'q',True)
        for _ in range(20):d.advance(v,.1)
        self.assertEqual(d.y,9.5)
        d.touch(v,0,90,24,98,27,0,False)
        self.assertIsNone(v.scout)

    def test_car_lot_title_office_and_remote_garage(self):
        from pnw.garage import buy
        v=self.v
        car=self.car()
        car.x=200.
        v.wallet=5000
        self.assertIsNone(self.c.bays.prepare(v,0)[0])
        self.assertIn('Visit',buy(v,0))
        car.x=300.
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'saved.json'
            self.c.load(v,path)
            self.choose('Career')
            self.choose('Garage')
            self.choose('Car lot')
            self.choose('Silver Hatchback')
            self.choose('Buy Hatchback')
            self.assertEqual(v.wallet,1800)
            self.assertEqual(self.c.bays.order.actor_kind,22)
            self.assertIn('previous',buy(v,0))
            self.c.load(v,path)
            self.assertEqual(self.c.bays.order.actor_kind,22)
            self.assertIsNone(self.c.bays.prepare(v,0)[0])
            car.x=0.
            self.choose('Bay 1')
            self.choose('Register purchase')
            self.assertFalse(self.c.bays.order)
            self.assertEqual(self.c.bays.homes[0],('Bays',100.,0.))
            self.assertIsNone(self.c.bays.prepare(v,0)[0])
            self.assertEqual(car.actor_kind,10)

    def test_title_run_and_damage_sensitive_transfer(self):
        v=self.v
        car=self.car()
        self.assertFalse(missions.start(v,'Title courier'))
        job=self.c.mission
        for x in (300.,0.,100.):
            self.assertEqual(job.target[1],x)
            car.x=x
            car.speed=6
            job.update(v,3)
            self.assertEqual(job.hold,0)
            car.speed=0
            job.update(v,2)
        self.assertFalse(self.c.mission)
        self.assertEqual(v.wallet,34)
        self.assertFalse(missions.start(v,'Dealer transfer'))
        car.damage=.1
        self.c.mission.update(v,.1)
        self.assertFalse(self.c.mission)
        self.assertEqual(v.wallet,34)
