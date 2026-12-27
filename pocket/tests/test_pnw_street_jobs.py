"""Session economy, service, pursuit and covered roads."""
from collections import deque
from itertools import product
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw import fuel,street_jobs as jobs
from pnw.outings import StreetRide
from pnw.shop_counter import CounterMenu
from pnw.shop_rooms import Room


class Contracts(unittest.TestCase):
    def setUp(self):
        self.room=Room('Test bank','bank',400,0,1,0,2,((400,-2),(400,2)),2)
        self.car=StreetRide('car')
        self.car.x,self.car.z=0.,0.
        self.car.actor_kind=10
        self.car.taken_paint=self.car.paint
        self.view=NS(road=self.car,camera=(0,0,0,0),wallet=20,sale=None,food_order=None,work_order=None,
                     completed_work=set(),parked_cars=[],navigation_car=None,patrol_owner=None,age=0.,
                     neighborhood=NS(doors=[self.room],parking={1:(220,0,1)}))
        mode=patch.dict('os.environ',POCKET_MAYHEM_MODE='1',POCKET_KID_MODE='0')
        mode.start()
        self.addCleanup(mode.stop)

    def use_profile(self):
        from pnw.career import Career
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.view.career=Career()
        self.view.career.path=Path(folder.name)/'profile.json'

    def check_saved(self):
        from pnw.career import Career
        loaded=NS()
        Career().load(loaded,self.view.career.path)
        self.assertEqual(loaded.wallet,self.view.wallet)
        self.assertEqual(loaded.completed_work,self.view.completed_work)

    def choose(self,prefix):
        offers=jobs.offers(self.view)
        return jobs.accept(self.view,next(key for key in offers if key.startswith(prefix)),offers)

    def test_mayhem_opt_in_and_kid_override(self):
        for mayhem,kid in [('0','0'),('1','1')]:
            with patch.dict('os.environ',POCKET_MAYHEM_MODE=mayhem,POCKET_KID_MODE=kid):
                self.assertEqual(list(jobs.offers(self.view)),['Express 400 m   +$3000'])
                self.assertFalse(any('Vault' in r for r in CounterMenu(self.view,self.room).lines(80)))

    def test_driver_controls_and_occupied_cars_default_to_family_play(self):
        from pnw.outings import PauseMenu
        from pnw.scene import RainierView
        from geometry import HeightField,Vec
        view=RainierView(NS())
        view.regional=True
        view.outing='market'
        view.world=(HeightField(2,2,Vec(0,0,0),100,100,(0,)*4,'meters'),None)
        view.neighborhood=NS(parking={},escapes=[],room=None)
        view.camera=(10.,10.,0.,0.)
        menu=PauseMenu(view)
        menu.page='Driving controls'
        with patch.dict('os.environ',POCKET_MAYHEM_MODE='0'),patch.object(view.traffic,'nearest_car') as nearest:
            view.change_car()
            nearest.assert_not_called()
            self.assertIsNone(view.road)
            view.road=self.car
            self.assertFalse(any('Driving style' in r for r in menu.rows()))
        self.assertTrue(any('Driving style' in r for r in menu.rows()))

    def test_express_requires_correct_branch(self):
        self.use_profile()
        self.choose('Express')
        v=self.view
        v.road=None
        other=Room(self.room.name,'bank',500,0,1,0,2,(),2)
        self.assertNotIn('Hand over order',CounterMenu(v,other).lines(80))
        menu=CounterMenu(v,self.room)
        menu.activate_row(menu.lines(80).index('Hand over order'))
        self.assertEqual(v.wallet,3020)
        self.check_saved()
        self.assertIsNone(v.food_order)

    def test_sale_needs_car_exit_clearance_and_pays_once(self):
        self.use_profile()
        v=self.view
        self.choose('Chop shop')
        sale=v.sale
        car=self.car
        car.x=220.
        self.assertIn('exit',sale.handover(v))
        v.camera=(220.,0,0,0)
        v.road=None
        v.parked_cars.append(car)
        car.patrol=(0.,5.)
        car.pursuit='following'
        self.assertIn('police',sale.handover(v))
        car.pursuit='Clear'
        car.paint+=1
        self.assertIn('10250',sale.handover(v))
        self.check_saved()
        sale.handover(v)
        self.assertEqual(v.wallet,10270)
        self.assertEqual(v.parked_cars,[])

    def test_hidden_trail_and_repaint(self):
        car=self.car
        car.shop_target=('Shop',(0,0))
        car.pursuit='following'
        car.patrol=(0,30)
        car.tracks=deque()
        car.shop_action('paint')
        self.assertEqual(car.pursuit,'following')
        car.can_see_driver=False
        car.advance_patrol(2.)
        self.assertFalse(car.tracks)
        car.seen_at_shop=True
        car.shop_action('paint')
        self.assertEqual(car.pursuit,'following')
        car.seen_at_shop=False
        car.shop_action('paint')
        self.assertEqual(car.pursuit,'Clear')
        car.pursuit='following'
        car.advance_patrol(12.)
        self.assertEqual(car.pursuit,'Clear')

    def test_local_outage_expires_and_only_unlocks_nearby_job(self):
        from pnw import block_power
        v=self.view
        job=jobs.callout(Room('Town bank','bank',402,0,1,0,2,(),2))
        block_power.trip(v,0.,0.)
        self.assertIn('blackout',job.finish(v))
        block_power.trip(v,402.,0.)
        self.assertTrue(block_power.dark(v,402.,0.))
        job.finish(v)
        self.assertIn(job,v.completed_work)
        v.age=120.
        self.assertFalse(block_power.dark(v,402.,0.))

    def test_counter_challenge(self):
        self.use_profile()
        v=self.view
        v.road=None
        for room in (self.room,Room('Shop','retail',0,200,0,1,2,((0,0),(1,0)),1)):
            job=jobs.callout(room)
            v.work_order=job
            menu=CounterMenu(v,room)
            menu.activate_row(next(i for i,k in enumerate(menu.lines(80)) if k.startswith(job.title)))
            initial=menu.board.lights
            turns=next(n for n in product(range(3),repeat=3)
                       if all((initial[i]+n[i]+n[i-1])%3==0 for i in range(3)))
            for i,n in enumerate(turns):
                for _ in range(n):menu.activate_row(i+1)
            self.assertIsNone(v.work_order)
            self.assertIn(job,v.completed_work)
            self.assertEqual(job.finish(v),'Job closed')
        self.assertEqual(v.wallet,14020)
        self.check_saved()
        self.assertEqual(v.patrol_owner.pursuit,'reported')

    def test_fill_only_when_stopped_with_wallet_and_tank_limits(self):
        car=self.car
        v=self.view
        car.fuel_use=True
        car.fuel=1.
        fuel.consume(car,16*22*1609.344)
        self.assertAlmostEqual(car.fuel,0)
        v.neighborhood.counters=[NS(kind='fuel',x=2.,z=1.)]
        car.speed=-2.
        self.assertFalse(fuel.at_pump(v))
        car.speed=0.
        from pnw.scene import RainierView
        v.on_city_foot=lambda:False
        v.dock_services=lambda:()
        v.vehicle_slip=None
        self.assertIn('refuel',[row[0] for row in RainierView.walk_tools(v,100,30)])
        fuel.refuel(v)
        self.assertAlmostEqual(car.fuel,20/64)
        self.assertEqual(v.wallet,0)
        v.wallet=200
        fuel.refuel(v)
        self.assertEqual((car.fuel,v.wallet),(1.,156))
