# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the actual native tile layout without needing a GL context."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


class RiverMeshTests(unittest.TestCase):
    def test_indexed_opaque_geometry_and_transparent_tail(self):
        cc = shlex.split(os.environ.get('CC', 'cc'))
        if not shutil.which(cc[0]):
            self.skipTest('Requires a host C compiler')
        native = Path(__file__).resolve().parents[1]/'graphics'/'native'
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp)/'mesh'
            subprocess.run([*cc, '-std=c99', '-Wall', '-Wextra', '-Werror', '-O2',
                            '-I', str(native), '-x', 'c', '-', '-o', str(exe)], input=r"""
#include <assert.h>
#include "river_mesh.h"

int main(void){
 enum { opaque=195,total=opaque+6 };
 float mesh[total][7]={0};
 for(unsigned i=0;i<total;i++){
  mesh[i][0]=i%5;
  mesh[i][6]=i<opaque?.013f:i<opaque+3?.298f:.351f;
 }
 mesh[5][6]=.216f; /* Same position, different material. */
 mesh[6][3]=.6f;   /* Same position, different tint. */
 unsigned saved,indices[opaque];
 int16_t sites[opaque][2]={0};
 sites[7][0]=1;
 river_index_vertices(mesh[0],opaque,sites,indices);
 assert(indices[2]!=indices[7] && indices[3]==indices[8]);
 unsigned *packed=river_pack_city(mesh[0],opaque,total,&saved);
 assert(packed && saved*sizeof(mesh[0])>opaque*sizeof(unsigned));
 float *out=(float *)(packed+opaque);
 for(unsigned i=0;i<opaque;i++){
  assert(packed[i]<opaque-saved);
  assert(!memcmp(mesh[i],out+7*packed[i],sizeof(mesh[i])));
 }
 assert(!memcmp(mesh[opaque],out+7*(opaque-saved),6*sizeof(mesh[0])));
 free(packed);
 /* No savings or no opaque section must reset a recycled slot. */
 assert(!river_pack_city(mesh[0],3,3,&saved) && !saved);
 saved=5;
 assert(!river_pack_city(mesh[opaque],0,6,&saved) && !saved);
 return 0;
}
""", text=True, check=True)
            subprocess.run([str(exe)], check=True)
