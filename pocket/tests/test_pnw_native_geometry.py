# SPDX-License-Identifier: GPL-2.0-or-later
"""Fictional DEMs and roads. No SDL, OpenGL context or regional download needed."""
from array import array
import ctypes as C
import os
from pathlib import Path
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root/'graphics'), str(root/'shell'), str(root/'shell/apps/landscape-lab')]
from geometry import HeightField, Vec
from pnw import native_geometry as native
from pnw.carriageways import rectangle
from pnw.elevation import Elevation
from pnw.outings import terrain_grid_mesh
from pnw.regional_scenery import mesh_writer
from pnw.river_scene_cache import RegionalMesh
from pnw.stream_ground import SurveyWindow


class NativeGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shlex.split(os.environ.get('CC', 'cc'))
        if not shutil.which(cc[0]):
            raise unittest.SkipTest('Requires a host C compiler')
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        lib = Path(temp.name)/'mesh.so'
        subprocess.run([*cc, '-O2', '-std=c99', '-Wall', '-Wextra', '-Werror', '-fPIC',
                        '-shared', str(root/'graphics/native/terrain_mesh.c'), '-lm', '-o', str(lib)], check=True)
        cls.lib = C.CDLL(str(lib))

    def setUp(self):
        self.addCleanup(setattr, native, '_library', native._library)
        with patch.dict(os.environ, POCKET_NATIVE_GEOMETRY='1'):
            native.configure(self.lib)
        self.assertIs(native._library, self.lib)
        self.origin = Vec(-2654479.31, 0, 1357812.41)
        self.samples = tuple((i*911 % 3101)-10.4 for i in range(23*17))
        self.field = HeightField(23, 17, self.origin, 7.3, 4.1, self.samples)

    def test_terrain_byte_order_materials_and_partial_culling_blocks(self):
        raw = array('f', (i % 3 for i in range(len(self.samples))))
        for indexed in (False, True):
            for photo, aerial, region in ((True, None, 'sound'), (False, None, 'hoh'),
                                           (False, True, 'sound'), (False, None, 'sound')):
                def build():
                    return terrain_grid_mesh(self.field, raw, aerial, region, photo=photo,
                                             indexed=indexed, buffer_type=RegionalMesh)
                with patch.object(native, '_library', None):
                    expected = build()
                with patch.object(self.lib, 'pocket_terrain_mesh', wraps=self.lib.pocket_terrain_mesh) as pack:
                    actual = build()
                    pack.assert_called_once()
                self.assertIsInstance(actual, RegionalMesh)
                self.assertEqual(actual.tobytes(), expected.tobytes())

    def compare(self, field, polygons, tiles=None, *, scratch=None, airborne=False):
        elevation = Elevation(field, tiles)
        mesh = array('f')
        batch = native.Pavement(mesh, mesh_writer(mesh), field, elevation, elevation, airborne=airborne)
        if scratch is not None:
            batch.scratch = scratch
        with patch.object(batch, 'scalar', wraps=batch.scalar) as fallback:
            for i, points in enumerate(polygons):
                batch.add(points, i % 3, elevation.regions)
            batch.flush()
        expected = array('f')
        scalar = native.Pavement(expected, mesh_writer(expected), field, elevation, elevation, airborne=airborne)
        for i, points in enumerate(polygons):
            scalar.scalar(points, i % 3, elevation.regions)
        self.assertGreater(len(mesh), 0)
        self.assertEqual(len(mesh), len(expected))
        self.assertEqual(mesh.tobytes(), expected.tobytes())
        return fallback.call_count

    def test_paint_junctions_and_rotated_roads_on_both_grids(self):
        rng = random.Random(84)
        x, z = self.origin.x, self.origin.z
        polygons = [rectangle(x+rng.uniform(15, 118), z+rng.uniform(14, 46),
                              rng.uniform(-11, 31), rng.uniform(-10, 12), rng.choice((.075, 4, 7)))
                    for _ in range(150)]
        polygons.append(((x, z), (x+7.3, z), (x, z+4.1)))
        for kind in (HeightField, SurveyWindow):
            field = kind(23, 17, self.origin, 7.3, 4.1, self.samples)
            self.assertEqual(self.compare(field, polygons), 0)

    def test_flight_stripe_coordinates_survive_grid_and_diagonal_cuts(self):
        x, z = self.origin.x+15, self.origin.z+12
        strips = []
        for dx,dz in ((60,0),(0,37),(31,22)):
            a,b,c,d = rectangle(x,z,dx,dz,.23)
            strips.append((a,d,c,b))
        for kind in (HeightField, SurveyWindow):
            field = kind(23, 17, self.origin, 7.3, 4.1, self.samples)
            self.assertEqual(self.compare(field, strips*3, airborne=True), 0)
        mesh = array('f')
        elevation = Elevation(self.field)
        batch = native.Pavement(mesh, mesh_writer(mesh), self.field, elevation, elevation, airborne=True)
        batch.add(strips[0], 1, ())
        batch.flush()
        # Mid-stripe vertices cut by the terrain must use their actual
        # transverse positions, even far from the projection origin.
        self.assertGreater(len(mesh), 6*7)
        self.assertAlmostEqual(min(mesh[3::7]), .27, places=5)
        self.assertAlmostEqual(max(mesh[3::7]), .73, places=5)
        self.assertTrue(any(.28 < v < .72 for v in mesh[3::7]))

    def test_priority_seams_and_flat_survey(self):
        field = HeightField(9, 9, Vec(-32, 0, -32), 8, 8, tuple(range(81)))
        flat = SurveyWindow(9, 9, Vec(-16, 0, -16), 4, 4, (91.,)*81)
        roads = [rectangle(x, 0, length, 0, 2) for x, length in
                 ((-24, 6), (-22, 15), (-11, 24), (12, 4), (20, 5))]
        self.assertEqual(self.compare(field, roads, {109: (0, 0, 16, flat)}), 2)

    def test_height_and_clipping_grids_must_agree(self):
        base = HeightField(5, 5, Vec(-8, 0, -8), 4, 4, (1.,)*25)
        patch_grid = SurveyWindow(5, 5, base.origin, 4, 4, (21.,)*25)
        elevation = Elevation(base, {109: (0, 0, 8, patch_grid)})
        mesh = array('f')
        batch = native.Pavement(mesh, mesh_writer(mesh), base, elevation, elevation)
        road = rectangle(-5, 0, 10, 0, 1)
        # The local cut list can omit a patch even if it still supplies heights.
        self.assertIsNone(batch.select(road, ()))
        batch.add(road, 0, ())
        batch.flush()
        self.assertAlmostEqual(mesh[1], 21.031, places=5)

    def test_small_output_never_publishes_a_partial_batch(self):
        roads = [rectangle(self.origin.x, self.origin.z, 38, 30, 4)]*2
        self.assertEqual(self.compare(self.field, roads, scratch=array('f', [0.])*42), 2)

    def test_custom_sampler_and_disabled_frontend(self):
        class Custom(HeightField):
            def sample(self, x, z):
                return 15.
        field = Custom(2, 2, Vec(0, 0, 0), 10, 10, (0.,)*4)
        self.assertEqual(self.compare(field, [rectangle(1, 1, 6, 7, 1)]), 1)
        with patch.dict(os.environ, POCKET_NATIVE_GEOMETRY='0'):
            native.configure(self.lib)
        self.assertIsNone(native._library)
