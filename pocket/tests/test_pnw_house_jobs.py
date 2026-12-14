"""Resident identity and paid work at a two-storey address."""
from pathlib import Path
import math
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw import field_missions
from pnw.home_interior import Entry
from pnw.residents import resident
from pnw.scene import RainierView
from pnw.street_dialogue import LOCAL,prompt
from pnw.street_memory import StreetMemory,identity


class ResidentTests(unittest.TestCase):
    def setUp(self):
        self.v=v=RainierView(SimpleNamespace())
        v.regional=True
        v.outing='market'
        v.camera=(100,90,0.,0.)
        self.e=e=Entry(100.,96.,0.,-1.,102.,1.32,7.55,4.45,.55)
        v.neighborhood=SimpleNamespace(home=e,entries=[e],doors=[],downstairs=False,room=None)
        self.st=st=v.street
        st.last=1.
        st.listener=v.camera[:2]
        st.narrator=Mock()
        st.dialogue.binary=None
        st.activity={13:('walk',0,7)}
        st.target=13,'walk',7
        self.assertTrue(st.begin(v))
        st.queue.clear()

    def ask(self,label):
        self.st.selected=self.st.labels.index(label)
        self.st.button(0,self.v)
        result=self.st.queue.copy()
        self.st.queue.clear()
        return result

    def test_projects_and_spoken_introductions_match_background(self):
        person=resident(self.st.person)
        self.assertIn(person.name,self.ask('Your name?')[-1][1].text)
        self.assertIn(person.project,self.ask('Project?')[-1][1].text)
        self.assertIn(person.work,self.ask('Workday?')[-1][1].text)
        self.assertIn(person.project,prompt(self.st.person,LOCAL['project'],0,False,'walk',None,''))
        self.assertEqual(resident(identity(13,7,(0,0))),person)
        self.assertGreater(len({resident(identity(k,7,(0,0))) for k in range(40)}),35)

    def place(self,u,d,down=False,yaw=0):
        self.v.neighborhood.downstairs=down
        self.v.camera=(*self.e.point(u,d),yaw,0.)

    def test_offer_requires_acceptance_and_completion_is_remembered(self):
        v,st=self.v,self.st
        who=st.person
        st.offer='Moving day'
        self.ask('Odd jobs?')
        self.assertIsNone(v.career.mission)
        self.ask('Move $1450')
        m=v.career.mission
        self.assertIsNone(st.partner)
        wallet=v.wallet
        for n,(sign,down) in enumerate(((1,False),(-1,False),(1,True))):
            self.place(0,-.68)
            before=m.house.boxes(m)
            self.assertIs(before,m.house.boxes(m))
            for _ in range(3):m.update(v,.5)
            self.assertEqual(m.stage,2*n+1)
            self.assertLess(len(m.house.boxes(m) or []),len(before))
            self.place(sign*self.e.passage,2.,not down)
            for _ in range(4):m.update(v,.5)
            self.assertEqual(m.stage,2*n+1)
            self.place(sign*self.e.passage,2.,down)
            for _ in range(3):m.update(v,.5)
        self.assertIsNone(v.career.mission)
        m.update(v,.5)
        self.assertEqual(v.wallet,wallet+1450)
        with tempfile.TemporaryDirectory() as tmp:
            st.memory.path=Path(tmp)/'people.json'
            st.memory.save()
            loaded=StreetMemory(st.memory.path)
            self.assertEqual(loaded.favors[who],'Moving day')
            self.assertIn('unpacked',loaded.greet(who).text)

    def test_inspection_requires_facing_fixture_and_correct_address(self):
        v=self.v
        self.assertEqual(field_missions.start(v,'Home inspection'),'')
        m=v.career.mission
        wallet=v.wallet
        for i,(room,down,sign,_) in enumerate(m.house.tasks):
            self.place(sign*self.e.passage,1.95,down)
            m.update(v,.1)
            a,b=m.target[1:]
            x,z=v.camera[:2]
            yaw=math.atan2(a-x,b-z)
            self.place(sign*self.e.passage,1.95,down,yaw+math.pi)
            for _ in range(4):m.update(v,.5)
            self.assertEqual(m.hold,0)
            self.place(sign*self.e.passage,1.95,down,yaw)
            v.neighborhood.home=None
            for _ in range(4):m.update(v,.5)
            self.assertEqual(m.stage,i)
            v.neighborhood.home=self.e
            for _ in range(3):m.update(v,.5)
            self.assertEqual(m.stage,i+1)
        self.assertEqual(v.wallet,wallet+950)

    def test_no_offer_without_fitted_house(self):
        self.v.neighborhood.entries=[]
        self.assertTrue(field_missions.start(self.v,'Moving day'))
        self.assertIsNone(self.v.career.mission)
