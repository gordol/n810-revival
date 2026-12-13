"""Fictional sidewalks and offline listener tests, with no installed voices."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'graphics'))
from pnw.foot_traffic import OUTDOOR_WALKER
from pnw.street_life import StreetLife
from pnw.street_memory import StreetMemory,identity
from pnw.street_voices import SpeechPCM


class MemoryTests(unittest.TestCase):
    def test_acquaintance_survives_restart_without_crossing_towns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'memory.json'
            memory=StreetMemory(path)
            who=identity(1,42,(2.,3.))
            memory.met(who,5,'work')
            memory.save()
            again=StreetMemory(path)
            self.assertEqual(again.greet(who).cue,'hello2')
            for stranger in (identity(1,43,(2.,3.)),identity(1,42,(400.,900.))):
                self.assertEqual(again.greet(stranger).cue,'hello')
            prior=again.people[who]
            self.assertIn('cleared',again.weather(prior,0,'sun').text)
            self.assertIn('shift',again.plans(who,(0,0,0),10,'home',prior).text)
            for i in range(400):again.met(str(i),0,'work')
            self.assertEqual(len(again.people),256)
            path.write_bytes(b'bad save')
            self.assertFalse(StreetMemory(path).people)

    def test_sight_hearing_distance_height_walls_and_expiry(self):
        memory=StreetMemory()
        people={'witness':(0,0,0,0),'friend':(2,0,0,180),'other':(20,0,0,180),
                'above':(0,6,0,0)}
        event=('wreck',(0,0,9))
        wall=Mock()
        wall.contact.return_value=True
        memory.observe(0,people,[event],[wall])
        self.assertFalse(memory.news)
        memory.observe(1,people,[event],[])
        self.assertEqual(list(memory.news),['witness'])
        story=memory.local('witness',(0,0,0),2)
        memory.overhear(story,(0,0,0),people,[wall],3)
        self.assertNotIn('friend',memory.news)
        memory.overhear(story,(0,0,0),people,[],4)
        self.assertEqual(set(memory.news),{'witness','friend'})
        self.assertTrue(memory.news['witness'].firsthand)
        self.assertFalse(memory.news['friend'].firsthand)
        self.assertIn('Someone',memory.plans('friend',(0,0,0),5,'shop',None).text)
        memory.overhear(memory.news['friend'],(0,0,0),{'outsider':(1,0,0,0)},[],6)
        self.assertNotIn('outsider',memory.news)
        self.assertIsNone(memory.local('friend',(0,0,150),6))
        self.assertIsNone(memory.local('friend',(0,0,0),181))
        memory.observe(200,people,[('tow',(0,0,9))],[])
        self.assertIn('tow truck',memory.plans('witness',(0,0,0),201,'shop',None).text)

    def test_only_spoken_reports_spread_and_cancelled_greetings_do_not_count(self):
        street=StreetLife()
        street.narrator=Mock()
        street.narrator.line.return_value=SpeechPCM(b'hi')
        key=OUTDOOR_WALKER|1
        friend=key+1
        street.activity={key:('work',0,7),friend:('shop',0,9)}
        def frame(age):
            street.last=age
            people=[(0,0.,0.,2.,0.,3.,key),(0,2.,0.,2.,180.,3.,friend)]
            street.update(None,people,(0.,0.,0.,0.),0.,(),None,0,False,True,True,
                          events=[('wreck',(0,0,8))])
        with patch('pnw.street_life.submit',return_value=0) as play:
            frame(0)
            who=street.who(friend)
            self.assertTrue(street.begin())
            frame(.1)
            play.return_value=1
            frame(.2)
            street.stop()
            self.assertFalse(street.memory.people)
            play.return_value=0
            frame(.3)
            self.assertTrue(street.begin())
            frame(.4)
            frame(.5)
            self.assertIn(street.who(key),street.memory.people)
            street.button(12)
            street.button(0)
            frame(.6)
            self.assertNotIn(who,street.memory.news)
            frame(.7)
            self.assertIn('saw a wreck',street.narrator.line.call_args.args[-1])
            self.assertFalse(street.memory.news[who].firsthand)
            street.stop()
            frame(.8)
            self.assertTrue(street.begin())
            self.assertEqual(street.queue[-1][1].cue,'hello2')
