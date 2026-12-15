"""Massing and facade regressions on mapped and anonymous footprints."""
from array import array
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import zlib

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'tools'),str(pocket/'graphics'),str(pocket/'shell')]
from bake_region import build
from pnw import building_styles as styles
from pnw.homes import house
from pnw.regional_scenery import building_shell,mesh_writer,roof_faces
from pnw.terrain import location
from pnw.vehicle_impact import StreetObstacles


def decode_window(value):
    # Match the native vertex shader after the float32 buffer round trip.
    code=value*256-96
    style=int(code)
    return (style+(226 if style<4 else 306 if style<12 else 314))/1000,(code-style)*256-32


class BuildingStyleTests(unittest.TestCase):
    def test_shop_rows_end_and_exclude_other_building_uses(self):
        examples=[(47.59540,-120.66119,'alpine'),(47.16219,-122.51529,'retail'),
                  (47.25291,-122.43809,'warehouse_row'),(33.51519,-86.80199,'merchant')]
        for lat,lon,expected in examples:
            x,z=location('sound',lat,lon)
            self.assertEqual(styles.frontage({},x,z,8,'building'),expected)
            self.assertEqual(styles.frontage({},x+1000,z,8,'building'),'plain')
            for use in ('shed','apartments','school','industrial'):
                self.assertEqual(styles.frontage({'use':use},x,z,8,'building'),'plain')
        self.assertEqual(styles.frontage({'use':'retail'},0,0,8,'building'),'retail')

    def test_office_bays_follow_construction_evidence(self):
        for year,material,expected in [('1967','','ribbon'),('1990','','curtain_wall'),
                                        ('1967','brick','plain'),('','glass','curtain_wall'),('','','plain')]:
            tags={'use':'office','year':year,'wall_material':material}
            style=styles.frontage(tags,0.,0.,16.,'building')
            self.assertEqual(style,expected)
            if style=='ribbon':
                self.assertEqual(styles.wall_material(tags,style,16.,(0,0),(8,0)),.312)

    def test_map_colors_precede_material_and_local_palette(self):
        tags={'wall_color':'navy','wall_material':'wood','roof_material':'slate'}
        self.assertEqual(styles.wall_color(tags,(1,1,1)),(0,0,128/255))
        self.assertEqual(styles.roof_color(tags,(1,1,1)),styles.ROOFS['slate'])
        self.assertEqual(styles.wall_material(tags,'merchant',8,(0,0),(0,8)),.313)

    def test_surveyed_finishes_override_inferred_exteriors(self):
        ring=[(0,0),(14,0),(14,8),(0,8)]
        for material in ('brick','stone','wood_shingles','stucco','concrete'):
            solid=styles.CLADDING[material]
            for use in ('house','commercial','industrial','warehouse'):
                with self.subTest(material=material,use=use):
                    tags={'osm':'way/52','use':use,'wall_color':'#123456',
                          'wall_material':material,'roof_color':'#654321'}
                    faces=[]
                    kind='house' if use=='house' else 'building'
                    building_shell(kind,8,70,40,ring,lambda *_:0,lambda *f:faces.append(f),tags)
                    walls=[m for _,color,m in faces if color==styles.mapped_color('#123456')]
                    expected=styles.GLAZED[solid] if use=='commercial' else solid
                    self.assertGreaterEqual(len(walls),len(ring))
                    if use=='commercial':
                        walls=[decode_window(value)[0] for row in walls for value in row]
                    self.assertEqual(set(walls),{expected})
                    self.assertIn(styles.mapped_color('#654321'),[color for _,color,_ in faces])

    def test_same_home_keeps_its_shell_when_detail_loads(self):
        ring=[(0,0),(12,0),(12,8),(0,8)]
        finishes=set()
        roofs=set()
        for index in range(32):
            tags={'osm':f'way/{index}','home':'house','year':'1964','basement':'no'}
            coarse=[]
            building_shell('house',6.3,60,40,ring,lambda *_:0,lambda *f:coarse.append(f),tags)
            detailed=[]
            house(ring,roof_faces(ring),lambda *_:0,lambda *f:detailed.append(f),6.3,
                  styles.feature_seed(tags,0),tags,True)
            self.assertEqual(coarse,detailed[:len(coarse)])
            finishes.add(coarse[4][2])
            roofs.add(coarse[-1][1])
            # The low upper floor has space for shorter windows below the eaves.
            self.assertTrue(any(vs[0][1]>3 and color==(.26,.37,.41)
                                for vs,color,_ in detailed))
        self.assertGreaterEqual(len(finishes),3)
        self.assertGreaterEqual(len(roofs),3)

    def test_commercial_bays_vary_without_overriding_the_construction_era(self):
        tags={'use':'office'}
        def variants(style):
            return {styles.wall_material(tags,style,12,(0,0),(12,0),seed) for seed in range(120)}
        self.assertEqual(len(variants('plain')),4)
        self.assertEqual(variants('ribbon'),{.312})
        self.assertEqual(variants('curtain_wall'),{.229})

    def test_commercial_rows_fit_grade_and_trim_at_any_elevation(self):
        ring=[(0,0),(20,0),(20,10),(0,10)]
        for elevation in (-6.4,0.,1185.125):
            def ground(x,z):return elevation+.06*x+.04*z+2*(x==10 and z==0)
            grade=styles.facade_grade(ring,ground)
            self.assertAlmostEqual(grade,elevation+2.6)
            for material in styles._BAYS:
                mesh=array('f')
                top=elevation+12.
                styles.wall_face((0,ground(0,0)-1,0),(20,ground(20,0)-1,0),
                                 (0,top,0),(20,top,0),(.5,.3,.2),material,
                                 styles.COURSES['retail'],mesh_writer(mesh),grade)
                self.assertTrue(all(v==0 for v in mesh[6:-84:7]))
                foundation=mesh[-84:-42]
                for value in foundation[6::7]:self.assertAlmostEqual(value,styles.ASHLAR,places=5)
                self.assertAlmostEqual(max(foundation[1::7]),grade+.16,delta=.001)
                last=mesh[-42:]
                decoded=[decode_window(value) for value in last[6::7]]
                self.assertEqual({style for style,_ in decoded},{material})
                a,b,trim=[level for _,level in decoded[:3]]
                far=styles.window_levels(material,grade,top,[(0,y,0) for y in (last[1],last[8],top)])
                low,end,count=[decode_window(v)[1] for v in far]
                self.assertAlmostEqual(a,low,delta=.002)
                self.assertAlmostEqual(b,end,delta=.002)
                self.assertEqual(count,round(count))
                self.assertGreater(count,0)
                self.assertLess(trim,count)
                self.assertGreater(trim,count-.15)
                for bottom,level in ((last[1],a),(last[8],b)):
                    self.assertLess(level,0)
                    datum=bottom-level*(last[15]-bottom)/(trim-level)
                    self.assertAlmostEqual(datum,grade+.32,delta=.01)
        self.assertEqual(styles.window_levels(.327,2.,3.,ring),0.)

    def test_split_landing_and_daylight_basements_follow_the_lot(self):
        ring=[(0,0),(12,0),(12,8),(0,8)]
        def exterior(grade,**tags):
            faces=[]
            house(ring,roof_faces(ring),grade,lambda *row:faces.append(row),
                  7.,11,dict(home='house',year='1968',**tags),True)
            return faces
        def panes(faces,color):return [vs for vs,tone,_ in faces if tone==color]
        flat=lambda *_:0.
        split=exterior(flat)
        foundation=panes(split,(.46,.29,.22))[0][2][1]
        door=panes(split,(.83,.64,.33))[0][0][1]-.91
        self.assertAlmostEqual(foundation-door,1.32)
        lower=(.24,.31,.33)
        self.assertTrue(panes(split,lower))
        self.assertTrue(all(0<v[1]<foundation for vs in panes(split,lower) for v in vs))
        self.assertTrue(all(v[1]>foundation for vs in panes(split,(.26,.37,.41)) for v in vs))
        self.assertFalse(panes(exterior(flat,basement='no'),lower))
        self.assertTrue(panes(exterior(flat,split_entry=False,basement='yes'),lower))
        def hill(x,z):return (x-6)*.3-z*.15
        sloped=exterior(hill,split_entry=True)
        self.assertTrue(panes(sloped,lower))
        for color in (lower,(.26,.37,.41)):
            for vs in panes(sloped,color):
                for x,y,z in vs:self.assertGreater(y,hill(x,z))

    def test_basement_and_split_entry_tags_reach_scenery(self):
        geometry={'type':'Polygon','coordinates':[[[-122.2,47.2],[-122.1999,47.2],
                    [-122.1999,47.2001],[-122.2,47.2001],[-122.2,47.2]]]}
        properties=({'building':'house','building:architecture':'split_level','building:levels:underground':'1'},
                    {'building':'house','building:levels:underground':'0'})
        stream=io.BytesIO(b'\n'.join(json.dumps(dict(type='Feature',geometry=geometry,properties=t)).encode()
                                      for t in properties))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'homes.sqlite'
            build([stream],path)
            with sqlite3.connect(path) as db:
                tags=[json.loads(zlib.decompress(b))[5] for b, in db.execute("select data from features where model='building'")]
        self.assertEqual({(t['basement'],t.get('split_entry')) for t in tags},{('yes',True),('no',None)})

    def test_trim_has_no_extra_footprint_and_keeps_the_door_lintel_clear(self):
        faces=[]
        styles.wall_face((0,3.28,0),(5,3.28,0),(0,6,0),(5,6,0),(.5,.3,.2),.228,
                         styles.COURSES['merchant'],lambda verts,*_:faces.extend(verts))
        self.assertEqual({p[2] for p in faces},{0})
        self.assertEqual({p[0] for p in faces},{0,5})
        self.assertEqual(min(p[1] for p in faces),3.28)
        self.assertEqual(max(p[1] for p in faces),6)

    def test_mapped_commercial_roof_is_solid_at_ridge_and_eaves(self):
        ring=[(0,0),(16,0),(16,8),(0,8)]
        for shape in ('flat','gabled','hipped','pyramidal','skillion'):
            mesh=array('f')
            building_shell('building',8,80,40,ring,lambda *_:0,mesh_writer(mesh),{'roof':shape})
            layer=StreetObstacles(mesh,len(mesh)//7)
            if shape=='skillion':
                self.assertGreater(abs(layer.roof_height(8,1)-layer.roof_height(8,7)),1.)
            else:
                self.assertAlmostEqual(layer.roof_height(8,4),8.,places=3)
                if shape!='flat':self.assertLess(layer.roof_height(8,1),8.)

    def test_surveyed_height_includes_roof_but_levels_exclude_it(self):
        from pnw.building_profile import dimensions,metres
        ring=[(0,0),(160,0),(160,80),(0,80)]
        tags=dict(roof='gabled',wall_material='cement_block',roof_material='steel')
        self.assertEqual(dimensions({'building:levels':'2','roof:angle':'45'},ring,tags,'house'),(10.3,True))
        self.assertEqual((tags['roof_height'],tags['wall_material'],tags['roof_material']),(4.,'concrete','metal'))
        tags=dict(roof='hipped')
        self.assertEqual(dimensions({'height':'12 m','building:levels':'3','roof:height':'3'},ring,tags,'office'),(12,True))
        self.assertEqual(tags['roof_height'],3)
        self.assertAlmostEqual(metres("30' 6\""),9.2964)
        self.assertIsNone(metres('nan'))
        self.assertEqual(dimensions({'height':'bad','num_floors':'1'},ring,{},'warehouse'),(6.,True))

    def test_mapped_bearings_drive_render_and_roof_collision(self):
        ring=[(0,0),(16,0),(16,8),(0,8)]
        def roof(**tags):
            mesh=array('f')
            building_shell('building',8,80,40,ring,lambda *_:0,mesh_writer(mesh),dict(tags,roof_height=2.))
            return StreetObstacles(mesh,len(mesh)//7).roof_height
        for bearing in ('E','90'):
            h=roof(roof='skillion',roof_direction=bearing)
            self.assertGreater(h(1,4)-h(15,4),1.5)
        h=roof(roof='gabled',roof_orientation='across')
        self.assertAlmostEqual(h(8,1),8.)
        for shape in ('round','saltbox','half-hipped'):
            h=roof(roof=shape)
            self.assertGreater(h(8,4),h(8,1))

    def test_unmarked_building_fits_lobby_without_overriding_a_real_tenant(self):
        from pnw.storefronts import Frontages
        for use,kind,form in [('supermarket','market','grocery'),('hospital','health','hospital'),
                              ('college','school',''),('library','library','')]:
            rooms=[]
            front=Frontages()
            front.draw([(0,0),(21,0),(21,16),(0,16)],lambda *_:0,lambda *_:None,False,rooms,use=use,height=5)
            self.assertEqual(rooms[0].kind,kind)
            if form:self.assertEqual(rooms[0].form,form)
        front.add(10,1,'Books','shop=books')
        rooms=[]
        front.draw([(0,0),(21,0),(21,16),(0,16)],lambda *_:0,lambda *_:None,False,rooms,use='college',height=5)
        self.assertEqual([r.name for r in rooms],['Books'])

    def test_landuse_fills_only_unknown_buildings_and_keeps_map_tags(self):
        def rectangle(x,z,size,tags):
            ring=[[x,z],[x+size,z],[x+size,z+size],[x,z+size],[x,z]]
            return {'type':'Feature','properties':tags,'geometry':{'type':'Polygon','coordinates':[ring]}}
        features=[rectangle(-122.2,47.2,.009,{'landuse':'industrial'}),
                  rectangle(-122.199,47.201,.0005,{'building':'yes'}),
                  rectangle(-122.198,47.202,.0005,{'building':'school','building:material':'stone','roof:material':'metal','roof:shape':'hipped','start_date':'1908'})]
        stream=io.BytesIO(b'\n'.join(json.dumps(f).encode() for f in reversed(features)))
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'scene.sqlite'
            build([stream],db)
            with sqlite3.connect(db) as con:
                tags=[json.loads(zlib.decompress(b))[5] for b, in con.execute("select data from features where model='building'")]
        self.assertIn({'use':'industrial','inferred':'landuse'},tags)
        self.assertIn({'use':'school','year':'1908','roof_material':'metal','roof':'hipped','wall_material':'stone'},tags)

    def test_shop_poi_by_shared_wall_gets_an_exposed_door(self):
        from pnw.storefronts import Frontages
        shops=Frontages(lambda x,z:12<x<22 and 0<z<10)
        shops.add(11.9,6,'Stationers','shop=stationery')
        rooms=[]
        shops.draw([(0,0),(12,0),(12,10),(0,10)],lambda *_:0,lambda *_:None,False,rooms)
        self.assertEqual(len(rooms),1)
        self.assertNotEqual(rooms[0].edge,((12,0),(12,10)))
        self.assertFalse(shops.occupied(*rooms[0].point(0,-1)))
