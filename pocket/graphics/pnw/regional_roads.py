"""Tile-local access to the optional region's drivable OSM network."""
from functools import lru_cache
import math
import sqlite3
import struct
import zlib

SEGMENT=struct.Struct('<iiiiB')
WIDTHS={'motorway':8.,'trunk':6.,'primary':6.,'secondary':5.,'tertiary':4.5,
        'residential':3.5,'unclassified':3.5,'service':2.4,'living_street':2.8,
        'track':2.,'road':3.}


@lru_cache(maxsize=1)
def available(path):
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='road_tiles'").fetchone())


@lru_cache(maxsize=48)
def tile(path,tx,tz):
    if not available(path):return ()
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        row=db.execute('SELECT data FROM road_tiles WHERE tx=? AND tz=?',(tx,tz)).fetchone()
    if not row:return ()
    result=[]
    for ax,az,bx,bz,width in SEGMENT.iter_unpack(zlib.decompress(row[0])):
        dx,dz=(bx-ax)/10.,(bz-az)/10.
        result.append((ax/10.,az/10.,dx,dz,dx*dx+dz*dz,width/10.))
    return tuple(result)


def nearby(x,z,radius):
    from pnw.regional_scenery import database_path
    path=database_path().resolve()
    for tx in range(math.floor((x-radius-32)/512),math.floor((x+radius+32)/512)+1):
        for tz in range(math.floor((z-radius-32)/512),math.floor((z+radius+32)/512)+1):
            for seg in tile(path,tx,tz):
                ax,az,dx,dz,_,w=seg
                if (min(ax,ax+dx)-w<=x+radius and max(ax,ax+dx)+w>=x-radius
                        and min(az,az+dz)-w<=z+radius and max(az,az+dz)+w>=z-radius):
                    yield seg


@lru_cache(maxsize=32)
def road_joints(path,tx,tz):
    """Shared road edges and junction mouths, including the adjacent tiles."""
    arms={}
    west,east=tx*512-80,(tx+1)*512+80
    south,north=tz*512-80,(tz+1)*512+80
    for i in range(tx-1,tx+2):
        for j in range(tz-1,tz+2):
            for x,z,dx,dz,l2,width in tile(path,i,j):
                # Source endpoints are integer decimetres. Leave room for
                # float rounding at the inclusive boundary before the exact test.
                ex,ez=x+dx,z+dz
                if ((x<west-.1 and ex<west-.1) or (x>east+.1 and ex>east+.1) or
                    (z<south-.1 and ez<south-.1) or (z>north+.1 and ez>north+.1)):continue
                length=math.sqrt(l2)
                a=(round(x,1),round(z,1))
                b=(round(x+dx,1),round(z+dz,1))
                for p,q,sign in ((a,b,1),(b,a,-1)):
                    if west<=p[0]<=east and south<=p[1]<=north:
                        arms.setdefault(p,{})[q]=(sign*dx/length,sign*dz/length,width,length)
    edges={}
    mouths={}
    for p,neighbors in arms.items():
        for q,(dx,dz,w,length) in neighbors.items():
            nx,nz=w*dz,-w*dx
            inset=0.
            if len(neighbors)==2:
                ex,ez,ew,_=next(v for k,v in neighbors.items() if k!=q)
                divisor=1-dx*ex-dz*ez
                if divisor>.4:
                    scale=(w+ew)*.5/divisor
                    nx,nz=(dz-ez)*scale,(ex-dx)*scale
            elif len(neighbors)>2:
                inset=min(max(v[2] for v in neighbors.values()),length*.35)
            edges[p,q]=(p[0]+inset*dx,p[1]+inset*dz,nx,nz,inset)
            if inset:mouths.setdefault(p,[]).append(edges[p,q])
    return edges,mouths
