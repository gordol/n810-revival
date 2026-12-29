from array import array
from pathlib import Path
import sqlite3
import sys
import unittest

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tools'),str(root/'graphics')]
from bake_housing import ResidentialAreas
from pnw.homes import house
from pnw.regional_scenery import roof_faces
from pnw.vehicle_impact import StreetObstacles


class HousingTests(unittest.TestCase):
    def test_crown_instances_preserve_tree_shape_and_leave_trunks_in_collision_mesh(self):
        from pnw import habitats
        from pnw.regional_scenery import StreetMesh,mesh_writer
        for site,seed in [(1,1),(2,1),(2,3)]:
            shape=habitats.crown(site,seed)
            plain=array('f')
            habitats.draw_crown(site,seed,123.,5.,35.,shape,False,mesh_writer(plain))
            mesh=StreetMesh()
            count=mesh.add_crown(site,seed,123.,5.,35.,shape,mesh_writer(mesh))
            self.assertEqual(len(mesh),21 if shape[0] else 0)
            self.assertEqual(sum(map(len,mesh.crowns)),8)
            mesh.expand_crowns()
            self.assertEqual(len(mesh),count*7)
            # Only the ordering of the separate trunk pass differs.
            expected=plain[-21:]+plain[:-21] if shape[0] else plain
            for a,b in zip(expected,mesh):self.assertAlmostEqual(a,b,delta=.00002)


    def test_woodland_refinement_keeps_existing_tree_positions(self):
        from pnw.regional_scenery import woodland_samples
        points=list(range(127))
        sparse=list(woodland_samples(points,8))
        dense=list(woodland_samples(points,61))
        self.assertEqual(dense[:8],sparse)
        self.assertEqual(sorted(woodland_samples(points,200)),points)

    def test_residential_mask_excludes_holes(self):
        with sqlite3.connect(':memory:') as db:
            db.execute("create table features(model)")
            district=ResidentialAreas(db)
            def ring(l,r):return [(l,l),(l,r),(r,r),(r,l),(l,l)]
            district.add([ring(0,1000),ring(300,700)],lambda x,z:(x,z))
            for i,p in enumerate((100,500,2000),1):
                db.execute("insert into features values('building')")
                db.execute('insert into possible_homes values(?,?,?)',(i,p,p))
            district.finish(db)
            self.assertEqual([x for x, in db.execute('select model from features')],['house','building','building'])

    def test_observation_tower_is_already_in_the_static_scenery(self):
        from pnw.regional_scenery import authored_building
        # Survey footprint centroid in the v21 regional inventory, in decimetres.
        cx,cz=-128766,435475
        self.assertTrue(authored_building(184,[],cx,cz))
        self.assertFalse(authored_building(4,[],cx,cz))

    def test_same_outline_survives_centroid_rounding(self):
        import json
        from pnw.regional_scenery import ASSETS,authored_building,location
        ring=json.loads((ASSETS/'buildings.json').read_text())['32802910'][2]
        cx,cz=-199580,26763
        points=[location('sound',lat/1e7,lon/1e7) for lon,lat in reversed(ring)]
        offsets=[(round(x*10)-cx,round(z*10)-cz) for x,z in points]
        self.assertTrue(authored_building(8,offsets,cx,cz))
        self.assertFalse(authored_building(8,[(0,0),(20,0),(0,20)],cx,cz))

    def test_flight_lights_follow_mapped_sites_and_bound_dense_tiles(self):
        import json,tempfile,zlib
        from pnw.regional_scenery import flight_lights,flight_silhouettes,sightline_tile
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'lights.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                def insert(tx,kind,row):
                    db.execute('INSERT INTO features VALUES(?,0,?,?)',
                               (tx,kind,zlib.compress(json.dumps(row).encode())))
                insert(0,'street_lamp',[100,350,'pole','sodium','9 m'])
                insert(0,'street_lamp',[150,180,'bollard','LED',2,True])
                for i in range(500):
                    insert(1,'street_lamp',[5120+i*10,160,'pole','LED',8])
                    insert(1,'house',[6,[[0,0],[80,0],[80,80],[0,80]],5120+i*10,120,1])
            ground=lambda x,z:12.
            def lights(tx):
                mesh=array('f')
                flight_lights(mesh,path,1,tx,0,ground)
                return mesh
            self.assertFalse(lights(-1))
            self.assertFalse(flight_silhouettes(path,1,0,0))
            pair=lights(0)
            self.assertEqual(len(pair),42)
            self.assertAlmostEqual(pair[0],11.15,places=5)
            self.assertEqual(tuple(pair[1:3]),(21.,35.))
            self.assertAlmostEqual(pair[5],.9)
            self.assertEqual(tuple(pair[21:24]),(15.,14.,18.))
            self.assertEqual(pair[26],1.)
            self.assertEqual(pair,sightline_tile(path,1,0,0,ground))
            local=array('f')
            flight_lights(local,path,1,0,0,ground,pavement=True)
            self.assertEqual(len(local),2*3*7)
            self.assertAlmostEqual(local[6],.352)
            self.assertEqual(local[21:24],pair[21:24])
            self.assertLess(local[24],0.)
            dense=lights(1)
            self.assertEqual(len(dense)%21,0)
            self.assertLessEqual(len(dense),480*7)
            self.assertTrue(any(t<.7 for t in dense[5::21]))
            self.assertEqual(dense,lights(1))

    def test_flight_tile_keeps_largest_building_when_dense(self):
        import json
        import tempfile
        import zlib
        from pnw.regional_scenery import flight_silhouettes
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'buildings.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                for i in range(61):
                    h=80 if i==60 else 4
                    row=[h,[[0,0],[100,0],[100,100],[0,100]],i*15,50,1]
                    db.execute("INSERT INTO features VALUES(0,0,'building',?)",
                               (zlib.compress(json.dumps(row).encode()),))
                for i in range(8):
                    row=[3,[[0,0],[60,0],[60,60],[0,60]],i*640,110,1]
                    db.execute("INSERT INTO features VALUES(0,0,'house',?)",
                               (zlib.compress(json.dumps(row).encode()),))
            selected=flight_silhouettes(path,1,0,0)
            self.assertEqual(sum(kind=='house' for _,kind,_ in selected),8)
            self.assertEqual(len({rowid for rowid,_,_ in selected}),len(selected))
            self.assertEqual(selected[0][2][0],80)
            self.assertLess(len(selected),61)
            self.assertIs(selected,flight_silhouettes(path,1,0,0))

    def test_unclassified_buildings_cover_blocks_in_flight_and_street_budgets(self):
        import json
        import tempfile
        import zlib
        from pnw.regional_scenery import flight_silhouettes,NEAR_BUILDING_VERTICES
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'generic.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                for i in range(8):
                    for j in range(8):
                        for k in range(4):
                            # All footprints have generic tags. Taller buildings
                            # cluster at one end of this fictional district.
                            row=[5+3*i,[[0,0],[90,0],[90,90],[0,90]],i*640+k*100,j*640,1]
                            db.execute("INSERT INTO features VALUES(0,0,'building',?)",
                                       (zlib.compress(json.dumps(row).encode()),))
            far=flight_silhouettes(path,1,0,0)
            near=flight_silhouettes(path,1,0,0,near=True)
            self.assertEqual(near[:len(far)],far)
            self.assertGreater(len(near),len(far))
            self.assertLessEqual(len(near)*30,3240+NEAR_BUILDING_VERTICES)
            self.assertEqual(len({rowid for rowid,_,_ in near}),len(near))
            squares=lambda rows:{(row[2]//640,row[3]//640) for _,_,row in rows}
            self.assertEqual(len(squares(far)),64)
            self.assertGreaterEqual(len(squares(far[:1920//30])),63)

            from pnw import regional_scenery as region
            from unittest.mock import patch
            import os
            dense=region.silhouette_sets(path,1,0,0,True)[1]
            self.assertEqual(dense[:len(near)],near)
            self.assertGreater(len(dense),len(near))
            with patch.dict(os.environ,XDG_CACHE_HOME=tmp):
                def mesh(level,revision=1):
                    vertices,lights=region.skyline_data(path,revision,0,0,lambda x,z:level,True)
                    return bytes(vertices),tuple(lights)
                original=mesh(5.)
                self.assertTrue(original[0])
                self.assertTrue(original[1])
                with patch.object(region,'dense_skyline',return_value=True):
                    cache=region.FlightTileCache()
                    def block(level,cache):
                        def ground(x,z):return level
                        ground.cell_detail=lambda *args:((),(level,))
                        return region.sightline_tile(path,1,0,0,ground,cache)
                    street=block(5.,cache)
                    self.assertEqual(street,block(5.,None))
                    with patch.object(region,'skyline_data',side_effect=AssertionError('reread')):
                        self.assertIs(street,block(5.,cache))
                    self.assertIsNot(street,block(6.,cache))
                    self.assertEqual(mesh(5.),original)
                with patch.object(region,'silhouette_sets',side_effect=AssertionError('reloaded')):
                    self.assertEqual(mesh(5.),original)
                self.assertNotEqual(mesh(7.),original)
                with patch.object(region,'building_shell',wraps=region.building_shell) as build:
                    mesh(7.,2)
                    self.assertTrue(build.called)

    def test_flight_reuses_cells_and_tracks_samples_beyond_cell_edges(self):
        from unittest.mock import patch
        from pnw.regional_scenery import FlightTileCache,Neighborhood
        region=Neighborhood()
        self.addCleanup(region.close)
        cache=FlightTileCache()
        cache.limit=0  # Even an empty spare cache must retain the active cells.
        built=[]
        changed=False
        def ground(x,z):return float(changed and x==2000)
        def detail(i,j,r):
            touched=abs((i+.5)*512-2000)<=r and abs((j+.5)*512-256)<=r
            return (),changed and touched
        ground.cell_detail=detail
        def build(x,z,sample,*args,**kw):
            built.append((x,z))
            region.places=[(x,z,'test')]
            region.signals=region.lamps=region.doors=region.wildlife=[]
            region.parking={}
            y=sample(2000 if x==256 and z==256 else x,z)
            return array('f',[x,y,z,int(kw['flight_local']),1,1,0]*3)
        region.update=build
        def select(x):region.flight_cells(x,256,ground,None,None,None,cache,retained_detail=region.flight_detail)
        with patch('pnw.regional_scenery.regional_landmarks'):
            ready=[]
            region.flight_cells(256,256,ground,None,None,None,cache,rings=1,ready=ready)
            self.assertEqual(ready,region.render_tiles)
            close={tile.serial for tile in region.render_tiles}
            self.assertEqual(len(built),9)
            select(256)
            self.assertTrue(close.issubset(tile.serial for tile in region.render_tiles))
            first={tile.serial for tile in region.render_tiles}
            self.assertEqual(len(built),49)
            select(256)
            self.assertEqual(len(built),49)
            self.assertEqual({tile.serial for tile in region.render_tiles},first)
            select(768)
            # Seven entering cells and three newly detailed cells. The three
            # streets behind the plane retain the detailed mesh on the turn.
            self.assertEqual(len(built),59)
            self.assertEqual(len(first.intersection(t.serial for t in region.render_tiles)),39)
            self.assertEqual(len(region.places),49)
            self.assertFalse(region.keeps_flight_detail(dict(cell=(0,0,True),flight_detail=frozenset())))
            select(256)
            self.assertTrue(close.issubset(tile.serial for tile in region.render_tiles))
            select(768)
            built.clear()
            changed=True
            select(768)
            self.assertIn((256,256),built)
            self.assertNotIn((-768,256),built)

    def test_sloped_lot_has_level_openings_over_an_exposed_foundation(self):
        points=[(0,0),(16,0),(16,8),(0,8)]
        ground=lambda x,z:10.+.2*x-.30*z
        faces=[]
        house(points,roof_faces(points),ground,lambda *face:faces.append(face),
              7.,14,{'home':'bungalow','wall_color':'#ff0000'},True)
        def panels(color):return [vs for vs,tone,_ in faces if tone==color]
        windows={mat for _,tone,mat in faces if tone==(.26,.37,.41)}
        self.assertEqual(windows,{.331,.296})
        foundation=panels((.50,.49,.45))
        floors={vs[2][1] for vs in foundation}
        self.assertEqual(len(floors),1)
        floor=floors.pop()
        self.assertGreater(floor-ground(0,8),2.)
        self.assertTrue(panels((1.,0.,0.)))
        for color in ((.26,.37,.41),(.24,.31,.33),(.25,.27,.25)):
            openings=panels(color)
            self.assertTrue(openings,color)
            for vs in openings:
                self.assertEqual(vs[0][1],vs[1][1])
                self.assertEqual(vs[2][1],vs[5][1])

    def test_rigid_wall_and_roof_share_their_survey_anchor(self):
        from pnw.river_scene_cache import RegionalMesh
        mesh=RegionalMesh('f')
        triangles=[((0,7,0),(10,7,0),(0,7,10)),
                   ((0,0,0),(10,0,0),(10,7,0)),
                   ((0,0,0),(10,7,0),(0,7,0)),
                   ((20,2,0),(30,2,0),(20,2,10))]
        for tri in triangles:
            for v in tri:mesh.extend((*v,1,1,1,0))
        mesh.anchors=array('f',[0,9,4,2])
        layer=StreetObstacles(mesh,12)
        layer.height_offset=lambda x,z:x*.5
        for x in (1.,8.):
            self.assertEqual(layer.roof_height(x,1.),9.)
            self.assertIsNotNone(layer.contact(x,.1,8.9,.4))
            self.assertIsNone(layer.contact(x,.1,9.3,.4))
        self.assertEqual(layer.roof_height(22,1),13.)

    def test_roof_surface_survives_lod_change(self):
        points=[(0,0),(12,0),(12,8),(0,8)]
        counts=[]
        for detail in (False,True):
            mesh=array('f')
            def face(vertices,color,material):
                for v in vertices:mesh.extend((*v,*color,material))
            house(points,roof_faces(points),lambda x,z:10.,face,7.,8,{},detail)
            layer=StreetObstacles(mesh,len(mesh)//7)
            self.assertAlmostEqual(layer.roof_height(6,4),17.,places=4)
            self.assertLess(layer.roof_height(6,1),17.)
            counts.append(len(mesh))
        self.assertGreater(counts[1],counts[0])

    def test_binoculars_stream_mapped_blocks_at_arbitrary_locations(self):
        import json
        import tempfile
        import zlib
        from unittest.mock import patch
        from pnw.regional_scenery import Neighborhood,sightline_cells
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'tiles.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE features(tx,tz,model,data)')
                for cx,cz in ((0,0),(-23,67)):
                    tx,tz=sightline_cells(cx,cz,0,8.,1.8)[0]
                    row=[7,[[0,0],[50,0],[50,50],[0,50]],tx*5120,tz*5120]
                    db.execute("INSERT INTO features VALUES(?,?,'house',?)",
                               (tx,tz,zlib.compress(json.dumps(row).encode())))
            with patch('pnw.regional_scenery.database_path',return_value=path):
                region=Neighborhood()
                self.addCleanup(region.close)
                ground=lambda x,z:10.
                for cx,cz in ((0,0),(-23,67),(100,100)):
                    region.cell=(cx,cz,False)
                    cells=sightline_cells(cx,cz,0,8.,1.8)
                    self.assertTrue(all(max(abs(i-cx),abs(j-cz))>2 for i,j in cells))
                    for _ in range(len(cells)+1):
                        tiles=region.sightline(0.,8.,1.8,ground)
                        if region.optic_job:region.optic_job.result(timeout=5.)
                    self.assertEqual(len(tiles),int(cx!=100))
                    if tiles:
                        heights=tiles[0][1::7]
                        self.assertIn(17.,heights)
                        self.assertTrue(any(10.<y<17. for y in heights))
                    self.assertFalse(region.sightline(3.14159,4.,1.8,ground))

    def test_postal_address_requires_an_unambiguous_footprint(self):
        from bake_region import build
        import io,json,tempfile,zlib
        def shape(kind,coords,**tags):
            feature=dict(geometry=dict(type=kind,coordinates=coords),properties=tags)
            return (json.dumps(feature)+'\n').encode()
        raw=bytearray()
        # Fictional houses. Export order must not affect address assignment.
        for i,nums in enumerate((['41'],['23','25'],['90'],[])):
            x=5.5555+i*.001
            a,b=x-.0001,x+.0001
            raw+=shape('Polygon',[[(a,5.5554),(b,5.5554),(b,5.5556),(a,5.5556),(a,5.5554)]],
                       building='house',**({'addr:housenumber':'39A'} if i==2 else {}))
            for j,n in enumerate(nums):
                raw+=shape('Point',[x+j*.00001,5.5555],**{'addr:housenumber':n,'addr:street':'Example Lane','addr:postcode':'01234'})
            raw+=shape('Point',[x+.00013,5.5555],**{'addr:housenumber':'87'})
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'town.sqlite'
            build([io.BytesIO(raw)],path)
            with sqlite3.connect(path) as db:
                rows=[json.loads(zlib.decompress(blob))[5] for blob, in db.execute(
                    "SELECT data FROM features WHERE model='building' ORDER BY rowid")]
        self.assertEqual([t.get('number') for t in rows],['41',None,'39A',None])
        self.assertEqual(rows[0]['street'],'Example Lane')
        self.assertEqual([t.get('postcode') for t in rows],['01234',None,None,None])

    def test_mailbox_follows_front_verge_and_falls_back_on_blocked_lots(self):
        from pnw.home_interior import Entry
        from pnw import postal
        from dataclasses import replace
        for nx,nz in ((0,-1),(1,0),(-1,0),(0,1)):
            e=Entry(0.,0.,nx,nz,.5,0,8.,4.,.5,number='246')
            a,b=e.point(-20,-12)
            mesh=[]
            def draw(*args):mesh.append(args)
            lane=(a,b,-nz*40,nx*40,1600,3.)
            clear=postal.furnish(e,lambda *_:0.,draw,lambda *_:False,[lane])
            self.assertAlmostEqual(e.local(*clear.post)[1],-8.18)
            self.assertGreater(abs(e.local(*clear.bins)[0]),2)
            wall=postal.furnish(e,lambda *_:0.,draw,lambda *_:True,[lane])
            self.assertFalse(wall.bins or wall.bed)
            self.assertAlmostEqual(e.local(*wall.post)[1],-.17)
            self.assertEqual(postal.lot_number(e),postal.lot_number(replace(e,main=1.4)))
            self.assertTrue(mesh)

    def test_directional_horizon_tracks_motion_without_overlapping_resident_tiles(self):
        from unittest.mock import patch
        from pnw.regional_scenery import Neighborhood,sightline_cells
        import math
        region=Neighborhood()
        self.addCleanup(region.close)
        region.cell=(11,-3,True)
        region.render_tiles=[None]*49
        with patch.dict('os.environ',POCKET_TERMUX='0'),patch.object(region,'sightline') as fetch:
            region.horizon(0,1.8,None,4,0,True)
            low=fetch.call_args.args
            region.horizon(math.pi/2,1.8,None,180,55,True)
            high=fetch.call_args.args
            region.horizon(math.pi/2,1.8,None,180,0,True)
            self.assertEqual(fetch.call_args.args,high)
            region.cell=(12,-3,True)
            region.horizon(math.pi/2,1.8,None,180,0,True)
            self.assertLess(fetch.call_args.args[5],high[5])
            self.assertLess(low[5],high[5])
            self.assertGreater(high[6],low[6])
            self.assertLessEqual(high[5]+49+2,98)
            visible=sightline_cells(11,-3,16,1.,1.8,*high[4:])
            self.assertTrue(visible)
            self.assertTrue(all(x>11 and max(abs(x-11),abs(z+3))>3 for x,z in visible))
            with patch.dict('os.environ',POCKET_TERMUX='1'):
                region.horizon(0,1.8,None,180,55,True)
                self.assertLessEqual(fetch.call_args.args[5],12)
            region.flight_radius=1
            self.assertEqual(region.horizon(0,1.8,None,180,55,True),[])

    def test_winged_hip_stays_within_footprint_across_detail_changes(self):
        from pnw.regional_scenery import building_shell,mesh_writer
        from pnw.roof_form import wing_roof
        from pnw.homes import ROOF_MATERIAL
        ring=[(0,0),(9,0),(18,0),(18,8),(8,8),(8,22),(0,22)]
        for points in (ring,ring[::-1]):
            triangles=tuple(roof_faces(points))
            self.assertEqual(len(triangles),len(points)-2)
            panels=wing_roof(tuple(points),triangles)
            self.assertTrue(panels)
            area=0.
            for (a,h,b),(c,i,d),(e,j,f) in panels:
                self.assertTrue((a+c+e)/3<=8 or (b+d+f)/3<=8)
                area+=abs((c-a)*(f-b)-(e-a)*(d-b))/2
                for x,y,z in ((a,h,b),(c,i,d),(e,j,f)):
                    if (x,z) in ring:self.assertEqual(y,0.)
            self.assertAlmostEqual(area,18*8+8*14)
            mesh=array('f')
            building_shell('building',10.,90,110,points,lambda *_:0.,mesh_writer(mesh),
                           dict(use='school',roof='hipped',roof_height=3.))
            heights=[mesh[k+1] for k in range(0,len(mesh),7) if abs(mesh[k+6]-ROOF_MATERIAL)<1e-6]
            self.assertEqual((min(heights),max(heights)),(7.,10.))
            self.assertEqual(StreetObstacles(mesh,len(mesh)//7).roof_height(14,17),float('-inf'))

    def test_generated_yards_and_small_flight_mesh(self):
        from pnw import frontage,postal
        from pnw.home_interior import Entry
        def yard(x,coarse=False,obstructed=False):
            e=Entry(x,0.,0.,-1.,.5,0.,8.,4.,.5,number='212',sides=(6.,6.))
            lane=(x-20.,-12.,40.,0.,1600.,3.)
            blocked=lambda a,b,r:obstructed or abs(a-x)<6.+r and b>-r
            ground=lambda *_:0.
            if not coarse:e=postal.furnish(e,ground,lambda *a:None,blocked,[lane])
            cars={}
            faces=[]
            frontage.furnish(e,ground,lambda *a:faces.append(a),blocked,[lane],cars,[],coarse=coarse)
            for u,v,_,kind in cars.values():
                self.assertFalse(blocked(u,v,.5))
                if kind=='drive':self.assertGreater(abs(u-x),7.8)
            return faces,cars
        kinds=set()
        styles=set()
        roofs=set()
        for x in range(40):
            faces,cars=yard(x)
            self.assertEqual((faces,cars),yard(x))
            kinds.update(car[-1] for car in cars.values())
            roofs.add(any(p[1]>3 for vs,_,_ in faces for p in vs))
            styles.add(faces[0][1])
            small,_=yard(x,True)
            self.assertLess(sum(len(vs) for vs,_,_ in small),110)
            self.assertFalse(yard(x,obstructed=True)[1])
        self.assertEqual(kinds,{'bike','drive'})
        self.assertEqual(len(roofs),2)
        self.assertGreaterEqual(len(styles),3)

    def test_dark_homes_and_lit_windows_across_detail_levels(self):
        points=[(0,0),(14,0),(14,10),(0,10)]
        nights=set()
        for seed in range(32):
            for detail in (True,False):
                mats=set()
                entries=[]
                house(points,roof_faces(points),lambda *_:0.,lambda vs,c,m:mats.add(m),
                      7.,seed,{'use':'townhouse'},detail,entries)
                self.assertEqual(len(entries),1)
                nights.add(.296 in mats)
                if detail:lit=.296 in mats
                else:self.assertEqual(lit,.296 in mats)
        self.assertEqual(nights,{True,False})
