"""Massing and facade regressions on mapped and anonymous footprints."""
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
from pnw.regional_scenery import building_shell,roof_faces
from pnw.terrain import location
from pnw.vehicle_impact import StreetObstacles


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
                    self.assertEqual(set(walls),{expected})
                    self.assertIn(styles.mapped_color('#654321'),[color for _,color,_ in faces])

    def test_same_home_keeps_its_shell_when_detail_loads(self):
        ring=[(0,0),(12,0),(12,8),(0,8)]
        finishes=set()
        roofs=set()
        for index in range(32):
            tags={'osm':f'way/{index}','home':'house','year':'1964'}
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
            mesh=[]
            def collect(points,color,material):
                for point in points:mesh.extend((*point,*color,material))
            building_shell('building',8,80,40,ring,lambda *_:0,collect,{'roof':shape})
            layer=StreetObstacles(mesh,len(mesh)//7)
            if shape=='skillion':
                self.assertGreater(abs(layer.roof_height(8,1)-layer.roof_height(8,7)),1.)
            else:
                self.assertAlmostEqual(layer.roof_height(8,4),8.,places=3)
                if shape!='flat':self.assertLess(layer.roof_height(8,1),8.)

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
        self.assertIn({'use':'industrial'},tags)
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
