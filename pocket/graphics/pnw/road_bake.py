"""Fixed surveyed roadbed, shared by terrain, pavement and vehicle support."""
from array import array
from dataclasses import dataclass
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


def installed_path():
    return Path(os.environ.get('POCKET_ROAD_SURFACE') or rainier_cache()/'sound-road-surface.rbs')


def source_key():
    from pnw.lowland_mesh import ASSET
    from pnw.regional_scenery import database_path
    stat=database_path().stat()
    digest=hashlib.sha256(ASSET.read_bytes())
    for name in ('freeway.json','eastside-highways.json','overpasses.json','seattle-tacoma.json',
                 'streets.json','street-lanes.json','tacoma-streets.json'):
        digest.update(ASSET.with_name(name).read_bytes())
    digest.update(f'{stat.st_size}/{stat.st_mtime_ns}'.encode())
    return digest.digest()


@dataclass(frozen=True)
class RoadSurface(SurveyWindow):
    vertices: bytes=b''
    cache_key: bytes=b''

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
        for piece in self.pavement_faces(corners):
            points=[VERTEX.pack(u,surface(self,u,v),v,.28,.39,.24,.219) for u,v in piece]
            for i in range(1,len(points)-1):
                mesh.frombytes(points[0]+points[i]+points[i+1])
        return mesh


def write(path,grid):
    samples=array('f',grid.values)
    mesh=grid.terrain_vertices()
    if sys.byteorder!='little':
        samples.byteswap()
        mesh.byteswap()
    header=HEADER.pack(b'RBS2',source_key(),grid.origin.x,grid.origin.z,grid.nx,int(grid.dx),len(mesh)//7)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
        tmp=Path(out.name)
        try:
            out.write(header)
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
            if tag!=b'RBS2' or not 2<=n<=513 or step!=2:return None
            if count%3 or not 6<=count<=6*(n-1)**2 or key!=source_key():return None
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
    return RoadSurface(n,n,Vec(x,0.,z),step,step,tuple(samples),'meters',
                       vertices=vertices,cache_key=hashlib.sha256(raw).digest())
