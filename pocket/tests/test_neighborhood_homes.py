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
            selected=flight_silhouettes(path,1,0,0)
            self.assertEqual(selected[0][2][0],80)
            self.assertLess(len(selected),61)
            self.assertIs(selected,flight_silhouettes(path,1,0,0))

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
