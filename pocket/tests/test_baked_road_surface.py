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
from pnw.road_bake import RoadSurface,read,write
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
