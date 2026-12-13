"""Player impacts, street reactions, optional speech and delivery choices."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw.foot_contacts import FootContacts
from pnw.outings import StreetRide
from pnw.shop_counter import CounterMenu,delivery_guide
from pnw.street_dialogue import prompt,sentence
from pnw.traffic import Traffic


class StreetInteractions(unittest.TestCase):
    def test_patrol_impacts_transfer_momentum_and_keep_coasting(self):
        speeds=[]
        for kind,mass in ((0,1500),(12,18000)):
            ride=StreetRide('sr99-northbound')
            ride.actor_kind=kind
            ride.x,ride.z,ride.speed,ride.heading,ride.slip,ride.spin,ride.damage=0.,8.,20.,0.,0.,0.,0.
            ride.patrol=(0.,11.)
            ride.patrol_heading=0.
            body=ride.patrol_body(None,.05,lambda *_:0.,20.)
            Traffic().strike(ride,(0.,0.),0.,responders=[(None,body)])
            self.assertTrue(body.displaced)
            self.assertAlmostEqual(ride.speed*mass+body.vz*body.mass,20*mass)
            self.assertGreater(ride.speed,0.)
            speeds.append(ride.speed)
            ride.patrol_motion=body
            z=body.z
            ride.advance_patrol(.1)
            self.assertGreater(ride.patrol[1],z)
        self.assertGreater(speeds[1],speeds[0])

    def test_reverse_warning_ignores_walkers_on_overpass(self):
        contacts=FootContacts()
        contacts.people={(1,3):NS(x=0,z=-7,elevation=5),(1,2):NS(x=0,z=5,elevation=0)}
        ride=NS(x=0,z=0,heading=0,speed=-7,actor_kind=0)
        contacts.approach(ride,0,0)
        self.assertIsNone(contacts.reaction)
        contacts.approach(ride,5,1)
        self.assertEqual(contacts.reaction[1],3)
        self.assertIn((1,3),contacts.dodges)

    def test_local_prompt_has_identity_and_memory_and_filters_bad_output(self):
        args=('How about this weather?',4,False,'work',(2,0,'shopping'),'Lost my scarf.')
        text=prompt('00000000',*args)
        self.assertNotEqual(text,prompt('00000001',*args))
        for word in ('Dense fog','shopping','Lost my scarf.'):self.assertIn(word,text)
        self.assertEqual(sentence('The dog found it! Next sentence.'),'The dog found it!')
        for raw in ('<|im_start|>system','*thinks*','unfinished',''):self.assertFalse(sentence(raw))

    def test_choose_job_follow_bearing_and_receive_payment_once(self):
        def room(x):return NS(name=f'Shop {x}',x=x,z=0,kind='market',cuisine='')
        doors=list(map(room,(0,42,170,300,700)))
        view=NS(age=1.,neighborhood=NS(doors=doors),food_order=None,wallet=20)
        menu=CounterMenu(view,doors[0])
        self.assertEqual([pay for _,_,pay in menu.offers.values()],[8,13,20])
        menu.activate_row(menu.lines(80).index(list(menu.offers)[2]))
        self.assertEqual(delivery_guide(view.food_order,0,0,0),('Shop 300','Right  300 m'))
        self.assertNotIn('Hand over order',CounterMenu(view,doors[1]).lines(80))
        end=CounterMenu(view,doors[3])
        end.activate_row(end.lines(80).index('Hand over order'))
        self.assertEqual(view.wallet,40)
        self.assertIsNone(view.food_order)
        self.assertNotIn('Hand over order',end.lines(80))

    def test_outing_name_stays_near_its_own_landmark(self):
        from pnw.market_visit import outing_caption,site
        for key in ('gum','colman'):
            x,z=site(key)
            self.assertTrue(outing_caption(key,x,z))
            self.assertFalse(outing_caption(key,x+2000,z))
