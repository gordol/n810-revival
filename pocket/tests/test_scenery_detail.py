"""Small surveys exercise the same importer and streaming paths as regional packs."""
from array import array
from concurrent.futures import Future
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock,patch
import zlib

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tools'),str(root/'graphics')]
from bake_region import build
from bake_details import Details
from scenery_coverage import coverage
from pnw import block_power,opening_hours
from pnw.regional_scenery import Neighborhood,building_shell,FlightTile
from pnw.scene import RainierView
from pnw.service_grid import Circuit
from pnw.shop_rooms import Room


class SurveyTests(unittest.TestCase):
    def test_marina_layers_do_not_create_airborne_floors(self):
        from pnw import regional_scenery as region
        ring=[[-90,-30],[90,-30],[90,30],[-90,30]]
        row=[7.5,ring,0,0,True,{'clearance':5.}]
        points=[(x/10,z/10) for x,z in ring]
        with tempfile.TemporaryDirectory() as folder,patch('pnw.inland_water.wet',return_value=True):
            path=Path(folder)/'port.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                for tags in ({'use':'no'},row[-1],{'use':'ship'}):
                    blob=zlib.compress(json.dumps([*row[:-1],tags]).encode())
                    db.execute("INSERT INTO features VALUES(0,0,'building',?)",(blob,))
            road=((-1.,-8.),(1.,-8.),(1.,8.),(-1.,8.))
            with patch('pnw.carriageways.footprints',return_value=[road]):
                self.assertEqual(region.overhead_tags(row,path,1)['clearance'],5.)
            measured=[*row[:-1],dict(row[-1],measured_clearance=True)]
            self.assertEqual(region.overhead_tags(measured,path,1)['clearance'],5.)
            with patch('pnw.carriageways.footprints',return_value=[]):
                self.assertEqual([r[0] for r in region.district_features(path,1,0,0)],[2,3])
                selected=region.silhouette_sets(path,1,0,0,True)[1]
                self.assertEqual({r[0] for r in selected},{2,3})
                for rid,kind,feature in selected:
                    tags=feature[5]
                    self.assertNotIn('clearance',tags)
                    if rid==2:self.assertTrue(tags['moorage'])
                    mesh=array('f')
                    building_shell(kind,7.5,0,0,points,lambda *_:6.,region.mesh_writer(mesh),tags)
                    self.assertLessEqual(min(mesh[1::7]),6.)
                    self.assertGreater(max(mesh[1::7]),9.)
                    self.assertLessEqual(len(mesh)//7,region.shell_cost(kind,feature))

    def test_import_skips_non_buildings_and_preserves_actual_clearance(self):
        data=BytesIO()
        for value in ('no','yes'):
            coords=[[[-122.1,47.1],[-122.1001,47.1],[-122.1,47.1001],[-122.1,47.1]]]
            feature=dict(type='Feature',properties=dict(building=value,min_height='5',layer='1'),
                         geometry=dict(type='Polygon',coordinates=coords))
            data.write(json.dumps(feature).encode()+b'\n')
        data.seek(0)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'town.sqlite'
            build([data],path)
            with sqlite3.connect(path) as db:
                [(blob,)]=db.execute("SELECT data FROM features WHERE model='building'")
            tags=json.loads(zlib.decompress(blob))[5]
            self.assertTrue(tags['measured_clearance'])
            self.assertEqual(tags['clearance'],5.)

    def test_dense_district_fills_missing_homes_with_bounded_geometry(self):
        from pnw import regional_scenery as region
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'dense.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                for i in range(500):
                    row=[8.,[[-50,-35],[50,-35],[50,35],[-50,35]],i%25*200,i//25*200,True,{'home':'house'}]
                    db.execute("INSERT INTO features VALUES(0,0,'house',?)",(zlib.compress(json.dumps(row).encode()),))
            dense=region.silhouette_sets(path,1,0,0,True)[1]
            self.assertEqual(len(dense),len({r[0] for r in dense}))
            extra=[r for r in dense if r[2][-1].get('infill')]
            self.assertGreater(len(extra),200)
            self.assertLessEqual(sum(region.shell_cost(k,r) for _,k,r in extra),region.INFILL_VERTICES)
            self.assertFalse(any(r[-1].get('infill') for _,_,r in region.silhouette_sets(path,1,0,0)[1]))
            _,kind,(h,ring,x,z,solid,tags)=extra[0]
            points=[((x+a)/10,(z+b)/10) for a,b in ring]
            mesh=array('f')
            building_shell(kind,h,x,z,points,lambda *_:10.,region.mesh_writer(mesh),tags)
            self.assertEqual(max(mesh[1::7]),18.)
            self.assertEqual(len(mesh)//7,36)

    def test_takeoff_only_shows_completed_outer_cells_on_same_survey(self):
        hood=Neighborhood.__new__(Neighborhood)
        hood.cell=(0,0,True)
        hood.flight_radius=1
        hood.pending=Future()
        hood.pending_key=hood.loaded_key=(hood.cell,())
        hood.obsolete=NS(is_set=lambda:False)
        local,outer=NS(district=(1,0)),NS(district=(2,1))
        hood.building_tiles=[local,outer]
        self.assertEqual(hood.horizon(0,1.,None,0,0,True),[outer])
        hood.pending_key=(hood.cell,(1,))
        self.assertFalse(hood.horizon(0,1.,None,0,0,True))
        from pnw.regional_scenery import FlightProgress
        hood.building_tiles=FlightProgress()
        outer.serial=7
        hood.building_tiles.append(outer)
        hood.building_tiles.surveys[7]=512,('a',)
        ground=NS(cell_detail=lambda i,j,r:((),('a',)))
        self.assertEqual(hood.horizon(0,1.,ground,0,0,True),[outer])
        hood.building_tiles.surveys[7]=512,('b',)
        self.assertFalse(hood.horizon(0,1.,ground,0,0,True))

    def test_two_regions_same_pipeline(self):
        for lon,lat in [(-117.42,47.66),(-86.82,33.52)]:
            with self.subTest(lon=lon),tempfile.TemporaryDirectory() as folder:
                stream=BytesIO()
                def feature(kind,coords,**tags):
                    row=dict(properties=tags,geometry=dict(type=kind,coordinates=coords),type='Feature')
                    stream.write(json.dumps(row).encode()+b'\n')
                def rectangle(a,b,**tags):
                    ring=[[lon+i*.0001,lat+j*.0001] for i,j in [(a,-1),(b,-1),(b,1),(a,1),(a,-1)]]
                    feature('Polygon',[ring],**tags)
                rectangle(-1.8,0,**{'building:part':'yes','height':'8'})
                feature('Point',[lon,lat],highway='elevator',level='0;1')
                rectangle(-2,2,building='office')
                rectangle(0,1.8,**{'building:part':'yes','height':'24','building:material':'brick'})
                feature('Point',[lon,lat],name='Morning',amenity='cafe',opening_hours='Mo-Fr 06:00-13:00')
                feature('LineString',[[lon-.001,lat-.0002],[lon+.001,lat-.0002]],highway='residential')
                path=Path(folder)/'test.sqlite'
                stream.seek(0)
                build([stream],path)
                report=coverage(path)
                self.assertEqual([report[k] for k in ('shells','parts','indoor','usable_hours','inferred_drop')],[1,2,1,1,1])
                with sqlite3.connect(path) as db:
                    h,ring,cx,cz,roof,tags=json.loads(zlib.decompress(db.execute("select data from features where model='building'").fetchone()[0]))
                points=[((cx+x)/10,(cz+z)/10) for x,z in ring]
                heights=set()
                flat=lambda x,z:0.
                for far in (False,True):
                    heights.clear()
                    building_shell('building',h,cx,cz,points,flat,lambda pts,*_:heights.update(p[1] for p in pts),tags,distant=far)
                    self.assertTrue({8.,24.}<=heights)
                hood=Neighborhood(source=path)
                try:
                    hood.update(cx/10,cz/10,flat,on_foot=True)
                    self.assertTrue(hood.service_links)
                    room=next(d for d in hood.doors if d.name=='Morning')
                    self.assertTrue(room.vertical_access)
                    self.assertEqual(room.hours,'Mo-Fr 06:00-13:00')
                finally:hood.close()

    def test_closed_way_exported_twice_and_indoor_depth(self):
        from pnw.storefronts import Frontages
        details=Details()
        ring=[(0,0),(100,0),(100,80),(0,80),(0,0)]
        for kind,coords in [('LineString',ring),('MultiPolygon',[[ring]])]:
            details.observe({'building:part':'yes'},kind,coords,lambda a,b:(a,b),'way/3')
        self.assertEqual(sum(map(len,details.rows.values())),1)
        fronts=Frontages()
        fronts.add(10,1,'Market','shop=supermarket')
        for level,depth in [('0',7),('1',11)]:
            rooms=[]
            fronts.draw([(0,0),(20,0),(20,20),(0,20)],lambda *_:0.,lambda *_:None,False,
                        rooms,indoor=[('room',level,[(0,0),(200,0),(200,80),(0,80)],None)])
            self.assertEqual(rooms[0].depth,depth)

    def test_virtual_drops_cross_tiles_but_respect_mapped_service(self):
        details=Details()
        details.street([(4700,0),(5200,0),(6200,0)])
        self.assertEqual(set(details.services),{(0,0),(1,0)})
        links=[((a/10,b/10),(c/10,d/10)) for group in details.services.values() for (a,b),(c,d) in group]
        ring=[(-40,-40),(40,-40),(40,40),(-40,40)]
        hood=NS(wires=[((590,21),(620,21))],service_links=links,
                premises=[(5300,100,ring),(6000,100,ring)])
        v=NS(age=0,neighborhood=hood)
        f=block_power.trip(v,470,0)
        self.assertTrue(f.circuit.inferred)
        self.assertTrue(block_power.dark(v,530,10))
        self.assertFalse(block_power.dark(v,600,10))
        self.assertFalse(block_power.low_pressure(v,530,10))
        hood.service_links=[]
        v.age=46
        self.assertTrue(block_power.low_pressure(v,530,10))
        block_power.restore(v,f)
        self.assertFalse(block_power.low_pressure(v,530,10))
        self.assertTrue(Circuit(hood,(590,21)).dark(600,10))

    def test_schedule_and_overnight_service(self):
        v=NS(time_mode=3,age=0)
        room=Room('Shop','market',0,0,0,1,4,(),0,hours='Mo-Fr 08:00-12:00,13:00-18:00; Sa 22:00-02:00; Su off')
        for weekday,hour,expected in [(0,12,False),(2,15,True),(5,23,True),(6,1,True),(6,2,False),(6,22,False)]:
            v.age=(weekday*24+hour-12)*30
            self.assertEqual(opening_hours.open_now(v,room),expected)
            self.assertEqual(any(a<=hour<b for a,b in opening_hours.shifts(v,'aa',room)),expected)
        self.assertTrue(opening_hours.open_now(v,NS(hours='24/7')))
        self.assertIsNone(opening_hours.week('Mo-Fr sunrise-sunset'))
        self.assertTrue(opening_hours.open_now(v,NS(hours='PH off')))

    def test_change_of_survey_holds_old_district_until_ready(self):
        from collections import OrderedDict
        previous=object()
        h=NS(cell=(0,0),optic_detail=None,render_tiles=[],optic_previous={},scenery_path=None,optic_revision=1,optic_view=None,
             optic_tiles=OrderedDict([((3,2,1),previous)]),optic_job=None,loader=Mock())
        future=h.loader.submit.return_value=Future()
        ground=NS(cell_detail=lambda *args:((),2))
        with patch('pnw.regional_scenery.sightline_cells',return_value=((3,2),)):
            self.assertEqual(Neighborhood.sightline(h,0,1,1,ground),[previous])
            new=object()
            future.set_result(new)
            self.assertEqual(Neighborhood.sightline(h,0,1,1,ground),[new])

    def test_prestage_small_tiles_then_swap_without_upload(self):
        a,b,c=[FlightTile(memoryview(array('f',[1.]*21))) for _ in range(3)]
        a.district=b.district=(0,0)
        c.district=(1,0)
        h=NS(city_tile_slots={},city_tile_buffers={},neighborhood=NS(render_tiles=[a]))
        writes=[]
        upload=Mock(side_effect=lambda _,n,slots,ptrs,counts,mask,size:writes.append((n,list(mask[:2]))))
        ctx=NS(handle=None,check=lambda _:None,lib=NS(pocket_scene_city_tiles_sized=upload,pocket_scene_city_fades=True))
        RainierView.present_city_tiles(h,ctx,[a])
        RainierView.present_city_tiles(h,ctx,[a],[b,c,b])
        self.assertEqual(set(h.city_tile_slots),{a.serial})
        RainierView.present_city_tiles(h,ctx,[b])
        self.assertEqual(writes,[(1,[1,0]),(2,[1,4]),(0,[3,2])])

    def test_district_preload_respects_upload_and_slot_budgets(self):
        tiles=[FlightTile(memoryview(array('f',[1.])*(21*8192))) for _ in range(4)]
        h=NS(city_tile_slots={},city_tile_buffers={})
        upload=Mock()
        ctx=NS(handle=None,check=lambda _:None,lib=NS(pocket_scene_city_tiles_sized=upload))
        RainierView.present_city_tiles(h,ctx,tiles[:1],tiles[1:])
        self.assertEqual(upload.call_args.args[1],1)
        RainierView.present_city_tiles(h,ctx,tiles[:1],tiles[1:])
        self.assertEqual(upload.call_args.args[1],1)
        self.assertEqual(len(h.city_tile_buffers),2)

    def test_survey_delays_only_speculative_city_uploads(self):
        a,b=[FlightTile(memoryview(array('f',[1.]*21))) for _ in range(2)]
        h=NS(city_tile_slots={},city_tile_buffers={},photo_upload_bytes=2*1024**2)
        upload=Mock()
        ctx=NS(handle=None,check=lambda _:None,lib=NS(pocket_scene_city_tiles_sized=upload))
        RainierView.present_city_tiles(h,ctx,[a],[b])
        self.assertEqual(set(h.city_tile_buffers),{a.serial})
        h.photo_upload_bytes=0
        RainierView.present_city_tiles(h,ctx,[a],[b])
        self.assertEqual(set(h.city_tile_buffers),{a.serial,b.serial})

    def test_camera_turn_keeps_demoted_block_while_worker_is_busy(self):
        from collections import OrderedDict
        block=NS(district=(3,2))
        h=NS(cell=(0,0),optic_detail=[block],render_tiles=[],optic_previous={},scenery_path=None,
             optic_revision=1,optic_view=None,optic_tiles=OrderedDict(),optic_job=None,loader=Mock())
        future=h.loader.submit.return_value=Future()
        ground=NS(cell_detail=lambda *args:((),2))
        with patch('pnw.regional_scenery.sightline_cells',side_effect=[((3,2),),((3,2),(3,3)),((3,2),)]):
            self.assertEqual(Neighborhood.sightline(h,0,1,1,ground),[block])
            self.assertEqual(Neighborhood.sightline(h,.1,1,1,ground),[block])
            skyline=object()
            future.set_result(skyline)
            self.assertEqual(Neighborhood.sightline(h,0,1,1,ground),[skyline])
            self.assertNotIn((3,2),h.optic_previous)

    def test_full_cache_can_preload_without_displacing_visible_tiles(self):
        tiles=[FlightTile(memoryview(array('f',[1.]*21))) for _ in range(4)]
        a,b,c,d=tiles
        h=NS(city_tile_slots={},city_tile_buffers={},neighborhood=NS(render_tiles=[a]))
        upload=Mock()
        ctx=NS(handle=None,check=lambda _:None,lib=NS(pocket_scene_city_tiles_sized=upload))
        limits=NS(spare_gpu_mib=1,gpu_slots=3)
        with patch('pnw.regional_scenery.flight_cache_limits',return_value=limits):
            RainierView.present_city_tiles(h,ctx,[a,b,c])
            RainierView.present_city_tiles(h,ctx,[a,b])
            before=h.city_tile_slots
            RainierView.present_city_tiles(h,ctx,[a,b],[b,d])
            self.assertEqual(h.city_tile_slots,before)
            self.assertEqual(set(h.city_tile_buffers),{a.serial,b.serial,d.serial})
            self.assertEqual(upload.call_args.args[1],1)
            RainierView.present_city_tiles(h,ctx,[b,d])
            self.assertEqual(upload.call_args.args[1],0)

    def test_mip_batch_retries_without_publishing_a_partial_survey(self):
        from pnw.terrain import PhotoPyramid
        from geometry import HeightField,Vec
        h=RainierView.__new__(RainierView)
        base=HeightField(2,2,Vec(0,0,0),10,10,(0.,)*4)
        h.world=(base,)
        h.neighborhood=NS(cell=(0,0,True))
        h.pending_relief=None
        image=PhotoPyramid.__new__(PhotoPyramid)
        image.size=4
        image.level=image.row=0
        image.levels=[bytes(3*n*n) for n in (4,2,1)]
        levels={110:(5,5,10,image,base,None)}
        calls=[]
        def batch(_,slot,count,parts):
            calls.append([(p.level,p.side,p.first,p.rows) for p in parts])
            return -1 if len(calls)==1 else 0
        def check(rc):
            if rc:raise RuntimeError('upload failed')
        ctx=NS(handle=None,check=check,lib=NS(pocket_scene_photo_slices=batch))
        with self.assertRaises(RuntimeError):h.stage_relief(ctx,levels)
        self.assertIsNone(h.pending_relief)
        self.assertEqual((image.level,image.row),(0,0))
        survey=h.stage_relief(ctx,levels)
        self.assertEqual(calls,[[(0,4,0,4),(1,2,0,2),(2,1,0,1)]]*2)
        self.assertEqual(h.photo_upload_bytes,63)
        self.assertIn(110,survey.tiles)

    def test_survey_pair_shares_transfer_budget_and_publishes_together(self):
        from pnw.terrain import PhotoPyramid
        from geometry import HeightField,Vec
        import importlib.util
        if not importlib.util.find_spec('PIL'):self.skipTest('Pillow unavailable')
        base=HeightField(2,2,Vec(0,0,0),10,10,(0.,)*4)
        h=RainierView.__new__(RainierView)
        h.world=(base,)
        h.neighborhood=NS(cell=(0,0,True))
        h.pending_relief=None
        original=h.elevation
        levels={slot:(5,5,10,PhotoPyramid(bytes(3*1024**2),1024),base,None) for slot in (109,110)}
        writes=[]
        def record(_,slot,level,side,row,count,data):writes.append((slot,side*count*3))
        ctx=NS(handle=None,check=lambda _:None,lib=NS(pocket_scene_photo_slice=record))
        for i in range(5):
            first=len(writes)
            survey=h.stage_relief(ctx,levels)
            self.assertLessEqual(sum(size for _,size in writes[first:]),2*1024**2)
            if survey is not original:break
            self.assertIsNone(h.pending_relief)
        self.assertGreaterEqual(i,3)
        self.assertIs(h.elevation,original)
        self.assertEqual(set(survey.tiles),{109,110})
        self.assertIsNone(h.photo_transfer)
        for slot in levels:
            self.assertEqual(sum(n for s,n in writes if s==slot),4*1024**2-1)
