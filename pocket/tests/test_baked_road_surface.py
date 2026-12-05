"""A prepared road keeps the same surface through survey publication and eviction."""
from dataclasses import replace
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

pocket=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(pocket/'graphics'),str(pocket/'shell')]
from geometry import HeightField,Vec
from pnw.elevation import Elevation
from pnw.lowland_ground import LowlandTerrain
from pnw.road_bake import HEADER,RoadSurface,read,write
from pnw.seattle_places import pavement_faces


class BakedRoadTests(unittest.TestCase):
    def setUp(self):
        self.road=RoadSurface(9,9,Vec(0,0,0),2,2,
                              tuple(20+i/8+j/4 for j in range(9) for i in range(9)))

    def test_cache_contains_simplified_draw_mesh_and_matching_heights(self):
        with tempfile.TemporaryDirectory() as tmp, patch('pnw.road_bake.source_key',return_value=b'A'*32):
            path=Path(tmp)/'road.rbs'
            write(path,self.road)
            baked=read(path)
            self.assertEqual(baked.values,self.road.values)
            vertices=list(struct.iter_unpack('=7f',baked.vertices))
            self.assertEqual(len(vertices),6)
            for x,y,z,*color in vertices:self.assertEqual(y,20+x/16+z/8)
            # A previously installed RBS2 file has no bank vertex count.
            data = path.read_bytes()
            path.write_bytes(b'RBS2' + data[4:HEADER.size] + data[HEADER.size+4:])
            self.assertEqual(read(path).vertices, baked.vertices)
            with patch('pnw.road_bake.source_key',return_value=b'B'*32):
                self.assertIsNone(read(path))
            path.write_bytes(path.read_bytes()[:-8])
            self.assertIsNone(read(path))

    def test_wheel_height_and_pavement_through_detail_changes(self):
        base=LowlandTerrain(2,2,Vec(-32,0,-32),64,64,(5.,)*4,road_surface=self.road)
        mesh=[(2.,2.),(2.,14.),(14.,14.),(14.,2.)]
        view=Elevation(base)
        medium=HeightField(2,2,base.origin,64,64,(40.,)*4)
        fine=replace(medium,values=(80.,)*4)
        for slot,tile,outside in [(109,(0,0,32,medium),40.),(110,(0,0,30,fine),80.),
                                  (110,None,40.),(109,None,5.)]:
            view=view.with_tile(slot,tile)
            for x,z in ((4.5,8.),(16.,7.),(0.,0.)):
                self.assertEqual(view(x,z),20+x/16+z/8)
                self.assertEqual(view.baked_offset(x,z),0.)
            self.assertEqual(view(19.,7.),outside)
            self.assertEqual(pavement_faces(mesh,base,view.cell_detail(0,0)[0]),[mesh])

    def test_diagonal_retaining_bank_keeps_both_pavement_edges_on_grade(self):
        # Two parallel ramps rise together. Across the gap between their
        # shoulders the terrain climbs six metres in just two metres.
        from pnw.road_banks import bank_cells

        def point(station, offset):
            return (40 + 0.6*station + 0.8*offset, 40 + 0.8*station - 0.6*offset)

        def survey(x, z):
            along = (x-40)*0.6 + (z-40)*0.8
            offset = (x-40)*0.8 - (z-40)*0.6
            return 2 + 0.03*along + min(6, max(0, (offset-3)*3))

        n = 41
        grid = RoadSurface(n, n, Vec(0,0,0), 2, 2,
                           tuple(survey(2*i, 2*j) for j in range(n) for i in range(n)))
        streets = [(point(-18, k), point(18, k), 3) for k in (0, 8)]
        road = replace(grid, banks=bank_cells(grid, streets))
        with tempfile.TemporaryDirectory() as tmp, patch('pnw.road_bake.source_key',return_value=b'A'*32):
            path = Path(tmp)/'road.rbs'
            write(path,road)
            baked = read(path)
        self.assertTrue(baked.banks)
        for offset in (3, 5):
            errors = []
            for station in range(-12, 13):
                x, z = point(station, offset)
                target = survey(x,z)
                errors.append(abs(grid.sample(x,z)-target))
                self.assertAlmostEqual(baked.sample(x,z), target, delta=0.002)
            self.assertGreater(max(errors), 0.5)

        # Every replacement cell still covers the full two-by-two metre square.
        for triangles in baked.banks.values():
            area = sum(abs((b[0]-a[0])*(c[2]-a[2]) - (b[2]-a[2])*(c[0]-a[0]))/2
                       for a, b, c in triangles)
            self.assertAlmostEqual(area, 4, delta=0.0001)
        # The paint polygons and the wheel support use the same face planes.
        stripe = [point(-10, 2.8), point(10, 2.8), point(10, 3.2), point(-10, 3.2)]
        covered = 0
        for face in baked.pavement_faces(stripe):
            a = face[0]
            for b, c in zip(face[1:], face[2:]):
                area = abs((b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0]))/2
                if area < 1e-8:
                    continue
                covered += area
                center = [(a[k]+b[k]+c[k])/3 for k in (0,1)]
                self.assertAlmostEqual(baked.sample(*center),
                                       sum(baked.sample(*p) for p in (a,b,c))/3, delta=0.002)
        self.assertAlmostEqual(covered, 8.0, places=4)
        flat = replace(grid, values=(2.0,)*(n*n))
        self.assertFalse(bank_cells(flat,streets))
