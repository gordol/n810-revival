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


def lane_split(tags,lanes):
    """Explicit two-way divider measured from the left in OSM way order.

    Zero keeps the conservative center reservation. Three spare bits in
    the road style hold the backward count for asymmetric through lanes.
    """
    if lanes<3 or tags.get('lanes:both_ways','0')!='0' or tags.get('turn:lanes:both_ways'):return 0
    try:
        backward=int(tags['lanes:backward']) if 'lanes:backward' in tags else lanes-int(tags['lanes:forward'])
        forward=int(tags.get('lanes:forward',lanes-backward))
    except (KeyError,ValueError,TypeError):return 0
    if backward+forward!=lanes or not (0<backward<=7 and forward>0):return 0
    return backward if forward!=backward else 0


@lru_cache(maxsize=16)
def center_dividers(lanes,split=0):
    """Unspecified odd two-way layouts reserve the middle lane for turns."""
    if split:return frozenset((split,))
    return frozenset((lanes//2,(lanes+1)//2)) if lanes>1 else frozenset()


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


@lru_cache(maxsize=48)
def motorway_edges(path,tx,tz):
    """Match ground pavement to the direction of its mapped one-way carriageway."""
    from pnw.traffic import traffic_tile
    lines={}
    for _,route in traffic_tile(path,tx,tz):
        if route.local:continue
        indices={k for i in (2*tx,2*tx+1) for j in (2*tz,2*tz+1) for k in route[2].get((i,j),())}
        for k in indices:
            x,z,dx,dz,start,lanes,deck=route[0][k]
            end=route[1][k]
            if deck!=-1 or lanes<1 or (not route.motorway and lanes<2):continue
            length=end-start
            ex,ez=x+dx*length,z+dz*length
            for i in range(math.floor((min(x,ex)-.2)/32),math.floor((max(x,ex)+.2)/32)+1):
                for j in range(math.floor((min(z,ez)-.2)/32),math.floor((max(z,ez)+.2)/32)+1):
                    lines.setdefault((i,j),[]).append((x,z,dx,dz,length,lanes,route.motorway))
    def has_opposing_lanes(x,z,sn,cs,lanes):
        # Older packs store trunk roads as ordinary one-way roads. Look to
        # the driver's left for a parallel, opposite carriageway at road level.
        for i in range(math.floor((x-26)/32),math.floor((x+26)/32)+1):
            for j in range(math.floor((z-26)/32),math.floor((z+26)/32)+1):
                for u,v,dx,dz,length,count,_ in lines.get((i,j),()):
                    if sn*dx+cs*dz>-.95:continue
                    along=(x-u)*dx+(z-v)*dz
                    gap=(x-u)*cs-(z-v)*sn
                    if 0<=along<=length and 2.<gap<min(26.,1.8*(lanes+count)+8.):return True
        return False

    directions={}
    for index,(x,z,dx,dz,l2,_) in enumerate(tile(path,tx,tz)):
        mx,mz=x+dx*.5,z+dz*.5
        for u,v,sn,cs,length,lanes,motorway in lines.get((math.floor(mx/32),math.floor(mz/32)),()):
            along=(mx-u)*sn+(mz-v)*cs
            dot=dx*sn+dz*cs
            if (0<=along<=length and abs((mx-u)*cs-(mz-v)*sn)<.2 and
                    abs(dot)>.99*math.sqrt(l2) and (motorway or has_opposing_lanes(mx,mz,sn,cs,lanes))):
                directions[index]=1 if dot>0 else -1
                break
    return directions


@lru_cache(maxsize=48)
def road_bounds(path,tx,tz):
    """Keep width-expanded bounds in source order for repeated proximity queries."""
    bounds=[]
    for segment in tile(path,tx,tz):
        x,z,dx,dz,_,width=segment
        bounds.append((min(x,x+dx)-width,max(x,x+dx)+width,
                       min(z,z+dz)-width,max(z,z+dz)+width,segment))
    return bounds


def nearby(x,z,radius,path=None):
    from pnw.regional_scenery import database_path
    if path is None:path=database_path().resolve()
    left,right,bottom,top=x-radius,x+radius,z-radius,z+radius
    for tx in range(math.floor((left-32)/512),math.floor((right+32)/512)+1):
        for tz in range(math.floor((bottom-32)/512),math.floor((top+32)/512)+1):
            for xmin,xmax,zmin,zmax,seg in road_bounds(path,tx,tz):
                if xmin<=right and xmax>=left and zmin<=top and zmax>=bottom:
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
