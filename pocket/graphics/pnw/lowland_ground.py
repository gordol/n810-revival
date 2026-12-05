"""Fixed, parent-aligned survey overview from Seattle to Tacoma."""
from array import array
from dataclasses import dataclass
from pathlib import Path
import sys
import zlib

from geometry import HeightField,Vec
from pnw.summit_detail import RegionalTerrain

# Half-open Sound cell range, including the Seattle waterfront and I-5 to Tacoma.
COVERED=(70,142,108,264)
DIVISIONS=2
ASSET=Path(__file__).resolve().parents[1]/'assets/seattle/lowland-overview.i16.zlib'


@dataclass(frozen=True)
class LowlandTerrain(RegionalTerrain):
    covered: tuple=COVERED
    road_surface: object=None

    def height(self,x,z):
        from pnw.elevation import surface
        return surface(self,x,z)


def adaptive_enabled():
    import os
    return os.environ.get('POCKET_ADAPTIVE_LOWLANDS','1')=='1'


def attach(field):
    if adaptive_enabled():
        from pnw.lowland_mesh import LowlandMesh
        from pnw.road_bake import installed_path,read
        return LowlandTerrain(field.nx,field.nz,field.origin,field.dx,field.dz,field.values,field.units,LowlandMesh(field),road_surface=read(installed_path()))
    from pnw.elevation import surface
    west,south,east,north=COVERED
    nx,nz=(east-west)*DIVISIONS+1,(north-south)*DIVISIONS+1
    samples=array('h')
    samples.frombytes(zlib.decompress(ASSET.read_bytes()))
    if sys.byteorder!='little':samples.byteswap()
    if len(samples)!=nx*nz:raise ValueError('Incomplete Seattle–Tacoma overview')
    dx,dz=field.dx/DIVISIONS,field.dz/DIVISIONS
    origin=Vec(field.origin.x+west*field.dx,0,field.origin.z+south*field.dz)
    heights=[max(0,h) for h in samples]
    for j in range(nz):
        for i in range(nx):
            edge=min(i,j,nx-1-i,nz-1-j)
            if edge<DIVISIONS:
                old=surface(field,origin.x+i*dx,origin.z+j*dz)
                k=j*nx+i
                heights[k]=old+(heights[k]-old)*edge/DIVISIONS
    child=HeightField(nx,nz,origin,dx,dz,tuple(heights),'meters')
    return LowlandTerrain(field.nx,field.nz,field.origin,field.dx,field.dz,field.values,field.units,child)
