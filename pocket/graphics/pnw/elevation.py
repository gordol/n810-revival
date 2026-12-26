"""Ground elevations for a loaded world, in world-space metres."""
from dataclasses import dataclass
from functools import lru_cache
from math import floor
from types import MappingProxyType
from geometry import HeightField


class BaseCrop(HeightField):
    """Imagery mesh with vertices copied from the base DEM on its original grid."""


@dataclass(frozen=True)
class AlignedRelief(HeightField):
    """Only cells touching a modified vertex differ from the regional DEM."""
    changed_bounds: tuple=()


def surface(field,x,z):
    """Height on the two actual rendered triangles in this DEM cell."""
    road=getattr(field,'road_surface',None)
    if road is not None and road.contains(x,z):return road.sample(x,z)
    if field.nx==241 and field.nz==289 and (abs(x)>120*field.dx or abs(z)>144*field.dz):
        relief=getattr(field,'route_relief',None)
        if relief:
            level=relief(x,z)
            if level is not None:return level
        from pnw.scenic_highways import height
        return height(x,z)
    inset=getattr(field,'survey',None) or getattr(field,'inset',None)
    if inset and (inset.origin.x<=x<=inset.origin.x+(inset.nx-1)*inset.dx and
                  inset.origin.z<=z<=inset.origin.z+(inset.nz-1)*inset.dz):
        return surface(inset,x,z)
    if hasattr(field,'sample'):return field.sample(x,z)
    return triangle_height(field,field.values,x,z)


def triangle_height(field,values,x,z):
    fx=max(0.,min(field.nx-1.,(x-field.origin.x)/field.dx))
    fz=max(0.,min(field.nz-1.,(z-field.origin.z)/field.dz))
    i,j=min(int(fx),field.nx-2),min(int(fz),field.nz-2)
    u,v=fx-i,fz-j
    k=j*field.nx+i
    b,c=values[k+1],values[k+field.nx]
    if u+v<=1:
        a=values[k]
        return a+(b-a)*u+(c-a)*v
    d=values[k+field.nx+1]
    return d+(c-d)*(1-u)+(b-d)*(1-v)


class Elevation:
    """An immutable view of the base DEM and the relief tiles accepted by the renderer.

    Workers keep this snapshot while preparing geometry. Publishing a new tile
    changes the live snapshot without changing any in-progress height queries.
    """
    def __init__(self,base,tiles=None,versions=None):
        self.base=base
        self.tiles=MappingProxyType(dict(tiles or {}))
        self._versions={} if versions is None else versions
        detail=[]
        cells={}
        # Highest priority first, matching the native terrain draw order.
        ordered=sorted(self.tiles.items(),key=lambda item:-item[0] if item[0]>=109 else item[0])
        for index,(slot,patch) in enumerate(ordered):
            cx,cz,half,grid=patch
            # Imagery cut from the base introduces no new terrain triangles.
            # Its footprint still matters if it masks a lower-priority relief mesh.
            if grid is base and not any(other is not base and abs(cx-u)<=half+r and abs(cz-v)<=half+r
                                        for _,(u,v,r,other) in ordered[index+1:]):continue
            detail.append((-slot if slot>=109 else slot,*patch))
            for i in range(floor((cx-half)/8192),floor((cx+half)/8192)+1):
                for j in range(floor((cz-half)/8192),floor((cz+half)/8192)+1):
                    cells.setdefault((i,j),[]).append(patch)

        self.regions=tuple(detail)
        road=getattr(base,'road_surface',None)
        def grid_at(x,z):
            if road is not None and road.contains(x,z):return road
            for cx,cz,half,grid in cells.get((floor(x/8192),floor(z/8192)),()):
                if abs(x-cx)<=half and abs(z-cz)<=half:return grid
            return base
        self.grid_at=grid_at
        self.height=lru_cache(maxsize=2048)(lambda x,z:surface(grid_at(x,z),x,z))

        versions_by_rank={}
        for rank,cx,cz,half,grid in detail:
            slot=abs(rank)
            if slot not in self._versions:
                self._versions[slot]=getattr(grid,'offsets',None) or (None if grid is base else object())
            versions_by_rank[rank]=self._versions[slot]

        @lru_cache(maxsize=192)
        def cell_detail(i,j,radius=2600):
            # Covers the seven-cell scenery mesh and its approach geometry.
            x,z=(i+.5)*512,(j+.5)*512
            local=[]
            for rank,u,v,half,grid in reversed(detail):
                if abs(u-x)>half+radius or abs(v-z)>half+radius:continue
                if isinstance(grid,AlignedRelief):
                    limits=grid.changed_bounds
                    if not limits or (limits[0]>x+radius or limits[1]<x-radius or
                                      limits[2]>z+radius or limits[3]<z-radius):grid=base
                if grid is base and not any(other is not base and
                        abs(u-a)<=half+r and abs(v-b)<=half+r for _,a,b,r,other in local):continue
                local.append((rank,u,v,half,grid))
            patches=tuple(reversed(local))
            signature=tuple((rank,u,v,half,None if grid is base else versions_by_rank[rank])
                            for rank,u,v,half,grid in patches)
            return patches,signature
        self.cell_detail=cell_detail

    def with_tile(self,slot,patch):
        return self.with_tiles(((slot,patch),))

    def with_tiles(self,changes):
        tiles=versions=None
        for slot,patch in changes:
            if patch is not None and isinstance(patch[3],BaseCrop):
                patch=(*patch[:3],self.base)
            current=self.tiles if tiles is None else tiles
            if current.get(slot)==patch:continue
            if tiles is None:
                tiles=dict(self.tiles)
                versions=dict(self._versions)
            if patch is None:tiles.pop(slot)
            else:tiles[slot]=patch
            versions.pop(slot,None)
        if tiles is None:return self
        updated=Elevation(self.base,tiles,versions)
        # A new texture may cover exactly the same terrain triangles. Keep
        # sampled heights and their identity until a grid or mask changes.
        if len(updated.regions)==len(self.regions) and all(
                a[:4]==b[:4] and a[4] is b[4] for a,b in zip(self.regions,updated.regions)):
            updated.height=self.height
        return updated

    def __call__(self,x,z):
        return self.height(x,z)

    def baked_offset(self,x,z):
        grid=self.grid_at(x,z)
        if getattr(grid,'offsets',None):return triangle_height(grid,memoryview(grid.offsets).cast('f'),x,z)
        return 0.
