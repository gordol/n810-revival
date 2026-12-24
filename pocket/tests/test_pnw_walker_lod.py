# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the native crowd detail path without a GL context."""
import ctypes as C
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

graphics = Path(__file__).resolve().parents[1]/'graphics'


class WalkerDetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cc = shlex.split(os.environ.get('CC', 'cc'))
        if not shutil.which(cc[0]):
            raise unittest.SkipTest('Requires a host C compiler')
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        lib = Path(temp.name)/'walker.so'
        subprocess.run([*cc, '-std=c99', '-Wall', '-Wextra', '-Werror', '-O2', '-fPIC',
                        '-shared', '-I', str(graphics/'native'), '-x', 'c', '-', '-lm', '-o', str(lib)],
                       input="""
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include "walker_lod.h"
unsigned detail(float depth,float focal,float scale){return walker_lod(depth,focal,scale);}
unsigned simplify(uint32_t *out,const uint32_t *faces,unsigned n,const float *uv,
                  const int16_t *poses,unsigned nv,int limit){
 return walker_indices(out,faces,n,uv,poses,nv,limit);
}
""", text=True, check=True)
        cls.lib = C.CDLL(str(lib))
        cls.lib.detail.argtypes = [C.c_float]*3
        cls.lib.simplify.argtypes = [C.c_void_p, C.c_void_p, C.c_uint, C.c_void_p,
                                     C.c_void_p, C.c_uint, C.c_int]

    def test_projected_size_retains_near_and_zoomed_geometry(self):
        detail = self.lib.detail
        self.assertEqual([detail(z, 400, 1) for z in (-1, 10, 20, 40)], [0, 0, 1, 2])
        self.assertEqual(detail(40, 1600, 1), 0)
        self.assertEqual(detail(30, 200, 1), 2)
        self.assertEqual(detail(30, 400, 1.1), 1)

    def test_separate_motion_and_materials_survive_rest_pose_clustering(self):
        faces = (C.c_uint32*6)(0, 1, 2, 0, 3, 4)
        uv = (C.c_float*15)()
        uv[2*3] = .3  # another atlas tile
        uv[3*3+2] = 1  # another garment
        poses = (C.c_int16*(16*5*6))()
        poses[6*(15*5+1)] = 1000  # foot moves on a different key
        out = (C.c_uint32*6)()
        self.assertEqual(self.lib.simplify(out, faces, 6, uv, poses, 5, 700), 3)
        self.assertEqual(out[:3], [0, 1, 2])
        poses[6*(15*5+4)] = -1000
        self.assertEqual(self.lib.simplify(out, faces, 6, uv, poses, 5, 700), 6)
        self.assertEqual(out[:], faces[:])

    def test_packaged_models_have_two_smaller_valid_index_lists(self):
        for name in ('sam', 'maya'):
            blob = zlib.decompress((graphics/'assets'/'people'/f'{name}.zlib').read_bytes())
            _, nv, ni, frames = struct.unpack_from('<4s3I', blob)
            data = C.create_string_buffer(blob)
            faces = C.addressof(data)+24+24*frames
            uv = faces+4*ni
            poses = uv+12*nv
            out = (C.c_uint32*ni)()
            previous = ni
            for limit in (300, 700):
                n = self.lib.simplify(out, faces, ni, uv, poses, nv, limit)
                self.assertTrue(0 < n < previous)
                self.assertEqual(n % 3, 0)
                self.assertLess(max(out[:n]), nv)
                for i in range(0, n, 3):
                    self.assertEqual(len(set(out[i:i+3])), 3)
                previous = n
