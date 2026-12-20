"""Elevated transport, mapped channels and transitions across water."""
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from pnw import freight, waterways


class CrossingTests(unittest.TestCase):
    def test_freight_and_both_rails_span_the_same_ravine(self):
        route=([(0,0),(0,100),(0,140),(0,200),(0,300)],[0,100,140,200,300],[0,2,2,0,0])
        def ground(x,z):return -17 if 100<z<200 else 3+z*.01
        mesh=[]
        with patch.object(freight,'corridors',return_value=(route,)):
            freight.track_mesh(ground,lambda vs,c,m:mesh.extend(vs))
            cars,_=freight.nearby(0,0,150,0,ground)
        self.assertAlmostEqual(freight.bridge_height(route,140,ground),4.4)
        self.assertAlmostEqual(freight.bridge_height(route,200,ground),5)
        self.assertIsNone(freight.bridge_height(route,201,ground))
        rails=[(x,h,z) for x,h,z in mesh if abs(x)==.76 and 100<=z<=200]
        self.assertGreater(len(rails),4)
        for _,h,z in rails:self.assertAlmostEqual(h,3.18+z*.01)
        self.assertEqual(cars[0][0],30)
        for _,_,y,z,*_ in cars:self.assertAlmostEqual(y,3.18+z*.01)
        route[2][2]=1
        with patch.object(freight,'corridors',return_value=(route,)):
            cars,_=freight.nearby(0,0,150,0,ground)
        self.assertFalse(any(140<=car[3]<200 for car in cars))

    def test_open_channels_have_shared_edges_and_exclude_buried_sections(self):
        self.assertAlmostEqual(waterways.channel_width({'waterway':'stream','width':'10 ft'}),3.048)
        for tag in ({'tunnel':'culvert'},{'covered':'yes'},{'location':'underground'}):
            self.assertFalse(waterways.channel_width(dict(waterway='river',**tag)))
        lines=list(waterways.channels([(0,0),(0,600),(0,600),(70,620)],3))
        self.assertEqual(len(lines),3)
        for a,b in zip(lines,lines[1:]):self.assertEqual(a[1],b[0])

    def test_culvert_fill_only_changes_road_depression(self):
        values=[-5. if abs(i-32)<8 else 12. for j in range(65) for i in range(65)]
        center=32*65+32
        values[center+1]=18.
        waterways.fit_crossing(values,65,1,0,0,32,32,1,0,4)
        self.assertEqual(values[center],12.)
        self.assertEqual(values[center+1],18.)
        self.assertEqual(values[center+10*65],-5.)

    def test_predicts_first_driving_cell_even_if_longer_lead_lands_diagonally(self):
        from pnw.regional_scenery import next_street
        for x,z,vx,vz,cell in ((450,420,12,12,(1,0)),(510,510,10,10,(1,1)),
                               (512,300,-10,0,(0,0)),(400,450,0,0,(0,0))):
            target=next_street(x,z,vx,vz)
            self.assertEqual(tuple(math.floor(u/512) for u in target),cell)

    def test_rail_girders_clear_a_banked_road_and_join_both_approaches(self):
        from pnw import foot_traffic
        # Store the approaches first and reverse the second one. A rail
        # bridge is one mapped feature even if two tiles contain it.
        ways=[(1,'rail',((0.,-220.),(0.,-40.))),(2,'rail',((0.,220.),(0.,40.))),
              (3,'rail_bridge',((0.,-40.),(0.,40.)))]
        street=((-35.,-10.),(35.,10.),7.)
        def ground(x,z):return 100.+x*.1+max(0.,1.-abs(z)/18.)
        def streets(spans,path):
            from pnw.seattle_places import crossing_cells
            return {key:[street] for key in crossing_cells(*ways[-1][-1])}
        mesh={}
        def face(vertices,color,material):mesh.setdefault(material,[]).extend(vertices)
        with patch.object(foot_traffic,'tile',return_value=ways), patch.object(
                freight,'bundled_bridges',return_value=()),patch(
                'pnw.seattle_places.crossing_streets',side_effect=streets),patch(
                'pnw.inland_water.wet',return_value=False):
            foot_traffic.draw_paths(Path('tile'),[(0,0),(0,-1)],0.,0.,ground,face,3000)
        self.assertGreaterEqual(min(y for _,y,_ in mesh[.190]),ground(1.75,0.)+4.8)
        for z in (-40.,40.):
            self.assertEqual({round(y,3) for _,y,v in mesh[.191] if v==z},
                             {round(y,3) for _,y,v in mesh[.249] if v==z})
        self.assertAlmostEqual(max(y for _,y,v in mesh[.249] if v==220.),100.18)

    def test_local_rail_span_has_sides_and_does_not_duplicate_the_mainline(self):
        vs=[]
        def face(points,*args):vs.extend(points)
        line=[(0,0),(0,80)]
        with patch.object(freight,'bundled_bridges',return_value=()),patch('pnw.inland_water.wet',return_value=True):
            left=freight.local_bridge(line,lambda x,z:5,face,5,5,2000)
        self.assertEqual(2000-left,len(vs))
        self.assertAlmostEqual(max(p[1] for p in vs),5.18)
        self.assertLess(min(p[1] for p in vs),0)
        with patch.object(freight,'bundled_bridges',return_value=[line]):
            self.assertEqual(freight.local_bridge(line[::-1],lambda *_:0,face,0,0,2000),2000)
