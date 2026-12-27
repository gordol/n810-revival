import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell')]
from pnw.field_radio import Scanner,search_site


def flat(x,z):
    return 0.


class FieldRadioTests(unittest.TestCase):
    def test_open_channel_alerts_only_on_change(self):
        radio=Scanner()
        radio.tune(1,(0,0))
        traffic=SimpleNamespace(wrecks={1:SimpleNamespace(x=100,z=0)},tows={})
        self.assertTrue(radio.incidents((0,0),traffic))
        self.assertIn('090',radio.message)
        self.assertFalse(radio.incidents((4,0),traffic))
        traffic.tows[1]=object()
        self.assertTrue(radio.incidents((4,0),traffic))
        self.assertIn('Tow',radio.message)
        traffic.wrecks.clear()
        radio.incidents((4,0),traffic)
        self.assertNotIn('Tow',radio.message)

    def test_power_calls_yield_to_road_incidents_then_clear(self):
        radio=Scanner()
        radio.tune(1,(0,0))
        traffic=SimpleNamespace(wrecks={},tows={})
        fault=SimpleNamespace(source=(100,0),crew=2,started=6.,clients=True,circuit=SimpleNamespace(assigned=False))
        self.assertTrue(radio.incidents((0,0),traffic,[fault]))
        self.assertIn('Crew 2 · Missions',radio.message)
        self.assertFalse(radio.incidents((1,0),traffic,[fault]))
        traffic.wrecks[4]=SimpleNamespace(x=80,z=0)
        self.assertTrue(radio.incidents((0,0),traffic,[fault]))
        self.assertIn('Wreck',radio.message)
        traffic.wrecks.clear()
        radio.incidents((0,0),traffic)
        self.assertNotIn('Crew',radio.message)

    def test_search_on_mapped_walk_and_return_across_ridge(self):
        radio=Scanner()
        self.assertIsNone(search_site((0,0),(),0))
        site=search_site((0,0),[(1,[(0,0),(0,100)],[0,100])],0)
        self.assertEqual(site,(0,50))
        radio.tune(2,(0,0),site)
        self.assertEqual(radio.update(site,0,1,False,flat,()),0)
        self.assertFalse(radio.captured)
        self.assertEqual(radio.update(site,0,2,True,flat,()),0)
        self.assertTrue(radio.captured)
        ridge=lambda x,z:10 if 8<z<12 else 0
        self.assertEqual(radio.update((0,20),math.pi,3,True,ridge,()),0)
        self.assertIn('blocked',radio.message)
        self.assertEqual(radio.update((0,6),math.pi,4,True,ridge,()),35)
        self.assertIsNone(radio.link)
        self.assertEqual(radio.channel,1)

    def test_recording_needs_continuous_alignment_then_return(self):
        radio=Scanner()
        radio.tune(3,(0,0),(0,70))
        for age,yaw in ((1,0),(3,math.pi),(4,0),(6,0)):
            radio.update((0,60),yaw,age,True,flat,())
            self.assertFalse(radio.captured)
        radio.update((0,60),0,7,True,flat,())
        self.assertTrue(radio.captured)
        self.assertEqual(radio.update((0,25),math.pi,8,True,flat,()),25)
