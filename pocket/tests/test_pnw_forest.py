"""Geometry and material contracts used by the native forest shader."""
import math
from pathlib import Path
import random
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/d) for d in ('graphics','shell')]
from geometry import HeightField,Vec
from pnw.forest_floor import fern,moss_fringe
from pnw.rainier_habitat import regional_stand,rain_trees


class ForestTests(unittest.TestCase):
    def test_curved_fronds_and_hanging_moss_keep_continuous_uvs(self):
        for material in (.141,.151):
            vertices={}
            def face(a,b,c,color,along,*,across):
                for p,t,s in zip((a,b,c),along,across):
                    self.assertEqual(vertices.setdefault(p,(s,t)),(s,t))
                    self.assertTrue(material<=t<=material+.008)
                    self.assertIn(s,(0,1))
            if material==.141:
                fern(0,0,0,1,face,random.Random(87))
                self.assertGreater(max(p.y for p in vertices),.5)
                self.assertLess(len(vertices),400)
            else:
                moss_fringe(Vec(0,1,0),.75,1.,.6,face)
                self.assertAlmostEqual(min(p.y for p in vertices),0.)
            self.assertEqual({s for s,t in vertices.values()},{0,1})
            self.assertAlmostEqual(max(t for s,t in vertices.values()),material+.008)

    def test_rainforest_shadows_follow_the_same_trees_when_streaming(self):
        field=HeightField(3,3,Vec(-512,0,-512),512.,512.,(180.,)*9)
        def stand(x):
            trees,shade=regional_stand(field,0,x,0,lambda f,x,z:180.,None,rainforest=True)
            self.assertLessEqual(len(trees)//7,250000)
            cards=[trees[i:i+7] for i in range(0,len(trees),7) if .539<trees[i+6]<.561]
            self.assertTrue(cards)
            self.assertEqual(len(cards)%12,0)
            for i in range(0,len(cards),6):
                corners={(v[3],round((v[6]-.54)/.02)) for v in cards[i:i+6]}
                self.assertEqual(corners,{(0,0),(1,0),(0,1),(1,1)})
                self.assertLess(min(v[1] for v in cards[i:i+6]),180)
                self.assertGreater(max(v[1] for v in cards[i:i+6]),180)
            return shade
        west,east=stand(0),stand(96)
        self.assertEqual(list(rain_trees()),list(rain_trees()))
        for x,z,h in rain_trees():
            self.assertGreater(abs(x-(1.35*math.sin(z*.132)-.104*z)),3)
            k=(math.floor(z)+256)*512+math.floor(x)+256
            self.assertGreater(west[k],h*2)
            self.assertEqual(west[k],east[k-96])
