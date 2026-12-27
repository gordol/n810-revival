"""Regression cases for stacked roads, yielding and the civilian fleet."""
from pathlib import Path
import math
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell')]
from pnw.seattle_places import BridgeRoads
from pnw.traffic import Traffic,vehicle_type
from pnw.vehicle_impact import Body,StreetObstacles,walk_past_obstacles


class RoadSurfaceTests(unittest.TestCase):
    def test_flight_retains_supports_and_skips_the_crossing_below(self):
        from pnw.seattle_places import bridge_sections
        span=(5,'motorway',6.,(0.,0.),(0.,90.),90.,12.,0.)
        def crossing(x,z,*_):
            if z==48.:yield (-20.,48.,40.,0.,1600.,4.)
        with patch('pnw.seattle_places.driving_lanes',return_value={}),patch('pnw.regional_roads.nearby',crossing):
            for detail in (None,{(0,0)},set()):
                piers=[]
                bridge_sections([span],lambda *_:0.,lambda *_:None,lambda x,z,*a,**kw:piers.append(z),
                                {}.get,detail)
                self.assertEqual(piers,[16.,16.,80.,80.])

    def test_grass_strip_does_not_bridge_a_streamed_road_cut(self):
        from geometry import HeightField,Vec
        from pnw.elevation import Elevation
        from pnw.regional_scenery import draw_ground_strip
        from pnw.stream_ground import SurveyWindow
        base=HeightField(2,2,Vec(0,0,0),40,40,(9.,)*4)
        grid=SurveyWindow(5,5,base.origin,10,10,(9.,2.,1.,2.,9.)*5)
        ground=Elevation(base).with_tile(109,(20,20,20,grid))
        patches,_=ground.cell_detail(0,0)
        triangles=[]
        def collect(points,color,material):
            triangles.append(points)
        corners=[(4.,11.),(36.,11.),(35.,26.),(5.,26.)]
        draw_ground_strip(corners,0,ground,collect,base,patches,18000)
        self.assertGreater(len(triangles),2)
        for tri in triangles:
            x,y,z=(sum(axis)/3 for axis in zip(*tri))
            self.assertAlmostEqual(y,ground(x,z)+.018,places=5)
        triangles.clear()
        draw_ground_strip(corners,1,ground,collect,base,patches,6)
        self.assertEqual(len(triangles),2)

    def test_lamps_clear_widened_highway_and_skip_occupied_verges(self):
        from pnw.seattle_places import lamp_verge
        lanes=[(0.,0.,0.,30.,900.,9.6)]
        with patch('pnw.seattle_places.driving_lanes',return_value={(0,0):lanes}):
            x,z=lamp_verge(0.,15.,0.,1.,6.)
            self.assertGreater(x,9.6+.45)
            self.assertEqual(z,15.)
            lanes.append((0.,15.,30.,0.,900.,3.))
            self.assertIsNone(lamp_verge(0.,15.,0.,1.,6.))

    def test_freeway_lamp_clears_fanning_lanes_across_index_boundary(self):
        from pnw.seattle_places import lamp_verge
        # The 7.8 m half-width ends just short of the cell edge.
        with patch('pnw.seattle_places.driving_lanes',return_value={(0,0):[(24.,0.,0.,30.,900.,7.8)]}):
            x,z=lamp_verge(24.,15.,0.,1.,6.2,freeway=True)
            self.assertGreater(x,24.+5.4+3.6+1.35)

    def test_vehicle_support_is_resampled_on_survey_handoff(self):
        from pnw.scene import RainierView
        view=RainierView(None)
        view.traffic_bridges=SimpleNamespace(lane_height=lambda x,z,h,ground,deck,survey:survey(x,z)+deck)
        old=view.traffic_sampler(lambda x,z:42.)
        self.assertEqual(old(3.,5.,0.,2),44.)
        survey=lambda x,z:21.
        new=view.traffic_sampler(survey)
        self.assertIs(new,view.traffic_sampler(survey))
        self.assertEqual(new(3.,5.,0.,2),23.)

    def test_active_bridge_pack_is_shared_across_lookup_forms(self):
        from pnw.regional_scenery import database_path
        from pnw.seattle_places import overpasses
        decks=overpasses()
        self.assertIs(decks,overpasses(True))
        self.assertIs(decks,overpasses(source_path=database_path()))
        self.assertIsNot(decks,overpasses(False))

    def test_generated_ramp_rail_ends_before_parallel_pavement(self):
        from pnw.seattle_places import ramp_approach
        extension=[(0.,8.),(0.,20.)]
        # The ramp's own centerline, a perpendicular crossing, and then a merge.
        roads=[(0.,0.,0.,30.,900.,3.),(-20.,4.,40.,0.,1600.,6.)]
        with patch('pnw.regional_roads.nearby',return_value=roads):
            self.assertEqual(ramp_approach(None,(0.,0.),extension,3.),extension)
            roads.append((7.,10.,0.,40.,1600.,5.))
            self.assertEqual(ramp_approach(None,(0.,0.),extension,3.),extension[:1])

    def test_footbridge_approach_finishes_before_the_vehicle_lane(self):
        from pnw.seattle_places import ramp_approach
        extension=[(0.,8.),(0.,20.)]
        roads=[(0.,8.,0.,30.,900.,2.9)]
        with patch('pnw.regional_roads.nearby',return_value=roads):
            self.assertEqual(ramp_approach(None,(0.,0.),extension,1.65,footway=True),extension[:1])

    def test_short_road_tunnel_uses_approach_up_to_first_fork(self):
        from pnw.seattle_places import underpass_approaches
        spans=[('', 'tunnel', 3., [(0.,0.),(40.,0.)], [], [])]
        edges=[(-20.,0.,20.,0.),(-40.,0.,20.,0.),(-20.,-20.,0.,20.),(40.,0.,30.,0.)]
        rows=[(*s,s[2]**2+s[3]**2,3.) for s in edges]
        with (patch('pnw.regional_roads.available',return_value=True),
              patch('pnw.regional_roads.nearby',return_value=rows)):
            self.assertFalse(underpass_approaches(None,spans))
            rows.append((20.,-20.,0.,40.,1600.,6.))
            cuts=underpass_approaches(None,spans)
            self.assertEqual([cut[3] for cut in cuts],[[(0.,0.),(-20.,0.)],[(40.,0.),(70.,0.)]])

    def test_parallel_open_cuts_fit_the_shader_budget_without_bridging_bends(self):
        ways=[]
        rows=[]
        for k in range(4):
            x=k*12.
            nodes=[(x,z) for z in range(-80,81,8)]+[(x+4.,88.)]
            ways.append(('', 'cut',4.,nodes,[],[]))
            rows.extend((k,'cut',4.,a,b,math.dist(a,b),-3.,0.) for a,b in zip(nodes,nodes[1:]))
        with (patch('pnw.seattle_places.overpasses',return_value=ways),
              patch('pnw.seattle_places.bridge_spans',return_value=rows)):
            roads=BridgeRoads(lambda *_:0.)
        openings=roads.openings(0,0,lambda *_:0.)
        self.assertEqual(len(openings),8)
        self.assertEqual(sum(section[0]==160. for _,_,section,_ in openings),4)
        self.assertTrue(all(math.isinf(section[1]) for _,_,section,_ in openings))

    def test_only_a_nearby_crossing_extends_a_long_bore(self):
        from pnw.seattle_places import underpass_approaches
        spans=[('', 'tunnel',3.,[(0.,0.),(400.,0.)],[],[])]
        rows=[(-35.,0.,35.,0.,1225.,3.),(400.,0.,35.,0.,1225.,3.),
              (180.,-20.,0.,40.,1600.,6.)]
        with (patch('pnw.regional_roads.available',return_value=True),
              patch('pnw.regional_roads.nearby',return_value=rows),
              patch('pnw.seattle_places.freeway_data',return_value={'roads':[]})):
            self.assertFalse(underpass_approaches(None,spans))
            rows.append((15.,-20.,0.,40.,1600.,6.))
            cuts=underpass_approaches(None,spans)
        self.assertEqual([cut[3] for cut in cuts],[[(0.,0.),(-35.,0.)]])

    def test_divided_approaches_share_a_narrow_median_without_losing_the_cut(self):
        from pnw.seattle_places import underpass_approaches
        spans=[('', 'tunnel',4.75,[(0.,0.),(40.,0.)],[],[]),
               ('', 'tunnel',4.75,[(40.,7.3),(0.,7.3)],[],[])]
        rows=[(40.,z,40.,0.,1600.,4.2) for z in (0.,7.3)]
        rows.append((15.,-20.,0.,40.,1600.,6.))
        with (patch('pnw.regional_roads.available',return_value=True),
              patch('pnw.regional_roads.nearby',return_value=rows),
              patch('pnw.seattle_places.freeway_data',return_value={'roads':[]})):
            cuts=underpass_approaches(None,spans)
        self.assertEqual([cut[3][-1] for cut in cuts],[(80.,0.),(80.,7.3)])
        ways=spans+cuts
        decks=[(i,kind,w,a,b,40.,0.,0.) for i,(_,kind,w,(a,b),_,_) in enumerate(ways)]
        with (patch('pnw.seattle_places.overpasses',return_value=ways),
              patch('pnw.seattle_places.bridge_spans',return_value=decks)):
            roads=BridgeRoads(lambda *_:0.)
        for a,b in ((decks[0],decks[1]),(decks[2],decks[3])):
            left=roads.driving_width(a,20.,-1)
            right=roads.driving_width(b,20.,-1 if b[0]==1 else 1)
            self.assertLessEqual(left+right,7.3)
            self.assertGreaterEqual(min(left,right),3.55)
            self.assertEqual(roads.driving_width(a,20.,1),4.75)

    def test_bundled_passages_restore_missing_bores_without_duplicating_baked_geometry(self):
        from pnw.seattle_places import bundled_passages
        data={'roads':[(i,'motorway',tags,()) for i,tags in enumerate((
            {'tunnel':'yes'},{'tunnel':'yes'},{'tunnel':'yes','layer':'-2'},{}))]}
        lines=[('', 'motorway',[(x,0.),(x,50.)],4.2,()) for x in (0.,10.,20.,30.)]
        spans=[('', 'tunnel',4.75,[(10.01,50.),(10.,0.)],[],[])]
        with (patch('pnw.seattle_places.freeway_data',return_value=data),
              patch('pnw.seattle_places.freeway_lines',return_value=lines)):
            [missing]=bundled_passages({0},spans)
        self.assertEqual(missing[1:4],('tunnel',4.75,lines[2][2]))
        self.assertEqual(missing[3].depth,2)

    def test_two_ramps_under_a_deck_reach_their_common_surface_exit(self):
        from pnw.seattle_places import SurfaceExit,underpass_approaches
        spans=[('', 'tunnel',2.9,[(0.,z),(40.,z)],[],[]) for z in (0.,10.)]
        spans.extend(('', 'tertiary',5.,[(x,-20.),(x,30.)],[],[]) for x in (20.,140.))
        end=(210.,5.)
        paths=[[(40.,0.),(93.,1.),(158.,2.),end],[(40.,10.),(125.,8.),end],[end,(250.,5.)]]
        lines=[('', 'motorway_link',pts,2.4,()) for pts in paths]
        data={'roads':[(i,'motorway_link',{}) for i in range(3)]}
        with (patch('pnw.regional_roads.available',return_value=True),
              patch('pnw.regional_roads.nearby',return_value=[]),
              patch('pnw.seattle_places.freeway_data',return_value=data),
              patch('pnw.seattle_places.freeway_lines',return_value=lines)):
            cuts=underpass_approaches(None,spans)
            self.assertEqual([cut[3] for cut in cuts],paths[:2])
            self.assertTrue(all(isinstance(cut[3],SurfaceExit) for cut in cuts))
            ordinary=underpass_approaches(None,spans[:-1])
            self.assertTrue(all(cut[3][-1]!=end for cut in ordinary))

    def test_short_bore_can_descend_along_bundled_lanes_before_a_bridge(self):
        from pnw.seattle_places import underpass_approaches
        spans=[('', 'tunnel',3.,[(0.,0.),(40.,0.)],[],[]),
               ('', 'motorway',6.,[(20.,-30.),(20.,30.)],[],[])]
        lines=[('', 'motorway_link',[(0.,0.),(-19.983,0.),(-40.,0.)],3.,()),
               ('', 'motorway_link',[(40.,0.),(80.,0.)],3.,())]
        data={'roads':[(1,'motorway_link',{}),(2,'motorway_link',{'bridge':'yes'})]}
        with (patch('pnw.regional_roads.available',return_value=True),
              patch('pnw.regional_roads.nearby',return_value=[]),
              patch('pnw.seattle_places.freeway_data',return_value=data),
              patch('pnw.seattle_places.freeway_lines',return_value=lines)):
            cuts=underpass_approaches(None,spans)
        # Exact intermediate nodes make both original ground edges
        # removable even though the connectivity index rounds to 10 cm.
        self.assertEqual([cut[3] for cut in cuts],[lines[0][2]])

    def test_generated_retaining_walls_stop_before_a_parallel_lane_merges(self):
        from pnw.seattle_places import underpass_approaches
        spans=[('', 'tunnel',w,[(0.,z),(40.,z)],[],[]) for z,w in ((0.,7.),(14.,3.))]
        spans.append(('', 'motorway',6.,[(20.,-30.),(20.,30.)],[],[]))
        lines=[('', 'motorway_link',[(40.,z),(60.,z),(100.,v)],w,())
               for z,v,w in ((0.,0.,7.),(14.,6.,3.))]
        data={'roads':[(i,'motorway_link',{}) for i in range(2)]}
        with (patch('pnw.regional_roads.available',return_value=True),
              patch('pnw.regional_roads.nearby',return_value=[]),
              patch('pnw.seattle_places.freeway_data',return_value=data),
              patch('pnw.seattle_places.freeway_lines',return_value=lines)):
            cuts=underpass_approaches(None,spans)
        self.assertEqual([cut[3][-1] for cut in cuts],[(60.,0.),(60.,14.)])

    def test_woodland_crowns_clear_the_road_and_reachable_bridge_decks(self):
        from pnw.carriageways import canopy_over_road,rectangle
        ground=lambda x,z:0.
        with patch('pnw.carriageways.footprints',return_value=[rectangle(0.,0.,0.,30.,4.)]):
            self.assertTrue(canopy_over_road(6.,15.,3.,12.,None,ground,None))
            self.assertFalse(canopy_over_road(8.,15.,3.,12.,None,ground,None))
        span=(1,'motorway',4.,(0.,0.),(0.,30.),30.,10.,0.)
        bridge=SimpleNamespace(cells={(0,0):[span]},fitted_span=lambda s,g:s)
        with patch('pnw.carriageways.footprints',return_value=[]):
            self.assertTrue(canopy_over_road(6.,15.,3.,12.,None,ground,bridge))
            self.assertFalse(canopy_over_road(6.,15.,3.,7.,None,ground,bridge))
            bridge.cells[0,0]=[(1,'tunnel',*span[2:])]
            bridge.tunnel_roofs={1:4.5}
            self.assertTrue(canopy_over_road(3.,15.,2.,8.,None,lambda *_:11.,bridge))
            self.assertFalse(canopy_over_road(3.,15.,2.,8.,None,lambda *_:16.,bridge))

    def test_mapped_tree_crowns_clear_road_in_near_and_far_meshes(self):
        import json,sqlite3,tempfile,zlib
        from pnw.carriageways import rectangle
        from pnw.regional_scenery import Neighborhood
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'trees.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                # Both trunks are outside the curb at x=24. Only the first
                # tree's crown reaches the roadway.
                for x in (25,35):
                    row=[x*10,200,0,'broadleaved','deciduous']
                    db.execute("INSERT INTO features VALUES(0,0,'tree',?)",
                               (zlib.compress(json.dumps(row).encode()),))
            road=rectangle(20.,0.,0.,50.,4.)
            with (patch('pnw.regional_scenery.database_path',return_value=path),
                  patch('pnw.carriageways.footprints',return_value=[road])):
                for near in (True,False):
                    neighborhood=Neighborhood()
                    try:
                        mesh=neighborhood.update(32.,24.,lambda x,z:0.,airborne=True,flight_local=near)
                        crown=[mesh[i] for i in range(0,len(mesh),7) if abs(mesh[i+6]-.515)<1e-5]
                        self.assertTrue(crown)
                        self.assertGreater(min(crown),29.)
                    finally:
                        neighborhood.close()

    def test_minimap_and_surface_checks_share_the_city_lane_index(self):
        from pnw.seattle_places import driving_lanes
        city=driving_lanes()
        corridor=driving_lanes(True)
        self.assertIs(driving_lanes(False),city)
        self.assertIs(driving_lanes(),city)
        self.assertIs(driving_lanes(True),corridor)

    def test_outer_flight_tile_keeps_divided_road_edges_after_filtering(self):
        import sqlite3
        import tempfile
        import zlib
        from pnw.regional_roads import SEGMENT
        from pnw.regional_scenery import Neighborhood

        # Narrow streets come first in the packed tile. Their omission must
        # preserve the freeway's index in both style and direction tables.
        segments=[SEGMENT.pack(100,k*10,300,k*10,24) for k in range(64)]
        segments.append(SEGMENT.pack(500,1200,1800,1200,80))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'scenery.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                for table,blob in [('road_tiles',b''.join(segments)),
                                   ('road_styles',bytes([1]*64+[16+3]))]:
                    db.execute(f'CREATE TABLE {table}(tx,tz,data)')
                    db.execute(f'INSERT INTO {table} VALUES(0,0,?)',(zlib.compress(blob),))
            with (patch('pnw.regional_scenery.database_path',return_value=path),
                  patch('pnw.regional_roads.motorway_edges',return_value={64:1})):
                neighborhood=Neighborhood()
                try:
                    mesh=neighborhood.update(256.,256.,lambda x,z:0.,airborne=True,flight_local=False)
                    paint=[mesh[i:i+7] for i in range(0,len(mesh),7) if abs(mesh[i+1]-.064)<1e-5]
                    self.assertTrue(any(abs(v[4]-.7)<1e-5 for v in paint))
                    self.assertTrue(any(abs(v[4]-.85)<1e-5 for v in paint))
                    self.assertTrue(all(7.5<abs(v[2]-120.)<8. for v in paint))
                finally:
                    neighborhood.close()

    def test_flight_filter_preserves_cut_and_bridge_stripe_centres(self):
        from array import array
        from pnw.native_geometry import FLIGHT_PAINT
        from pnw.regional_scenery import bridge_faces,mesh_writer
        ground=lambda *_:0.
        for kind in ('cut','motorway'):
            span=(0,kind,5.,(0.,0.),(0.,40.),40.,6.,.025)
            with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
                roads=BridgeRoads(ground)
            def paint(detail):
                mesh=array('f')
                with patch('pnw.seattle_places.passage_stripes',return_value=(2,0,False)), \
                     patch('pnw.seattle_places.bridge_stripes',return_value={0:(2,0,False)}):
                    bridge_faces(roads,[span],ground,mesh_writer(mesh),detail)
                return [mesh[i:i+7] for i in range(0,len(mesh),7)
                        if mesh[i+4]>.7 and mesh[i+1]>5. and mesh[i+1]<7.1]
            street=paint(None)
            flight=paint({(0,0)})
            self.assertEqual(len(street),len(flight))
            self.assertGreater(len(flight),12)
            for i in range(0,len(flight),6):
                a,b,c,_,_,d=flight[i:i+6]
                self.assertAlmostEqual(a[6],FLIGHT_PAINT)
                self.assertAlmostEqual(a[3],.275)
                self.assertAlmostEqual(c[3],.725)
                self.assertEqual(street[i][6],0.)
                for left,right,j,k in ((a,d,i,i+5),(b,c,i+1,i+2)):
                    for axis in range(3):
                        self.assertAlmostEqual(left[axis]+right[axis],street[j][axis]+street[k][axis],places=5)
                    self.assertAlmostEqual(abs(left[0]-right[0]),3*abs(street[j][0]-street[k][0]),places=5)

    def test_highway_crossing_uses_existing_cut_and_clears_lower_street(self):
        from pnw.seattle_places import highway_abutment_profile
        stations=range(0,121,10)
        old=[20.+5.8*math.sin(math.pi*d/120) for d in stations]
        spans=[(1,'motorway',6.,(d,0.),(d+10,0.),10.,a,(b-a)/10)
               for d,a,b in zip(stations,old,old[1:])]
        street=((30.,-20.),(30.,20.),3.)
        cells={(0,0):[street],(1,0):[street]}
        flat=list(highway_abutment_profile(spans,lambda x,z:12.,cells))
        self.assertTrue(all(abs(s[6]-20.)<1e-6 and abs(s[7])<1e-6 for s in flat))
        raised=list(highway_abutment_profile(spans,lambda x,z:16.5,cells))
        self.assertGreaterEqual(raised[3][6],16.5+5.8)
        self.assertAlmostEqual(raised[0][6],20.)
        self.assertAlmostEqual(raised[-1][6]+raised[-1][5]*raised[-1][7],20.)

    def test_survey_street_removes_short_hump_and_preserves_grade_and_bank(self):
        from pnw.portal_terrain import fit_approaches
        size=65
        def grade(x,z):return 15.+z*.12+x*.02
        data=[grade(x,z) for z in range(size) for x in range(size)]
        for z in range(31,34):
            for x in range(25,40):data[z*size+x]+=3.
        data[20*size+32]=-999999.
        road=((32.,8.),(32.,56.),5.)
        fit_approaches(data,size,1.,0.,0.,(),streets=(road,))
        for z in range(12,54):
            for x in range(28,37):
                if (x,z)!=(32,20):self.assertAlmostEqual(data[z*size+x],grade(x,z))
        self.assertEqual(data[20*size+32],-999999.)
        self.assertEqual(data[32*size+25],grade(25,32)+3.)

    def test_interurban_bend_keeps_both_shoulders_on_the_road_bench(self):
        from pnw.lowland_mesh import installed_mesh
        if not installed_mesh().is_file():
            self.skipTest("requires the locally baked Seattle–Tacoma mesh")
        from geometry import HeightField,Vec
        from pnw.lowland_mesh import LowlandMesh
        from pnw.terrain import layout,location
        step=layout('sound')[2]
        parent=HeightField(241,289,Vec(-120*step,0.,-144*step),step,step,[0.]*(241*289))
        ground=LowlandMesh(parent)
        # Four lanes on Interurban Avenue S below the bluff along the Green River.
        x,z=location('sound',47.466521,-122.250817)
        def across(distance):
            return ground.sample(x+.58*distance,z+.815*distance)
        self.assertLess(abs(across(7.8)-across(-7.8)),.9)
        self.assertGreater(abs(across(60)-across(-60)),8.)

    def test_bake_fits_parallel_roads_of_different_widths_on_a_hill(self):
        # Synthetic survey in local metres. Both streets climb the hillside.
        try:
            import numpy as np
            from scipy.interpolate import LinearNDInterpolator
            from osgeo import gdal
        except ImportError:
            self.skipTest("road baker needs GDAL, NumPy and SciPy")
        with patch.object(sys,'path',[str(pocket/'tools'),*sys.path]):
            from bake_lowland_mesh import refine_road_grades
        # Interior road benches on different shelves, well clear of the
        # perimeter where the terrain must meet the coarser parent mesh.
        z,x=np.mgrid[:401,:401]
        survey=20.+11./(1.+np.exp(-(x-192)/1.7))+.14*z
        coarse=np.s_[::16,::16]
        nodes=np.column_stack((4*x[coarse].ravel(),4*z[coarse].ravel(),
                               np.rint(10*survey[coarse].ravel()))).astype(int)
        roads=[((184.,178.),(184.,222.),3.),((204.,178.),(204.,222.),7.)]
        reference=refine_road_grades(nodes,roads,survey,0.,0.,1.)
        ox,oz=-1000.,2600.
        shifted=[((x+ox,z+oz),(u+ox,v+oz),width) for (x,z),(u,v),width in roads]
        duplicates=[(b,a,width) for a,b,width in shifted]
        translated=refine_road_grades(nodes,shifted+duplicates,survey,ox,oz,1.)
        np.testing.assert_array_equal(reference,translated)
        field=LinearNDInterpolator(reference[:,:2],reference[:,2]*.1)
        def height(x,z):return field(4*x,4*z)
        for (cx,_),_,width in roads:
            for cz in (188.,200.,213.):
                self.assertLess(abs(height(cx+width,cz)-height(cx-width,cz)),2*width*.08)
            self.assertAlmostEqual(height(cx,216.)-height(cx,184.),32*.14,delta=.4)
            self.assertAlmostEqual(height(cx,200.),survey[200,int(cx)],delta=1.3)
        self.assertAlmostEqual(height(0.,32.),survey[32,0],delta=.06)

    def test_baked_freeway_grades_across_and_along_the_carriageway(self):
        from pnw.lowland_mesh import installed_mesh
        if not installed_mesh().is_file():
            self.skipTest("requires the locally baked Seattle–Tacoma mesh")
        from geometry import HeightField,Vec
        from pnw.lowland_mesh import LowlandMesh
        from pnw.terrain import layout,location
        step=layout('sound')[2]
        parent=HeightField(241,289,Vec(-120*step,0.,-144*step),step,step,[0.]*(241*289))
        ground=LowlandMesh(parent)
        # Directed tangents and half-widths at the Tacoma Spur bank and the
        # downtown I-5 approach where the ground road meets the covered deck.
        sites=[(47.253065,-122.436198,.20051,-.97969,4.2),
               (47.608602,-122.330757,-.28752,.95778,7.8)]
        for lat,lon,dx,dz,width in sites:
            with self.subTest(lat=lat,lon=lon):
                x,z=location('sound',lat,lon)
                def level(along,cross):
                    return ground.sample(x+along*dx+cross*dz,z+along*dz-cross*dx)
                self.assertLess(abs(level(0,width)-level(0,-width)),.08*2*width)
                self.assertLess(abs(level(4,0)-level(-4,0)),.13*8)

    def test_planar_survey_road_simplifies_and_curved_faces_track_ground(self):
        from geometry import Vec
        from pnw.elevation import surface
        from pnw.seattle_places import pavement_faces
        from pnw.stream_ground import SurveyWindow
        from dataclasses import replace
        size=17
        values=tuple(8.+.1*z-.02*x for z in range(size) for x in range(size))
        field=SurveyWindow(size,size,Vec(-9,0,70),1,1,values)
        road=[(-7.2,73.),(5.,74.5),(4.,82.2),(-7.8,81.)]
        self.assertEqual(pavement_faces(road,field),[road])
        ridge=list(values)
        ridge[8*size+8]+=1.
        field=replace(field,values=tuple(ridge))
        faces=pavement_faces(road,field)
        self.assertGreater(len(faces),1)
        def area(points):
            return abs(sum(x*v-u*z for (x,z),(u,v) in zip(points,points[1:]+points[:1])))/2
        self.assertAlmostEqual(sum(map(area,faces)),area(road))
        for face in faces:
            for a,b in zip(face[1:],face[2:]):
                tri=(face[0],a,b)
                x,z=(sum(coords)/3 for coords in zip(*tri))
                h=sum(surface(field,*p) for p in tri)/3
                self.assertAlmostEqual(h,surface(field,x,z),delta=.008)

    def test_overlapping_approaches_share_one_curve_without_shortening_a_crossing_walk(self):
        from pnw.seattle_places import divide_approaches
        curve=[(16.,1.),(38.,9.),(55.,24.)]
        west=('', 'motorway',6.,[(-10.,0.),(0.,0.)],[],curve.copy())
        east=('', 'motorway',6.,[(72.,45.),(87.,60.)],curve[::-1],[])
        walk=('', 'footway',1.5,[(73.,45.),(88.,60.)],curve[::-1],[])
        sideways=('', 'secondary',3.,[(38.,-60.),(38.,-40.)],[],[(38.,-15.),curve[1],(38.,25.)])
        divide_approaches([west,east,walk,sideways])
        self.assertEqual(west[-1],curve[:2])
        self.assertEqual(east[-2],curve[:0:-1])
        self.assertEqual(walk[-2],curve[::-1])
        self.assertEqual(len(sideways[-1]),3)

    def test_legacy_bridge_approach_leaves_the_last_surface_leg_into_a_junction_open(self):
        import json,sqlite3,zlib
        from pnw.seattle_places import clip_traffic_approaches
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE traffic_cells(tx,tz,way)')
        db.execute('CREATE TABLE traffic_paths(way,points)')
        for way,line in enumerate(([(1,1),(10,1),(20,1),(30,1)],[(20,1),(20,15)],[(10,-1),(10,3)])):
            db.execute('INSERT INTO traffic_paths VALUES(?,?)',(way,zlib.compress(json.dumps(line).encode())))
            db.execute('INSERT INTO traffic_cells VALUES(0,0,?)',(way,))
        extension=[(10,1),(20,1),(30,1)]
        approaches={11:([],extension.copy()),12:([],extension.copy())}
        clip_traffic_approaches(db,approaches,[(11,'motorway_link',[(0,1),(1,1)]),(12,'footway',[(0,1),(1,1)])])
        self.assertEqual(approaches[11][1],extension[:1])
        self.assertEqual(approaches[12][1],extension)

    def test_divided_surface_road_edges_follow_traffic_direction(self):
        from pnw import regional_roads,traffic
        routes=[(1,traffic.make_route([(10,10),(10,100)],lane_count=2,decks={},motorway=True)),
                (2,traffic.make_route([(20,100),(20,10)],lane_count=2,decks={},motorway=True))]
        routes.extend([(3,traffic.make_route([(80,10),(80,100)],lane_count=3,decks={})),
                       (4,traffic.make_route([(67,100),(67,10)],lane_count=3,decks={})),
                       (5,traffic.make_route([(140,10),(140,100)],lane_count=3,decks={}))])
        segments=[(x,10,0,90,8100,4) for x in (10,20,30,80,67,140)]
        self.addCleanup(regional_roads.motorway_edges.cache_clear)
        with (patch.object(traffic,'traffic_tile',return_value=routes),
              patch.object(regional_roads,'tile',return_value=segments)):
            self.assertEqual(regional_roads.motorway_edges(None,0,0),{0:1,1:-1,3:1,4:-1})

    def test_airport_pavement_has_one_owner_across_cell_boundaries(self):
        from pnw.regional_scenery import airport_road_index,airport_road_quads
        # The middle quad crosses x=0 with its midpoint exactly on the boundary.
        roads=[('Airport', 'access', ((-24,8),(24,8)), 2, ())]
        for cache in (airport_road_index,airport_road_quads):
            cache.cache_clear()
            self.addCleanup(cache.cache_clear)
        with patch('pnw.seattle_places.street_lines', return_value=roads):
            west=airport_road_quads(-1,0)
            east=airport_road_quads(0,0)
            self.assertEqual([q[0][0] for q in west],[-24])
            self.assertEqual([q[0][0] for q in east],[-8,8])
            self.assertEqual(west[-1][1:3],(east[0][0],east[0][3]))
            self.assertEqual(airport_road_quads(0,1),())

    def test_pavement_crosses_an_embedded_survey_ridge(self):
        from geometry import HeightField,Vec
        from pnw.elevation import surface
        from pnw.survey_ground import SurveyGround
        from pnw.seattle_places import pavement_faces
        child=HeightField(3,3,Vec(2,0,2),1,2,(0,0,0,0,12,0,0,0,0),'meters')
        parent=SurveyGround(2,2,Vec(0,0,0),10,10,(0,0,0,0),'meters',survey=child)
        faces=pavement_faces([(1,3),(6,3),(6,5),(1,5)],parent)
        self.assertIn((3,4),[p for face in faces for p in face])
        area=0.
        for face in faces:
            for b,c in zip(face[1:],face[2:]):
                a=face[0]
                area+=abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/2
                x,z=(sum(axis)/3 for axis in zip(a,b,c))
                self.assertAlmostEqual(surface(parent,x,z),sum(surface(parent,*p) for p in (a,b,c))/3)
        self.assertAlmostEqual(area,10.)

    def test_shared_tile_keeps_roof_and_wall_contacts_after_crossing(self):
        from array import array
        roof=array('f',(v for x,z in ((0,0),(8,0),(0,8)) for v in (x,3.,z,.3,.3,.3,0.)))
        tile=StreetObstacles(roof,3)
        tile.add_wall(0,0,0,8,0,3)
        for _ in range(2):
            neighborhood=StreetObstacles([],0)
            neighborhood.include(tile)
            self.assertEqual(neighborhood.roof_height(1,1),3)
            self.assertIsNotNone(neighborhood.contact(.1,1,1,.3))
            neighborhood.add_wall(4,0,4,8,0,3)
            self.assertIsNone(tile.contact(4.1,1,1,.3))

    def test_elliott_way_width_follows_the_mapped_lane_count(self):
        from pnw.seattle_places import street_lines
        widths={width for name,_,_,width,_ in street_lines('seattle') if name=='Elliott Way'}
        self.assertAlmostEqual(min(widths),3.95)
        self.assertNotIn(8.,widths)

    def test_yard_streams_long_siding_from_its_far_end(self):
        from pnw.street_furniture import inventory,nearby
        from pnw.terrain import location
        self.assertTrue(inventory()['yard_outlines'])
        x,z=location('sound',47.5815,-122.3385)
        rails=[row for row in nearby(x,z,300) if row[0]=='siding' and math.dist(row[1:3],row[-2:])>800]
        self.assertTrue(rails)
        for rail in rails:self.assertIn(rail,nearby(*rail[-2:],10))

    def test_shoreline_can_preview_a_level_bridge_entry_without_moving(self):
        span=(5,'motorway',4.,(0.,0.),(0.,50.),50.,.055,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(lambda x,z:0.)
        roads.sample(0.,-1.,0.,update=True)
        self.assertIsNone(roads.reachable_deck(0.,25.,0.))
        support=roads.reachable_deck(0.,1.,0.,preferred=5)
        self.assertEqual(support,(5,.055))
        self.assertEqual((roads.deck,roads.last_position),(None,(0.,-1.)))
        self.assertTrue(roads.move_supported(0.,1.,0.,1.,5))
        self.assertEqual(roads.deck,5)

    def test_bridge_fork_connects_to_ground_in_adjacent_tile_only_at_endpoints(self):
        from pnw.seattle_places import regional_ground_joins
        segments=[(512.,16.,12.,0.,144.,4.)]
        with patch('pnw.regional_roads.tile',side_effect=lambda _,i,j: segments if (i,j)==(1,0) else []):
            self.assertEqual(regional_ground_joins([(512.,16.),(524.,16.),(517.,16.)],Path('.')),
                             {(512.,16.),(524.,16.)})

    def test_side_street_ending_on_rounded_deck_node_does_not_lift_the_bridge(self):
        from pnw.seattle_places import clear_crossing_lanes
        spans=[(7,'tertiary',4.,(x,.02),(x+10,.02),10.,.1,0.) for x in range(0,101,10)]
        access=((50.,0.),(53.,30.),3.)
        self.assertEqual(list(clear_crossing_lanes(spans,{(1,0):[access]},lambda *_:0.,0.,110.)),spans)
        transverse=((50.,-1.),(53.,30.),3.)
        fitted=list(clear_crossing_lanes(spans,{(1,0):[transverse]},lambda *_:0.,0.,110.))
        self.assertGreaterEqual(fitted[5][6],5.8)

    def test_adjacent_bores_do_not_restore_shoulders_at_the_tightest_point(self):
        from pnw.seattle_places import MEDIAN_ALLOWANCE
        spans=[(0,'tunnel',8.45,(0.,0.),(0.,8.),8.,0.,0.),
               (1,'tunnel',2.9,(8.85,4.),(8.85,12.),8.,0.,0.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(lambda *_:0.)
        for row,side in zip(spans,(1,-1)):
            self.assertAlmostEqual(roads.driving_width(row,4.,side),row[2]-MEDIAN_ALLOWANCE)
            self.assertEqual(roads.driving_width(row,4.,-side),row[2])

    def test_tunnel_under_open_freeway_cut_keeps_its_roof_below_pavement(self):
        ways=[]
        spans=[]
        for i,(kind,width) in enumerate((('tunnel',3.),('cut',8.45))):
            points=[(x,0.) if not i else (0.,x) for x in range(-160,161,8)]
            ways.append(('',kind,width,points,[],[]))
            spans.extend((i,kind,width,a,b,8.,-6.,0.) for a,b in zip(points,points[1:]))
        ground=lambda *_:0.
        with (patch('pnw.seattle_places.overpasses',return_value=ways),
              patch('pnw.seattle_places.bridge_spans',return_value=spans)):
            roads=BridgeRoads(ground)
        roads.fix_passage_profiles({})
        for survey in (ground,lambda x,z:2. if abs(z)>100 else 0.):
            upper=roads.fitted_span(roads.regional_spans[1][20],survey)
            lower=[roads.fitted_span(r,survey) for r in roads.regional_spans[0]]
            self.assertLessEqual(max(abs(r[7]) for r in lower),.15)
            for r in lower[18:23]:
                self.assertGreaterEqual(upper[6]-r[6],5.55)
            self.assertEqual(lower[0][6],0.)
            self.assertAlmostEqual(lower[-1][6]+lower[-1][7]*8.,0.)

    def test_crossing_uses_full_approach_before_pinching_the_grade(self):
        from pnw.seattle_places import clear_crossing_lanes
        spans=[(7,'secondary',4.,(x,0.),(x+10,0.),10.,0.,0.) for x in range(0,100,10)]
        street=((41.,-20.),(41.,20.),4.)
        rows=list(clear_crossing_lanes(spans,{(1,0):[street]},lambda *_:0.,0.,100.))
        self.assertLess(max(abs(r[7]) for r in rows),.16)
        self.assertAlmostEqual(next(r[6] for r in rows if r[3]==(37.,0.)),5.8)
        self.assertEqual(rows[0][6],0.)
        self.assertAlmostEqual(rows[-1][6]+rows[-1][7]*rows[-1][5],0.)

    def test_bridge_keeps_clearance_over_all_lower_lanes_and_meets_its_ends(self):
        from pnw.seattle_places import clear_crossing_lanes
        spans=[(7,'secondary',4.,(x,0.),(x+10,0.),10.,.1,0.) for x in range(0,101,10)]
        freeway=((54.,-32.),(54.,32.),11.)
        clearance=list(clear_crossing_lanes(spans,{(1,0):[freeway]},lambda *_:0.,0.,110.))
        for x in (43.,54.,65.):
            *_,y,slope=clearance[int(x//10)]
            self.assertGreaterEqual(y+(x%10)*slope,5.8)
        self.assertEqual(clearance[0][6],.1)
        self.assertAlmostEqual(clearance[-1][6]+10*clearance[-1][7],.1)
        self.assertEqual(list(clear_crossing_lanes(spans,{(1,0):[freeway]},lambda *_:0.,60.,110.)),spans)

    def test_streamed_survey_preserves_crossing_clearance_between_abutments(self):
        from pnw.seattle_places import BridgeRoads,clear_crossing_lanes
        spans=[(7,'residential',3.5,(x,0.),(x+10,0.),10.,6.,0.) for x in range(0,100,10)]
        highway=((55.,-30.),(55.,30.),7.)
        def regional_spans(height,*,crossing_supports):
            return clear_crossing_lanes(spans,{(1,0):[highway]},height,0.,100.,crossing_supports)
        with patch('pnw.seattle_places.bridge_spans',side_effect=regional_spans):
            roads=BridgeRoads(lambda *_:0.)
        for rise in (8.,12.):
            # The live terrain between the two abutments has risen more
            # than either end since the original bridge mesh was prepared.
            def survey(x,z):return 20.+.02*x+(rise if 48.<=x<=62. else 0.)
            fitted=[roads.fitted_span(span,survey) for span in roads.regional_spans[7]]
            self.assertAlmostEqual(fitted[0][6],26.)
            self.assertAlmostEqual(fitted[-1][6]+10.*fitted[-1][7],28.)
            for a,b in zip(fitted,fitted[1:]):
                self.assertAlmostEqual(a[6]+a[5]*a[7],b[6])
            for x in (48.,55.,62.):
                row=next(r for r in fitted if r[3][0]<=x<=r[4][0])
                self.assertGreaterEqual(row[6]+(x-row[3][0])*row[7],survey(55.,0.)+5.8-1e-7)

    def test_low_midspan_does_not_capture_walker_below_it(self):
        spans=[(1,'motorway',4.,(0,0),(0,10),10.,0.,.07),
               (1,'motorway',4.,(0,10),(0,30),20.,.7,0.),
               (1,'motorway',4.,(0,30),(0,40),10.,.7,-.07)]
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(lambda x,z:0.)
        for x in range(-8,9):
            self.assertEqual(roads.sample(x,20,0.,True),0.)
        for z in range(21):y=roads.sample(0,z,0.,True)
        self.assertAlmostEqual(y,.7)

    def test_unattended_drive_detects_a_missed_deck_and_allows_an_underpass(self):
        from integration.road_trip import wrong_road_level
        from pnw.road_autopilot import RouteDriver
        ground=lambda *_:0.
        span=(5,'motorway',6.,(0.,0.),(0.,60.),60.,5.8,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(ground)
        car=SimpleNamespace(x=1.4,z=30.,heading=0.,actor_kind=14,bridge_roads=roads)
        car.autopilot=RouteDriver([span[3],span[4]],car.x,car.z,0.,20.)
        self.assertEqual(wrong_road_level(car,ground,ground)['height_error_m'],-5.8)
        roads.deck=5
        self.assertIsNone(wrong_road_level(car,ground,lambda *_:5.8))
        roads.deck=None
        car.autopilot=RouteDriver([(-30.,30.),(30.,30.)],car.x,car.z,math.pi/2,20.)
        self.assertIsNone(wrong_road_level(car,ground,ground))

    def test_single_step_can_cross_a_grounded_bridge_seam_in_an_outer_lane(self):
        # The seam is reachable at the tire track. A full highway-speed step
        # lands beyond it, already more than a metre above the ground below.
        ground=lambda x,z: .6 if x>3. else 0.
        rows=[(5,'motorway',7.8,(0.,0.),(0.,12.),12.,.055,.5),
              (5,'motorway',7.8,(0.,12.),(0.,24.),12.,6.055,-.5)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            for outside,inside,far in ((-.4,2.8,26.),(24.4,21.2,-2.)):
                roads=BridgeRoads(lambda *_:0.,ground)
                self.assertTrue(roads.move_supported(-5.4,outside,0.,1.))
                self.assertTrue(roads.move_supported(-5.4,inside,0.,1.,5))
                self.assertEqual(roads.deck,5)
                self.assertGreater(roads.last_height,1.)
                self.assertTrue(roads.move_supported(-5.4,24.-inside,0.,1.,5))
                self.assertTrue(roads.move_supported(-5.4,far,0.,1.))
                self.assertIsNone(roads.deck)
            # A lower lane can pass along the same alignment. It must not
            # acquire the deck if its elevation differs at the actual seam.
            lower=lambda x,z:-4. if 4.<x<6. else 0.
            roads=BridgeRoads(lambda *_:0.,lower)
            for z in (-.2,1.4):
                self.assertTrue(roads.move_supported(5.,z,-4.,1.,5))
                self.assertIsNone(roads.deck)
            roads=BridgeRoads(lambda *_:0.,ground)
            for x in (-12.,-4.,4.,12.):
                self.assertTrue(roads.move_supported(x,12.,ground(x,12.),1.))
                self.assertIsNone(roads.deck)

    def test_entry_deck_meets_sloping_pavement_across_its_width(self):
        from pnw.seattle_places import bridge_sections
        terrain=lambda x,z:.035*x
        span=(5,'motorway_link',2.4,(0.,0.),(0.,10.),10.,.055,.06)
        faces=[]
        bridge_sections([span],terrain,lambda vertices,*_:faces.append(vertices),lambda *args,**kwargs:None,{}.get)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(terrain)
        for x,y,z in (faces[0][0],faces[0][-1]):
            self.assertAlmostEqual(y,terrain(x,z)+.055)
            self.assertAlmostEqual(roads.sample(x,z,terrain(x,z),True),y)
            self.assertAlmostEqual(roads.lane_height(x,z,0.,terrain(x,z),5),y)

    def test_full_width_of_a_bridge_transitions_to_a_cross_sloping_road(self):
        from pnw.seattle_places import bridge_sections
        base=lambda x,z:0.
        ground=lambda x,z:.4*x
        spans=[(5,'motorway',6.,(0.,z),(0.,z+12.),12.,.055,0.) for z in (0.,12.,24.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(base,ground)
        faces=[]
        bridge_sections(spans,ground,lambda points,color,material=0.:faces.append((points,material)),
                        lambda *a,**kw:None,{}.get,roads=roads)
        asphalt=[face for face,material in faces if material==.249]
        for x,y,z in asphalt[0]+asphalt[-1]:
            if z in (0.,36.):self.assertAlmostEqual(y,ground(x,z)+.055)
        for x in (-5.,0.,5.):
            roads.deck=roads.last_position=roads.last_height=None
            for z in (-.1,.1,12.,24.,35.9,36.1):
                self.assertTrue(roads.move_supported(x,z,ground(x,z),.55))
                if 0.<z<36.:
                    self.assertEqual(roads.deck,5)
                    self.assertAlmostEqual(roads.last_height,roads.lane_height(x,z,0.,ground(x,z),5))
                else:self.assertIsNone(roads.deck)
            self.assertLess(abs(roads.lane_height(x,18.,0.,ground(x,18.),5)),.31)

    def test_bridge_uses_surveyed_abutments_for_mesh_driver_and_traffic(self):
        flat=lambda x,z:0.
        surveyed=lambda x,z:32.+.05*z+.1*x
        spans=[(1,'motorway',4.,(0,0),(0,20),20.,.055,.25),
               (1,'motorway',4.,(0,20),(0,40),20.,5.055,-.25)]
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(flat,surveyed)
        mesh=[roads.fitted_span(span,surveyed) for span in spans]
        self.assertAlmostEqual(mesh[0][6],surveyed(0,0)+.055)
        for z in range(41):
            _,_,_,a,_,_,y,grade=mesh[int(z>=20)]
            expected=y+(z-a[1])*grade
            self.assertAlmostEqual(roads.sample(0,z,surveyed(0,z),True),expected)
            self.assertAlmostEqual(roads.lane_height(0,z,0,surveyed(0,z),1),expected)
            self.assertEqual(roads.lane_height(0,z,0,surveyed(0,z),-1),surveyed(0,z))

    def test_long_deck_does_not_move_when_a_distant_shore_streams_out(self):
        spans=[(1,'motorway',7.,(0,z),(0,z+10),10.,16.,0.) for z in range(0,2200,10)]
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(lambda x,z:0.)
        for west,east in ((-8.,0.),(0.,3.),(0.,0.)):
            def survey(x,z):return west if z==0 else east if z==2200 else 0.
            mesh=[roads.fitted_span(span,survey) for span in spans]
            self.assertAlmostEqual(mesh[0][6],16.+west)
            self.assertAlmostEqual(mesh[-1][6]+10*mesh[-1][7],16.+east)
            for a,b in zip(mesh,mesh[1:]):
                self.assertAlmostEqual(a[6]+10*a[7],b[6])
                self.assertLess(abs(a[7]),.05)
            for i in (45,110,175):
                self.assertAlmostEqual(mesh[i][6],16.)
                self.assertAlmostEqual(roads.lane_height(0,i*10,0,0.,1,survey=survey),16.)

    def test_wheels_reuse_the_deck_fit_until_the_survey_changes(self):
        span=(5,'motorway_link',2.4,(0.,0.),(0.,10.),10.,.055,.06)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(lambda x,z:0.)
        with patch.object(roads,'fitted_span',wraps=roads.fitted_span) as fit:
            for level in (2.,9.):
                survey=lambda x,z:level
                for z in (2.,5.,8.):
                    self.assertAlmostEqual(roads.lane_height(0,z,0.,level,5,survey=survey),
                                           level+.055+.06*z)
            self.assertEqual(fit.call_count,2)

    def test_irrelevant_bridge_spans_skip_survey_lookups(self):
        span=(1,'motorway',4.,(0,0),(0,20),20.,.055,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(lambda x,z:0.)
        with patch.object(roads,'live_height',side_effect=AssertionError('unneeded survey lookup')):
            self.assertEqual(roads.lane_height(0,10,math.pi/2,12.),12.)
            self.assertEqual(roads.lane_height(12,10,0.,12.),12.)
            self.assertEqual(roads.lane_height(0,10,0.,12.,2),12.)

    def test_tunnel_keeps_its_portals_and_level_floor_across_the_hillside(self):
        from pnw.seattle_places import passage_profile,bridge_sections
        stations=[0.,20.,50.,100.,140.]
        heights=passage_profile(stations,[3.,0.,19.,-3.,4.])
        self.assertEqual((heights[0],heights[-1]),(3.,4.))
        for a,b,y,h in zip(stations,stations[1:],heights,heights[1:]):
            self.assertLessEqual(abs(h-y),.085*(b-a)+1e-9)
        ground=lambda x,z:10.+x*.5
        span=(3,'tunnel',4.,(0.,0.),(0.,20.),20.,4.,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
            roads=BridgeRoads(ground)
        faces=[]
        bridge_sections([span],ground,lambda vertices,*_:faces.append(vertices),lambda *args:None,{}.get)
        roads.deck=3
        for x,y,z in faces[0]:
            self.assertEqual(y,4.)
            self.assertEqual(roads.sample(x,z,ground(x,z)),y)
            self.assertEqual(roads.lane_height(x,z,0.,ground(x,z),3),y)

    def test_leaves_ground_level_bridge_at_abutment_before_steep_approach(self):
        for direction in (1,-1):
            ground=lambda x,z:max(0.,abs(z)-10.)*.4
            span=(0,'primary',4.,(0.,-10.),(0.,10.),20.,.055,0.)
            with patch('pnw.seattle_places.bridge_spans',return_value=[span]):
                roads=BridgeRoads(ground)
            roads.deck,roads.last_height,roads.last_position=0,.055,(1.,direction*9.9)
            for d in range(1,7):
                z=direction*(10+d*.7)
                self.assertTrue(roads.move_supported(1.,z,ground(1.,z),1.))
                self.assertIsNone(roads.deck)

    def test_short_steep_spans_do_not_hold_a_car_past_the_abutment(self):
        ground=lambda *_:0.
        for sign in (-1,1):
            rows=[(0,'motorway',9.,(0.,sign*a),(0.,sign*b),b-a,y,-.18)
                  for a,b,y in ((0.,8.,2.575),(8.,14.,1.135))]
            with patch('pnw.seattle_places.bridge_spans',return_value=rows):
                roads=BridgeRoads(ground)
            roads.deck,roads.last_height,roads.last_position=0,.055,(1.,14.*sign)
            for step in range(1,14):
                self.assertTrue(roads.move_supported(1.,sign*(14.+step/4.),0.,1.))
                self.assertIsNone(roads.deck)

    def test_outer_lanes_have_continuous_pavement_at_a_divided_bridge_fork(self):
        from array import array
        from pnw.regional_scenery import bridge_faces,mesh_writer
        from pnw.vehicle_impact import vehicle_wall_contacts
        ground=lambda *_:0.
        for reverse,shared in ((False,False),(True,False),(False,True),(True,True)):
            def span(owner,kind,half,a,b):
                if reverse:a,b=b,a
                return owner,kind,half,a,b,math.dist(a,b),8.,0.
            node=(0.,0.)
            outer=7.2 if shared else 5.4
            rows=[span(3,'motorway',outer+2.35,(0.,-40.),node)]
            intervals=((0.,10.),(10.,20.),(20.,40.),(40.,90.))
            for side in (-1,1):
                half=7.75 if shared and side<0 else 4.15
                rows.extend(span(5+side,'motorway_link',half,(side*.1*a,a),(side*.1*b,b))
                            for a,b in (intervals[::-1] if reverse else intervals))
            with patch('pnw.seattle_places.bridge_spans',return_value=rows):
                roads=BridgeRoads(ground)
            mesh=array('f')
            bridge_faces(roads,rows,ground,mesh_writer(mesh))
            walls=StreetObstacles(mesh,len(mesh)//7)
            for side in (-1,1):
                roads.deck,roads.last_height,roads.last_position=3,8.,(side*outer,-2.)
                for i in range(100):
                    z=-2.+i*.32
                    x=side*(outer+max(0.,z)*.03)
                    self.assertTrue(roads.move_supported(x,z,0.,1.,5+side))
                    self.assertAlmostEqual(roads.last_height,8.)
                    self.assertAlmostEqual(walls.top_surface(walls.pavement,x,z),8.,msg=(reverse,side,x,z))
                    self.assertFalse(any(vehicle_wall_contacts(18,x,z,8.75,0.,1.,[walls])))
                self.assertEqual(roads.deck,5+side)

    def test_surface_split_keeps_a_climbing_ramps_rail_out_of_the_descending_lane(self):
        from array import array
        from pnw.regional_scenery import bridge_faces,mesh_writer
        from pnw.vehicle_impact import vehicle_wall_contacts
        ground=lambda *_:0.
        for reverse in (False,True):
            # Only the outgoing arms are elevated. A new survey puts their
            # far landings on opposite sides of a hill.
            rows=[]
            for owner,half,side in ((1,2.7,1),(2,6.,0)):
                path=[(side*min(.4*z,7.+.05*z),float(z)) for z in range(0,81,10)]
                if reverse:path.reverse()
                def level(z):return 10.+min(4.,.2*z,.2*(80.-z))
                for a,b in zip(path,path[1:]):
                    run=math.dist(a,b)
                    rows.append((owner,'motorway_link',half,a,b,run,level(a[1]),(level(b[1])-level(a[1]))/run))
            with patch('pnw.seattle_places.bridge_spans',return_value=rows):
                roads=BridgeRoads(ground)
            survey=lambda x,z:(9.*x/11.-5.)*z/80.
            mesh=array('f')
            bridge_faces(roads,rows,survey,mesh_writer(mesh))
            walls=StreetObstacles(mesh,len(mesh)//7)
            for z in range(3,26):
                y=roads.lane_height(1.5,z,0.,0.,2,survey=survey)
                self.assertFalse(any(vehicle_wall_contacts(10,1.5,z,y+.75,0.,1.,[walls])),(reverse,z))
            for owner,x in ((1,11.),(2,0.)):
                self.assertAlmostEqual(roads.lane_height(x,80.,0.,0.,owner,survey=survey),10.+survey(x,80.))
                for row in roads.regional_spans[owner]:
                    self.assertLessEqual(abs(roads.fitted_span(row,survey)[7]),.085001)

    def test_diverging_bridge_grades_share_pavement_until_the_split(self):
        from array import array
        from pnw.regional_scenery import bridge_faces,mesh_writer
        from pnw.vehicle_impact import vehicle_wall_contacts
        ground=lambda x,z:0.
        survey=lambda x,z:.03*x
        for reverse in (False,True):
            rows=[]
            for owner,half,side,slope,stations in (
                    (1,5.95,0.,0.,[-30.,0.]),
                    (2,2.9,0.,.05,range(0,121,6)),
                    (3,2.9,.12,-.045,range(0,121,6))):
                order=list(reversed(stations)) if reverse else stations
                for start,end in zip(order,order[1:]):
                    a,b=(start*side,start),(end*side,end)
                    length=math.dist(a,b)
                    rows.append((owner,'motorway_link',half,a,b,length,12.+slope*start,slope*(end-start)/length))
            with patch('pnw.seattle_places.bridge_spans',return_value=rows):
                roads=BridgeRoads(ground)
            mesh=array('f')
            bridge_faces(roads,rows,survey,mesh_writer(mesh))
            walls=StreetObstacles(mesh,len(mesh)//7)
            for deck,side in ((2,0.),(3,.12)):
                yaw=math.atan(side)
                for z in range(6,45):
                    x=z*side
                    y=roads.lane_height(x,z,yaw,survey(x,z),deck,survey=survey)
                    self.assertAlmostEqual(y,walls.top_surface(walls.pavement,x,z),delta=.09)
                    self.assertFalse(any(vehicle_wall_contacts(10,x,z,y+.75,math.sin(yaw),math.cos(yaw),[walls])))
                # The far abutments still match their independently surveyed grades.
                end=120.
                expected=12.+end*(.05 if deck==2 else -.045)+survey(side*end,end)
                self.assertAlmostEqual(roads.lane_height(side*end,end,yaw,0.,deck,survey=survey),expected)

    def test_staggered_portal_trim_stays_out_of_adjacent_lanes(self):
        from array import array
        from pnw.regional_scenery import bridge_faces,mesh_writer
        ground=lambda *_:0.
        bore=(0,'tunnel',3.,(0.,0.),(0.,40.),40.,0.,0.)
        for height,blocked in ((0.,False),(8.,True)):
            peer=(1,'tunnel',5.,(7.,0.),(7.,38.),38.,height,0.)
            with patch('pnw.seattle_places.bridge_spans',return_value=[bore,peer]):
                roads=BridgeRoads(ground)
            mesh=array('f')
            bridge_faces(roads,[bore],ground,mesh_writer(mesh))
            walls=StreetObstacles(mesh,len(mesh)//7)
            self.assertEqual(walls.contact(3.33,40.05,1.,.12) is not None,blocked)
            self.assertIsNotNone(walls.contact(-3.33,40.05,1.,.12))

    def test_open_cut_retaining_wall_ends_at_the_bank_height(self):
        from array import array
        from pnw.regional_scenery import bridge_faces,mesh_writer
        ground=lambda x,z:z/10.
        rows=[(0,'cut',4.,(0.,0.),(0.,40.),40.,0.,0.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(ground)
        mesh=array('f')
        bridge_faces(roads,rows,ground,mesh_writer(mesh))
        walls=StreetObstacles(mesh,len(mesh)//7)
        self.assertIsNone(walls.contact(3.9,2.,1.,.3))
        self.assertIsNotNone(walls.contact(3.9,30.,1.,.3))
        self.assertIsNone(walls.contact(3.9,30.,4.,.3))

    def test_low_tunnel_lining_stays_below_crossing_and_blocks_cars_inside(self):
        from array import array
        from pnw.regional_scenery import bridge_faces, mesh_writer
        from pnw.vehicle_impact import vehicle_wall_contacts
        ground=lambda *_:0.
        tunnel=(0,'tunnel',4.,(0.,0.),(0.,40.),40.,-4.,0.)
        overpass=(1,'motorway_link',3.,(-10.,20.),(10.,20.),20.,0.,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[tunnel,overpass]), \
                patch('pnw.seattle_places.tunnel_ceilings',return_value={0:3.1}):
            roads=BridgeRoads(ground)
        with patch('pnw.seattle_places.passage_stripes',return_value=(2,1,False)):
            mesh=array('f')
            bridge_faces(roads,[tunnel],ground,mesh_writer(mesh))
        walls=StreetObstacles(mesh,len(mesh)//7)
        self.assertTrue(any(vehicle_wall_contacts(18,-3.8,20.,-3.25,0.,1.,[walls])))
        for x in range(-10,11):
            self.assertFalse(any(vehicle_wall_contacts(18,x,20.,.75,1.,0.,[walls])))

    def test_first_layer_highway_clears_a_sloping_tunnel_and_keeps_its_landings(self):
        ground=lambda *_:0.
        highway=[(x,0.) for x in range(-100,101,10)]
        bore=[(0.,-50.),(0.,50.)]
        ways=[('', 'motorway',7.,highway,[],[]),('', 'tunnel',4.,bore,[],[])]
        rows=[(0,'motorway',7.,a,b,10.,0.,0.) for a,b in zip(highway,highway[1:])]
        rows.append((1,'tunnel',4.,*bore,100.,-5.,.04))
        with patch('pnw.seattle_places.overpasses',return_value=ways), \
                patch('pnw.seattle_places.bridge_spans',return_value=rows), \
                patch('pnw.seattle_places.tunnel_ceilings',return_value={1:5.2}):
            roads=BridgeRoads(ground)
        for x in (-100.,-4.,0.,4.,100.):
            top=roads.lane_height(x,0.,math.pi/2,0.,0,survey=ground)
            if abs(x)==100.:self.assertAlmostEqual(top,0.)
            else:self.assertGreaterEqual(top,-3.+7.*.04+5.2+.99)

    def test_retaining_wall_clears_a_narrow_walkway_between_vertices(self):
        from pnw.seattle_places import retaining_wall_ceiling
        walk=(1,'footway',1.5,(0.,-5.),(0.,5.),10.,7.,.04)
        neighbors=lambda cell:[walk]
        self.assertAlmostEqual(retaining_wall_ceiling((-9.,1.,0.),(8.,1.,0.),neighbors),6.4)
        self.assertTrue(math.isinf(retaining_wall_ceiling((-9.,1.,9.),(8.,1.,9.),neighbors)))
        self.assertTrue(math.isinf(retaining_wall_ceiling((-9.,9.,0.),(8.,9.,0.),neighbors)))

    def test_split_overpass_carries_the_approach_across_a_way_boundary(self):
        ground=lambda *_:0.
        ways=[]
        rows=[]
        for k,points in enumerate(([(x,0.) for x in range(-100,1,5)],
                                   [(x,0.) for x in range(0,101,5)],
                                   [(8.,z) for z in range(-40,41,5)])):
            ways.append(('', 'secondary',3.,points,[],[]))
            rows.extend((k,'secondary',3.,a,b,5.,0.,0.) for a,b in zip(points,points[1:]))
        layers={(-100,0,0,0):2,(0,0,100,0):2}
        with (patch('pnw.seattle_places.overpasses',return_value=ways),
              patch('pnw.seattle_places.bridge_spans',return_value=rows),
              patch('pnw.seattle_places.bridge_layers',return_value=layers)):
            roads=BridgeRoads(ground)
        left=roads.fitted_span(rows[19],ground)
        right=roads.fitted_span(rows[20],ground)
        self.assertAlmostEqual(left[6]+left[5]*left[7],right[6])
        self.assertGreater(right[6],4.)
        self.assertGreaterEqual(roads.fitted_span(rows[21],ground)[6],5.8-1.e-6)
        self.assertAlmostEqual(roads.fitted_span(rows[0],ground)[6],0.)

    def test_upper_street_clears_grade_change_beyond_bore_centerline(self):
        ground=lambda *_:0.
        street=[(x,0.) for x in range(-120,121,10)]
        bore=[(0.,z) for z in range(-40,41,4)]
        ways=[('', 'secondary',10.,street,[],[]),('', 'tunnel',4.,bore,[],[])]
        rows=[(0,'secondary',10.,a,b,10.,0.,0.) for a,b in zip(street,street[1:])]
        rows.extend((1,'tunnel',4.,a,b,4.,-4.+.06*max(0.,a[1]),.06 if a[1]>=0 else 0.)
                    for a,b in zip(bore,bore[1:]))
        with (patch('pnw.seattle_places.overpasses',return_value=ways),
              patch('pnw.seattle_places.bridge_spans',return_value=rows),
              patch('pnw.seattle_places.tunnel_ceilings',return_value={1:5.1})):
            roads=BridgeRoads(ground)
        for x in (-4.,0.,4.):
            top=roads.lane_height(x,0.,math.pi/2,0.,0,survey=ground)
            self.assertGreaterEqual(top,-4.+.06*10.+5.1+.999)

    def test_short_bore_blends_both_portals_after_datum_change(self):
        ground=lambda *_:0.
        path=[(x,0.) for x in range(0,25,6)]
        rows=[(0,'tunnel',3.,a,b,6.,0.,0.) for a,b in zip(path,path[1:])]
        with (patch('pnw.seattle_places.overpasses',return_value=[('', 'tunnel',3.,path,[],[])]),
              patch('pnw.seattle_places.bridge_spans',return_value=rows)):
            roads=BridgeRoads(ground)
        roads.fix_passage_profiles({path[0]:30.,path[-1]:30.})
        for row in rows:
            fitted=roads.fitted_span(row,ground)
            self.assertAlmostEqual(fitted[6],0.)
            self.assertAlmostEqual(fitted[7],0.)

    def test_covered_road_borrows_reversed_open_approach_for_headroom(self):
        ground=lambda *_:0.
        ways=[]
        rows=[]
        for k,(kind,points) in enumerate((
                ('secondary',[(x,0.) for x in range(-20,21,5)]),
                ('tunnel',[(0.,z) for z in range(-10,11,5)]),
                ('cut',[(0.,z) for z in range(-10,-111,-5)]),
                ('cut',[(0.,z) for z in range(10,111,5)]))):
            ways.append(('',kind,4.,points,[],[]))
            rows.extend((k,kind,4.,a,b,5.,0.,0.) for a,b in zip(points,points[1:]))
        with (patch('pnw.seattle_places.overpasses',return_value=ways),
              patch('pnw.seattle_places.bridge_spans',return_value=rows),
              patch('pnw.seattle_places.tunnel_ceilings',return_value={1:5.1})):
            roads=BridgeRoads(ground)
        roads.fix_passage_profiles({})
        heights={}
        for row in rows:
            owner,_,_,a,b,length,y,g=roads.fitted_span(row,ground)
            self.assertLessEqual(abs(g),.15001)
            for node,h in ((a,y),(b,y+length*g)):
                key=bool(owner),node
                self.assertAlmostEqual(heights.setdefault(key,h),h)
        for z in (-110.,110.):self.assertAlmostEqual(heights[True,(0.,z)],0.)
        self.assertGreaterEqual(heights[False,(0.,0.)]-heights[True,(0.,0.)],6.09)

    def test_elevated_walk_landing_and_join_clear_the_lower_road(self):
        cases=[('motorway',[(0.,-20.),(0.,20.)],5.,3.),
               ('footway',[(-40.,0.),(-20.,0.),(-10.,0.)],1.5,4.),
               ('footway',[(-10.,0.),(0.,0.),(10.,0.)],1.5,4.)]
        ways=[('',kind,w,points,[],[]) for kind,points,w,y in cases]
        rows=[(i,kind,w,a,b,math.dist(a,b),y,0.)
              for i,(kind,points,w,y) in enumerate(cases) for a,b in zip(points,points[1:])]
        ground=lambda *_:0.
        with (patch('pnw.seattle_places.overpasses',return_value=ways),
              patch('pnw.seattle_places.bridge_spans',return_value=rows),
              patch('pnw.seattle_places.bridge_layers',return_value={(-10,0,10,0):2})):
            roads=BridgeRoads(ground)
        approach,first,last=[roads.fitted_span(r,ground) for r in rows[-3:]]
        self.assertAlmostEqual(approach[6]+approach[5]*approach[7],first[6])
        self.assertGreaterEqual(min(first[6],last[6],last[6]+last[5]*last[7]),8.8)

    def test_only_an_adjacent_walk_inherits_the_overpass_clearance(self):
        ways=[]
        spans=[]
        for k,(kind,half,z) in enumerate((('motorway',8.,None),('tertiary',4.,0.),
                                          ('footway',1.5,5.),('footway',1.5,-18.))):
            points=[(0.,x) if z is None else (x,z) for x in range(-100,101,10)]
            if k==2:points.reverse()
            ways.append(('',kind,half,points,[],[]))
            spans.extend((k,kind,half,a,b,10.,6.,0.) for a,b in zip(points,points[1:]))
        with patch('pnw.seattle_places.overpasses',return_value=ways), \
             patch('pnw.seattle_places.bridge_spans',return_value=spans), \
             patch('pnw.seattle_places.bridge_layers',return_value={(-100,0,100,0):2}):
            roads=BridgeRoads(lambda *_:0.)
        for surface in (lambda *_:0.,lambda x,z:abs(z)/80.):
            freeway=roads.fitted_span(spans[10],surface)[6]
            for row in roads.regional_spans[2]:
                if abs(row[3][0])<=8:
                    self.assertGreaterEqual(roads.fitted_span(row,surface)[6],freeway+5.8)
            self.assertNotIn(3,roads.over_roads)

    def test_short_tunnel_exit_stays_connected_when_surveys_disagree(self):
        rows=[(0,'tunnel',4.,(x,0.),(x+8,0.),8.,0.,0.) for x in range(0,48,8)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        roads.fix_passage_profiles({(0.,0.):0.,(48.,0.):10.})
        for y in (10.,6.):
            roads.live_height=lambda x,z:y*x/48.
            last=roads.fitted_span(rows[-1],roads.live_height)
            self.assertAlmostEqual(last[6]+last[5]*last[7],y)
            roads.deck,roads.last_height,roads.last_position=0,y,(47.99,0.)
            self.assertTrue(roads.move_supported(48.1,0.,y,1.))
            self.assertIsNone(roads.deck)

    def test_split_through_way_keeps_the_shared_fork_elevation_at_its_internal_joint(self):
        rows=[]
        for k,half,start,end,side in ((0,7.,0,100,0.),(1,7.,100,140,0.),(2,2.4,0,140,.06)):
            for x in range(start,end,10):
                a,b=(x,x*side),(x+10,(x+10)*side)
                rows.append((k,'motorway_link' if k==2 else 'motorway',half,a,b,math.dist(a,b),10.,0.))
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        survey=lambda x,z:-6. if (x,z)==(100.,0.) else 0.
        roads.live_height=survey
        roads.deck,roads.last_height,roads.last_position=2,10.,(103.,5.)
        self.assertTrue(roads.move_supported(104.,5.,0.,1.,preferred=1))
        self.assertEqual(roads.deck,1)
        self.assertIsNone(roads.reachable_deck(104.,15.,0.,preferred=2))
        for k in (0,1,2):
            for row in roads.regional_spans[k]:
                *_,run,h,g=roads.fitted_span(row,survey)
                self.assertAlmostEqual(h,10.)
                self.assertAlmostEqual(h+g*run,10.)

    def test_surveyed_tunnel_cover_limits_the_entire_lining(self):
        rows=[(0,'tunnel',4.,(x,0.),(x+8,0.),8.,10.,0.) for x in range(0,400,8)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        roads.tunnel_roofs={0:5.}
        roads.fix_passage_profiles({(200.,0.):12.})
        fitted=[roads.fitted_span(row,lambda *_:0.) for row in rows]
        self.assertLessEqual(fitted[25][6],6.)
        self.assertAlmostEqual(fitted[0][6],10.)
        self.assertAlmostEqual(fitted[-1][6]+8*fitted[-1][7],10.)
        self.assertLessEqual(max(abs(row[7]) for row in fitted),.085001)

    def test_shared_tunnel_lining_opens_until_the_two_bores_separate(self):
        from array import array
        from pnw.regional_scenery import bridge_faces,mesh_writer
        ground=lambda *_:0.
        rows=[(0,'tunnel',8.,(0.,-50.),(0.,0.),50.,0.,0.)]
        for owner,side,grade in ((1,0.,.055),(2,.1,-.015)):
            for z in range(0,240,8):
                a,b=(side*z,z),(side*(z+8),z+8)
                length=math.dist(a,b)
                rows.append((owner,'tunnel',4.75,a,b,length,grade*z,grade*8/length))
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(ground)
        roads.fix_passage_profiles({})
        mesh=array('f')
        bridge_faces(roads,rows,ground,mesh_writer(mesh))
        walls=StreetObstacles(mesh,len(mesh)//7)
        for z in range(20,76):
            y=roads.lane_height(0.,z,0.,0.,1,survey=ground)
            other=roads.lane_height(.1*z,z,math.atan(.1),0.,2,survey=ground)
            self.assertAlmostEqual(y,other,delta=.06)
            self.assertIsNone(walls.contact(0.,z,y+.75,.95))
        for row in roads.regional_spans[1]:
            self.assertLessEqual(abs(roads.fitted_span(row,ground)[7]),.085001)
        # The outer lining and the divider beyond the split remain solid.
        for x,z in ((-4.6,48.),(4.6,208.)):
            y=roads.lane_height(0.,z,0.,0.,1,survey=ground)
            self.assertIsNotNone(walls.contact(x,z,y+.75,.95))

    def test_streaming_keeps_a_connected_tunnel_fork_level(self):
        fork=(0.,0.)
        edges=[((0.,-100.),fork),(fork,(0.,100.)),(fork,(16.,100.))]
        rows=[(i,'tunnel',4.,a,b,math.dist(a,b),0.,0.) for i,(a,b) in enumerate(edges)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(lambda *_:0.)
        roads.fix_passage_profiles({node:8. for edge in edges for node in edge})
        for row in rows:
            cold=roads.fitted_span(row,lambda *_:0.)
            warm=roads.fitted_span(row,lambda *_:8.)
            for point,d in ((row[3],0.),(row[4],row[5])):
                self.assertAlmostEqual(cold[6]+d*cold[7],8. if point==fork else 0.)
                self.assertAlmostEqual(warm[6]+d*warm[7],8.)

    def test_streaming_half_a_bent_bridge_preserves_all_its_geometry(self):
        from pnw.seattle_places import bridge_mesh
        ground=lambda x,z:0.
        a=(0.,0.);b=(0.,20.);c=(12.,36.)
        spans=[(1,'motorway',4.,a,b,20.,6.,0.),(1,'motorway',4.,b,c,20.,6.,0.),
               (2,'motorway_link',2.,(6.,32.),(20.,32.),14.,6.,0.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(ground)
        def mesh(parts):
            faces=[]
            bridge_mesh(ground,lambda *args:faces.append(args),lambda *args,rotation:faces.append((*args,rotation)),parts,roads=roads)
            return faces
        self.assertEqual(mesh(spans[:2]),mesh(spans[:1])+mesh(spans[1:2]))

    def test_driver_can_select_routed_fork_only_on_reachable_pavement(self):
        ground=lambda *_:0.
        fork=(0.,0.)
        rows=[(0,'motorway_link',3.,(0.,-15.),fork,15.,5.,0.),
              (1,'motorway_link',3.,fork,(0.,25.),25.,5.,0.),
              (2,'motorway_link',3.,fork,(3.,25.),math.hypot(3,25),5.,0.),
              (3,'motorway_link',3.,(-20.,1.),(20.,1.),40.,12.,0.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=rows):
            roads=BridgeRoads(ground)
        self.assertEqual(roads.departure_deck(fork,(3.,25.)),2)
        for preferred,expected in ((None,1),(2,2),(3,1)):
            roads.deck,roads.last_height,roads.last_position=0,5.,(0.,-.1)
            self.assertTrue(roads.move_supported(0.,1.,0.,1.,preferred))
            self.assertEqual(roads.deck,expected)

    def test_walking_out_of_car_in_connected_ramp_overlap_keeps_deck(self):
        from pnw.scene import RainierView
        from pnw.outings import StreetRide
        from geometry import HeightField,Vec
        ground=lambda x,z:0.
        fork=(0.,0.)
        length=math.hypot(5,60)
        spans=[(1,'motorway',4.,fork,(0.,60.),60.,4.,0.),
               (2,'motorway_link',3.,fork,(5.,60.),length,4.,0.),
               (3,'motorway',6.,(4.,-60.),(4.,60.),120.,10.,0.)]
        with patch('pnw.seattle_places.bridge_spans',return_value=spans):
            roads=BridgeRoads(ground)
        roads.deck,roads.last_position,roads.last_height=1,(3.,55.),4.
        view=RainierView(SimpleNamespace())
        view.world=(HeightField(2,2,Vec(0,0,0),100,100,(0,)*4,'meters'),None)
        view.regional=True
        view.outing='market'
        car=view.road=StreetRide('sports-car')
        car.bridge_roads=roads
        car.x,car.z,car.heading=3.,55.,math.pi
        self.assertTrue(view.change_car())
        x,z=view.trip_pose[:2]
        self.assertGreater(x,4)
        self.assertEqual(view.walk_bridges.deck,2)
        self.assertEqual(view.walk_bridges.last_position,(x,z))
        self.assertEqual(view.walk_height(x,z),4.)
        self.assertEqual(car.bridge_roads.deck,1)

    def test_fork_grade_eases_without_moving_landings_or_losing_clearance(self):
        from pnw.seattle_places import vertical_curve
        stations=list(range(0,201,10))
        levels=[12.]*10+[6.]*11
        vertical_curve(stations,levels,{10:11.8})
        self.assertEqual((levels[0],levels[-1]),(12.,6.))
        self.assertGreaterEqual(levels[10],11.8)
        self.assertLessEqual(max(abs(a-b) for a,b in zip(levels,levels[1:])),.850001)

    def test_layered_highway_decks_clear_each_other_after_resurvey(self):
        ways=[]
        spans=[]
        for k,kind in enumerate(('motorway','motorway_link')):
            points=[(x,0.) if k else (0.,x) for x in range(-160,161,10)]
            ways.append(('Freeway',kind,4.,points,[],[]))
            spans.extend((k,kind,4.,a,b,10.,6.,0.) for a,b in zip(points,points[1:]))
        with patch('pnw.seattle_places.overpasses',return_value=ways), \
             patch('pnw.seattle_places.bridge_spans',return_value=spans), \
             patch('pnw.seattle_places.bridge_layers',return_value={(-160,0,160,0):2}):
            roads=BridgeRoads(lambda *_:0.)
        for ground in (lambda *_:0.,lambda x,z:abs(z)/80.):
            lower=roads.lane_height(0.,0.,0.,0.,0,survey=ground)
            self.assertAlmostEqual(lower,6.+ground(0.,160.))
            upper=[roads.fitted_span(row,ground) for row in roads.regional_spans[1]]
            for row in upper:
                self.assertLessEqual(abs(row[7]),.085001)
            for x in (-4.,0.,4.):
                lane=roads.lane_height(x,0.,math.pi/2,0.,1,survey=ground)
                self.assertGreaterEqual(lane,lower+5.8-1e-6)
                row=upper[16+math.floor(x/10)]
                self.assertAlmostEqual(lane,row[6]+(x-row[3][0])*row[7])
            self.assertAlmostEqual(upper[0][6],6.)
            self.assertAlmostEqual(upper[-1][6]+10*upper[-1][7],6.)

    def test_overhead_boards_follow_the_fitted_deck_when_the_survey_changes(self):
        from pnw.seattle_places import highway_signs
        span=(10,'motorway',9.,(0.,0.),(0.,100.),100.,60.,0.)
        sites={(0,0):[(0.,50.,0.,['EXIT'],9.)]}
        for ground,deck in ((40.,59.),(4.,16.)):
            mesh=[]
            def capture(points,color):
                for i in (0,1,2,0,2,3):mesh.extend((*points[i],*color,0.))
            roads=SimpleNamespace(cells={(0,1):[span]},fitted_span=lambda row,h:(*row[:6],deck,.02))
            with patch('pnw.seattle_places.highway_boards',return_value=sites):
                highway_signs(roads,sites,lambda *_:ground,capture)
            walls=StreetObstacles(mesh,len(mesh)//7)
            self.assertIsNone(walls.contact(0.,50.,deck+1.75,.95))
            self.assertIsNotNone(walls.contact(0.,50.,deck+7.,.95))

    def test_highway_and_edge_stripes_follow_streamed_triangles_through_a_merge(self):
        from pnw.seattle_places import streets,HIGHWAY_PAINT
        main=('Highway','motorway',[(0.,0.),(0.,100.)],7.8,(False,))
        ramp=('Ramp','motorway_link',[(0.,0.),(18.,100.)],2.4,(False,))
        road=[]
        def capture(points,color,material=0.):
            if material==HIGHWAY_PAINT:road.append((points,color))
        with patch('pnw.seattle_places.road_lines',return_value=[main,ramp]), \
             patch('pnw.seattle_places.bridge_spans',return_value=()):
            streets(lambda *_:0.,capture)
        ramp_yellow=[]
        for points,colors in road:
            for (x,_,z),(across,phase,code) in zip(points,colors):
                mask=int(code*4)
                half=64*code-mask*16
                self.assertAlmostEqual(min(abs(half-7.8),abs(half-2.4)),0.)
                if half<3 and mask&1 and across<.001:ramp_yellow.append((x,z))
                if half>7:
                    self.assertAlmostEqual(across,.5+x/15.6)
                    self.assertAlmostEqual((phase*128-z)/16,round((phase*128-z)/16))
            # No triangle interpolates across the 10 m survey grid or its diagonal.
            for axis in (lambda x,z:x,lambda x,z:z,lambda x,z:x+z):
                values=[axis(x,z)/10 for x,_,z in points]
                self.assertLessEqual(math.ceil(max(values)-1e-7)-math.floor(min(values)+1e-7),1)
        self.assertTrue(ramp_yellow)
        self.assertGreaterEqual(min(x for x,_ in ramp_yellow),7.8)
        self.assertGreater(max(z for _,z in ramp_yellow),95.)

    def test_short_freeway_crossing_recovers_both_levels_on_flat_survey(self):
        from pnw.portal_terrain import corridor_profiles
        a,b=(-24.,0.),(24.,0.)
        west=((-224.,0.),a,7.)
        east=((224.,0.),b,7.)
        north=((0.,200.),(0.,0.),4.5)
        south=((0.,0.),(0.,-200.),4.5)
        other=((-150.,110.),(150.,110.),5.)
        roads=[west,east,north,south,other]
        for order in (roads,roads[::-1]):
            # Two adjacent spans can report the same intersection.
            deck=[(a,b,a,(0.,0.),1,1),(a,b,(0.,0.),b,1,1)]
            profiles=corridor_profiles(order,lambda x,z:20.,10.,{},deck)
            top=profiles[west][0][-1]
            bottom=profiles[south][0][0]
            self.assertAlmostEqual(top,profiles[east][0][-1])
            self.assertAlmostEqual(bottom,profiles[north][0][-1])
            self.assertAlmostEqual(top-bottom,5.8)
            self.assertEqual(set(profiles[other][0]),{20.})
            for road,(heights,_) in profiles.items():
                step=math.dist(*road[:2])/(len(heights)-1)
                self.assertLessEqual(max(abs(x-y) for x,y in zip(heights,heights[1:])),.075*step+.0001)
                self.assertEqual(heights[-1 if road==south else 0],20.)
        # Neither a missing landing nor a parallel side road establishes
        # a second level on its own.
        for surfaces in ([west,north,south],[west,east,other]):
            profiles=corridor_profiles(surfaces,lambda x,z:20.,10.,{},deck)
            for heights,_ in profiles.values():self.assertEqual(set(heights),{20.})

    def test_freeway_join_uses_only_the_ground_landing(self):
        from pnw.portal_terrain import corridor_profiles
        a,b=(-21.,0.),(21.,0.)
        east=(b,(110.,0.),7.8)
        lower=((0.,-55.),(0.,55.),3.5)
        for joined,expected in ((1,0.),(2,5.8),(3,0.)):
            deck=[(a,b,a,b,joined,1)]
            profiles=corridor_profiles([east,lower],lambda x,z:20.,10.,{},deck)
            self.assertAlmostEqual(profiles[east][0][0]-min(profiles[lower][0]),expected)

    def test_highway_landing_uses_the_grade_outside_a_survey_hollow(self):
        from pnw.portal_terrain import corridor_profiles
        road=((0.,0.),(0.,120.),7.8)
        def ground(x,z):
            return 30.+.025*z-max(0.,3.-.1*z)
        # Only the aligned bridge at the end of the road should lift the joint.
        raw=corridor_profiles([road],ground,10.,{})[road][0][0]
        self.assertLess(raw,28.)
        for direction,expected in [((0.,1.),30.),((1.,0.),raw)]:
            profiles=corridor_profiles([road],ground,10.,{(0.,0.):direction})
            heights=profiles[road][0]
            self.assertAlmostEqual(heights[0],expected)
            self.assertAlmostEqual(heights[-1],33.)

    def test_divided_highway_shares_a_coarse_survey_without_banking_into_the_median(self):
        from pnw.portal_terrain import corridor_profiles
        def hillside(x,z):
            return .28*x+.04*z-max(0.,11.-abs(z-120.)*.5)
        roads=[((0.,float(z)),(0.,float(z-40)),4.2) for z in range(240,0,-40)]
        roads+=[((13.,float(z)),(13.,float(z+30)),4.2) for z in range(0,240,30)]
        profiles=corridor_profiles(roads,hillside,10.,{})
        for a,b,w in roads:
            heights,banks=profiles[a,b,w]
            self.assertLessEqual(max(map(abs,banks)),.031)
            spacing=math.dist(a,b)/(len(heights)-1)
            self.assertLess(max(abs(u-v)/spacing for u,v in zip(heights,heights[1:])),.08)
        # The two sides can be sampled in either order.
        reverse=corridor_profiles(reversed(roads),hillside,10.,{})
        for key,pair in profiles.items():
            for left,right in zip(pair,reverse[key]):
                for a,b in zip(left,right):self.assertAlmostEqual(a,b)

    def test_shared_grade_ends_smoothly_when_one_carriageway_leaves_the_ground(self):
        from pnw.portal_terrain import corridor_profiles
        through=[((0.,z),(0.,z-60.),7.8) for z in (180.,120.,60.)]
        opposite=((18.,60.),(18.,180.),7.8)
        profiles=corridor_profiles(through+[opposite],lambda x,z:.16*x+.04*z,10.,{})
        for road in through:
            heights=profiles[road][0]
            spacing=60./(len(heights)-1)
            self.assertLessEqual(max(abs(a-b)/spacing for a,b in zip(heights,heights[1:])),.075001)
        self.assertAlmostEqual(profiles[through[1]][0][-1],profiles[through[2]][0][0])

    def test_descending_deck_eases_into_uphill_road_in_either_direction(self):
        for sign in (-1,1):
            def ground(x,z):return .04*max(0.,z-120.)
            nodes=list(range(0,121,10))[::sign]
            heights=[.055+.08*min(z,120-z) for z in nodes]
            spans=[(0,'motorway',6.,(0.,a),(0.,b),10.,h,(k-h)/10.)
                   for a,b,h,k in zip(nodes,nodes[1:],heights,heights[1:])]
            with patch('pnw.seattle_places.bridge_spans',return_value=spans):
                roads=BridgeRoads(ground)
            exit_span=spans[-1 if sign>0 else 0]
            self.assertLess(abs(roads.fitted_span(exit_span,ground)[7]),.04)
            self.assertAlmostEqual(roads.lane_height(0.,120.,0.,0.,0),.055)

    def test_coarse_road_grade_filters_a_short_survey_ridge(self):
        from pnw.portal_terrain import street_profile
        def sample(x,z):
            return .04*z+(5. if abs(z-48.)<10. else 0.)
        levels,_=street_profile(sample,0.,0.,0.,1.,7.,96.,12,10.)
        self.assertAlmostEqual(levels[0],0.)
        self.assertAlmostEqual(levels[-1],.04*96.)
        self.assertLess(levels[6],.04*48.+2.)

    def test_ground_median_opens_only_on_ground_ramp(self):
        from pnw.seattle_places import ground_highways,median_sections
        points=[(0,0),(16,0),(32,0)]
        cells=ground_highways([('Ramp','motorway_link',points,3.,())],{frozenset(points[1:])})
        index=[poly for _,poly in cells[0,0]]
        # The old 16 m midpoint test missed an opening at the very end.
        self.assertEqual(median_sections((15.,-16.),(15.,0.),index),[(0.,.75,False),(.75,1.,True)])
        self.assertEqual(median_sections((15.,0.),(15.,16.),index),[(0.,.25,True),(.25,1.,False)])
        self.assertEqual(median_sections((24.,-16.),(24.,0.),index),[(0.,1.,False)])

    def test_motorway_join_opens_median_and_edge_paint_over_through_lanes(self):
        from pnw.seattle_places import ground_highways,median_sections
        branch=((0.,-40.),(0.,0.))
        main=((-16.,-40.),(0.,0.))
        for reverse in (False,True):
            arm,through=(tuple(reversed(p)) if reverse else p for p in (branch,main))
            lines=[('arm','motorway',arm,2.4,()),('main','motorway',through,9.6,())]
            fork=[poly for owner,poly in ground_highways(lines,set())[-1,-1] if owner==1]
            for edge,margin in ((-2.84,1.),(-2.335,.15)):
                runs=median_sections((edge,-40.),(edge,0.),fork,margin)
                self.assertFalse(runs[0][2])
                self.assertTrue(runs[-1][2])
            cells=ground_highways(lines,{frozenset(through)})
            self.assertFalse(any(owner==1 for group in cells.values() for owner,_ in group))

    def test_separately_mapped_opposing_motorways_share_no_concrete_or_double_paint(self):
        from pnw.seattle_places import streets,HIGHWAY_PAINT
        main=('North','motorway',[(0.,0.),(0.,90.)],6.,(False,))
        peer=('South','motorway',[(-9.,80.),(-9.,10.)],4.2,(False,))
        for lines in ([main,peer],[peer,main]):
            walls=[]
            painted=[]
            def capture(points,color,material=0.):
                if min(y for x,y,z in points)>.8:
                    walls.append(tuple(z for x,y,z in points))
                if color==(.25,.26,.265):
                    # The paved median opening must not cover either lane.
                    xs,_,zs=zip(*points)
                    self.assertTrue(max(zs)<=10. or min(zs)>=80.)
                if material==HIGHWAY_PAINT:
                    painted.append(points)
                    # The narrower arm yields the shared strip to the mainline.
                    if (color[0][2]*64)%16<5:
                        self.assertLessEqual(max(x for x,y,z in points),-6.+1e-6)
            with patch('pnw.seattle_places.road_lines',return_value=lines), \
                 patch('pnw.seattle_places.elevated_street_segments',return_value=set()):
                streets(lambda *_:0.,capture)
            self.assertTrue(walls)
            self.assertTrue(all(max(z)<=9.01 or min(z)>=80.99 for z in walls))
            # Both roads retain exactly their union, including at grid cuts.
            area=sum(abs(sum(a[0]*b[2]-a[2]*b[0] for a,b in zip(p,p[1:]+p[:1])))/2 for p in painted)
            self.assertAlmostEqual(area,12.*90.+7.2*70.)

    def test_widened_ramp_reaches_past_its_nominal_edge(self):
        from pnw.seattle_places import bridge_sections
        main=(4,'motorway',4.,(0.,0.),(0.,32.),32.,6.,0.)
        ramp=(5,'motorway_link',2.,(8.5,0.),(8.5,32.),32.,6.,0.)
        with patch('pnw.seattle_places.bridge_spans',return_value=[main,ramp]):
            roads=BridgeRoads(lambda x,z:0.)
        roads.fork_shoulders[5]={(ramp[3],-1):(4.,32.)}
        mesh=[]
        bridge_sections([main],roads.height,lambda pts,color,*_:mesh.append((pts,color)),
                        lambda *args,**kwargs:None,roads.cells.get,roads=roads)
        rails=[(pts[0][2],pts[1][2]) for pts,color in mesh if color==(.48,.48,.45) and pts[0][0]==4.]
        self.assertEqual(len(rails),1)
        start,end=rails[0]
        self.assertTrue(0.<start<32.)
        self.assertEqual(end,32.)

    def test_parallel_bridge_merge_marks_only_the_open_side_on_both_hands(self):
        from pnw.seattle_places import bridge_mesh
        for side in (-1,1):
            main=(4,'motorway',4.,(0.,0.),(0.,32.),32.,6.,0.)
            a,b=(side*6.,0.),(side*2.,32.)
            ramp=(5,'motorway_link',2.,a,b,math.dist(a,b),6.,0.)
            for height,guide in ((6.,True),(13.,False)):
                faces=[]
                with patch('pnw.seattle_places.bridge_stripes',return_value={}):
                    bridge_mesh(lambda *_:0.,lambda p,c,m=0.:faces.append((p,c)),lambda *a,**k:None,
                                [main,(*ramp[:-2],height,0.)])
                # Mainline dotted guide has short white strokes. At a stacked
                # crossing the complete outer parapet and its solid line remain.
                dots=[p for p,c in faces if c==(.86,.86,.83) and 3.3<side*p[0][0]<3.8
                      and abs(p[0][1]-6.018)<.001 and .05<abs(p[1][2]-p[0][2])<1.01]
                self.assertEqual(bool(dots),guide)
                outer=[p for p,c in faces if c==(.48,.48,.45) and p[0][0]==-side*4.]
                self.assertTrue(any(abs(p[1][2]-p[0][2])>=31.9 for p in outer))

    def test_vehicle_sweep_across_rendered_merge_clears_only_on_same_level(self):
        from array import array
        from pnw.regional_scenery import mesh_writer
        from pnw.seattle_places import bridge_mesh
        from pnw.vehicle_impact import vehicle_wall_contacts
        for side in (-1,1):
            main=(4,'motorway',4.,(0.,0.),(0.,32.),32.,6.,0.)
            a,b=(side*6.,0.),(side*2.,32.)
            for height,blocked in ((6.,False),(12.,True)):
                ramp=(5,'motorway_link',2.,a,b,math.dist(a,b),height,0.)
                mesh=array('f')
                face=mesh_writer(mesh)
                def quad(vertices,color,material=0.):
                    a,b,c,d=vertices
                    face((a,b,c,a,c,d),color,material)
                with patch('pnw.seattle_places.bridge_stripes',return_value={}):
                    bridge_mesh(lambda *_:0.,quad,lambda *a,**k:None,[main,ramp])
                walls=StreetObstacles(mesh,len(mesh)//7)
                yaw=math.atan2(side*2.6,13.)
                contacts=[]
                for tick in range(81):
                    f=tick/80.
                    x,z=side*(1.6+2.6*f),3.+13.*f
                    hits=list(vehicle_wall_contacts(18,x,z,6.75,math.sin(yaw),math.cos(yaw),[walls]))
                    if hits:contacts.append((tick,x,z,hits[0]))
                    if not blocked:
                        self.assertAlmostEqual(walls.top_surface(walls.pavement,x,z),6.)
                self.assertEqual(bool(contacts),blocked,contacts[:2])

    def test_first_hill_portland_ramp_uses_a_single_centered_lane(self):
        from pnw.terrain import location
        from pnw.traffic import routes,point
        x,z=location('sound',47.6058,-122.3292)
        route=routes()[0]
        candidates=[]
        for (a,b,dx,dz,start,lanes,deck),end in zip(route[0],route[1]):
            d=(x-a)*dx+(z-b)*dz
            if not 0<=d<=end-start:continue
            px,pz,_=point(route,start+d,0.)
            candidates.append((math.hypot(px-x,pz-z),start+d,lanes,deck))
        gap,at,lanes,deck=min(candidates)
        self.assertLess(gap,8)
        self.assertEqual(deck,-1)  # approach below the elevated lanes
        self.assertEqual(lanes,1)
        self.assertEqual(point(route,at,-1.8),point(route,at,1.8))

    def test_wall_blocks_inward_motion_and_allows_sliding_parallel(self):
        walls=StreetObstacles([],0)
        walls.cells[(0,0)]={(10.,0.,0.,20.,0.,1.)}
        x,z=walk_past_obstacles((9.,2.),(12.,5.),lambda x,z:0.,[walls])
        self.assertLess(x,9.8)
        self.assertAlmostEqual(z,5.)

    def test_target_stop_ignores_car_above_and_opposing_traffic(self):
        traffic=Traffic()
        def car(z,angle,height):return Body(0.,z,angle,0.,0.,0.,1500.,2.2,.95,elevation=height)
        traffic.bodies={1:car(5,0,5),2:car(8,math.pi,0),3:car(20,0,0)}
        self.assertEqual(traffic.car_ahead(SimpleNamespace(x=0,z=0,heading=0),0),3)

    def test_coupes_are_uncommon_and_patrol_vehicles_are_in_traffic(self):
        fleet=[vehicle_type(i) for i in range(1541)]
        self.assertLess(fleet.count(10)/len(fleet),.05)
        self.assertGreater(sum(fleet.count(k) for k in (14,15,18,22,23,24))/len(fleet),.65)
        self.assertTrue({22,23,24,25}.issubset(fleet))
        household=[vehicle_type(i,household=True) for i in range(20000)]
        for kinds,share in [((14,22,23,18,10),446),((15,24),302),((17,),161),((25,),47),((19,),29)]:
            measured=sum(household.count(k) for k in kinds)/len(household)
            self.assertAlmostEqual(measured,share/985,delta=.012)
        self.assertIn(9,fleet)

    def test_long_bridge_checks_each_cell_and_keeps_stacked_crossing_closed(self):
        from pnw.seattle_places import bridge_sections
        deck=(4,'motorway',3.,(4.,0.),(4.,96.),96.,6.,0.)
        neighbors={}
        for i,level in enumerate((6.,11.,6.)):
            z=8.+32.*i
            ramp=(5+i,'motorway_link',1.5,(7.,z),(12.,z),5.,level,0.)
            neighbors[0,i]=[deck,ramp]
        mesh=[]
        bridge_sections([deck],lambda x,z:0.,lambda pts,color,*_:mesh.append((pts,color)),
                        lambda *args,**kwargs:None,neighbors.get)
        def walls(x):
            return [(p[0][2],p[1][2]) for p,c in mesh if c==(.48,.48,.45) and p[0][0]==x]
        self.assertEqual(walls(7.),[(0.,6.),(10.,70.),(74.,96.)])
        self.assertEqual(walls(1.),[(0.,96.)])

    def test_merge_opens_only_the_overlapping_part_of_parapet(self):
        from pnw.seattle_places import bridge_sections
        span=(4,'motorway',3.,(4.,0.),(4.,12.),12.,6.,0.)
        merge=(5,'motorway_link',1.5,(7.,8.),(12.,8.),5.,6.,0.)
        for offset,expected in ((0,[(0,6),(10,12)]),(5,[(0,12)])):
            mesh=[]
            other=(*merge[:-2],6.+offset,0.)
            bridge_sections([span],lambda x,z:0.,lambda pts,color,*_:mesh.append((pts,color)),
                            lambda *args:None,{(0,0):[span,other]}.get)
            rails=[(p[0][2],p[1][2]) for p,c in mesh if c==(.48,.48,.45) and p[0][0]==7.]
            self.assertEqual(rails,expected)

    def test_first_hill_merges_continue_onto_the_common_deck(self):
        from pnw.seattle_places import overpasses,freeway_data,freeway_lines
        ways={r[0]:line[2] for r,line in zip(freeway_data()['roads'],freeway_lines())}
        bridges=overpasses()
        for way in (1156843250,1156843251):
            points=ways[way]
            deck=next(i for i,row in enumerate(bridges) if tuple(row[3])==points)
            roads=BridgeRoads(lambda x,z:0.)
            a,b=points
            for j in range(101):
                roads.sample(*(u+(v-u)*j/100 for u,v in zip(a,b)),0.,True)
                self.assertEqual(roads.deck,deck)
            onward=next(i for i in roads.joins[b] if bridges[i][3][0]==b)
            c=bridges[onward][3][1]
            for j in (1.,2.,5.,10.):
                y=roads.sample(*(u+(v-u)*j/math.dist(b,c) for u,v in zip(b,c)),0.,True)
                self.assertEqual(roads.deck,onward)
                self.assertGreater(y,1.)

    def test_first_hill_walker_can_cross_under_a_parked_truck(self):
        from pnw.seattle_places import freeway_data,freeway_lines
        ground=lambda x,z:0.
        vehicle=BridgeRoads(ground)
        foot=BridgeRoads(ground)
        ways={r[0]:line[2] for r,line in zip(freeway_data()['roads'],freeway_lines())}
        (ax,az),(bx,bz)=ways[1156843250]
        length=math.hypot(bx-ax,bz-az)
        for i in range(96):
            x,z=ax+(bx-ax)*i/100,az+(bz-az)*i/100
            deck=vehicle.sample(x,z,0.,True)
        self.assertGreater(deck,3.)
        self.assertTrue(foot.overhead(x,z,1.7))
        self.assertFalse(vehicle.overhead(x,z,deck+1.7))
        for offset in range(-12,13):
            u,v=x+offset*(bz-az)/length,z-offset*(bx-ax)/length
            self.assertEqual(foot.sample(u,v,0.,True),0.)
            self.assertIsNone(foot.deck)
            self.assertEqual(vehicle.sample(x,z,0.),deck)

    def test_tagged_viaducts_have_traffic_and_collision_decks(self):
        from pnw.seattle_places import freeway_data,freeway_lines
        from pnw.traffic import highway_geometry
        profiles=highway_geometry()[1]
        checked=0
        for road,(_,_,points,_,_) in zip(freeway_data()['roads'],freeway_lines()):
            if road[2].get('bridge')!='viaduct':continue
            for edge in zip(points,points[1:]):
                self.assertGreaterEqual(profiles[edge][1],0,road[0])
            checked+=1
        self.assertGreater(checked,0)
