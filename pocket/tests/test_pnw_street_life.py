"""Offline street simulation, listener and spoken interaction regressions."""
from concurrent.futures import Future
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'tools'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw.foot_traffic import OUTDOOR_WALKER,Visit,actors,commute
from pnw.street_life import StreetLife,spatial,visible,voice_bank
from pnw.shop_rooms import Room
from pnw.scene import RainierView
from pnw.outings import PauseMenu


def flat(x,z):return 0.


class StreetTests(unittest.TestCase):
    person=(0,0.,0.,2.,0.,3.,OUTDOOR_WALKER|7)
    camera=(0.,0.,0.,0.)

    def test_bank_matches_every_topic_and_voice(self):
        from bake_street_voices import STREET,PLAYER
        bank=voice_bank()
        self.assertEqual(set(bank),{voice+'/'+line for voice in ('rms','slt') for line in STREET}
                         |{'awb/'+line for line in PLAYER})
        for clip in bank.values():
            self.assertTrue(0<len(clip)<=66150 and len(clip)%2==0)
            self.assertGreater(len(set(clip)),32)

    def test_commute_stays_on_shared_sidewalk(self):
        line=((0.,0.),(70.,0.))
        stop=(False,20.,15.,4.,'public_transport=platform')
        store=(False,20.,55.,-2.,'shop=bakery')
        link=commute(line,0,[stop,store])
        self.assertEqual(link[0],((55.,0.),(15.,0.)))
        self.assertIsNone(commute(line,0,[store]))
        self.assertIsNone(commute(line,0,[stop,(False,40.,55.,32.,'shop=bakery')]))
        purposes=set()
        for t in range(180):
            activity={}
            for x in (15.,55.):
                actors(x,0,t,flat,routes=[(-4,*link)],activity=activity)
            purposes.update(row[0] for row in activity.values())
        self.assertEqual(purposes,{'home','work'})

    def test_customer_crosses_open_door_twice_and_uses_counter(self):
        room=Room('Wash','laundry',6,0,0,-1,3,((0,0),(12,0)),6)
        samples=[room.customer(t/10,flat) for t in range(650)]
        self.assertEqual(len({p[6] for p in samples}),1)
        crossings=0
        for a,b in zip(samples,samples[1:]):
            self.assertLess(math.dist(a[1:4],b[1:4]),.11)
            if room.contains(a[1],a[3])!=room.contains(b[1],b[3]):
                self.assertAlmostEqual(a[1],room.x)
                crossings+=1
        self.assertGreaterEqual(crossings,2)
        self.assertTrue(any(p[3]>2.5 and p[5]==12.5 for p in samples))
        self.assertLess(max(p[3] for p in samples),3.48)

    def test_visibility_and_spatial_audio(self):
        self.assertTrue(visible(self.camera,0,self.person,()))
        wall=SimpleNamespace(contact=lambda x,z,y,r: .9<z<1.1)
        self.assertFalse(visible(self.camera,0,self.person,[wall]))
        self.assertFalse(visible(self.camera,3,self.person,()))
        self.assertFalse(visible((0,0,math.pi,0),0,self.person,()))
        gain,pan=spatial(2,0,0)
        self.assertGreater(pan,0)
        self.assertLess(spatial(2,0,math.pi)[1],0)
        self.assertLess(spatial(8,0,0)[0],gain)

    def test_waiting_friends_take_turns_and_do_not_repeat(self):
        life=StreetLife()
        life.bank=voice_bank()
        routes=[(-1,((0.,0.),(0.,40.)),(0.,40.),Visit(4.,0.,35,'food',-2)),
                (-2,((0.,0.),(0.,40.)),(0.,40.),Visit(4.,0.,35,'food',-1))]
        with patch('pnw.street_life.submit',return_value=0) as play:
            for t in range(200):
                life.last=t
                life.activity.clear()
                people=actors(0,0,t,flat,routes=routes,activity=life.activity)
                if len(life.activity)!=2 or not all(row[1] for row in life.activity.values()):continue
                for dt in (0.,2.,4.,6.):
                    life.last=t+dt
                    life.update(None,people,self.camera,0,(),None,5,False,True,True)
                break
            self.assertEqual(play.call_count,2)
            lines=[next(k for k,v in life.bank.items() if v==call.args[1]) for call in play.call_args_list]
            self.assertEqual([s.split('/')[1] for s in lines],['dry','dry_reply'])
            self.assertNotEqual(lines[0][:3],lines[1][:3])

    def test_interaction_pauses_one_walker_and_game_clock_keeps_running(self):
        v=RainierView(None)
        v.world=v.regional=True
        v.camera=self.camera
        v.outing='market'
        v.climb_target=lambda:None
        st=v.street
        load=Future()
        load.set_result((voice_bank(),None))
        submit=Mock(return_value=load)
        route=(7,((0.,0.),(0.,40.)),(0.,40.))
        start=2/1.325-(7*2654435761)%65521+1000*(2*(40/1.325+13))
        def frame(dt):
            st.prepare(start+dt,submit,True)
            people=actors(0,0,start+dt,flat,routes=[route],activity=st.activity,delays=st.delays)
            st.update(None,people,self.camera,0,(),None,5,False,True,True)
            return people[0]
        with patch('pnw.street_life.submit',return_value=0) as play:
            first=frame(0)
            v.controller_button(3)
            self.assertTrue(st.partner)
            self.assertIsNone(v.notebook)
            self.assertEqual(first[1:4],frame(.4)[1:4])
            frame(.8)
            v.controller_button(12)
            self.assertEqual(st.selected,1)
            v.controller_button(11)
            v.controller_button(0)
            frame(1.2)
            frame(1.6)
            self.assertEqual(play.call_args.args[1],st.bank[('slt' if first[6]&1 else 'rms')+'/rain'])
            _,_,(x,y,_,_)=v.walk_tools(70,23)[-1]
            v.scene_tap(x+1,y+1,70,23)
            frame(2.)
            frame(2.4)
            self.assertIsNone(st.partner)
            self.assertGreater(frame(2.8)[3],first[3])
            submit.assert_called_once()

    def test_voice_switch_and_mute(self):
        v=RainierView(None)
        v.regional=v.world=True
        v.outing='market'
        menu=PauseMenu(v)
        menu.selected=menu.rows().index('Street voices: On')
        menu.activate()
        self.assertFalse(v.street.enabled)
        load=Mock()
        v.street.prepare(1.,load,True)
        v.street.enabled=True
        v.street.prepare(2.,load,False)
        load.assert_not_called()
        self.assertFalse(v.street.begin())

    def test_step_and_door_chime_are_panned_even_with_speech_off(self):
        room=Room('Laundry','laundry',2.,0.,0.,-1.,3.,((0,0),(6,0)),2.)
        st=StreetLife()
        st.enabled=False
        with patch('pnw.street_life.submit',return_value=0) as play:
            for t,z in enumerate((-.3,-.2)):
                st.prepare(t,None,True)
                people=[(0,2.,0.,z,0.,5.+t,self.person[6])]
                st.update(None,people,self.camera,0,(),room,0,False,True,True)
            play.assert_called_once()
            for left,right in play.call_args.args[-2:]:self.assertGreater(right,left)
