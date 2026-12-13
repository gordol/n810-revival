"""Interactive radio games, character continuity and ambient speech budgets."""
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw.street_games import FoxHunt,hide_beacon
from pnw.street_life import StreetLife,voice_bank
from pnw.street_memory import StreetMemory
from pnw.street_stories import greeting,story,plans
from pnw.foot_traffic import OUTDOOR_WALKER


class StreetGameTests(unittest.TestCase):
    def setUp(self):
        self.st=st=StreetLife()
        st.last=1.
        st.listener=(0.,0.)
        st.bank=voice_bank()
        st.routes=((7,((0,0),(0,100)),(0,100)),)
        key=OUTDOOR_WALKER|13
        st.activity={key:('walk',0,7)}
        st.target=key,'walk',7
        self.assertTrue(st.begin())
        st.queue.clear()

    def press(self,label):
        self.st.selected=self.st.labels.index(label)
        self.st.button(0)
        queue=self.st.queue.copy()
        self.st.queue.clear()
        return queue

    def test_radio_copy_replay_and_retry(self):
        st=self.st
        prompt=self.press('Radio check')
        code=st.radio.code
        self.assertEqual([line for _,line in prompt[2:]],code)
        self.assertEqual(len(code),3)
        self.press(code[0].title())
        self.assertEqual(st.radio.index,1)
        self.assertEqual(self.press('Replay'),prompt[2:])
        self.assertEqual(st.radio.index,0)
        wrong=next(w for w in code if w!=code[0])
        self.assertEqual(self.press(wrong.title())[-1][1],'miss')
        self.assertIsNone(st.radio)
        self.press('Radio check')
        for word in st.radio.code:queue=self.press(word.title())
        self.assertEqual(queue[-1][1],'copy')
        self.assertIsNone(st.radio)

    def test_complete_and_remember_a_hunt_after_leaving_conversation(self):
        st=self.st
        self.assertIsNone(hide_beacon((100,0),st.routes,7))
        self.assertEqual(self.press('Fox hunt')[-1][1],'hunt')
        host=st.person
        st.memory.met(host,0,'walk')
        st.stop()
        def walk(x,z):
            st.update(None,[],(x,z,0,0),0,(),None,0,False,False,True,ground=lambda *_:0)
        walk(*st.hunt.beacon)
        self.assertTrue(st.hunt.returning)
        self.assertFalse(st.result)
        walk(0,0)
        self.assertTrue(st.result)
        self.assertIsNone(st.hunt)
        with tempfile.TemporaryDirectory() as tmp:
            st.memory.path=Path(tmp)/'people.json'
            st.memory.save()
            saved=StreetMemory(st.memory.path)
            self.assertIn('fox hunter',greeting(saved,host).text)
            self.assertNotIn('other',saved.finds)

    def test_direction_and_obstruction(self):
        hunt=FoxHunt((0,0),(0,50),'person')
        def ridge(x,z):return 5 if 12<z<18 else 0
        self.assertIn('Obstructed',hunt.update((0,0),0,1,ridge)[0])
        self.assertIn('Sweep',hunt.update((0,20),0,1,ridge)[0])
        self.assertEqual(hunt.hint((0,0),math.pi).cue,'behind')
        self.assertEqual(hunt.hint((0,0),math.pi/2).cue,'left')
        self.assertEqual(hunt.hint((0,0),-math.pi/2).cue,'right')
        wall=Mock()
        wall.contact.return_value=True
        self.assertIn('Obstructed',hunt.update((0,22),0,1,ridge,[wall])[0])

    def test_personality_and_exhaustion(self):
        st=self.st
        people=[f'{n:08x}' for n in range(4)]
        self.assertEqual(len({story(who,None) for who in people}),4)
        self.assertEqual(len({plans(who,None,st.memory.plans(who,(0,0,0),0,'walk',None)).text
                              for who in people}),4)
        first,followup=story(st.person,None)
        self.assertNotEqual((first,followup),story(st.person,(1,0,'walk')))
        self.assertEqual(self.press('Bigfoot')[-1][1],first)
        self.assertEqual(self.press('And then?')[-1][1],followup)
        self.assertNotIn('Bigfoot',st.labels)
        self.assertNotIn('And then?',st.labels)
        self.press('Weather')
        self.assertNotIn('Weather',st.labels)
        self.assertEqual(st.labels[-1],'Bye')

    def test_pairs_do_not_loop_rain_lines(self):
        st=self.st
        st.stop()
        st.chatter(1,2,(),1.,5)
        self.assertEqual(st.queue[0][1],'dry')
        st.queue.clear()
        st.chatter(2,1,(),27.,5)
        self.assertFalse(st.queue)
        st.chatter(3,4,(),53.,5)
        self.assertNotEqual(st.queue[0][1],'dry')
