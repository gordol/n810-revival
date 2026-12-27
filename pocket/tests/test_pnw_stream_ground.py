from array import array
from io import BytesIO
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'graphics'),str(root/'shell'),str(root/'shell/apps/landscape-lab')]
from geometry import HeightField,Vec
from pnw import stream_ground as ground


class StreamGroundTests(unittest.TestCase):
    def test_trip_fallback_spans_long_legs_and_preserves_unmapped_ground(self):
        from pnw.summit_detail import RegionalTerrain
        from pnw.elevation import surface
        field=RegionalTerrain(241,289,Vec(0.,0.,0.),10.,10.,[])
        def sample(source,nodes):
            self.assertLessEqual(len(nodes),65536)
            return {(x,z):600.+.01*x+.02*z for x,z in nodes}
        with patch.object(ground,'passage_anchor_samples',side_effect=sample):
            relief=ground.route_relief('survey',[(2000.,0.),(18000.,0.)],field)
        self.assertAlmostEqual(relief(10016.,-10.),699.96)
        self.assertAlmostEqual(relief(10184.,-10.),701.64)
        self.assertIsNone(relief(10000.,5000.))
        from dataclasses import replace
        with patch('pnw.scenic_highways.height',return_value=15.):
            self.assertEqual(surface(field,10016.,-10.),15.)
            self.assertAlmostEqual(surface(replace(field,route_relief=relief),10016.,-10.),699.96)

    def test_late_photo_relief_cannot_fold_pavement_at_a_street_seam(self):
        from pnw.elevation import Elevation
        from pnw.summit_detail import RegionalTerrain
        from pnw.terrain import relief_mesh
        from dataclasses import replace
        field=RegionalTerrain(241,289,Vec(-1200.,0.,-1440.),10.,10.,[])
        def samples(source,nodes):
            return {(x,z):900.+.01*(x-8192)-.02*z for x,z in nodes}
        with patch.object(ground,'passage_anchor_samples',side_effect=samples):
            field=replace(field,route_relief=ground.route_relief('survey',[(6000.,0.),(10000.,0.)],field))
        photo,_=relief_mesh((2,0),field,[898.]*(129*129))
        street=HeightField(2,2,Vec(8192.,0.,0.),10.,10.,[900.,900.1,899.8,899.9])
        before=Elevation(field,{109:(8197.,5.,5.,street)})
        after=before.with_tile(17,(8192.,0.,4096.,photo))
        self.assertAlmostEqual(after(8195.,-.1),before(8195.,-.1))
        self.assertAlmostEqual(after(8195.,-.1)-after(8195.,0.),.002)
        self.assertEqual(after(8195.,2500.),898.)

    def test_overlapping_portal_gradients_bound_cut_and_leave_adjacent_road_alone(self):
        from types import SimpleNamespace
        def cuts(sample,inside):
            self.assertTrue(inside(0.,0.))
            return {(0.,0.):(3.,(15.,0.),4.),(2.,0.):(3.,(15.,0.),4.)}
        values=[100.]*101**2
        grid=HeightField(101,101,Vec(-100.,0.,-100.),2.,2.,values)
        ground.grade_crossings(SimpleNamespace(portal_grades=cuts),grid,values,None)
        origin=50*101+50
        self.assertEqual(min(values),95.5)
        self.assertEqual(values[origin],95.5)
        self.assertLess(values[origin-9],100.)
        self.assertGreater(values[origin-9],values[origin])
        self.assertEqual(values[origin-20],100.)
        self.assertEqual(values[origin+7*101],100.)

    def test_street_backpressure_preserves_normal_driving_and_airborne_streams(self):
        from pnw.regional_scenery import Neighborhood
        from types import SimpleNamespace
        n=SimpleNamespace(cell=(0,0,False),pending=True,bore_active=False)
        self.assertEqual(Neighborhood.street_rate(n,768.,256.,13.),13.)
        self.assertEqual(Neighborhood.street_rate(n,848.,256.,13.),7.)
        self.assertAlmostEqual(Neighborhood.street_rate(n,768.,256.,13.,32.),5.8)
        self.assertEqual(Neighborhood.street_rate(n,848.,256.,13.,32.),1.)
        self.assertEqual(Neighborhood.street_rate(n,848.,256.,1.,32.),1.)
        self.assertEqual(Neighborhood.street_rate(n,256.,-450.,13.),1.)
        self.assertEqual(Neighborhood.street_rate(n,256.,-450.,.5),.5)
        n.pending=False
        self.assertEqual(Neighborhood.street_rate(n,256.,-450.,13.),13.)
        n.pending=True
        n.cell=(0,0,True)
        self.assertEqual(Neighborhood.street_rate(n,256.,-450.,13.),13.)

    def test_fast_forward_tracks_the_displayed_survey_even_with_fresh_streets(self):
        from pnw.regional_scenery import Neighborhood
        from types import SimpleNamespace
        n=SimpleNamespace(cell=(0,-2,False),pending=False,bore_active=False)
        # The driver has just entered the next street cell. Its road mesh
        # still matches the previous elevation window through a late upload.
        n.loaded_key=(n.cell,((-110,0.,-512.,64.,object()),(-109,0.,0.,960.,object())))
        self.assertEqual(Neighborhood.street_rate(n,0.,-400.,13.,32.),13.)
        self.assertEqual(Neighborhood.street_rate(n,0.,-480.,13.,32.),7.)
        self.assertEqual(Neighborhood.street_rate(n,0.,-560.,13.,32.),1.)
        self.assertEqual(Neighborhood.street_rate(n,0.,-560.,.5,32.),.5)
        n.loaded_key=(n.cell,((-109,0.,-640.,960.,object()),))
        self.assertEqual(Neighborhood.street_rate(n,0.,-560.,13.,32.),13.)
        n.loaded_key=(n.cell,((-109,0.,0.,960.,None),))
        self.assertEqual(Neighborhood.street_rate(n,0.,-560.,13.,32.),13.)

    def test_indexed_survey_keeps_scalar_vertex_bytes(self):
        from pnw.outings import terrain_grid_mesh
        try:import numpy
        except ImportError:self.skipTest('NumPy unavailable')
        heights=(-1.,1.,2400.,2400.01,23.,9.14,23.2,18.17,5.,21.,21.3,5.)
        grid=HeightField(4,3,Vec(-101.3,0,11.6),3.2,4.1,heights)
        raw=array('f',(0.,0.,1.,1.,5.,0.,1.,1.,1.,1.,1.,1.))
        mesh=terrain_grid_mesh(grid,raw,None,'sound',photo=True,indexed=True)
        with patch.dict(sys.modules,numpy=None):
            scalar=terrain_grid_mesh(grid,raw,None,'sound',photo=True,indexed=True)
        self.assertEqual(mesh.tobytes(),scalar.tobytes())

    def test_installed_street_survey_keeps_nearby_ground_inside_both_windows(self):
        with patch.dict(os.environ,TERRAIN_FINE_DEM='installed.vrt',POCKET_TERMUX='0'), patch.object(
                ground,'portal_window',return_value=None):
            entry=ground.street_window(0.,0.,driving=True)
            key,width=entry
            self.assertEqual(width,ground.STREET_WIDTH)
            for direction in (-1.,1.):
                seconds,predicted=ground.next_window(0.,0.,(direction*10.,0.),width,key)
                boundary=seconds*direction*10.
                self.assertEqual(ground.street_window(boundary*.99,0.,entry,driving=True),entry)
                self.assertEqual(ground.street_window(boundary*.99,0.,entry),entry)
                self.assertEqual(ground.street_window(boundary,0.,entry,driving=True),(predicted,width))
                for center in (key,predicted):
                    self.assertGreaterEqual(width/2-abs(boundary-center[0]*ground.PATCH_STEP),60.)
            with patch.dict(os.environ,POCKET_TERMUX='1'):
                self.assertEqual(ground.street_window(0.,0.,driving=True)[1],ground.FINE_WIDTH)

    def test_driving_handoff_leads_the_car_and_holds_through_a_stop(self):
        for width,speed,distance in ((ground.DRIVE_WIDTH,29.,160.),(ground.STREET_WIDTH,12.,20.)):
            for sign in (-1.,1.):
                origin=((0.,0.),width)
                def window(x,v,current):
                    focus=ground.driving_focus(sign*x,0.,(sign*v,0.),width,current)
                    return ground.window_key(*focus,width,current),width
                self.assertEqual(window(distance-1,speed,origin),origin)
                shifted=window(distance,speed,origin)
                self.assertEqual(shifted[0][0]*ground.PATCH_STEP,sign*ground.window_stride(width))
                # The outgoing survey covers a late mesh build and the road ahead.
                self.assertGreater(width/2-distance-speed*4,40.)
                for v in (speed,2.,0.,speed):
                    self.assertEqual(window(distance,v,shifted),shifted)
                self.assertEqual(window(distance,-speed,shifted),origin)

    def test_diagonal_handoff_avoids_back_to_back_street_rebuilds(self):
        width=ground.STREET_WIDTH
        origin=((0.,0.),width)
        def target(x,z,velocity,current):
            focus=ground.driving_focus(x,z,velocity,width,current)
            return ground.window_key(*focus,width,current),width
        self.assertEqual(target(42.,-5.,(5.,-8.),origin),origin)
        diagonal=target(46.,-12.,(5.,-8.),origin)
        self.assertEqual(tuple(k*ground.PATCH_STEP for k in diagonal[0]),(100.,-100.))
        self.assertEqual(target(46.,-12.,(0.,0.),diagonal),diagonal)
        self.assertEqual(target(46.,-12.,(-5.,8.),diagonal),origin)

    def test_lookahead_follows_turn_while_stopped_without_changing_manual_driving(self):
        from unittest.mock import Mock
        pilot=Mock()
        pilot.lane_ahead.return_value=[(10.,0.,1.,0.,10.,0.),(20.,0.,0.,-1.,80.,10.)]
        for velocity in ((0.,0.),(10.,0.)):
            self.assertEqual(ground.street_velocity(10.,0.,velocity,pilot),(2.5,-7.5))
            self.assertEqual(ground.street_velocity(10.,0.,velocity,None),velocity)

    def test_preload_turns_at_red_light_without_publishing_a_new_survey(self):
        from types import SimpleNamespace
        from pnw.terrain import FlightHorizon
        horizon=FlightHorizon()
        self.addCleanup(horizon.close)
        current=((0.,0.),ground.STREET_WIDTH)
        horizon.resident={109:((0.,0.),ground.DRIVE_WIDTH),110:current}
        pilot=SimpleNamespace(lane_ahead=lambda *args:[(10.,0.,1.,0.,10.,0.),(20.,0.,0.,-1.,100.,10.)])
        with patch.dict(os.environ,POCKET_TERRAIN_STREAM='1',TERRAIN_MEDIUM_DEM='medium',
                        TERRAIN_FINE_DEM='fine',POCKET_TERMUX='0'), patch.object(
                ground,'portal_window',return_value=None), patch.object(horizon.pool,'submit'):
            self.assertEqual(horizon.update(10.,0.,object(),'Street',pilot=pilot),([],None))
            self.assertEqual(horizon.pending,(110,((0.,-100./ground.PATCH_STEP),ground.STREET_WIDTH)))
            self.assertEqual(horizon.resident[110],current)
            self.assertEqual(horizon.pending_parent,horizon.resident[109])

    def test_wider_overlap_preserves_highway_hysteresis(self):
        from pnw.terrain import FlightHorizon
        horizon=FlightHorizon()
        self.addCleanup(horizon.close)
        # Start with the highway survey ahead so a valid medium prefetch
        # cannot mask an unexpected fine rebuild.
        horizon.resident[109]=((640./ground.PATCH_STEP,0.),ground.DRIVE_WIDTH)
        horizon.resident[110]=((0.,0.),ground.STREET_WIDTH)
        with patch.dict(os.environ,POCKET_TERRAIN_STREAM='1',TERRAIN_MEDIUM_DEM='medium',
                        TERRAIN_FINE_DEM='fine',POCKET_TERMUX='0'), patch.object(
                ground,'portal_window',return_value=None), patch.object(horizon.pool,'submit') as submit:
            def drive(x,speed):
                return horizon.update(x,0,object(),'Street',flight_speed=speed,velocity=(speed,0.))
            # Keep the outgoing tile while it covers the driver. Do not
            # queue a replacement every 100 m at freeway speed.
            self.assertEqual(drive(75,27),([],None))
            self.assertEqual(drive(121,27),([110],None))
            drive(125,18)
            submit.assert_not_called()
            drive(130,11)
            self.assertEqual(horizon.pending[1][1],ground.STREET_WIDTH)

    def test_street_survey_stays_on_paired_mouths_in_both_directions(self):
        mouths=(((0.,0.),(0.,1.)),((10.,0.),(0.,1.)))
        self.addCleanup(ground.portal_window.cache_clear)
        with patch.dict(os.environ,TERRAIN_FINE_DEM='installed.vrt'), \
             patch('pnw.regional_scenery.database_path',return_value=Path(__file__)), \
             patch('pnw.portal_terrain.local_mouths',return_value=mouths):
            for sign in (-1,1):
                entry=ground.street_window(0.,sign*92.)
                self.assertEqual(entry,((5./ground.PATCH_STEP,0.),ground.PORTAL_WIDTH))
                for z in (60.,20.,-20.,-60.,-108.):
                    self.assertEqual(ground.street_window(0.,sign*z,entry),entry)
                self.assertEqual(ground.street_window(0.,-sign*125.,entry)[1],ground.FINE_WIDTH)

    def test_predict_first_edge_and_simultaneous_corner(self):
        stride=64/ground.PATCH_STEP
        current=(0,0)
        for z,expected in ((20,(stride,0)),(25,(stride,stride)),(-25,(stride,-stride))):
            velocity=(10,-10 if z<0 else 10)
            arrival,key=ground.next_window(25,z,velocity,128,current)
            self.assertAlmostEqual(arrival,1.5)
            self.assertEqual(key,expected)
        self.assertEqual(ground.next_window(-40,0,(-10,0),128,current),(0.,(-stride,0)))
        self.assertIsNone(ground.next_window(0,0,(0,0),128,current))

    def test_installed_drive_prediction_matches_diagonal_handoff_at_highway_speeds(self):
        width=ground.DRIVE_WIDTH
        current=ground.window_key(0,0,width)
        for mph in (48,80,90):
            speed=mph*.44704
            for sign in (-1,1):
                x,z=sign*260.,240.
                vx,vz=sign*speed*.8,speed*.6
                t,key=ground.next_window(x,z,(vx,vz),width,current)
                self.assertLess(t,10.)
                self.assertGreaterEqual(width/2-abs(x+t*vx),560.)
                self.assertEqual(key,ground.window_key(x+vx*(t+.01),z+vz*(t+.01),width,(current,width)))
                self.assertEqual(key,(sign*640/ground.PATCH_STEP,640/ground.PATCH_STEP))
                self.assertEqual(key,ground.window_key(x+vx*t,z+vz*t,width,(key,width)))

    def test_highway_support_vertices_do_not_inherit_the_hillside(self):
        from pnw.portal_terrain import fit_approaches
        heights=[10.+.5*x+.1*z for z in range(0,110,10) for x in range(0,110,10)]
        fit_approaches(heights,11,10.,0.,0.,(),streets=[((50.,0.),(50.,100.),6.)])
        for j in range(2,9):
            i=11*j+5
            self.assertAlmostEqual(heights[i],35.+j)
            self.assertAlmostEqual(heights[i+1]-heights[i-1],.8)
            self.assertEqual(heights[i+3],50.+j)

    def test_downhill_bridge_uses_crossing_chord_and_short_approach(self):
        from pnw.portal_terrain import corridor_profiles
        first,last=(0.,0.),(60.,0.)
        approach=((-120.,0.),first,8.)
        exit=(last,(115.,0.),8.)
        lower=((25.,-100.),(25.,100.),2.4)
        def hillside(x,z):return 27.-.1*max(0.,min(60.,x))
        def sample(crossings):
            profiles=corridor_profiles([approach,exit,lower],hillside,10.,{},crossings)
            return profiles[exit][0],profiles[lower][0]
        original,street=sample([])
        graded,under=sample([(first,last,first,last,1,1)])
        self.assertGreater(graded[0],original[0]+1.)
        self.assertAlmostEqual(graded[-1],original[-1])
        self.assertLess(min(under),min(street)-1.)
        self.assertGreater(graded[0]-min(under),original[0]-min(street)+3.)

    def test_parallel_fills_do_not_raise_the_lower_cross_street(self):
        from pnw.portal_terrain import blend_parallel_edges
        axes={i:(0.,1.,-3.,0.) for i in range(6)}
        for sign in (1,-1):
            axes[0]=(sign,0.,-3.,0.)
            heights=[56.,56.]+[64.]*4
            blend_parallel_edges(heights,6,10.,axes)
            self.assertLess(abs(heights[1]-heights[0]),.5)
            self.assertLess(abs(heights[1]-56.),.5)
            # A real height separation at the crossing is not a junction.
            heights=[40.]+[56.]*5
            blend_parallel_edges(heights,6,10.,axes)
            self.assertEqual(heights,[40.]+[56.]*5)

    def test_parallel_ramp_shares_terrain_without_flattening_a_distant_road(self):
        from pnw.portal_terrain import fit_approaches
        size=25
        for direction in (1,-1):
            heights=[.28*x+.03*z for z in range(0,250,10) for x in range(0,250,10)]
            roads=[((65.,20.),(65.,220.),2.4),((80.,20.),(80.,220.),6.),
                   ((150.,20.),(150.,220.),6.)]
            if direction<0:roads[1]=roads[1][1],roads[1][0],6.
            fit_approaches(heights,size,10.,0.,0.,(),streets=roads)
            for j in range(6,18):
                start=j*size
                for i in (6,7):
                    self.assertLess(abs(heights[start+i]-heights[start+i+1]),.5)
                self.assertAlmostEqual(heights[start+15],42.+.3*j)
                self.assertAlmostEqual(heights[start+11],30.8+.3*j)

    def test_stopped_car_with_residual_speed_has_no_upcoming_survey(self):
        from pnw.terrain import FlightHorizon
        horizon=FlightHorizon()
        self.addCleanup(horizon.close)
        horizon.resident[109]=((0.,0.),ground.MEDIUM_WIDTH)
        with patch.dict(os.environ,POCKET_TERRAIN_STREAM='1',TERRAIN_MEDIUM_DEM='installed.vrt'), \
             patch.object(ground,'street_window',return_value=((0.,0.),ground.FINE_WIDTH)), \
             patch.object(ground,'fine_available',return_value=False):
            self.assertEqual(horizon.update(0.,0.,object(),'Street',velocity=(1e-320,0.)),([],None))
            self.assertIsNone(horizon.job)

    def test_exit_keeps_drive_survey_until_normal_walking_handoff(self):
        from pnw.terrain import FlightHorizon
        horizon=FlightHorizon()
        self.addCleanup(horizon.close)
        horizon.resident[109]=((0.,0.),ground.DRIVE_WIDTH)
        with patch.dict(os.environ,POCKET_TERRAIN_STREAM='1',TERRAIN_MEDIUM_DEM='installed.vrt'), \
             patch.object(ground,'street_window',return_value=((0.,0.),ground.FINE_WIDTH)), \
             patch.object(ground,'fine_available',return_value=False) as available, \
             patch.object(horizon.pool,'submit'):
            # Step out on the far side of the driving handoff boundary.
            self.assertEqual(horizon.update(401.,0.,object(),'Local'),([],None))
            self.assertIsNone(horizon.job)
            available.assert_called_once()
            horizon.update(490.,0.,object(),'Local')
            self.assertEqual(horizon.pending,(109,(ground.window_key(490.,0.,ground.MEDIUM_WIDTH),ground.MEDIUM_WIDTH)))

    def test_flight_orbit_keeps_10m_survey_and_predicts_departure(self):
        import math
        width=ground.FLIGHT_WIDTH
        x,z=-4104.,8437.
        anchor=ground.window_key(x,z+520,width)
        for index in range(180):
            angle=index*math.tau/90
            self.assertEqual(ground.window_key(x+520*math.sin(angle),z+520*math.cos(angle),
                                               width,(anchor,width)),anchor)
        x,z=(v*ground.PATCH_STEP for v in anchor)
        elapsed,key=ground.next_window(x,z,(40,3),width,anchor)
        self.assertEqual(ground.window_key(x+40*elapsed+.01,z+3*elapsed,width,(anchor,width)),key)
        self.assertNotEqual(key,anchor)

    def test_aircraft_detail_requires_low_and_slow_and_keeps_a_landing_band(self):
        from pnw.terrain import FlightHorizon
        horizon=FlightHorizon()
        self.addCleanup(horizon.close)
        self.assertFalse(horizon.select_flight_detail(300,2))
        self.assertFalse(horizon.select_flight_detail(5,38))
        self.assertTrue(horizon.select_flight_detail(70,20))
        self.assertTrue(horizon.select_flight_detail(85,23))
        self.assertFalse(horizon.select_flight_detail(100,20))
        self.assertTrue(horizon.select_flight_detail(0,45,ground_roll=True))

    def test_cached_fit_tracks_dem_and_refits_parent_edges(self):
        width=ground.STREET_WIDTH
        size=width+1
        samples=array('f',[51.])*(size*size)
        def patch_at(height):
            base=HeightField(2,2,Vec(-200,0,-200),400,400,(height,)*4)
            return ground.streamed_patch((0,0),base,width)[1][0]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XDG_CACHE_HOME=tmp,TERRAIN_FINE_DEM='fine.vrt'), \
             patch('pnw.regional_scenery.database_path',return_value=Path(__file__)), \
             patch.object(ground,'window_raster'),patch.object(ground,'survey_image'), \
             patch.object(ground,'raster_samples',side_effect=lambda *_:samples[:]), \
             patch.object(ground,'fit_streets') as fit:
            first=patch_at(44.)
            second=patch_at(43.)
            self.assertEqual(fit.call_count,1)
            self.assertEqual((first.values[0],second.values[0]),(44.,43.))
            samples[len(samples)//2]=53.
            self.assertEqual(patch_at(43.).values[len(samples)//2],53.)
            self.assertEqual(fit.call_count,2)

    def test_disposable_cache_evicts_old_rows_and_ignores_damage(self):
        from pnw import scenery_cache as cache
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XDG_CACHE_HOME=tmp), \
             patch.object(cache,'BUDGET',100):
            cache.write('old',bytes(range(60)))
            cache.write('new',bytes(range(61)))
            self.assertIsNone(cache.read('old'))
            self.assertEqual(cache.read('new'),bytes(range(61)))
            db=cache.database()
            try:
                with db:db.execute("UPDATE tiles SET data=x'00'")
            finally:db.close()
            self.assertIsNone(cache.read('new'))

    def test_wide_installed_survey_keeps_sample_spacing_and_corrections(self):
        for width in (ground.FLIGHT_WIDTH,ground.DRIVE_WIDTH):
            with self.subTest(width=width):self.check_grid(width)

    def check_grid(self,width):
        from PIL import Image
        size=width//10+1
        buf=BytesIO()
        Image.new('F',(size,size),51.).save(buf,format='TIFF')
        base=HeightField(2,2,Vec(-2000,0,-2000),4000,4000,(44.,)*4)
        with patch.dict(os.environ,TERRAIN_MEDIUM_DEM='installed.vrt'), \
             patch.object(ground,'window_raster',return_value=buf.getvalue()) as read, \
             patch.object(ground,'flight_patch',return_value=(bytes(1024*1024*3),None)), \
             patch('pnw.seattle_places.survey_pavement',side_effect=lambda rgb,*_:rgb):
            _,(grid,mesh)=ground.streamed_patch((0,0),base,width)
        read.assert_called_once_with(['installed.vrt'],(0,0),width,size)
        self.assertEqual((grid.nx,grid.dx,len(mesh)//7),(size,10,size**2))
        offsets=memoryview(grid.offsets).cast('f')
        self.assertEqual((offsets[0],offsets[len(offsets)//2]),(0.,7.))

    def test_survey_texture_marks_ground_roads_and_skips_bridge_deck(self):
        from PIL import Image
        from pnw import seattle_places as places
        points=((3.,8.),(14.,8.),(25.,8.))
        with patch.object(places,'road_lines',return_value=[('road','primary',points,2.,())]), \
             patch.object(places,'elevated_street_segments',return_value={frozenset(points[1:])}):
            places.survey_road_cells.cache_clear()
            self.addCleanup(places.survey_road_cells.cache_clear)
            from pnw.portal_terrain import surface_streets
            self.assertEqual(surface_streets(None,0,0,32),[(points[0],points[1],2.)])
            data=bytes([255])*32*32*3
            result=Image.frombytes('RGB',(32,32),places.survey_pavement(data,32,0,0,32))
            self.assertEqual(result.getpixel((8,8)),(62,65,67))
            self.assertEqual(result.getpixel((8,12)),(255,255,255))
            self.assertEqual(result.getpixel((20,8)),(255,255,255))

    def raster(self,height):
        from PIL import Image
        image=Image.new('F',(129,129),height)
        buf=BytesIO()
        image.save(buf,format='TIFF')
        return buf.getvalue()

    def test_revisiting_uses_cached_elevation_and_zero_budget_evicts(self):
        with tempfile.TemporaryDirectory() as folder, patch('data_paths.rainier_cache',return_value=Path(folder)), \
             patch.object(ground.shutil,'which',return_value='gdalwarp'), \
             patch.object(ground,'window_raster',return_value=self.raster(23)) as fetch:
            for _ in range(2):self.assertEqual(ground.cached_samples((0,0),1280)[400],23)
            self.assertEqual(fetch.call_count,1)
            with patch.dict(os.environ,TERRAIN_CACHE_MIB='0'):
                ground.cached_samples((0,0),1280)
            db=sqlite3.connect(Path(folder)/'streamed-elevation-v1.sqlite')
            try:self.assertEqual(db.execute('SELECT count(*) FROM tiles').fetchone()[0],0)
            finally:db.close()

    def test_fine_window_uses_parent_at_edges_and_nodata(self):
        from PIL import Image
        samples=array('f',[51.]*(129*129))
        samples[64*129+64]=-999999
        buf=BytesIO()
        Image.frombytes('F',(129,129),samples.tobytes()).save(buf,format='TIFF')
        parent=HeightField(2,2,Vec(-100,0,-100),200,200,(44.,)*4)
        with patch.dict(os.environ,TERRAIN_FINE_DEM='fine.vrt'), \
             patch.object(ground,'window_raster',return_value=buf.getvalue()), \
             patch.object(ground,'flight_patch',return_value=(b'',None)):
            _,(grid,mesh)=ground.streamed_patch((0,0),parent,128)
        self.assertEqual(grid.dx,1)
        self.assertEqual(grid.values[0],44)
        self.assertEqual(grid.values[64*129+64],44)
        self.assertEqual(grid.values[64*129+63],51)
        self.assertEqual(len(mesh)//7,129*129)
