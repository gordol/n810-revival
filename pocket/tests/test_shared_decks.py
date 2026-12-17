"""Connected ways, parallel walks and an unrelated lower freeway."""
import math
from pathlib import Path
import sys
import unittest

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell'),str(pocket/'shell/apps/landscape-lab')]
from pnw.shared_decks import crossings, lower_roads
from pnw.seattle_places import BridgeRoads


def way(kind,width,*points):
    return '',kind,width,list(points),[],[]


class CrossingTests(unittest.TestCase):
    def setUp(self):
        self.ways=[way('secondary',9.,(0,0),(30,0)),way('secondary',7.,(80,0),(30,0)),
                   way('footway',1.5,(0,-10),(80,-10)),way('footway',1.5,(80,10),(0,10))]

    def test_one_level_for_sidewalks_and_lane_change_in_both_directions(self):
        deck,=crossings(self.ways,dict.fromkeys(range(4),1))
        def surface(x,z):return 11.-x/100 if x in (0,80) else 4.
        for i,(a,b) in enumerate(((0,30),(80,30),(0,80),(80,0))):
            _,kind,width,points,*_=self.ways[i]
            span=(i,kind,width,*points,abs(a-b),0,0)
            fitted=BridgeRoads.shared_span(span,(deck,i>=2,True),surface)
            self.assertEqual(fitted[2],1.5 if i>=2 else 9.)
            self.assertAlmostEqual(fitted[6],11.055-a/100+.15*(i>=2))
            self.assertAlmostEqual(fitted[7],math.copysign(.01,a-b))

    def test_turn_lane_closes_at_shared_centerline(self):
        deck,=crossings(self.ways,dict.fromkeys(range(4),1))
        rows={i:[(i,kind,width,*points)] for i,(_,kind,width,points,*_) in enumerate(self.ways)}
        for back in (2,3):
            styles={0:(5,back,False),1:(4,2,False)}
            def at(lane):
                return (2*deck.width-1.1)*(lane/5-.5)+deck.stripe_shift(0,lane,styles,rows,30.,30.)
            self.assertAlmostEqual(at(2),0.)
            self.assertAlmostEqual(at(3),0.)
            self.assertAlmostEqual(at(1),-at(4))

    def test_fit_only_missing_clearance_and_retain_fork(self):
        deck,=crossings(self.ways,dict.fromkeys(range(4),1))
        line=[(35,z,0,40,1600,6) for z in range(-140,140,40)]
        self.assertFalse(lower_roads(deck,line[1:]))
        line.extend([(35,-20,15,-40,1825,3),(50,-60,0,-90,8100,3)])
        cuts=lower_roads(deck,line)
        self.assertEqual(len(cuts),3)
        path=cuts[0][3]
        self.assertAlmostEqual(path.floor((35,0),lambda x,z:10),3.805)
        self.assertAlmostEqual(path.floor((35,0),lambda x,z:2 if x==35 else 10),2.055)
        self.assertAlmostEqual(path.floor((35,140),lambda x,z:10),10.055)
        self.assertFalse(lower_roads(deck,line+[(35,-20,20,0,400,4)]))

    def test_wall_returns_to_grade_without_a_step_or_a_sharp_crest(self):
        from pnw.shared_decks import Crossing,Underpass
        path=Underpass([],Crossing((-40.,0.),(40.,0.),7.,2.,(),()))
        ground=lambda x,z:10.
        for sign in (-1,1):
            heights=[path.floor((0.,sign*(17+d)),ground) for d in range(101)]
            grades=[b-a for a,b in zip(heights,heights[1:])]
            self.assertAlmostEqual(heights[0],3.805)
            self.assertAlmostEqual(heights[-1],10.055)
            self.assertGreaterEqual(min(grades),0.)
            self.assertLess(max(grades),.07)
            self.assertLess(max(grades[0],grades[-1]),.005)

    def test_long_traffic_edge_and_continuous_driving_through_cut(self):
        from unittest.mock import patch
        deck,=crossings(self.ways,dict.fromkeys(range(4),1))
        cuts=lower_roads(deck,[(35,z,0,40,1600,6) for z in range(-140,140,40)])
        ground=lambda x,z:10.
        with patch('pnw.seattle_places.overpasses',side_effect=lambda region=True,source_path=None:self.ways+cuts if region else []):
            roads=BridgeRoads(ground)
        previous=10.
        for z in range(-145,146):
            y=roads.sample(35,z,10.,True)
            self.assertLess(abs(y-previous),.1)
            self.assertAlmostEqual(roads.lane_height(35,z,0.,10.,-1),y,delta=.08)
            previous=y
        road=roads.lane_height(35,0,math.pi/2,10.,1)
        self.assertGreater(road-roads.lane_height(35,0,0.,10.,-1),6.)
        self.assertEqual(roads.lane_height(35,0,math.pi/2,10.,-1),10.)

    def test_underpass_tapers_one_side_and_seals_both_approaches(self):
        from unittest.mock import patch
        from pnw.shared_decks import Underpass
        from dataclasses import replace
        from pnw.seattle_places import bridge_sections
        deck,=crossings(self.ways,dict.fromkeys(range(4),1))
        deck=replace(deck,roads=(),paths=())
        ground=lambda x,z:5.+x*.01
        for travel in (1,-1):
            for increase in (False,True):
                widths=(7.8,9.6) if increase else (9.6,7.8)
                ways=[('', 'cut', w, Underpass([(35.,z),(35.,z+120.)],deck),[],[])
                      for z,w in zip((-120.,0.),widths)]
                def style(path,a,b):
                    return (16+(5 if (a[1]==0)==increase else 4),travel)
                with (patch('pnw.seattle_places.overpasses',side_effect=lambda region=True,source_path=None:ways if region else []),
                      patch('pnw.regional_roads.mapped_style',side_effect=style)):
                    roads=BridgeRoads(ground)
                openings=sorted(roads.openings(1,0,ground),key=lambda row:row[1][1])
                self.assertEqual(len(openings),2)
                (_,a,run_a,width_a),(_,b,run_b,width_b)=openings
                self.assertGreater(a[1],-120.)
                self.assertAlmostEqual(a[1]+run_a[0],b[1])
                self.assertLess(b[1]+run_b[0],120.)
                self.assertEqual(width_a[2:],width_b[:2])
                wide=int(increase)
                for owner in (0,1):
                    spans=roads.regional_spans[owner]
                    at_join=spans[0] if owner else spans[-1]
                    d=0. if owner else at_join[5]
                    self.assertAlmostEqual(roads.driving_width(at_join,d,-travel),9.6)
                    self.assertAlmostEqual(roads.driving_width(at_join,d,travel),6.)
                    for span in spans:
                        median,outside=(roads.driving_width(span,0,side) for side in (-travel,travel))
                        if owner==wide:self.assertAlmostEqual(median,9.6)
                        else:self.assertAlmostEqual(median+outside,15.6)
                    faces=[]
                    def emit(points,color,material=0.):faces.append((points,color,material))
                    with patch('pnw.seattle_places.passage_stripes',side_effect=lambda _,n:(n,0,travel<0)):
                        bridge_sections(spans,ground,emit,None,roads.cells.get,{(0,0),(0,-1)},roads)
                    # Only the exposed end gets a sloping lap below the ground road.
                    laps=[p for p,c,m in faces if m==.249 and abs(p[1][2]-p[0][2])<2.]
                    self.assertEqual(len(laps),1)
                    self.assertLess(laps[0][1][1],laps[0][0][1])
                    # The solid median stripe meets the neighbouring road on both sides.
                    paint=[p for p,c,m in faces if m==.013 and c[2]<.5]
                    self.assertEqual(len(paint),len(spans))
                    tip=paint[0] if owner else paint[-1]
                    edge=[x for x,y,z in tip if abs(z)<.001]
                    self.assertEqual(len(edge),2)
                    self.assertAlmostEqual(sum(edge)/2,35.-travel*(9.6-.24))

    def test_ramp_fork_preserves_through_lanes_and_terrain_opening(self):
        from unittest.mock import patch
        from pnw.shared_decks import Crossing,Underpass
        deck=Crossing((-40.,0.),(40.,0.),7.,2.,(),())
        ground=lambda x,z:10.
        for side in (-1,1):
            for reverse in (False,True):
                node=(0.,-60.)
                ways=[]
                styles={}
                for width,code,points in (
                        (7.8,20,[(0.,-140.),node]),
                        (6.,19,[node,(0.,0.),(0.,140.)]),
                        (2.9,16,[node,(side*20.,140.)])):
                    if reverse:points.reverse()
                    for j,pair in enumerate(zip(points,points[1:])):
                        styles[pair]=(code,None if code==19 and j==0 else -1 if reverse else 1)
                    ways.append(('', 'cut',width,Underpass(points,deck),[],[]))
                with (patch('pnw.seattle_places.overpasses',side_effect=lambda region=True,source_path=None:ways if region else []),
                      patch('pnw.regional_roads.mapped_style',side_effect=lambda path,a,b:styles[a,b])):
                    roads=BridgeRoads(ground)
                outside=-side if reverse else side
                def width_at_node(owner,sign):
                    row=roads.regional_spans[owner][-1 if reverse else 0]
                    return roads.driving_width(row,row[5] if reverse else 0.,sign)
                self.assertEqual(roads.cut_styles[1],(19,-1 if reverse else 1))
                self.assertAlmostEqual(width_at_node(1,-outside),7.8)
                self.assertAlmostEqual(width_at_node(1,outside),4.2)
                self.assertAlmostEqual(width_at_node(2,outside),7.8)
                self.assertAlmostEqual(roads.cut_offset(1,roads.lengths[1] if reverse else 0.,0),-outside*1.8)
                # Terrain clipping uses one line per mapped edge. The
                # tessellated asphalt must follow it at intermediate samples.
                for owner in (1,2):
                    length=roads.lengths[owner] if owner==2 else 60.
                    for d in (0.,length*.25,length*.5,length):
                        at=roads.lengths[owner]-d if reverse else d
                        start=roads.lengths[owner] if reverse else 0.
                        end=start-length if reverse else length
                        delta=roads.cut_offset(owner,start,outside)
                        expected=delta+(roads.cut_offset(owner,end,outside)-delta)*d/length
                        self.assertAlmostEqual(roads.cut_offset(owner,at,outside),expected)
                openings=roads.openings(0,0,ground)
                exits=[w[2:] if reverse else w[:2] for _,frame,run,w in openings
                       if abs(frame[1]+(run[0]*frame[3] if reverse else 0.)-node[1])<.01]
                self.assertEqual(len(exits),2)
                self.assertAlmostEqual(max(w[int(outside>0)] for w in exits),7.8)
                styles[tuple(ways[2][3])]=(16,1 if reverse else -1)
                with (patch('pnw.seattle_places.overpasses',side_effect=lambda region=True,source_path=None:ways if region else []),
                      patch('pnw.regional_roads.mapped_style',side_effect=lambda path,a,b:styles[a,b])):
                    self.assertFalse(BridgeRoads(ground).cut_tapers)

    def test_dash_phase_survives_arbitrary_subdivision(self):
        from pnw.regional_roads import dash_intervals
        for length in (31.8,41.,78.,243.):
            whole=list(dash_intervals(length,0.,length))
            self.assertGreater(whole[0][0],0.)
            self.assertAlmostEqual(whole[0][0],length-whole[-1][1])
            pieces=[]
            for start in range(0,math.ceil(length),7):
                for a,b in dash_intervals(length,start,min(7.,length-start)):
                    a,b=a+start,b+start
                    if pieces and abs(pieces[-1][1]-a)<1e-6:
                        a=pieces.pop()[0]
                    pieces.append((a,b))
            self.assertEqual(len(pieces),len(whole))
            for pair,original in zip(pieces,whole):
                for actual,expected in zip(pair,original):
                    self.assertAlmostEqual(actual,expected)

    def test_no_join_across_layers_forks_detached_or_single_walks(self):
        for ways,layers in ((self.ways,[1,1,2,1]),(self.ways[:-1],[1]*3),
                            (self.ways+[way('primary',6,(30,0),(50,55))],[1]*5),
                            (self.ways[:-1]+[way('footway',1,(80,17),(0,17))],[1]*4)):
            self.assertFalse(list(crossings(ways,dict(enumerate(layers)))))
