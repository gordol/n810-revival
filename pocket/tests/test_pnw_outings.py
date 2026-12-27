"""Regional scenery registration and outing controls without live providers."""
import math
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from urllib.parse import parse_qs,urlparse

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell'),str(pocket/'shell/apps/landscape-lab')]
from pnw import outings as pnw
from pnw import terrain as pnw_terrain
from pnw.outings import ExploreMenu,SoundVehicle


class OutingTests(unittest.TestCase):
    def test_bundled_town_walk_arrives_on_its_own_mapped_ground(self):
        from pnw import market_visit, town_walk
        from pnw.hiking import bounds
        from pnw.regional_roads import tile
        from pnw.regional_scenery import Neighborhood
        for key, area in town_walk.TOWNS.items():
            with self.subTest(key=key):
                self.assertIn(area.name, ExploreMenu.groups['On foot'])
                self.assertFalse(pnw.is_road_ride(key))
                field = pnw.build_world(key)[0]
                x, z, heading, _ = market_visit.arrival(key, field.scenery_path)
                self.assertEqual(heading, area.heading)
                self.assertLess(math.dist((x,z), pnw_terrain.location('sound',area.latitude,area.longitude)), 10.)
                west,east,south,north = bounds(field)
                self.assertTrue(west < x < east and south < z < north)
                self.assertGreater(max(field.values), min(field.values))
                hood = Neighborhood(source=field.scenery_path)
                self.addCleanup(hood.close)
                cell = math.floor(x/512), math.floor(z/512)
                self.assertTrue(tile(hood.scenery_path, *cell))
                self.assertTrue(hood.db.execute("SELECT 1 FROM features WHERE tx=? AND tz=? AND model='building' LIMIT 1",cell).fetchone())

    def test_front_street_gazebo_and_shops_use_the_mapped_walk(self):
        from pnw import front_street, town_walk
        from pnw.regional_scenery import Neighborhood
        from pnw.vehicle_impact import StreetObstacles

        field = town_walk.world('leavenworth')[0]
        hood = Neighborhood(source=field.scenery_path)
        self.addCleanup(hood.close)
        gx, gz = front_street.GAZEBO
        mesh = hood.update(gx, gz, lambda x,z: 356., field=field, on_foot=True)
        materials = {round(value, 3) for value in mesh[6::7]}
        self.assertTrue({front_street.SNOW_ROOF_MATERIAL, front_street.LIGHT, front_street.WINDOW} <= materials)
        # The old generic shell had no platform at the centre of the bandstand.
        walls = StreetObstacles(mesh, len(mesh)//7)
        self.assertAlmostEqual(walls.roof_height(gx, gz, ceiling=358.), 356.14, places=2)
        self.assertGreater(walls.roof_height(gx, gz), 362.)
        self.assertFalse(front_street.on_shop_row(gx, gz))
        self.assertFalse(front_street.in_park(gx+500, gz))

    def test_termux_decodes_images_and_caches_real_cockpits_natively(self):
        from io import BytesIO
        import os
        import tempfile
        from unittest.mock import patch
        from PIL import Image
        from pnw.cockpit import panel
        def encoded(size,fmt):
            buf=BytesIO()
            Image.new('RGB',size,(128,12,0)).save(buf,fmt)
            return buf.getvalue()
        tile=encoded((256,256),'PNG')
        aerial=encoded(pnw_terrain.IMAGE_SIZE,'JPEG')
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,POCKET_TERMUX='1',XDG_DATA_HOME=tmp),patch(
                'pnw.terrain.urlopen',side_effect=lambda url,timeout:BytesIO(tile if 'terrarium' in url else aerial)),patch(
                'pnw.terrain.subprocess.run',side_effect=AssertionError('unexpected worker process')):
            for region in ('sound','hoh'):
                decoded=pnw_terrain.elevations(region)
                self.assertEqual(set(decoded[:241]),{12})
            self.assertEqual(len(pnw_terrain.sound_aerial()),1280*1536*3)
            panel.cache_clear()
            try:
                self.assertEqual(len(panel()),1000*244*4)
                panel.cache_clear()
                self.assertEqual(len(panel()),1000*244*4)
                self.assertNotEqual(panel(True),panel())
            finally:panel.cache_clear()

    def test_streamed_imagery_and_relief_restore_offline(self):
        from io import BytesIO
        import os
        import tempfile
        from unittest.mock import patch
        from PIL import Image
        from geometry import HeightField,Vec
        field=HeightField(2,2,Vec(-8192,0,-8192),16384,16384,(800,)*4,'meters')
        color=BytesIO()
        Image.new('RGB',(1024,1024),(34,87,51)).save(color,'JPEG')
        dem=BytesIO()
        Image.new('F',(129,129),1100.).save(dem,'TIFF')
        def fetch(url,timeout):
            return BytesIO(dem.getvalue() if '3DEPElevation' in url else color.getvalue())
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,XDG_DATA_HOME=tmp,POCKET_TERMUX='0'):
            with patch('pnw.terrain.urlopen',side_effect=fetch) as requests:
                rgb,(fine,vertices)=pnw_terrain.flight_patch((0,0),field)
            self.assertEqual(requests.call_count,2)
            self.assertEqual(fine.values[0],800.)
            self.assertEqual(fine.height(0,0),1100.)
            self.assertEqual(vertices.columns,129)
            self.assertEqual(len(vertices)//7,129*129+6*4*128)
            self.assertEqual(tuple(vertices[1:7*129*129:7]),fine.values)
            with patch('pnw.terrain.urlopen',side_effect=AssertionError('network used')):
                rgb2,(fine2,mesh2)=pnw_terrain.flight_patch((0,0),field)
            self.assertEqual((rgb,fine.values,vertices),(rgb2,fine2.values,mesh2))

            with patch('pnw.terrain.urlopen',side_effect=OSError('offline')):
                fallback,_=pnw_terrain.load_surface((0,0),field,'Aerial',2048)
            self.assertEqual(fallback,rgb)

    def test_scenery_and_traversal_use_the_visible_relief_tile(self):
        from geometry import HeightField,Vec
        from pnw.scene import RainierView
        def grid(level):
            return HeightField(2,2,Vec(-100,0,-100),200,200,(level,)*4,'meters')
        view=RainierView.__new__(RainierView)
        view.world=(grid(10.),)
        from pnw.elevation import Elevation
        view._elevation=Elevation(view.world[0],{3:(0,0,80,grid(40.)),109:(0,0,40,grid(85.)),110:(0,0,20,grid(130.))})
        self.assertEqual([view.terrain_height(x,0) for x in (0,30,60,90)],[130.,85.,40.,10.])
        # The footprint includes its edges. Ordinary slots can arrive out of order.
        old=view.elevation
        view._elevation=old.with_tile(1,(60,0,10,grid(31.)))
        self.assertEqual(old(60,0),40.)
        self.assertEqual([view.terrain_height(x,0) for x in (20,40,50,70,80)],[130.,85.,31.,31.,40.])
        view._elevation=view.elevation.with_tile(110,None)
        self.assertEqual(view.terrain_height(0,0),85.)

    def test_distant_relief_does_not_invalidate_lowland_buildings(self):
        from geometry import HeightField,Vec
        from pnw.elevation import AlignedRelief,Elevation
        base=HeightField(2,2,Vec(-8192,0,-8192),16384,16384,(0.,)*4)
        service=Elevation(base)
        mixed=AlignedRelief(2,2,base.origin,base.dx,base.dz,base.values,'meters',
                            (6000,8192,6000,8192))
        updated=service.with_tile(28,(0,0,8192,mixed))
        self.assertEqual(updated.cell_detail(0,0),service.cell_detail(0,0))
        self.assertTrue(updated.cell_detail(12,12)[1])
        self.assertFalse(updated.with_tile(3,(6400,6400,4096,base)).cell_detail(0,0)[1])

    def test_one_elevation_snapshot_for_surveys_imagery_and_mesh_workers(self):
        from array import array
        from geometry import HeightField,Vec
        from pnw.elevation import BaseCrop,Elevation
        from pnw.stream_ground import SurveyWindow
        base=HeightField(2,2,Vec(0,0,0),10,10,(0.,0.,0.,40.))
        overview=Elevation(base)
        # The point lies inside the first rendered triangle.
        self.assertEqual(overview(2.,2.),0.)
        crop=BaseCrop(2,2,base.origin,10,10,base.values)
        imagery=overview.with_tile(0,(5,5,5,crop))
        self.assertEqual(imagery.cell_detail(0,0),overview.cell_detail(0,0))
        self.assertIs(imagery.height,overview.height)
        offsets=array('f',(4,8,12,16)).tobytes()
        grid=SurveyWindow(2,2,base.origin,10,10,(4.,8.,12.,56.),'meters',offsets)
        survey=imagery.with_tile(110,(5,5,5,grid))
        self.assertEqual(survey.grid_at(2,2),grid)
        self.assertIsNot(survey.height,imagery.height)
        self.assertIs(survey.with_tile(0,None).height,survey.height)
        self.assertAlmostEqual(survey(2,2),6.4)
        self.assertAlmostEqual(survey.baked_offset(2,2),6.4)
        self.assertNotEqual(survey.cell_detail(0,0)[1],imagery.cell_detail(0,0)[1])
        self.assertEqual(survey.cell_detail(20,20),imagery.cell_detail(20,20))
        self.assertEqual(imagery(2,2),0.)
        self.assertEqual(survey.with_tile(110,None)(2,2),0.)

    def test_publish_relief_only_when_matching_neighborhood_is_ready(self):
        from array import array
        from unittest.mock import Mock
        from geometry import HeightField,Vec
        from pnw.scene import RainierView
        view=RainierView.__new__(RainierView)
        view.world=(HeightField(2,2,Vec(0,0,0),10,10,(0.,)*4),)
        original=view.elevation
        grid=HeightField(2,2,Vec(0,0,0),10,10,(4.,)*4)
        candidate=original.with_tile(109,(5,5,5,grid))
        view.pending_relief=candidate,{109:(5,5,10,bytes(3),grid,array('f',[0.]*21))}
        view.neighborhood=SimpleNamespace(loaded_key=((0,0,True),original.cell_detail(0,0)[1]))
        ctx=Mock()
        view.present_flight_elevation(ctx)
        self.assertIs(view.elevation,original)
        self.assertIs(view.prepare_flight_elevation(5,5,50),candidate)
        ctx.lib.pocket_scene_flight_photo.assert_not_called()
        view.neighborhood.loaded_key=((0,0,True),candidate.cell_detail(0,0)[1])
        view.present_flight_elevation(ctx)
        view.present_flight_elevation(ctx)
        ctx.lib.pocket_scene_flight_photo.assert_called_once()
        self.assertEqual(view.elevation(5,5),4.)
        self.assertIsNone(view.pending_relief)

    def test_acceleration_retires_late_street_grid_before_it_can_lift_the_car(self):
        from geometry import HeightField,Vec
        from pnw.scene import RainierView
        from pnw.stream_ground import STREET_WIDTH
        from unittest.mock import Mock
        view=RainierView.__new__(RainierView)
        view.world=(HeightField(2,2,Vec(-500,0,-500),1000,1000,(50.,)*4),)
        grid=HeightField(2,2,Vec(-120,0,-120),240,240,(53.,)*4)
        view._elevation=view.elevation.with_tile(110,(0,0,120,grid))
        candidate=view.elevation.with_tile(110,(100,0,120,grid))
        view.pending_relief=candidate,{110:(100,0,STREET_WIDTH,bytes(3),grid,None)}
        view.flight_horizon=SimpleNamespace(resident={109:object(),110:object()},settled='loaded')
        view.road=SimpleNamespace(streaming_speed=12.)
        self.assertIs(view.prepare_flight_elevation(130,0,50),candidate)
        view.road.streaming_speed=27.
        self.assertIs(view.prepare_flight_elevation(90,0,50),candidate)
        parent=view.prepare_flight_elevation(130,0,50)
        self.assertEqual(parent(130,0),50.)
        self.assertEqual(list(view.flight_horizon.resident),[109])
        self.assertIsNone(view.flight_horizon.settled)
        view.neighborhood=SimpleNamespace(loaded_key=((0,0,False),parent.cell_detail(0,0)[1]))
        ctx=Mock()
        view.present_flight_elevation(ctx)
        ctx.lib.pocket_scene_drop_flight_photo.assert_called_once_with(ctx.handle,110)
        ctx.lib.pocket_scene_flight_photo.assert_not_called()
        self.assertIs(view.elevation,parent)

    def test_aircraft_samples_extension_before_detail_is_resident(self):
        from unittest.mock import patch
        from geometry import Vec
        from pnw.scene import RainierView
        view=RainierView.__new__(RainierView)
        view.world=(SimpleNamespace(nx=241,nz=289,dx=100.,dz=100.,origin=Vec(-12000,0,-14400)),)
        view.regional=True
        view.road=view.walk_bridges=view.vehicle_slip=None
        view.glider=object()
        view.outing='jet'
        with patch('pnw.scenic_highways.height',return_value=620.) as sample:
            self.assertEqual(view.walk_height(13000.,0),620.)
            sample.assert_called_once_with(13000.,0)

    def test_floatplane_speed_tracks_motion_in_cockpit_and_external_view(self):
        from unittest.mock import Mock
        ground=lambda x,z:0.
        plane=SoundVehicle('seaplane',SimpleNamespace(height=ground))
        ink=Mock()
        plane.draw(ink,96,27)
        self.assertTrue(any(call.args[2].endswith('AGL  0 kt') for call in ink.label.call_args_list))
        plane.roll_state=None
        plane.altitude=150.
        plane.speed=42.
        for plane.external in (False,True):
            start=plane.x,plane.z
            plane.advance(.05,ground,(-1e6,1e6,-1e6,1e6))
            knots=math.dist(start,(plane.x,plane.z))/.05*3600/1852
            self.assertGreater(knots,80)
            ink.reset_mock()
            plane.draw(ink,96,27)
            self.assertTrue(any(call.args[2].endswith(f'AGL  {knots:.0f} kt') for call in ink.label.call_args_list))

    def test_jet_instruments_leave_the_canopy_free_of_touch_targets(self):
        from pnw.scene import RainierView
        for kind in ('jet','hangar-jet'):
            view=RainierView.__new__(RainierView)
            view.outing=kind
            jet=view.glider=SoundVehicle(kind,SimpleNamespace(height=lambda x,z:0.))
            for w,h in ((36,58),(96,27)):
                self.assertEqual(jet.controls(w,h),[])
                self.assertTrue(view.footer(w//3,w))
                self.assertIn('fast',[action for action,_,_ in jet.controls(w,h)])
                view.footer(w//3,w)

    def test_aircraft_crosses_prepared_boundary_while_boat_stays_inside(self):
        ground=lambda x,z:0.
        for mode in ('jet','boat'):
            vehicle=SoundVehicle(mode,SimpleNamespace(height=ground))
            vehicle.x=vehicle.z=vehicle.heading=0.
            vehicle.advance(.5,ground,(-1.,1.,-1.,1.))
            if mode=='boat':self.assertEqual(vehicle.z,1.)
            else:self.assertGreater(vehicle.z,1.)

    def test_rebuilt_identical_tile_retains_its_collision_index_and_gpu_identity(self):
        from array import array
        from pnw.regional_scenery import FlightTileCache
        cache=FlightTileCache()
        values=array('f',range(21))
        first=cache.intern(memoryview(values))
        first.obstacles=object()
        self.assertIs(cache.intern(memoryview(values)),first)
        values[1]+=1
        self.assertIsNot(cache.intern(memoryview(values)),first)

    def test_flight_swaps_only_changed_gpu_tiles(self):
        from array import array
        from unittest.mock import Mock
        from pnw.regional_scenery import FlightTile
        from pnw.scene import RainierView
        vertices=array('f',[0.,1.,0.,.2,.3,.4,0.]*3)
        a,b,c=(FlightTile(memoryview(vertices)) for _ in range(3))
        self.assertEqual(a,vertices)
        calls=[]
        upload=Mock(side_effect=lambda handle,n,slots,ptrs,counts,mask:calls.append(
            (list(zip(slots,counts)),[i for i,v in enumerate(mask) if v])))
        ctx=SimpleNamespace(handle=None,check=lambda _:None,lib=SimpleNamespace(pocket_scene_city_tiles=upload))
        view=SimpleNamespace(city_tile_slots={},city_tile_buffers={})
        for wanted in ((a,b),(b,c),(c,b),(a,b),()):
            RainierView.present_city_tiles(view,ctx,wanted)
        self.assertEqual(calls,[([(0,3),(1,3)],[0,1]), ([(2,3)],[1,2]),
                                ([],[0,1]), ([(0,0),(1,0),(2,0)],[])])

    def test_street_handoff_preserves_triangles_and_reuses_identical_districts(self):
        from pnw.regional_scenery import StreetMesh,FlightTileCache
        cache=FlightTileCache()
        def prepare():
            mesh=StreetMesh()
            mesh.extend(range(21))
            for _,_,_,_,value in mesh.building_rows(((2,3,1,'house',21),(2,3,2,'tree',42),
                                                    (3,3,3,'building',63),(2,3,4,'garage',84))):
                mesh.extend(range(value,value+21))
            mesh.extend(range(105,126))
            tiles=mesh.split_buildings(cache)
            self.assertEqual([t.district for t in tiles],[(2,3),(3,3)])
            self.assertEqual(list(mesh),[*range(21),*range(42,63),*range(105,126)])
            self.assertEqual(list(tiles[0]),[*range(21,42),*range(84,105)])
            self.assertEqual(list(tiles[1]),list(range(63,84)))
            return tiles
        first=prepare()
        self.assertEqual([t.serial for t in first],[t.serial for t in prepare()])

    def test_district_swap_keeps_old_slot_until_complementary_fade_finishes(self):
        from array import array
        from unittest.mock import Mock
        from pnw.regional_scenery import FlightTile
        from pnw.scene import RainierView
        values=memoryview(array('f',[1.]*21))
        a,b,c=(FlightTile(values) for _ in range(3))
        a.district=b.district=(7,8)
        c.district=(8,8)
        writes=[]
        upload=Mock(side_effect=lambda _,n,slots,ptrs,counts,mask,size:writes.append((n,list(mask[:3]))))
        ctx=SimpleNamespace(handle=None,check=lambda _:None,lib=SimpleNamespace(
            pocket_scene_city_tiles_sized=upload,pocket_scene_city_fades=True))
        view=SimpleNamespace(city_tile_slots={},city_tile_buffers={},neighborhood=SimpleNamespace(render_tiles=[a]))
        for wanted in ([a],[b],[b,c],[c,b],[a,c],[]):
            RainierView.present_city_tiles(view,ctx,wanted)
        self.assertEqual(writes,[(1,[1,0,0]),(1,[3,2,0]),(1,[4,1,2]),(0,[2,3,1]),(3,[0,0,0])])

    def test_laptop_keeps_return_tiles_without_drawing_them(self):
        from array import array
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import FlightTile,flight_cache_limits
        from pnw.scene import RainierView
        upload=Mock()
        ctx=SimpleNamespace(handle=None,check=lambda _:None,lib=SimpleNamespace(pocket_scene_city_tiles_sized=upload))
        view=SimpleNamespace(city_tile_slots={},city_tile_buffers={})
        vertices=memoryview(array('f',[0.]*21))
        tiles=[FlightTile(vertices) for _ in range(147)]
        with patch.dict('os.environ',POCKET_FLIGHT_CACHE='large',POCKET_TERMUX='0'):
            for start in (0,49,98,0):
                RainierView.present_city_tiles(view,ctx,tiles[start:start+49])
            _,changes,_,_,_,mask,capacity=upload.call_args.args
            self.assertEqual(capacity,flight_cache_limits().gpu_slots)
            self.assertEqual(changes,0)
            self.assertEqual(sum(mask),49)
            self.assertEqual(len(view.city_tile_buffers),147)
        with patch.dict('os.environ',clear=True),patch('sys.platform','darwin'):
            self.assertEqual(flight_cache_limits().gpu_slots,capacity)
        with patch.dict('os.environ',POCKET_FLIGHT_CACHE='large',POCKET_TERMUX='1'):
            self.assertEqual(flight_cache_limits().gpu_slots,98)

    def test_inactive_gpu_buffers_obey_phone_budget_and_slot_limit(self):
        from unittest.mock import Mock,patch
        from pnw.scene import RainierView
        class Tile:
            itemsize=4
            def __init__(self,serial):self.serial=serial
            def __len__(self):return 21
            def buffer_info(self):return (123,21)
        upload=Mock()
        ctx=SimpleNamespace(handle=None,check=lambda _:None,lib=SimpleNamespace(pocket_scene_city_tiles=upload))
        # Tile 0 is older and cannot fit once tile 1 is retained.
        view=SimpleNamespace(city_tile_slots={0:0,1:1},city_tile_buffers={0:(0,3*1024**2),1:(1,3*1024**2)})
        with patch.dict('os.environ',POCKET_TERMUX='1'):
            RainierView.present_city_tiles(view,ctx,[Tile(2)])
        self.assertEqual(set(view.city_tile_buffers),{1,2})
        self.assertEqual(set(view.city_tile_slots),{2})
        RainierView.present_city_tiles(view,ctx,[Tile(i) for i in range(3,101)])
        self.assertEqual(set(view.city_tile_slots.values()),set(range(98)))
        self.assertEqual(view.city_tile_buffers.keys(),view.city_tile_slots.keys())

    def test_sand_point_legacy_spike_is_corrected_on_cached_load(self):
        from array import array
        import tempfile,zlib
        from unittest.mock import patch
        _,_,_,_,nx,nz=pnw_terrain.GRIDS['sound']
        index=264*nx+107
        with tempfile.TemporaryDirectory() as tmp,patch('data_paths.rainier_cache',return_value=Path(tmp)):
            samples=array('h',[5])*(nx*nz)
            samples[index]=292
            if sys.byteorder!='little':samples.byteswap()
            (Path(tmp)/'sound-terrarium-v1.i16.zlib').write_bytes(zlib.compress(samples.tobytes()))
            self.assertEqual(pnw_terrain.elevations('sound')[index],292)
            import struct
            overlay=struct.pack('<4Hh',107,264,1,1,7)
            (Path(tmp)/'lake-overview.i16.zlib').write_bytes(zlib.compress(overlay))
            loaded=pnw_terrain.elevations('sound')
            self.assertEqual(loaded[index],7)
            self.assertEqual(loaded[0],5)

    def test_neighborhood_prioritizes_center_and_reuses_tiles_after_crossing(self):
        from unittest.mock import patch
        imagery=pnw_terrain.FlightImagery()
        self.addCleanup(imagery.close)
        width=pnw_terrain.PATCH_WIDTH
        def settle(x,source,driving=False):
            imagery.update(x,0,None,source,driving=driving)
            for i in range(60):
                if not imagery.jobs:return
                self.assertLessEqual(len(imagery.jobs),2)
                for job in imagery.jobs.values():job.result()
                imagery.update(x,0,None,source,driving=driving)
            self.fail('Tile queue did not finish')
        with patch('pnw.terrain.local_photo',side_effect=lambda key,field,source,size,refresh:((b'image',None),size)) as load:
            settle(0,'Aerial',driving=True)
            self.assertEqual(list(imagery.resident.values()),[((0,0),'Aerial',2048)])
            settle(width*.45,'Aerial',driving=True)
            self.assertEqual(len(imagery.resident),2)
            settle(width*.55,'Aerial',driving=True)
            self.assertIn(((2,0),'Aerial',2048),imagery.resident.values())
            settle(0,'Aerial')
            sizes=[size for key,source,size in imagery.resident.values()]
            # The higher resolution tile from the drive stays resident in flight.
            self.assertEqual([sizes.count(n) for n in (2048,1024,512)],[2,7,16])
            settle(width,'Drawn terrain')
            load.reset_mock()
            settle(2*width,'Drawn terrain')
            self.assertEqual(load.call_count,5)
            self.assertEqual(len(imagery.resident),25)

    def test_cold_photo_uses_smaller_download_before_map_fill(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        photo=bytes(1024**2*3)
        with (TemporaryDirectory() as tmp,patch('data_paths.rainier_cache',return_value=Path(tmp)),
              patch('pnw.terrain.offline',return_value=False),
              patch.dict('os.environ',TERRAIN_AERIAL=''),
              patch('pnw.terrain.flight_patch',side_effect=[OSError(),(photo,None)]) as fetch):
            self.assertEqual(pnw_terrain.load_surface((2,2),None,'Aerial',2048),(photo,None))
            self.assertEqual([call.args[2] for call in fetch.call_args_list],[2048,1024])

    def test_aerial_retries_map_fill_and_keeps_the_best_photo(self):
        from unittest.mock import patch
        imagery=pnw_terrain.FlightImagery()
        self.addCleanup(imagery.close)
        def update():
            return imagery.update(0,0,None,'Aerial',driving=True)
        def finish():
            self.assertIsNone(update())
            job,=imagery.jobs.values()
            job.exception(timeout=2)
            return update()
        with (patch('pnw.terrain.offline',return_value=False),
              patch('pnw.terrain.time.monotonic',return_value=0.) as clock,
              patch('pnw.terrain.load_surface',side_effect=OSError),
              patch('pnw.terrain.map_patch',return_value=(b'map',None)),
              patch('pnw.terrain.flight_patch',side_effect=[OSError(),(bytes(2048**2*3),None)]),
              patch('pnw.terrain.photo_levels',side_effect=lambda rgb,relief:(rgb,relief))):
            self.assertEqual(finish()[2],b'map')
            self.assertEqual(imagery.resident[0],((0,0),'Aerial',0))
            clock.return_value=5.
            self.assertIsNone(update())
            self.assertFalse(imagery.jobs)
            clock.return_value=11.
            self.assertIsNone(finish())
            self.assertEqual(imagery.resident[0][2],0)
            clock.return_value=42.
            self.assertEqual(len(finish()[2]),2048**2*3)
            self.assertEqual(imagery.resident[0][2],2048)
            self.assertIsNotNone(imagery.complete)

    def test_survey_prefetch_is_staged_until_crossing_and_reused(self):
        import os
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        def step(x,v):
            result=horizon.update(x,0,None,'Local',flight_speed=abs(v),velocity=(v,0))
            if horizon.job:horizon.job.result()
            return result[1]
        with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium'}), patch(
                'pnw.stream_ground.fine_available',return_value=False), patch(
                'pnw.stream_ground.streamed_patch',return_value=(b'image',('height','mesh'))) as load:
            step(295,0)
            current=step(295,0)
            self.assertEqual(current[0],109)
            self.assertEqual(load.call_count,1)
            self.assertIsNone(step(295,40))
            self.assertIsNone(step(305,40))
            self.assertEqual(load.call_count,2)
            self.assertEqual(horizon.resident[109][0],current[1])
            self.assertIsNone(step(330,40))
            self.assertIsNone(step(318,40))
            crossing=step(405,40)
            self.assertNotEqual(crossing[1],current[1])
            self.assertEqual(horizon.resident[109][0],crossing[1])
            self.assertEqual(load.call_count,2)
            step(405,-40)
            step(405,0)
            self.assertIsNone(horizon.ahead)
            self.assertEqual(horizon.resident[109][0],crossing[1])

    def test_plane_can_move_while_first_installed_survey_builds(self):
        import os
        from concurrent.futures import Future
        from unittest.mock import patch
        from pnw.stream_ground import FLIGHT_WIDTH
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        first=Future()
        with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium'}), \
             patch.object(horizon.pool,'submit',return_value=first) as submit:
            def fly(x):return horizon.update(x,0,None,'Local',aircraft=True,flight_speed=38)[1]
            self.assertIsNone(fly(35))
            self.assertIsNone(fly(85))
            first.set_result((b'image',('height','mesh')))
            self.assertEqual(fly(125)[:2],(109,(0.,0.)))
            self.assertEqual(horizon.resident[109],((0.,0.),FLIGHT_WIDTH))
            self.assertEqual(submit.call_count,1)

    def test_warm_street_photo_is_visible_without_waiting_for_wider_imagery(self):
        from unittest.mock import patch
        from concurrent.futures import Future
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        base=object()
        with patch('pnw.terrain.flight_patch',return_value=(b'near',(base,b'mesh'))) as load, patch.object(
                horizon.pool,'submit',side_effect=lambda *a:Future()):
            horizon.prime_street_photo(0,0,base)
            load.assert_called_once_with((0.,0.),base,2048,512,cache_only=True)
            self.assertIn(110,horizon.departure_surface(base).tiles)
            def update(x):return horizon.update(x,0,base,'Street',velocity=(12.,0.),allow_survey=False)[1]
            self.assertEqual(update(0)[:3],(110,(0.,0.),b'near'))
            horizon.job.set_result((b'wide',(base,b'mesh')))
            self.assertEqual(update(100)[0],109)
            self.assertEqual(horizon.pending,(110,((1/16,0.),512)))
            horizon.job.set_result((b'next',(base,b'mesh')))
            self.assertIsNone(update(115))
            self.assertEqual(update(130)[:3],(110,(1/16,0.),b'next'))

    def test_missing_departure_photo_never_fetches_on_loader(self):
        import tempfile
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        with tempfile.TemporaryDirectory() as folder, patch('data_paths.rainier_cache',return_value=Path(folder)), patch(
                'pnw.terrain.urlopen') as fetch:
            horizon.prime_street_photo(0,0,object())
            fetch.assert_not_called()
            self.assertFalse(horizon.retry)
            self.assertIsNone(horizon.ahead)

    def test_departure_survey_is_visible_on_first_frame_and_return_reuses_geometry(self):
        from pnw.stream_ground import FLIGHT_WIDTH
        from unittest.mock import patch
        import os
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        base=object()
        with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium'}), patch(
                'pnw.stream_ground.streamed_patch',side_effect=lambda *args,roads=None:(b'image',(object(),object()))) as build, patch(
                'pnw.stream_ground.survey_image',return_value=b'read image') as image:
            horizon.prime_departure(0,0,base,38.)
            _,tiles=horizon.visible_updates(0,0,base,'Local',aircraft=True,flight_speed=38.)
            self.assertEqual([tile[0] for tile in tiles],[109])
            for i in (1,2):horizon.prepare_survey(((i,0),FLIGHT_WIDTH),None,base,base)
            rgb,relief=horizon.prepare_survey(((0,0),FLIGHT_WIDTH),None,base,base)
            self.assertIs(relief,tiles[0][3])
            self.assertEqual(rgb,b'read image')
            self.assertEqual(build.call_count,3)
            image.assert_called_once()
            horizon.prepare_survey(((0,0),FLIGHT_WIDTH),None,base,object())
            self.assertEqual(build.call_count,4)

    def test_parked_plane_displays_both_installed_surveys_on_its_first_draw(self):
        from unittest.mock import patch
        import os
        base=object()
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium','TERRAIN_FINE_DEM':'fine'}), patch(
                'pnw.stream_ground.streamed_patch',side_effect=lambda *args,roads=None:(b'image',(object(),object()))) as build:
            horizon.prime_departure(0,0,base,0.)
            _,tiles=horizon.visible_updates(0,0,base,'Local',aircraft=True)
            self.assertEqual([t[0] for t in tiles],[109,110])
            self.assertIs(build.call_args.args[1],tiles[0][3][0])
            self.assertEqual(build.call_count,2)

    def test_tunnel_drives_open_with_both_surveys_at_the_car(self):
        from array import array
        from unittest.mock import patch
        from pnw.scene import prepare_outing
        field=object()
        world=(field,None,array('f'),None,None,None,0)
        pack={'POCKET_TERRAIN_STREAM':'1','POCKET_TERRAIN_OFFLINE':'1',
              'TERRAIN_MEDIUM_DEM':'medium','TERRAIN_FINE_DEM':'fine'}
        for kind in pnw.SR99_DRIVES:
            with self.subTest(kind=kind), patch('pnw.regional_scenery.Neighborhood.prepare_drive') as prepare, patch.dict('os.environ',pack), patch.object(
                    pnw,'build_world',return_value=world), patch('pnw.seattle_places.BridgeRoads'), patch(
                    'pnw.stream_ground.streamed_patch',side_effect=lambda *args,roads=None:(b'photo',(object(),object()))) as build:
                *_,first,(car,horizon)=prepare_outing(kind,'Aerial')
                self.assertIs(first,prepare.return_value)
                self.assertEqual(prepare.call_args.args[:2],(car.x,car.z))
                self.addCleanup(horizon.close)
                _,tiles=horizon.visible_updates(car.x,car.z,field,'Street')
                self.assertEqual([tile[0] for tile in tiles],[109,110])
                for slot,_,_,(grid,_) in tiles:
                    self.assertIs(prepare.call_args.args[2].tiles[slot][3],grid)
                self.assertEqual(build.call_count,2)
                self.assertIs(build.call_args.args[1],tiles[0][3][0])

    def test_orbit_reuses_completed_survey_after_reversing(self):
        from unittest.mock import patch
        import os
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        def enter(x):
            for _ in range(3):
                _,tile=horizon.update(x,0,None,'Local',flight_speed=40)
                if tile:return tile
                horizon.job.result()
            self.fail('survey window did not load')
        with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium'}), patch(
                'pnw.stream_ground.streamed_patch',side_effect=lambda *args,roads=None:(b'image',(object(),'mesh'))) as build:
            first=enter(0)
            enter(640)
            again=enter(0)
            self.assertIs(first[3],again[3])
            self.assertEqual(build.call_count,2)

    def test_driving_photo_transfer_keeps_rows_and_level_order_within_budget(self):
        from pnw.terrain import PhotoPyramid
        import importlib.util
        if not importlib.util.find_spec('PIL'):self.skipTest('Pillow unavailable')
        rgb=bytes(range(192))
        pyramid=PhotoPyramid(rgb,8)
        restored=[bytearray() for _ in pyramid.levels]
        def upload(level,side,row,count,image):
            self.assertEqual(side,8>>level)
            self.assertEqual(len(restored[level]),row*side*3)
            restored[level].extend(image[row*side*3:(row+count)*side*3])
        for i in range(12):
            old=sum(map(len,restored))
            done=pyramid.transfer(upload,48)
            self.assertLessEqual(sum(map(len,restored))-old,48)
            if done:break
        self.assertTrue(done)
        self.assertEqual(restored,pyramid.levels)
        self.assertEqual([len(data) for data in restored],[192,48,12,3])

    def test_walk_streams_room_and_discards_stale_survey_after_exit(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            area=Neighborhood()
        area.cell=(0,0,False)
        area.loaded_key=(area.cell,())
        area.loader=Mock()
        area.loader.submit.side_effect=lambda *args,**kwargs:Future()
        area.update=Mock(side_effect=AssertionError('render thread rebuilt streets'))
        ground=Mock()
        ground.cell_detail.return_value=((),(1,))
        door=SimpleNamespace(x=510,z=20,contains=lambda x,z:False)
        area.doors=[door]
        def walk(x):return area.walk(x,20,ground,None,None)
        self.assertEqual(walk(510),(None,None))
        old=area.pending
        self.assertTrue(old.set_running_or_notify_cancel())
        self.assertEqual(walk(510),(None,None))
        self.assertIs(area.pending,old)
        self.assertIsNone(area.room)
        old.set_result(('obsolete','walls',{'room':door}))
        ground.cell_detail.return_value=((),(2,))
        self.assertEqual(walk(510),(None,None))
        self.assertIsNone(area.room)
        area.pending.set_result(('shop','walls',dict(room=door,walking_detail=True,loaded_key=(area.cell,(2,)))))
        self.assertEqual(walk(510),('shop','walls'))
        self.assertIs(area.room,door)
        # Crossing the tile seam inside the storefront buffer keeps the shop.
        self.assertEqual(walk(514),(None,None))
        self.assertIsNone(area.pending)
        self.assertEqual(walk(560),(None,None))
        old=area.pending
        area.drive(560,20,0,0,ground,None,None)
        self.assertTrue(old.cancelled())
        self.assertEqual(area.pending_cell,(1,0,False))

    def test_walk_consumes_prepared_arrival_once_and_rebuilds_when_boarding(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        cell=(0,0,False)
        first=('foot','walls',dict(cell=cell,loaded_key=(cell,()),walking_detail=True))
        with patch('pnw.regional_scenery.sqlite3.connect'):
            area=Neighborhood(first)
        area.loader=Mock()
        area.loader.submit.side_effect=lambda *args,**kwargs:Future()
        area.update=Mock(side_effect=AssertionError('duplicate arrival build'))
        self.assertEqual(area.walk(20,20,None,None,None),('foot','walls'))
        self.assertEqual(area.walk(20,20,None,None,None),(None,None))
        self.assertEqual(area.drive(20,20,0,0,None,None,None),(None,None))
        self.assertEqual(area.loaded_key,(cell,()))
        self.assertTrue(area.walking_detail)
        area.pending.set_result(('car','walls',dict(cell=cell,walking_detail=False)))
        self.assertEqual(area.drive(20,20,0,0,None,None,None),('car','walls'))
        self.assertFalse(area.walking_detail)
        area.loader.submit.assert_called_once()

    def test_walk_cell_worker_builds_collision_snapshot_from_bundled_pack(self):
        from pnw import front_street,town_walk
        from pnw.regional_scenery import Neighborhood
        field=town_walk.world('leavenworth')[0]
        area=Neighborhood(source=field.scenery_path)
        self.addCleanup(area.close)
        gx,gz=front_street.GAZEBO
        area.cell=(math.floor(gx/512),math.floor(gz/512),False)
        area.loaded_key=area.cell,()
        def walk():return area.walk(gx,gz,lambda x,z:356.,field,None)
        self.assertEqual(walk(),(None,None))
        area.pending.result(timeout=30)
        mesh,walls=walk()
        self.assertTrue(mesh)
        self.assertTrue(area.walking_detail)
        self.assertAlmostEqual(walls.roof_height(gx,gz,ceiling=358.),356.14,places=2)
        self.assertEqual(walk(),(None,None))
        self.assertIsNone(area.pending)

    def test_drive_keeps_late_road_and_wall_snapshot_until_exact_cell_arrives(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            area=Neighborhood()
        area.cell=(0,0,False)
        area.loaded_key=(area.cell,())
        area.loader=Mock()
        area.loader.submit.side_effect=lambda *args:Future()
        ground=Mock()
        ground.cell_detail.return_value=(),()
        def drive(x):return area.drive(x,256,math.pi/2,350,ground,None,None)
        drive(480)
        late=area.pending
        self.assertEqual(area.pending_cell,(1,0,False))
        self.assertEqual(drive(1060),(None,None))
        self.assertIs(late,area.pending)
        self.assertFalse(area.obsolete.is_set())
        late.set_result(('road','walls',{'cell':area.pending_cell}))
        self.assertEqual(drive(1110),('road','walls'))
        self.assertEqual(area.loaded_key,((1,0,False),()))
        self.assertEqual(area.pending_cell,(2,0,False))
        area.pending.set_result(('exact','new walls',{'cell':area.pending_cell}))
        self.assertEqual(drive(1220),('exact','new walls'))
        # A stale survey is never accepted, even if the next mesh is closer.
        area.pending.set_result(('obsolete','old walls',{'cell':area.pending_cell}))
        ground.cell_detail.return_value=(),('new survey',)
        self.assertEqual(drive(2050),(None,None))
        self.assertEqual(area.cell,(2,0,False))
        self.assertEqual(area.pending_key,((4,0,False),('new survey',)))

    def test_drive_prefetch_follows_turn_and_survives_red_light(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            area=Neighborhood()
        area.cell=(0,0,False)
        area.loaded_key=area.cell,()
        area.loader=Mock()
        area.loader.submit.side_effect=lambda *args:Future()
        pilot=Mock()
        pilot.lane_ahead.return_value=[(470,460,1,0,10,0),(480,460,0,1,90,10)]
        area.drive(470,460,math.pi/2,8,None,None,None,pilot=pilot)
        self.assertEqual(area.pending_cell,(0,1,False))
        area.pending.set_result(('prepared','walls',{'cell':area.pending_cell}))
        self.assertEqual(area.drive(480,460,0,0,None,None,None,pilot=pilot),(None,None))
        self.assertEqual(area.drive(480,515,0,0,None,None,None),('prepared','walls'))
        area.loader.submit.assert_called_once()

    def test_drive_catches_up_without_rebuilding_the_cell_it_is_leaving(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            area=Neighborhood()
        area.cell=(0,0,False)
        area.loaded_key=area.cell,()
        area.loader=Mock()
        area.loader.submit.side_effect=lambda *args:Future()
        def drive(x):return area.drive(x,256,math.pi/2,350,None,None,None)
        drive(970)
        self.assertEqual(area.pending_cell,(2,0,False))
        area.pending.set_result(('next','walls',{'cell':area.pending_cell}))
        self.assertEqual(drive(980),('next','walls'))
        self.assertIsNone(area.pending)
        drive(990)
        self.assertIsNone(area.pending)
        drive(1040)
        self.assertEqual(area.pending_cell,(3,0,False))

    def test_drive_finishes_resident_survey_refresh_across_boundary(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            area=Neighborhood()
        area.cell=(0,0,False)
        area.loaded_key=area.cell,('old',)
        area.loader=Mock()
        area.loader.submit.side_effect=lambda *args:Future()
        ground=Mock()
        ground.cell_detail.return_value=(),('new',)
        def drive(x):return area.drive(x,256,math.pi/2,350,ground,None,None)
        drive(480)
        refresh=area.pending
        self.assertEqual(area.pending_cell,area.cell)
        self.assertEqual(drive(540),(None,None))
        self.assertIs(area.pending,refresh)
        self.assertFalse(area.obsolete.is_set())
        refresh.set_result(('updated road','updated walls',{'cell':area.cell}))
        self.assertEqual(drive(580),('updated road','updated walls'))
        self.assertEqual(area.loaded_key,(area.cell,('new',)))
        self.assertEqual(area.pending_cell,(1,0,False))

    def test_drive_jump_replaces_obsolete_prefetch_off_thread(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            area=Neighborhood()
        area.cell=(0,0,False)
        area.loaded_key=(area.cell,())
        area.loader=Mock()
        area.loader.submit.side_effect=lambda *args:Future()
        area.update=Mock(side_effect=AssertionError('render thread rebuilt streets'))
        def drive(x):return area.drive(x,20,math.pi/2,25,None,None,None)
        drive(450)
        old=area.pending
        self.assertEqual(drive(1700),(None,None))
        self.assertTrue(old.cancelled())
        self.assertEqual(area.cell,(0,0,False))
        self.assertEqual(area.pending_cell,(3,0,False))
        area.pending.set_result(('mesh','walls',{'cell':area.pending_cell}))
        self.assertEqual(drive(1700),('mesh','walls'))
        self.assertEqual(area.cell,(3,0,False))


    def test_airborne_neighborhood_prefetch_revisit_and_ground_change(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            neighborhood=Neighborhood()
        neighborhood.loader=Mock()
        def submit(fn,x,z,*args):
            future=Future()
            future.set_running_or_notify_cancel()
            return future
        neighborhood.loader.submit.side_effect=submit
        ground=Mock()
        ground.cell_detail.return_value=(),()
        def fly(x,speed=0):
            return neighborhood.drive(x,20,math.pi/2,speed,ground,None,None,airborne=True)
        def finish():
            mesh,walls=object(),object()
            neighborhood.pending.set_result((mesh,walls,{'cell':neighborhood.pending_cell}))
            return mesh,walls
        fly(300)
        first=finish()
        self.assertEqual(fly(400,50),first)
        fly(585,50)
        second=finish()
        self.assertEqual(fly(480,50),(None,None))
        self.assertEqual(neighborhood.cell,(0,0,True))
        self.assertEqual(fly(540),(None,None))
        self.assertEqual(fly(660),second)
        self.assertEqual(fly(350),first)
        self.assertEqual(neighborhood.loader.submit.call_count,2)
        self.assertEqual(neighborhood.loader.submit.call_args.args[1:3],(768,256))
        fly(1140,60)
        ground.cell_detail.return_value=(),('new survey',)
        fly(980)
        self.assertTrue(neighborhood.obsolete.is_set())
        finish()
        self.assertEqual(fly(980),(None,None))
        replacement=finish()
        self.assertEqual(fly(980),replacement)

        # Cold-start work is still usable after crossing the first boundary
        # if its detailed roads cover the plane and the survey still matches.
        neighborhood.cell=None
        neighborhood.air_snapshots.clear()
        fly(490)
        overlapping=finish()
        self.assertEqual(fly(525),overlapping)
        self.assertEqual(neighborhood.cell,(0,0,True))
        ground.cell_detail.return_value=(),('later survey',)
        fly(525)
        neighborhood.pending.set_result(None)  # Worker stopped at a tile boundary.
        self.assertEqual(fly(525),(None,None))
        self.assertFalse(neighborhood.obsolete.is_set())
        self.assertEqual(neighborhood.pending_key[1],('later survey',))

    def test_first_nine_cells_publish_then_expand_without_moving(self):
        from concurrent.futures import Future
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            neighborhood=Neighborhood()
        neighborhood.loader=Mock()
        neighborhood.loader.submit.side_effect=lambda *args:Future()
        ground=lambda x,z:0.
        def fly():return neighborhood.drive(256,256,0,0,ground,None,None,True)
        def finish(radius):
            mesh,walls=object(),object()
            neighborhood.pending.set_result((mesh,walls,{'cell':(0,0,True),'flight_radius':radius}))
            return mesh,walls
        self.assertEqual(fly(),(None,None))
        self.assertEqual(neighborhood.loader.submit.call_args.args[-2],1)
        first=finish(1)
        self.assertEqual(fly(),first)
        self.assertEqual(neighborhood.loader.submit.call_args.args[-2],3)
        full=finish(3)
        self.assertEqual(fly(),full)
        self.assertEqual(fly(),(None,None))
        self.assertEqual(neighborhood.loader.submit.call_count,2)

    def test_fast_flight_uses_completed_neighbor_after_passing_it(self):
        from unittest.mock import Mock,patch
        from pnw.regional_scenery import Neighborhood
        with patch('pnw.regional_scenery.sqlite3.connect'):
            neighborhood=Neighborhood()
        ground=Mock()
        ground.cell_detail.return_value=(),()
        neighborhood.cell=(0,0,True)
        neighborhood.loaded_key=(neighborhood.cell,())
        intermediate=(1,0,True)
        mesh,walls=object(),object()
        neighborhood.air_snapshots[intermediate,()]=(mesh,walls,{'cell':intermediate})
        neighborhood.loader=Mock()
        self.assertEqual(neighborhood.drive(1070,256,math.pi/2,40,ground,None,None,True),
                         (mesh,walls))
        self.assertEqual(neighborhood.cell,intermediate)
        self.assertEqual(neighborhood.pending_cell,(2,0,True))

    def test_slow_survey_extends_prefetch_lead(self):
        import os
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium'}), patch(
                'pnw.stream_ground.fine_available',return_value=False), patch(
                'pnw.stream_ground.streamed_patch',return_value=(b'image',('height','mesh'))), patch(
                'pnw.terrain.time.monotonic') as clock:
            clock.return_value=0.
            horizon.update(240,0,None,'Local',velocity=(40,0))
            horizon.job.result()
            clock.return_value=5.
            horizon.update(240,0,None,'Local',velocity=(40,0))
            horizon.update(240,0,None,'Local',velocity=(40,0))
            # Four seconds from this boundary, beyond the initial three-second lead.
            self.assertEqual(horizon.pending,(109,((640/pnw_terrain.PATCH_STEP,0),1280)))
            horizon.job.result()

    def test_prefetched_fine_window_uses_its_active_parent(self):
        import os
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        def step(x,speed):
            removed,tile=horizon.update(x,0,None,'Local',flight_speed=speed,velocity=(speed,0))
            if horizon.job:horizon.job.result()
            return removed,tile
        def build(key,parent,width,field,*,roads=None):
            return b'image',((key,width),'mesh')
        with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium'}), patch(
                'pnw.stream_ground.fine_available',return_value=True), patch(
                'pnw.stream_ground.streamed_patch',side_effect=build) as load:
            step(15,10)
            step(15,10)
            step(15,10)
            step(15,10)
            _,tile=step(42,10)
            self.assertEqual(tile[0],110)
            self.assertEqual(load.call_count,3)
            self.assertEqual(load.call_args.args[1],horizon.stream_parent)
            step(390,0)
            step(390,0)
            step(390,10)
            step(390,10)
            removed,parent=step(405,10)
            self.assertEqual(parent[0],109)
            self.assertIn(110,removed)
            _,child=step(405,10)
            self.assertEqual(child[0],110)
            self.assertEqual(load.call_args.args[1],horizon.stream_parent)

    def test_crossing_with_visible_fine_mesh_publishes_replacements_together(self):
        import os
        from concurrent.futures import wait
        from pnw.stream_ground import FINE_WIDTH
        from unittest.mock import patch
        for fail_child in (False,True):
            with self.subTest(fail_child=fail_child):
                horizon=pnw_terrain.FlightHorizon()
                self.addCleanup(horizon.close)
                def build(key,parent,width,field,*,roads=None):
                    if fail_child and width==FINE_WIDTH and parent[0]!=(0,0):
                        raise OSError('survey unavailable')
                    return b'image',((key,width),'mesh')
                def step(x):
                    removed,tiles=horizon.visible_updates(x,0,None,'Local')
                    if horizon.job:
                        # Wait deterministically, including the simulated read failure.
                        wait([horizon.job])
                    return removed,[tile[0] for tile in tiles]
                with patch.dict(os.environ,{'POCKET_TERRAIN_STREAM':'1','TERRAIN_MEDIUM_DEM':'medium'}), patch(
                        'pnw.stream_ground.fine_available',return_value=True), patch(
                        'pnw.stream_ground.streamed_patch',side_effect=build):
                    for _ in range(3):step(0)
                    for _ in range(3):step(390)
                    self.assertIn(110,horizon.resident)
                    self.assertEqual(step(405),([],[]))
                    self.assertEqual(step(405),([],[]))
                    self.assertEqual(step(405),([110],[109]) if fail_child else ([],[109,110]))
                    self.assertEqual(step(405),([],[]))

    def test_landmark_uses_resident_local_tile_and_returns_after_eviction(self):
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        key=pnw_terrain.LANDMARKS[0]
        def settle(local):
            dropped=[]
            for _ in range(32):
                removed,_=horizon.update(0,0,None,'50 km',allow_survey=False,local_landmarks=local)
                dropped.extend(removed)
                if horizon.job is None:return dropped
                horizon.job.result()
            self.fail('landmark requests did not finish')
        with patch('pnw.terrain.flight_patch',return_value=(b'image',None)) as load:
            settle((key,))
            self.assertNotIn(25,horizon.resident)
            self.assertFalse(any(call.args[0]==key for call in load.call_args_list))
            settle(())
            self.assertEqual(horizon.resident[25],(key,pnw_terrain.PATCH_WIDTH))
            self.assertEqual(settle((key,)),[25])

    def test_auto_horizon_does_not_block_on_host_memory(self):
        from unittest.mock import patch
        from concurrent.futures import Future
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        probe=Future()
        with patch.object(horizon.pool,'submit',side_effect=[probe,Future()]) as submit:
            horizon.update(0,0,None,'Auto')
            horizon.update(0,0,None,'Auto')
            self.assertEqual(submit.call_count,2)
            self.assertEqual(horizon.auto,90)
            probe.set_result(800*1024**2)
            horizon.update(0,0,None,'Auto')
            self.assertEqual(horizon.auto,50)

    def test_airborne_traffic_leads_the_plane_but_stays_local_on_approach(self):
        from pnw.traffic import Traffic
        self.assertEqual(Traffic.flight_focus(10,20,0,75),(10,20))
        self.assertEqual(Traffic.flight_focus(10,20,0,350),(10,320))
        x,z=Traffic.flight_focus(10,20,math.pi/2,3000)
        self.assertAlmostEqual(x,910)
        self.assertAlmostEqual(z,20)

    def test_airborne_sample_expires_on_move_time_survey_or_new_tick(self):
        from pnw.traffic import Traffic
        traffic=Traffic()
        ground=object()
        traffic.last=2.
        traffic.air_frame=2.,ground,10,20,'frame'
        self.assertEqual(traffic.flight_frame(12,20,2.05,ground)[0],'frame')
        for args in ((10,20,1.9,ground),(10,20,2.08,ground),(10,20,2.05,object()),(90,20,2.05,ground)):
            self.assertIsNone(traffic.flight_frame(*args)[0])
        traffic.last=2.04
        self.assertIsNone(traffic.flight_frame(12,20,2.05,ground)[0])

    def test_flight_traffic_keeps_a_reserve_and_expands_into_sparse_areas(self):
        from pnw.traffic import Traffic
        traffic=Traffic()
        traffic.center=(0,0)
        self.assertEqual(traffic.flight_radius(0,0,850,96),1500.)
        traffic.visible=[(6*i,) for i in range(200)]
        self.assertEqual(traffic.flight_radius(0,0,850,96),750.)
        traffic.visible=[]
        self.assertEqual(traffic.flight_radius(20,0,850,96),774.)
        self.assertEqual(traffic.flight_radius(1000,0,850,96),1500.)
        self.assertEqual(traffic.flight_radius(0,0,20,96),670.)

    def test_horizon_keeps_landmarks_and_releases_tiles_under_memory_pressure(self):
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        def settle(x,setting='Auto'):
            removed=[]
            for i in range(100):
                drops,_=horizon.update(x,0,None,setting)
                removed.extend(drops)
                if horizon.memory_job:horizon.memory_job.result()
                elif not horizon.job:return removed
                if horizon.job:horizon.job.result()
            self.fail('Horizon did not settle')
        with patch('pnw.terrain.flight_patch',return_value=(b'image',None)), patch(
                'pnw.terrain.available_memory',return_value=4*1024**3) as memory:
            settle(0)
            self.assertEqual(len(horizon.resident),52)
            pins={i:horizon.resident[i] for i in (25,26,27)}
            settle(3*pnw_terrain.HORIZON_WIDTH)
            self.assertEqual({i:horizon.resident[i] for i in pins},pins)
            memory.return_value=None
            horizon.next_sample=0
            settle(0)
            self.assertEqual(len(horizon.resident),52)
            settle(0,'120 km')
            self.assertEqual(len(horizon.resident),84)
            memory.return_value=800*1024**2
            horizon.next_sample=0
            self.assertEqual(len(settle(0)),72)
            self.assertEqual(len(horizon.resident),12)
            memory.return_value=128*1024**2
            horizon.next_sample=0
            self.assertEqual(len(settle(0)),12)
            self.assertFalse(horizon.resident)
        args=lambda w:parse_qs(urlparse(pnw_terrain.aerial_url((8,-8),width=w)).query)
        def extent(w):
            a,b,c,d=map(float,args(w)['bbox'][0].split(','))
            return (a+c)/2,(b+d)/2,c-a
        near=extent(pnw_terrain.PATCH_WIDTH)
        far=extent(pnw_terrain.HORIZON_WIDTH)
        for i in (0,1):self.assertAlmostEqual(near[i],far[i])
        self.assertAlmostEqual(far[2],4*near[2])

    def test_wide_mixed_relief_keeps_lowland_ridge_at_all_photo_scales(self):
        from geometry import HeightField,Vec
        from pnw.elevation import surface
        # The narrow ridge sits between vertices of a photo-aligned grid.
        # High terrain elsewhere in the photo still uses the supplied survey.
        values=tuple(float((0,100,0,800,900)[i]) for j in range(5) for i in range(5))
        field=HeightField(5,5,Vec(-242,0,-262),120,130,values)
        dem=(1200.,)*(129*129)
        grid,mesh=pnw_terrain.relief_mesh((0,0),field,dem,width=400)
        ridge=field.origin.x+field.dx
        for x in (ridge-2,ridge,ridge+2):
            self.assertAlmostEqual(surface(grid,x,7),surface(field,x,7),places=5)
        self.assertGreater(surface(grid,150,0),surface(field,150,0))
        self.assertAlmostEqual(mesh[7*grid.nx+2],grid.origin.z+grid.dz,places=4)

    def test_exterior_tile_renders_real_lowland_elevation(self):
        from geometry import HeightField,Vec
        field=HeightField(2,2,Vec(-4096,0,-4096),8192,8192,(200,)*4,'meters')
        dem=[65]*(129*129)
        patch,mesh=pnw_terrain.relief_mesh((4,0),field,dem)
        self.assertEqual(mesh.columns,patch.nx)
        self.assertEqual(len(mesh)//7,patch.nx*patch.nz)
        self.assertEqual(set(patch.values),{65.})
        self.assertEqual(set(mesh[1::7]),{65.})
        with self.assertRaises(ValueError):pnw_terrain.relief_mesh((4,0),field)

    def test_drawn_surface_uses_map_vectors_and_preserves_islands_offline(self):
        from unittest.mock import patch
        from geometry import HeightField,Vec
        from struct import Struct
        field=HeightField(2,2,Vec(-8192,0,-8192),16384,16384,(125,)*4,'meters')
        def coords(*points):
            return [pnw_terrain.patch_corner(x,z) for x,z in points]
        water={'rings':[coords((-2500,-2500),(2500,-2500),(2500,2500),(-2500,2500)),
                        coords((-400,-400),(400,-400),(400,400),(-400,400))]}
        road={'kind':'primary','points':coords((-3000,1024),(3000,1024))}
        with patch('pnw.terrain.urlopen',side_effect=AssertionError('downloaded while drawing terrain')), \
                patch('map_hydrography.polygons_in',return_value=(water,)), \
                patch('map_geography.selected_geography',return_value=((),(road,),())):
            rgb,_=pnw_terrain.load_surface((0,0),field,'Drawn terrain')
        def color(x,y):return Struct('3B').unpack_from(rgb,3*(1024*y+x))
        self.assertEqual(color(512,700),(47,92,107))
        self.assertEqual(color(512,512),color(512,1000))
        self.assertEqual(color(512,640),(134,129,113))
        self.assertEqual(color(512,384),(47,92,107))

    def test_aerial_registration(self):
        args=parse_qs(urlparse(pnw_terrain.aerial_url()).query)
        x0,y0,x1,y1=map(float,args['bbox'][0].split(','))
        self.assertAlmostEqual((x1-x0)/(y1-y0),5/6)
        lat,_,_,_,nx,nz=pnw.GRIDS['sound']
        spacing=pnw.layout('sound')[2]
        for name,lat,lon in pnw.PLACES:
            x,z=pnw.location('sound',lat,lon)
            self.assertLess(abs(x),nx*spacing/2,name)
            self.assertLess(abs(z),nz*spacing/2,name)
            merc_x=lon*20037508.342789245/180
            self.assertAlmostEqual((merc_x-x0)/(x1-x0),.5+x/((nx-1)*spacing),places=7)

    def test_market_street_arrival_faces_the_arcade(self):
        from pnw import pike_market
        from pnw.seattle_places import arcade_origin
        center=arcade_origin()
        x,z,yaw,pitch=pike_market.arrival(center)
        self.assertGreater(x,center[0])
        self.assertGreater(z,center[1])
        self.assertAlmostEqual(x+38*math.sin(yaw),center[0])
        self.assertAlmostEqual(z+38*math.cos(yaw),center[1])
        self.assertLess(pitch,0)

    def test_counter_shoppers_can_browse_and_player_orders_queue(self):
        from pnw.market_life import FishCounter,actors
        counter=FishCounter()
        self.assertIsNone(counter.advance(5))
        self.assertEqual(counter.advance(12),0)
        counter.order(12.1)
        counter.order(12.2)
        self.assertEqual(counter.waiting,1)
        self.assertEqual(counter.advance(17),0)
        self.assertIsNone(counter.advance(44))
        self.assertNotIn(2,[a[0] for a in actors(44,lambda x,z:0,None)])
        arc=actors(14,lambda x,z:0,1.275)
        self.assertGreater(next(a[2] for a in arc if a[0]==2),2.)

    def test_market_walks_close_without_teleports_or_pivot_snaps(self):
        from pnw.market_life import actors
        def walkers(age):
            return [a for a in actors(age,lambda x,z:0,None) if a[0]==0]
        previous=walkers(0)
        for i in range(1,901):
            current=walkers(i*.1)
            for last,now in zip(previous,current):
                self.assertLess(math.hypot(now[1]-last[1],now[3]-last[3]),.22)
                self.assertLess(abs(math.remainder(now[4]-last[4],360)),18)
            previous=current

    def test_seeded_shopper_keeps_identity_and_purchase(self):
        from pnw.market_life import BOUQUET,actors,shopper
        def visitor(age):
            identity=shopper('flower table',0)
            return next(row for row in actors(age,lambda x,z:0,None)
                        if row[0]==0 and row[6]&~BOUQUET==identity)
        self.assertEqual(0,visitor(1)[6]&BOUQUET)
        self.assertEqual(visitor(1)[6]|BOUQUET,visitor(2)[6])
        self.assertEqual(visitor(2)[6],visitor(39)[6])
        self.assertNotEqual(shopper('market',1,'Seattle'),shopper('market',1,'Tacoma'))

    def test_plaza_dog_tracks_walker_on_sloping_ground(self):
        from pnw.market_life import plaza_walkers
        ground=lambda x,z:.1*x-.04*z
        for age in (0,9,70):
            owner,dog,*others=plaza_walkers(age,ground)
            self.assertEqual((owner[0],dog[0]),(0,7))
            self.assertAlmostEqual(dog[2],ground(dog[1],dog[3]))
            self.assertAlmostEqual(owner[2]-dog[2],dog[6])
            self.assertAlmostEqual(math.hypot(owner[1]-dog[1],owner[3]-dog[3]),math.hypot(.76,.30))
            self.assertEqual(len(others),3)

    def test_workers_rest_independently_and_reach_in_sequence(self):
        from pnw.market_life import actors
        def poses(age,since):
            return [a[5] for a in actors(age,lambda x,z:0,since) if a[0]==1]
        idle=poses(5,None)
        self.assertTrue(all(12<=pose<=13 for pose in idle))
        self.assertNotAlmostEqual(idle[0],idle[1])
        self.assertTrue(all(a!=b for a,b in zip(idle,poses(6,None))))
        self.assertAlmostEqual(poses(10,.8)[0],15.)
        self.assertAlmostEqual(poses(11,1.75)[1],17.)

    def test_market_purchases_use_the_display_geometry_in_hand(self):
        from pnw.market_visit import counter_item,held_item
        for kind in ('coffee','piroshky'):
            faces=counter_item(kind)
            mesh=held_item(kind)
            self.assertEqual(len(mesh),len(faces)*6*6)
            self.assertTrue(all(math.isfinite(v) for v in mesh))
            self.assertAlmostEqual(max(mesh[1::6]),max(y for points,_ in faces for _,y,_ in points))
        cup=held_item('coffee')
        self.assertTrue(.13<max(cup[1::6])<.15)
        self.assertGreater(max(held_item('piroshky')[0::6]),max(cup[0::6]))

    def test_staff_stand_on_the_rendered_slab_and_street_matches_mesh(self):
        from pnw.market_life import actors
        from pnw.pike_market import build,floor_height,offset
        from pnw.seattle_places import arcade_origin
        center=arcade_origin()
        def terrain(x,z):
            return 30+.11*(x-center[0])+.06*(z-center[1])
        def floor(x,z):return floor_height(center,terrain,x,z)
        people=[row for row in actors(4,floor,None) if row[0] in (0,1)]
        for _,x,y,z,*_ in people:self.assertAlmostEqual(y,floor(x,z))
        tiles=[]
        def capture(points,color,material=0.):
            if material in (.237,.256):tiles.append(points)
        build(center,terrain,capture)
        for x,y,z in [tuple(sum(p[k] for p in tile[:3])/3 for k in range(3)) for tile in tiles[::47]]:
            self.assertAlmostEqual(floor(x,z),y)
        for u,v in ((1.7,3.35),(3.4,6.25),(-12.,4.5),(20.,4.5)):
            def downhill(x,z):return 30.-.10*math.dist((x,z),center)
            self.assertAlmostEqual(floor_height(center,downhill,*offset(center,u,v)),30.065,places=3)

    def test_both_shoppers_have_recolorable_tops_and_trousers(self):
        import struct
        import zlib
        for name in ('sam','maya'):
            data=zlib.decompress((pocket/'graphics'/'assets'/'people'/f'{name}.zlib').read_bytes())
            _,nv,ni,frames,w,h=struct.unpack_from('<4s5I',data)
            uv=24+frames*24+ni*4
            atlas=uv+nv*12*(frames+1)
            cloth=set()
            for u,v,material in struct.iter_unpack('<3f',data[uv:uv+nv*12]):
                if material in (1.,2.):
                    cloth.add(material)
                    pixel=atlas+4*(int(v*h)*w+int(u*w))
                    r,g,b=data[pixel:pixel+3]
                    self.assertEqual((r,g),(g,b),name)
            self.assertEqual(cloth,{1.,2.},name)

    def test_baked_people_have_a_supporting_shoe_in_each_pose(self):
        import struct
        import zlib
        for name in ('sam','maya'):
            path=pocket/'graphics'/'assets'/'people'/f'{name}.zlib'
            data=zlib.decompress(path.read_bytes())
            magic,nv,ni,frames,w,h=struct.unpack_from('<4s5I',data)
            self.assertEqual((magic,frames),(b'NPC3',37))
            offset=24
            for frame in range(frames):
                lx,left,_,rx,right,_=struct.unpack_from('<6f',data,offset+frame*24)
                if frame>=28:self.assertGreater(min(left,right),.10)
                else:self.assertAlmostEqual(min(left,right),0)
                self.assertGreaterEqual(max(left,right),0)
                if frame<12:
                    self.assertLess(abs(lx-rx),.245)
                    self.assertLess(max(left,right),.08)
            for frame,sign in ((29,1),(33,-1)):
                _,left,_,_,right,_=struct.unpack_from('<6f',data,offset+frame*24)
                self.assertGreater(sign*(right-left),.30)
            grip,crown=(5593,10534) if name=='sam' else (5226,10445)
            start=offset+frames*24+ni*4+nv*12
            for frame in range(frames):
                base=start+nv*12*frame
                hand=struct.unpack_from('<h',data,base+grip*12+2)[0]
                head=struct.unpack_from('<h',data,base+crown*12+2)[0]
                self.assertLess(hand+1200,head)
            self.assertEqual(len(data),start+nv*12*frames+w*h*4)

    def test_market_levels_are_walkable_offline(self):
        from pnw import market_visit
        for key in market_visit.FLOORS:
            field,_,mesh,count,*_=pnw.build_world(key)
            x,z,*_=market_visit.arrival(key)
            self.assertEqual((x,z),market_visit.walk_inside(key,x,z))
            self.assertEqual(len(mesh),7*count)
            self.assertEqual(field.height(x,z),0.)
            self.assertNotEqual(market_visit.walk_inside(key,0,8),(0,8))
            self.assertEqual(market_visit.walk_inside(key,2,1),(2,1))

    def test_downunder_shoppers_mix_figures_and_outfits_on_each_floor(self):
        from pnw.market_life import shopper
        from pnw.market_visit import FLOORS
        for floor in FLOORS:
            group=[shopper(floor,i,'Seattle') for i in range(4)]
            self.assertEqual({identity&1 for identity in group},{0,1})
            self.assertGreater(len({(identity>>8)&7 for identity in group}),1)

    def test_downunder_landings_connect_adjacent_floors(self):
        from pnw.market_visit import stairs, stair_exit
        for floor,upper,lower in [('down5','market','down4'),('down4','down5','down3'),('down3','down4',None)]:
            self.assertIsNone(stair_exit(floor,-1,-9))
            self.assertEqual(stair_exit(floor,-1,-12.3),upper)
            self.assertEqual(stair_exit(floor,1,-12.3),lower)
            self.assertGreater(stairs(floor,-1,-12.3),stairs(floor,-1,-8))
            if lower:self.assertLess(stairs(floor,1,-12.3),stairs(floor,1,-8))

    def test_overlook_steps_descend_toward_the_waterfront(self):
        from pnw import market_visit
        x,z=market_visit.site('overlook')
        heights=[market_visit.deck_height(lambda *_:18.,x,z+i) for i in range(16,-38,-1)]
        self.assertEqual(sorted(heights,reverse=True),heights)
        self.assertGreater(heights[0]-heights[-1],4.)

    def test_delivery_yields_on_its_mapped_route(self):
        from pnw.market_life import Delivery
        from pnw.seattle_places import delivery_route
        delivery=Delivery()
        start=delivery_route()[0]
        for i in range(10):
            van=delivery.advance(i*.1,start,[],lambda x,z:5)
        self.assertEqual((van[1],van[3]),start)
        for i in range(10,20):
            delivery.advance(i*.1,(0,0),[],lambda x,z:5)
        self.assertGreater(delivery.distance,0)

    def test_bakery_displays_and_approach_are_on_the_street(self):
        import json
        from pnw.market_visit import storefront_point
        records=json.loads((pocket/'graphics/assets/seattle/buildings.json').read_text())
        for way in ('367894552','367894553'):
            outline=records[way][2]
            points=[pnw.location('sound',lat/1e7,lon/1e7) for lon,lat in outline]
            for across in (4,-6.6):
                for depth in (-1.95,-5.):
                    x,z=storefront_point(across,depth)
                    crossings=sum((az>z)!=(bz>z) and x<ax+(bx-ax)*(z-az)/(bz-az)
                                  for (ax,az),(bx,bz) in zip(points,points[1:]+points[:1]))
                    self.assertEqual(crossings%2,0,way)

    def test_shoppers_face_their_travel_direction_and_stay_grounded(self):
        from pnw.market_life import street_walkers
        from pnw.market_visit import site
        ground=lambda x,z:.06*x-.04*z
        for district in ('gum','bakery','overlook'):
            at=site(district)
            for age in range(32):
                before=street_walkers(age,ground,*at)
                after=street_walkers(age+.01,ground,*at)
                self.assertTrue(before)
                for a,b in zip(before,after):
                    self.assertAlmostEqual(a[2],ground(a[1],a[3]))
                    if a[0]==7:continue
                    self.assertEqual(a[6],b[6])
                    dx,dz=b[1]-a[1],b[3]-a[3]
                    if math.hypot(dx,dz)<1e-8:
                        self.assertGreaterEqual(a[5],12.)
                        continue
                    heading=math.radians(a[4])
                    self.assertGreater(dx*math.sin(heading)+dz*math.cos(heading),.008)
        self.assertFalse(street_walkers(0,ground,0,0))

    def test_needle_profile_uses_published_heights(self):
        from pnw.seattle_places import DECK_HEIGHT,TIP_HEIGHT,space_needle
        levels=set()
        space_needle(lambda x,z:20,lambda pts,color:levels.update(p[1]-20 for p in pts))
        self.assertTrue(any(abs(y-DECK_HEIGHT-1.04)<1e-5 for y in levels))
        self.assertAlmostEqual(max(levels),TIP_HEIGHT)
        self.assertTrue(any(abs(y-DECK_HEIGHT)<1e-5 for y in levels))

    def test_rotorcraft_can_hover_climb_and_land_without_forward_speed(self):
        ground=lambda x,z:12.
        craft=pnw.regional_vehicle('helicopter',SimpleNamespace(height=ground))
        bounds=(craft.x-50,craft.x+50,craft.z-50,craft.z+50)
        start=craft.x,craft.z
        craft.toggle_motor()
        craft.advance(2,ground,bounds)
        self.assertEqual(craft.clearance,12.)
        craft.toggle_motor()
        craft.advance(2,ground,bounds)
        self.assertEqual((craft.x,craft.z,craft.clearance),(*start,12.))
        craft.descending=True
        craft.advance(5,ground,bounds)
        self.assertEqual(craft.altitude,12.)

    def test_helicopter_analog_lift_strafe_and_independent_camera(self):
        ground=lambda x,z:0.
        craft=pnw.regional_vehicle('helicopter',SimpleNamespace(height=ground))
        craft.x=craft.z=craft.heading=0.
        limits=(-50,50,-50,50)
        craft.look=(.5,-.25)
        craft.strafe=.5
        craft.collective=.25
        craft.advance(1,ground,limits)
        self.assertAlmostEqual(craft.altitude,1.5)
        self.assertGreater(craft.x,0.)
        self.assertEqual((craft.z,craft.heading),(0.,0.))
        self.assertGreater(craft.look_yaw,0.)
        self.assertLess(craft.look_pitch,0.)
        craft.cancel_input()
        craft.advance(1,ground,limits)
        self.assertEqual(craft.altitude,1.5)
        craft.collective=-.25
        craft.advance(1,ground,limits)
        self.assertEqual(craft.altitude,.5)

    def test_helicopter_lands_on_a_roof_and_can_lift_off(self):
        from pnw.vehicle_impact import StreetObstacles
        ground=lambda x,z:0.
        craft=pnw.regional_vehicle('helicopter',SimpleNamespace(height=ground))
        craft.x=craft.z=2.
        craft.altitude=20.
        vertices=((0,12,0),(10,12,0),(0,12,10))
        layer=StreetObstacles([n for v in vertices for n in (*v,.4,.4,.4,0.)],3)
        self.assertLess(layer.roof_height(9,9),0)
        craft.descending=True
        limits=(-20,20,-20,20)
        for _ in range(5):craft.advance(1,ground,limits,[layer])
        self.assertEqual((craft.altitude,craft.clearance),(12.,0.))
        craft.descending=False
        craft.toggle_motor()
        craft.advance(1,ground,limits,[layer])
        self.assertEqual((craft.altitude,craft.clearance),(18.,6.))

    def test_parked_helicopter_can_be_reboarded_only_at_the_cabin_height(self):
        from geometry import HeightField,Vec
        from pnw.scene import RainierView
        field=HeightField(2,2,Vec(0,0,0),100,100,(0,)*4,'meters')
        view=RainierView(SimpleNamespace())
        view.world=(field,None)
        view.regional=True
        view.outing='helicopter'
        craft=view.glider=pnw.regional_vehicle('helicopter',SimpleNamespace(height=lambda x,z:0.))
        craft.x=craft.z=25.
        craft.altitude=craft.clearance=6.
        self.assertTrue(view.change_car())
        self.assertIs(view.glider,craft)
        craft.descending=True
        craft.advance(2,field.height,(0,100,0,100))
        view.controller_button(3)
        self.assertIsNone(view.glider)
        self.assertIs(view.parked_helicopter,craft)
        view.camera=view.trip_pose
        self.assertTrue(view.near_helicopter())
        view.roof_level=15.
        self.assertFalse(view.near_helicopter())
        view.roof_level=None
        view.camera=(60.,25.,0.,0.)
        self.assertFalse(view.near_helicopter())
        view.camera=view.trip_pose
        view.controller_button(3)
        self.assertIs(view.glider,craft)
        self.assertIsNone(view.parked_helicopter)
        self.assertEqual((craft.x,craft.z,craft.altitude),(25.,25.,0.))

    def test_paddle_outings_stop_on_land(self):
        for kind in ('canoe','kayak'):
            craft=pnw.regional_vehicle(kind,SimpleNamespace(height=lambda x,z:0.))
            start=(craft.x,craft.z)
            bounds=(craft.x-100,craft.x+100,craft.z-100,craft.z+100)
            craft.keys.add('up')
            craft.advance(1,lambda x,z:0.,bounds)
            self.assertGreater(math.dist(start,(craft.x,craft.z)),1.)
            water=(craft.x,craft.z)
            craft.advance(1,lambda x,z:2.,bounds)
            self.assertEqual((craft.x,craft.z,craft.speed),(*water,0.))

    def test_traffic_decodes_two_way_regional_pack_roads(self):
        import zlib
        from pnw.traffic import mapped_paths
        forward,reverse=mapped_paths(123,2,zlib.compress(b'[[1,2],[1,2],[1,12]]'))
        self.assertEqual(forward[1],reverse[1])
        self.assertEqual(forward[0][0][:4],(1,2,0.,1.))
        self.assertEqual(reverse[0][0][:4],(1,12,0.,-1.))

    def test_round_trips(self):
        duration=pnw.CROSSING+pnw.DOCK_TIME
        self.assertEqual(pnw.ferry_stop(0),'colman')
        self.assertIsNone(pnw.ferry_stop(duration/2))
        self.assertEqual(pnw.ferry_stop(duration+1),'bainbridge')
        self.assertLess(math.dist(pnw.ride_pose('ferry',duration)[:2],pnw.FERRY[-1]),.001)
        self.assertLess(math.dist(pnw.ride_pose('ferry',2*duration)[:2],pnw.FERRY[0]),.001)
        self.assertAlmostEqual(pnw.ride_pose('wheel',50)[4]-pnw.ride_pose('wheel',0)[4],46)

    def test_manual_sr99_starts_face_into_the_tunnel(self):
        from unittest.mock import patch
        for direction, heading in [('northbound', -.06925), ('southbound', -2.87065)]:
            with self.subTest(direction=direction), patch.dict('os.environ', POCKET_KID_MODE='1'):
                ride = pnw.StreetRide(f'sr99-{direction}')
                self.assertEqual(ride.kind, 'car')
                self.assertFalse(ride.assist)
                self.assertAlmostEqual(ride.heading, heading, places=3)
                self.assertEqual(ride.heading, ride.chase_heading)
                target, label, distance = ride.drive_guidance()
                self.assertEqual(label, 'SR 99 exit')
                self.assertGreater(distance, 3000)
                self.assertEqual(target[1] > ride.z, direction == 'northbound')

    def test_city_rides_and_assisted_deliveries(self):
        from unittest.mock import patch
        from pnw.seattle_places import on_road
        for kind in pnw.ROAD_RIDES.values():
            with patch.dict('os.environ',POCKET_KID_MODE='1'):
                ride=pnw.StreetRide(kind)
            self.assertTrue(on_road(ride.x,ride.z))
            ride.cruise=True
            for _ in range(12000):
                ride.advance(1 if ride.kind=='sports-car' else .1,(0,0))
                if ride.delivered:break
            self.assertTrue(ride.delivered,kind)
            self.assertFalse(ride.cruise)
            with patch.dict('os.environ',POCKET_KID_MODE='0'):
                manual=pnw.StreetRide(kind)
            pose=(manual.x,manual.z,manual.heading)
            for _ in range(12):manual.advance(.1,(.15,-1))
            self.assertGreater(math.dist(pose[:2],(manual.x,manual.z)),1.)
            self.assertNotEqual(manual.heading,pose[2])
            self.assertTrue(on_road(manual.x,manual.z))
        self.assertFalse(on_road(0,0))

    def test_two_wheel_turns_and_recovery(self):
        from unittest.mock import patch
        with patch.dict('os.environ',POCKET_KID_MODE='0'):
            for kind,model in (('motorcycle',19),('bicycle',13),('scooter',57),('dirt-bike',40)):
                with self.subTest(kind=kind):
                    ride=pnw.StreetRide(kind)
                    self.assertEqual(ride.actor_kind,model)
                    for _ in range(60):ride.advance(1/60,(1,0))
                    self.assertGreater(ride.fork,.4)
                    self.assertEqual(ride.bank,0.)
                    for _ in range(180):ride.advance(1/60,(1,-1))
                    self.assertGreater(ride.bank,.1)
                    self.assertLessEqual(ride.bank,math.radians(8 if model==57 else 15))
                    self.assertLess(ride.fork,.48)
                    for _ in range(180):ride.advance(1/60,(-1,-1))
                    self.assertLess(ride.bank,-.1)
                    for _ in range(180):ride.advance(1/60,(0,0))
                    self.assertLess(abs(ride.bank),.002)

    def test_bicycle_holds_its_crank_while_coasting(self):
        ride=pnw.StreetRide('bicycle')
        for _ in range(30):ride.advance(1/60,(0,-1))
        phase=ride.pedal_phase
        self.assertGreater(phase,0.)
        ride.cruise=False
        for _ in range(10):ride.advance(1/60,(0,0))
        self.assertEqual(ride.pedal_phase,phase)
        ride.advance(1/60,(0,-1))
        self.assertGreater(ride.pedal_phase,phase)

    def test_pedaling_rocks_the_bicycle_without_steering_it(self):
        ride=pnw.StreetRide('bicycle')
        heading=ride.heading
        sway=[]
        for _ in range(180):
            ride.advance(1/60,(0,-1))
            sway.append(math.degrees(ride.pedal_sway))
        self.assertTrue(-1.4<=min(sway)<-.4)
        self.assertTrue(.4<max(sway)<=1.4)
        self.assertEqual(ride.heading,heading)
        ride.cruise=False
        for _ in range(60):ride.advance(1/60,(0,0))
        self.assertLess(abs(ride.pedal_sway),1.e-6)

    def test_manual_drive_continues_beyond_indexed_roads(self):
        from pnw.seattle_places import on_road
        from unittest.mock import patch
        with patch.dict('os.environ',POCKET_KID_MODE='0'):
            car=pnw.StreetRide('car')
        car.x=car.z=car.heading=0.
        self.assertFalse(on_road(car.x,car.z))
        # Allow the stock sedan to reach 10 m/s from rest at 3.5 m/s².
        for _ in range(30):car.advance(.1,(0,-1))
        self.assertGreater(car.speed,10.)
        self.assertGreater(car.z,10.)
        self.assertFalse(on_road(car.x,car.z))

    def test_mirror_tap_and_controller_leave_driving_state_unchanged(self):
        from pnw.scene import RainierView
        view=RainierView(SimpleNamespace())
        view.outing='sports-car'
        ride=view.road=pnw.StreetRide(view.outing)
        state=ride.x,ride.z,ride.heading,ride.speed,ride.trip
        for width,height in ((98,27),(126,42)):
            self.assertTrue(view.scene_tap(int(.55*width),1,width,height))
            self.assertTrue(ride.rear_view)
            self.assertTrue(view.scene_tap(int(.55*width),1,width,height))
            self.assertFalse(ride.rear_view)
        view.controller_button(9)
        self.assertTrue(ride.rear_view)
        view.toggle_ground_view()
        self.assertFalse(ride.rear_view)
        self.assertTrue(ride.overhead)
        self.assertEqual(state,(ride.x,ride.z,ride.heading,ride.speed,ride.trip))
        ride.actor_kind=19
        self.assertFalse(view.toggle_rear_view())

    def test_partial_glance_and_shoulder_check_keep_driver_at_the_wheel(self):
        ride=pnw.StreetRide('sports-car')
        heading=ride.heading
        half=ride.cabin_direction(.50,0.)
        self.assertAlmostEqual(half,.5)
        self.assertEqual(ride.cabin_direction(-.5,0.),-half)
        self.assertGreater(ride.cabin_direction(.91,.65),1.)
        self.assertEqual(ride.cabin_direction(.8,.92),2)
        self.assertEqual(ride.cabin_direction(0.,0.),0)
        self.assertEqual(ride.heading,heading)

    def test_driveline_shift_hysteresis_reverse_and_suspension(self):
        ride=pnw.StreetRide('sports-car')
        ride.speed=8.1
        ride.driveline(.1,.6,.04)
        self.assertEqual(ride.gear,2)
        self.assertGreater(ride.rpm,850.)
        self.assertGreater(ride.engine_load,0.)
        self.assertGreater(ride.body_roll,0.)
        roll=ride.body_roll
        ride.speed=7.8
        ride.driveline(.1,-.3,0.)
        self.assertEqual(ride.gear,2)
        self.assertLess(ride.body_roll,roll)
        ride.speed=6.
        ride.driveline(.1,-.4,0.)
        self.assertEqual(ride.gear,1)
        ride.speed=-2.
        ride.driveline(.1,0.,0.)
        self.assertEqual(ride.gear,-1)
        self.assertGreaterEqual(ride.rpm,850.)

    def test_autopilot_stops_in_lane_on_dry_rain_and_snow(self):
        from pnw.road_autopilot import RouteDriver
        for vehicle in (10,11,12,57):
            for wet in (0.,.55,1.,1.32):
                with self.subTest(actor=vehicle,wetness=wet):
                    ride=pnw.StreetRide('scooter' if vehicle==57 else 'sports-car')
                    ride.actor_kind=vehicle
                    ride.assist=False
                    ride.trip=True
                    ride.heading=ride.x=ride.z=0.
                    ride.shop_route=((-1.4,0.),(-1.4,190.))
                    ride.autopilot=pilot=RouteDriver(ride.shop_route,0.,0.,0.,limit=35.)
                    ride.wetness=wet
                    ride.speed=min(27.,ride.maximum_speed())
                    for _ in range(900):
                        ride.advance(.05,(0.,0.))
                        if not ride.autopilot:break
                    self.assertTrue(pilot.arrived)
                    self.assertLess(abs(ride.z-190.),1.5)
                    self.assertEqual(ride.speed,0.)

    def test_icy_deck_reduces_grip_and_blends_out_under_cover(self):
        speeds=[]
        for exposed in (False,True):
            ride=pnw.StreetRide('sports-car')
            ride.road_condition(6,True,False,exposed,1.)
            ride.advance(.1,(0.,-1.))
            speeds.append(ride.speed)
        self.assertLess(speeds[1],speeds[0])
        ride.road_condition(6,True,True,False,.05)
        self.assertGreater(ride.ice,.5)
        self.assertEqual(ride.wetness,0.)
        ride.road_condition(6,True,True,False,2.)
        self.assertLess(ride.ice,.001)

    def test_loose_and_wet_surfaces_limit_acceleration(self):
        def speed(wet,loose=False):
            ride=pnw.StreetRide('sports-car')
            ride.wetness=wet
            ride.loose=loose
            ride.advance(.1,(0.,-1.))
            return ride.speed
        self.assertGreater(speed(0.),speed(0.,True))
        self.assertGreater(speed(0.),speed(1.))
        self.assertGreater(speed(1.),speed(1.32))

    def test_driver_stick_glances_return_to_selected_view(self):
        ride=pnw.StreetRide('sports-car')
        front=ride.cabin_camera(1.,1.25,2.,.37)
        for side,down,turn in ((-.9,.1,-1),(.9,.2,1),(.25,.85,2),(.1,.1,0),(0.,-1.,0)):
            direction=ride.cabin_direction(side,down)
            view=ride.cabin_camera(1.,1.25,2.,.37,direction)
            self.assertEqual(view[:3],front[:3])
            self.assertAlmostEqual(view[3],.37+turn*math.pi/2)
            self.assertFalse(ride.rear_view)
        ride.rear_view=True
        self.assertEqual(ride.cabin_direction(1.,0.),1)
        self.assertEqual(ride.cabin_direction(0.,0.),2)

    def test_driver_eye_and_rear_glass_follow_the_body(self):
        ride=pnw.StreetRide('sports-car')
        front=ride.cabin_camera(0.,1.25,0.,0.)
        self.assertLess(front[0],0.)
        self.assertLess(front[1],1.19)
        ride.rear_view=True
        self.assertEqual(ride.cabin_camera(0.,1.25,0.,0.),(*front[:3],math.pi))
        ride.actor_kind=5
        backup=ride.cabin_camera(0.,1.25,0.,0.)
        self.assertLess(backup[2],-2.)
        self.assertGreater(backup[1],front[1])
        self.assertEqual(backup[3],math.pi)

    def test_car_stays_below_bridge_unless_it_enters_on_approach(self):
        from pnw.seattle_places import BridgeRoads,overpasses
        roads=BridgeRoads(lambda x,z:0.)
        _,_,_,deck,approach,_=next(row for row in overpasses() if row[0]=='South Holgate Street')
        x,z=deck[len(deck)//2]
        self.assertEqual(roads.sample(x,z,0.,True),0.)
        self.assertTrue(approach)
        for px,pz in list(reversed(approach))+deck[:len(deck)//2+1]:
            height=roads.sample(px,pz,0.,True)
        self.assertGreaterEqual(height,5.8)
        self.assertAlmostEqual(height,roads.lane_height(x,z,math.atan2(deck[-1][0]-deck[0][0],deck[-1][1]-deck[0][1]),0.,roads.deck),places=1)
        self.assertEqual(roads.sample(0,0,0.,True),0.)

    def test_low_flight_prioritizes_approach_and_local_backdrop(self):
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        with patch('pnw.terrain.offline',return_value=False), patch('pnw.terrain.flight_patch',return_value=(b'image',None)):
            for width in (1024,512,pnw_terrain.HORIZON_WIDTH):
                horizon.update(0,0,None,'50 km',near_ground=True,aircraft=True,allow_survey=False)
                self.assertEqual(horizon.pending[1][1],width)
                horizon.job.result()

    def test_online_low_flight_covers_upcoming_photo_seam(self):
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        with patch('pnw.terrain.offline',return_value=False), patch('pnw.terrain.flight_patch',return_value=(b'image',None)):
            for _ in range(3):
                horizon.update(-511,510,None,'Local',near_ground=True,aircraft=True,
                               velocity=(0.,42.),allow_survey=False)
                if horizon.job:horizon.job.result()
            key,width=horizon.resident[109]
            cx,cz=(v*pnw_terrain.PATCH_STEP for v in key)
            self.assertLess(abs(cx+511),width/2)
            self.assertLess(abs(cz-510),width/2)
            self.assertGreater(cz+width/2-510,400)

    def test_driving_requests_detail_at_two_scales(self):
        from unittest.mock import patch
        horizon=pnw_terrain.FlightHorizon()
        self.addCleanup(horizon.close)
        with patch('pnw.terrain.flight_patch',return_value=(b'image',None)) as fetch:
            for _ in range(4):
                horizon.update(350,50,None,'Street')
                if horizon.job:horizon.job.result()
            self.assertEqual(horizon.resident[110],((.0625,0),512))
            self.assertEqual(horizon.resident[109],((0,0),1024))
            self.assertEqual([call.args[2:] for call in fetch.call_args_list],[(2048,512),(2048,1024)])

    def test_driving_photo_matches_the_road_dem_between_samples(self):
        from geometry import HeightField,Vec
        from pnw.scene import surface
        field=HeightField(9,9,Vec(-801,0,-763),200.,200.,
                          tuple((i*71+j*43)%170 for j in range(9) for i in range(9)),'meters')
        tile,_=pnw_terrain.relief_mesh((0,0),field,width=1024)
        for x,z in ((-511,509),(-420,-317),(19,127),(501,505)):
            self.assertAlmostEqual(surface(tile,x,z),surface(field,x,z))

    def test_freeway_guidance_advances_after_merge(self):
        from pnw.seattle_places import corridor_sample
        car=pnw.StreetRide('sports-car')
        distances=[]
        for along in (5200,6200):
            car.x,car.z,car.heading=corridor_sample(along,1.5)
            _,label,distance=car.drive_guidance()
            self.assertEqual(label,'I-5 S · Exit')
            distances.append(distance)
        self.assertAlmostEqual(distances[0]-distances[1],1000,delta=2)

    def test_tacoma_corridor_and_fictional_patrol(self):
        from pnw.seattle_places import on_road,tacoma_corridor
        from unittest.mock import patch
        with patch.dict('os.environ',POCKET_KID_MODE='0'):
            car=pnw.StreetRide('sports-car')
        length=sum(math.dist(a,b) for a,b in zip(car.route,car.route[1:]))
        self.assertTrue(50000<length<56000)
        for _,_,points,_,_ in tacoma_corridor():
            for a,b in zip(points,points[1:]):
                self.assertTrue(on_road((a[0]+b[0])/2,(a[1]+b[1])/2))
        x,z=car.patrol
        car.x,car.z=x+10,z
        car.speed=25
        car.advance_patrol(.1)
        self.assertEqual(car.pursuit,'following')
        self.assertLess(math.dist(car.patrol,(car.x,car.z)),10)
        car.speed=0
        for _ in range(10):car.advance_patrol(.1)
        self.assertEqual(car.pursuit,'Traffic stop')

    def test_boarding_taxi_and_runway_departure(self):
        ground=lambda x,z:0.
        limits=(-1e6,1e6,-1e6,1e6)
        for kind,(dx,_) in pnw.BAYS.items():
            plane=SoundVehicle(kind,SimpleNamespace(height=ground))
            start=(pnw.HANGAR[0]+dx,pnw.HANGAR[1]-5.,0.,0.)
            plane.board(start)
            first=plane.advance(.1,ground,limits)
            self.assertLess(math.dist(start[:2],first[:2]),1.)
            for _ in range(15):plane.advance(.1,ground,limits)
            self.assertEqual(plane.roll_state,'taxi')
            plane.descending=True
            plane.advance(.1,ground,limits)
            self.assertEqual(plane.roll_state,'taxi')
            plane.throttle=.55
            for _ in range(5000):
                px,pz=pnw.taxi_path()[plane.taxi_waypoint]
                error=math.remainder(math.atan2(px-plane.x,pz-plane.z)-plane.heading,math.tau)
                plane.stick=max(-1.,min(1.,3*error))
                plane.advance(.1,ground,limits)
                if plane.runway_at(plane.x,plane.z):break
            self.assertIsNotNone(plane.runway_at(plane.x,plane.z))
            plane.descending=True
            for _ in range(245):plane.advance(.1,ground,limits)
            self.assertGreater(plane.clearance,25.)
            self.assertIsNone(plane.roll_state)

    def test_scuba_swim_stays_between_surface_and_seabed(self):
        from pnw.hiking import bounds
        field=pnw.dive_world()[0]
        dive=pnw.start_sport('scuba',field)
        dive.action()
        for direction in (1,-1):
            dive.pitch_stick=direction
            for _ in range(150):
                x,z,_,_=dive.advance(.1,field.height,bounds(field))
                self.assertGreaterEqual(dive.altitude,field.height(x,z)+.24)
                self.assertLessEqual(dive.altitude,-1.8)
        self.assertGreater(abs(z),25.)

    def test_runway_departure_and_tacoma_touchdown(self):
        ground=lambda x,z:0.
        limits=(-1e6,1e6,-1e6,1e6)
        plane=SoundVehicle('thun',SimpleNamespace(height=ground))
        self.assertEqual(plane.roll_state,'parked')
        plane.descending=True
        for _ in range(150):plane.advance(.1,ground,limits)
        self.assertIsNone(plane.roll_state)
        self.assertGreater(plane.clearance,25.)
        x,z,plane.heading,_,_=plane.runways[1]
        plane.x,plane.z=x,z
        plane.altitude=12.
        plane.speed=32.;plane.descending=True
        for _ in range(130):plane.advance(.1,ground,limits)
        self.assertEqual(plane.roll_state,'parked')
        self.assertAlmostEqual(plane.speed,0.)
        self.assertIsNotNone(plane.runway_at(plane.x,plane.z))

    def test_research_jet_cruise_full_power_and_landing(self):
        ground=lambda x,z:0.
        limits=(-1e7,1e7,-1e7,1e7)
        field=SimpleNamespace(height=ground)
        jet=SoundVehicle('jet',field)
        trainer=SoundVehicle('plane',field)
        self.assertGreater(jet.speed,3*trainer.speed)
        jet.toggle_speed()
        trainer.toggle_speed()
        for _ in range(350):
            jet.advance(.1,ground,limits)
            trainer.advance(.1,ground,limits)
        self.assertAlmostEqual(jet.speed,420.,delta=.1)
        self.assertAlmostEqual(trainer.speed,150.,delta=.1)
        jet.x,jet.z,jet.heading,_,_=jet.runways[1]
        jet.altitude=5.
        jet.speed=65.
        jet.descending=True
        for _ in range(140):jet.advance(.1,ground,limits)
        self.assertEqual(jet.roll_state,'parked')

    def test_hangar_jet_gear_and_air_sports(self):
        from pnw.outings import AirSport
        ground=lambda x,z:0.
        field=SimpleNamespace(height=ground)
        limits=(-1e6,1e6,-1e6,1e6)
        plane=SoundVehicle('hangar-jet',field)
        plane.toggle_gear()
        self.assertTrue(plane.gear_down)
        plane.descending=True
        for _ in range(230):plane.advance(.1,ground,limits)
        self.assertIsNone(plane.roll_state)
        plane.toggle_gear()
        self.assertFalse(plane.gear_down)
        plane.descending=True
        plane.advance(.1,ground,limits)
        self.assertTrue(plane.gear_down)
        dive=AirSport('skydive',field)
        for _ in range(60):dive.advance(.1,ground,limits)
        self.assertLess(dive.vertical,-40.)
        dive.action()
        for _ in range(60):dive.advance(.1,ground,limits)
        self.assertGreater(dive.vertical,-5.)
        balloon=AirSport('balloon',field)
        balloon.action()
        for _ in range(60):balloon.advance(.1,ground,limits)
        self.assertGreater(balloon.clearance,120.)

    def test_landing_beams_use_airframe_heading_and_local_height(self):
        origin=SimpleNamespace(x=10.,y=100.,z=-40.)
        craft=SimpleNamespace(x=17.,altitude=103.,z=-20.,heading=math.pi/2,
                              clearance=3.,elevation=0.,roll_angle=0.,gear_down=True)
        x,y,z,width,sn,cs,slope,spread=pnw.landing_beam('seaplane',craft,origin)
        self.assertAlmostEqual(x,8.41)
        self.assertAlmostEqual(y,5.9)
        self.assertAlmostEqual(z,20.)
        self.assertEqual(width,2.15)
        self.assertAlmostEqual(sn,1.)
        self.assertAlmostEqual(cs,0.)
        self.assertLess(slope,0.)
        self.assertGreater(spread,0.)
        craft.elevation=-.1
        self.assertLess(pnw.landing_beam('plane',craft,origin)[6],slope)
        craft.gear_down=False
        self.assertFalse(pnw.landing_beam('jet',craft,origin))
        self.assertFalse(pnw.landing_beam('boat',craft,origin))
        del craft.roll_angle,craft.elevation,craft.gear_down
        beam=pnw.landing_beam('helicopter',craft,origin)
        self.assertEqual(beam[3],0.)
        self.assertLess(beam[6],slope)
        craft.clearance=800.
        self.assertFalse(pnw.landing_beam('helicopter',craft,origin))

    def test_plane_manual_approach_and_controller_release(self):
        ground=lambda x,z:0.
        plane=SoundVehicle('plane',SimpleNamespace(height=ground))
        plane.throttle_rate=-1.;plane.rudder=.4
        for _ in range(40):plane.advance(.1,ground,(-1e6,1e6,-1e6,1e6))
        self.assertEqual(plane.throttle,0.)
        plane.cancel_input()
        self.assertEqual((plane.throttle_rate,plane.rudder),(0.,0.))
        plane.x,plane.z,plane.heading,_,_=plane.runways[1]
        plane.altitude=3.;plane.speed=33.;plane.pitch_stick=.16
        for _ in range(130):plane.advance(.1,ground,(-1e6,1e6,-1e6,1e6))
        self.assertEqual(plane.roll_state,'parked')

    def test_jet_elevator_follows_the_canopy(self):
        ground=lambda x,z:0.
        limits=(-1e7,1e7,-1e7,1e7)
        for bank in (0,90,-90,180):
            with self.subTest(bank=bank):
                jet=SoundVehicle('jet',SimpleNamespace(height=ground))
                jet.roll_angle=math.radians(bank)
                jet.pitch_stick=-1.
                initial_heading,initial_alt=jet.heading,jet.altitude
                for _ in range(30):pose=jet.advance(1/60,ground,limits)
                self.assertAlmostEqual(pose[3],-jet.elevation)
                if abs(bank)==90:
                    self.assertAlmostEqual(jet.elevation,0.)
                    self.assertGreater((jet.heading-initial_heading)*math.copysign(1,bank),.1)
                else:
                    self.assertGreater((jet.altitude-initial_alt)*(1 if bank==0 else -1),5.)

    def test_airborne_jet_completes_inside_and_outside_loops(self):
        ground=lambda x,z:0.
        limits=(-1e7,1e7,-1e7,1e7)
        for direction in (-1,1):
            for hz in (30,60):
                with self.subTest(direction=direction,hz=hz):
                    jet=SoundVehicle('jet',SimpleNamespace(height=ground))
                    jet.altitude=4000.
                    jet.pitch_stick=direction
                    heading=jet.heading
                    # Project the nose onto the initial vertical flight plane.
                    # Unwrap its angle so crossing either pole counts continuously.
                    previous=angle=0.
                    for _ in range(10*hz):
                        _,_,yaw,pitch=jet.advance(1/hz,ground,limits)
                        current=math.atan2(-math.sin(pitch),math.cos(pitch)*math.cos(yaw-heading))
                        delta=math.remainder(current-previous,math.tau)
                        self.assertLess(abs(delta),.04)
                        previous=current
                        angle+=delta
                        if abs(angle)>=math.tau:break
                    self.assertGreaterEqual(-direction*angle,math.tau)
                    self.assertLess(abs(jet.elevation),.04)
                    self.assertGreater(math.cos(jet.roll_angle),.99)
                    self.assertGreater(math.cos(jet.heading-heading),.99)

    def test_aircraft_glance_roll_stall_and_recovery(self):
        ground=lambda x,z:0.
        limits=(-1e6,1e6,-1e6,1e6)
        plane=SoundVehicle('plane',SimpleNamespace(height=ground))
        plane.look=(1.,0.)
        heading=plane.heading
        for _ in range(20):pose=plane.advance(.05,ground,limits)
        self.assertGreater(pose[2]-heading,1.3)
        self.assertEqual(plane.heading,heading)
        plane.cancel_input()
        plane.stick=1.
        angles=[]
        for _ in range(90):
            plane.advance(.05,ground,limits)
            angles.append(plane.roll_angle)
        self.assertGreater(max(angles),3.)
        self.assertLess(min(angles),-3.)
        self.assertAlmostEqual(plane.look_yaw,0.,places=3)
        plane.stick=plane.roll_rate=plane.roll_angle=0.
        plane.throttle=0.
        plane.pitch_stick=-1.
        for _ in range(100):plane.advance(.05,ground,limits)
        self.assertTrue(plane.stalled)
        altitude=plane.altitude
        plane.advance(.1,ground,limits)
        self.assertLess(plane.altitude,altitude)
        plane.throttle=1.
        plane.pitch_stick=.3
        for _ in range(30):plane.advance(.05,ground,limits)
        self.assertFalse(plane.stalled)

    def test_dpad_distinguishes_pause_wheel_and_live_flight(self):
        from pnw.scene import RainierView
        from unittest.mock import Mock
        view=RainierView(SimpleNamespace())
        view.outing='plane'
        view.world=(object(),)
        plane=view.glider=SoundVehicle('plane',SimpleNamespace(height=lambda x,z:0.))
        view.pause_owner=SimpleNamespace(clock=Mock(side_effect=[10.,13.,13.]),paused_total=0.,cancel_keys=Mock())
        view.controller_button(6)
        view.controller_button(12)
        self.assertEqual(view.notebook.rows()[view.notebook.selected],'Controller')
        self.assertEqual(plane.flaps,0)
        view.controller_button(6)
        self.assertEqual(view.pause_owner.paused_total,3.)
        view.controller_button(4)
        self.assertTrue(plane.menu)
        view.controller_button(12)
        self.assertFalse(plane.menu)
        self.assertEqual(plane.flaps,0)
        view.controller_button(12)
        self.assertEqual(plane.flaps,1)

    def test_controller_selects_explore_destination(self):
        from unittest.mock import Mock
        from pnw.scene import RainierView
        view=RainierView(SimpleNamespace())
        menu=view.notebook=ExploreMenu(view)
        view.start_outing=Mock()
        view.controller_button(12)
        self.assertIn('> Fly',menu.menu_lines(40))
        view.controller_button(0)
        self.assertEqual(menu.group,'Fly')
        view.controller_button(12)
        self.assertIn('> Thun Field hangar',menu.menu_lines(40))
        view.controller_button(14)
        view.start_outing.assert_called_once_with('hangar')

    def test_boat_stops_at_land(self):
        boat=SoundVehicle('boat',SimpleNamespace(height=lambda x,z:0))
        start=boat.x,boat.z
        boat.advance(.1,lambda x,z:4,(-1e6,1e6,-1e6,1e6))
        self.assertEqual((boat.x,boat.z),start)
        self.assertEqual(boat.speed,0)

    def test_destinations_reachable(self):
        choices={item for group in ExploreMenu.groups.values() for item in group}
        self.assertTrue(set(pnw.OUTINGS)<=choices)
