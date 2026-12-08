"""Fixed surveyed roadbed, shared by terrain, pavement and vehicle support."""
from array import array
from dataclasses import dataclass,field
from collections import defaultdict
from math import floor
import hashlib
import os
from pathlib import Path
from struct import Struct
import sys
import tempfile
import zlib

from data_paths import rainier_cache
from geometry import Vec
from pnw.stream_ground import SurveyWindow

HEADER=Struct('<4s32sddIII')
VERTEX=Struct('=7f')
MAX_VERTICES=3_000_000  # Matches the native roadbed upload limit.


def installed_path():
    return Path(os.environ.get('POCKET_ROAD_SURFACE') or rainier_cache()/'sound-road-surface.rbs')


def source_key():
    from pnw.lowland_mesh import installed_mesh
    from pnw.regional_scenery import ASSETS
    from pnw.regional_scenery import database_path
    stat=database_path().stat()
    digest=hashlib.sha256(installed_mesh().read_bytes())
    for name in ('freeway.json','eastside-highways.json','overpasses.json','seattle-tacoma.json',
                 'streets.json','street-lanes.json','tacoma-streets.json'):
        digest.update((ASSETS/name).read_bytes())
    digest.update(f'{stat.st_size}/{stat.st_mtime_ns}'.encode())
    return digest.digest()


@dataclass(frozen=True)
class RoadSurface(SurveyWindow):
    vertices: bytes=b''
    cache_key: bytes=b''
    banks: dict=field(default_factory=dict,compare=False,repr=False)

    def planar_pavement(self, i0, i1, j0, j1):
        if self.banks and any((i, j) in self.banks for j in range(j0, j1) for i in range(i0, i1)):
            return False
        return super().planar_pavement(i0, i1, j0, j1)

    def sample(self, x, z):
        from pnw.elevation import triangle_height
        if self.banks:
            i = min(self.nx-2, max(0, floor((x-self.origin.x)/self.dx)))
            j = min(self.nz-2, max(0, floor((z-self.origin.z)/self.dz)))
            for a, b, c in self.banks.get((i, j), ()):
                dx, dz = b[0]-a[0], b[2]-a[2]
                ex, ez = c[0]-a[0], c[2]-a[2]
                det = dx*ez - dz*ex
                u = ((x-a[0])*ez - (z-a[2])*ex) / det
                v = (dx*(z-a[2]) - dz*(x-a[0])) / det
                if min(u, v, 1-u-v) >= -1e-8:
                    return a[1] + u*(b[1]-a[1]) + v*(c[1]-a[1])
        return triangle_height(self, self.values, x, z)

    def cell_pavement(self, piece, i, j):
        from pnw.seattle_places import split_pavement
        if (i, j) not in self.banks:
            return super().cell_pavement(piece, i, j)
        faces = []
        for tri in self.banks[i, j]:
            part = piece
            # The draw mesh winds clockwise in the x,z plane.
            for (x, _, z), (u, _, v) in zip(tri, tri[1:] + tri[:1]):
                nx, nz = v-z, x-u
                _, part = split_pavement(part, nx, nz, nx*x + nz*z)
                if len(part) < 3:
                    break
            else:
                faces.append(part)
        return faces

    def contains(self,x,z):
        return (self.origin.x<=x<=self.origin.x+(self.nx-1)*self.dx and
                self.origin.z<=z<=self.origin.z+(self.nz-1)*self.dz)

    def distance(self,x,z):
        return max(self.origin.x-x,x-self.origin.x-(self.nx-1)*self.dx,
                   self.origin.z-z,z-self.origin.z-(self.nz-1)*self.dz,0.)

    def terrain_vertices(self):
        from pnw.elevation import surface
        x,z=self.origin.x,self.origin.z
        width=(self.nx-1)*self.dx
        corners=[(x,z),(x,z+width),(x+width,z+width),(x+width,z)]
        mesh=array('f')
        # The bank triangles occupy a contiguous suffix so loading can index
        # just the corrected cells and leave all other height queries on the grid.
        def regular_cell(piece,i,j):
            if (i,j) in self.banks:
                return ()
            return self.cell_pavement(piece,i,j)

        for piece in self.pavement_faces(corners,regular_cell):
            points=[VERTEX.pack(u,surface(self,u,v),v,.28,.39,.24,.219) for u,v in piece]
            for i in range(1,len(points)-1):
                mesh.frombytes(points[0]+points[i]+points[i+1])
        for tris in self.banks.values():
            for tri in tris:
                for vertex in tri:mesh.frombytes(VERTEX.pack(*vertex,.28,.39,.24,.219))
        return mesh


def write(path,grid):
    samples=array('f',grid.values)
    mesh=grid.terrain_vertices()
    if len(mesh)//7>MAX_VERTICES:
        raise ValueError('Road mesh exceeds the renderer limit. Bake a smaller square.')
    if sys.byteorder!='little':
        samples.byteswap()
        mesh.byteswap()
    bank_count=3*sum(map(len,grid.banks.values()))
    header=HEADER.pack(b'RBS3',source_key(),grid.origin.x,grid.origin.z,grid.nx,int(grid.dx),len(mesh)//7)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        tmp=Path(out.name)
        try:
            out.write(header)
            out.write(bank_count.to_bytes(4,'little'))
            compressor=zlib.compressobj()
            out.write(compressor.compress(samples))
            out.write(compressor.compress(mesh))
            out.write(compressor.flush())
            out.close()
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)


def read(path):
    # A cache left over from another scenery database or an interrupted copy
    # must not prevent launching a normal outing.
    try:
        with path.open('rb') as stream:
            header=stream.read(HEADER.size)
            if len(header)!=HEADER.size:return None
            tag,key,x,z,n,step,count=HEADER.unpack(header)
            if tag not in (b'RBS2',b'RBS3') or not 2<=n<=513 or step!=2:return None
            bank_count=0
            if tag==b'RBS3':
                tail=stream.read(4)
                if len(tail)!=4:return None
                bank_count=int.from_bytes(tail,'little')
            if bank_count%3 or bank_count>count or count-bank_count>6*(n-1)**2:return None
            if count%3 or not 6<=count<=MAX_VERTICES or key!=source_key():return None
            size=n*n*4+count*VERTEX.size
            decoder=zlib.decompressobj()
            raw=decoder.decompress(stream.read(size+65536),size+1)
            if len(raw)!=size or not decoder.eof:return None
    except (OSError,zlib.error):
        return None
    samples=array('f')
    samples.frombytes(raw[:n*n*4])
    vertices=raw[n*n*4:]
    if sys.byteorder!='little':
        samples.byteswap()
        mesh=array('f')
        mesh.frombytes(vertices)
        mesh.byteswap()
        vertices=mesh.tobytes()
    banks=defaultdict(list)
    if bank_count:
        it=VERTEX.iter_unpack(memoryview(vertices)[-bank_count*VERTEX.size:])
        for a,b,c in zip(it,it,it):
            det=(b[0]-a[0])*(c[2]-a[2])-(b[2]-a[2])*(c[0]-a[0])
            if det==0:continue
            cell=(floor(((a[0]+b[0]+c[0])/3-x)/step),floor(((a[2]+b[2]+c[2])/3-z)/step))
            banks[cell].append((a[:3],b[:3],c[:3]) if det<0 else (a[:3],c[:3],b[:3]))
    return RoadSurface(n,n,Vec(x,0.,z),step,step,tuple(samples),'meters',
                       vertices=vertices,cache_key=hashlib.sha256(raw).digest(),banks=dict(banks))
