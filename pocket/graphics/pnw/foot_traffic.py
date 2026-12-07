"""Local foot trips along mapped paths, including stops at either end."""
from bisect import bisect_right
from functools import lru_cache
import json
import math
import sqlite3
import zlib


@lru_cache(maxsize=48)
def tile(path,tx,tz):
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='foot_cells'").fetchone():return ()
        rows=db.execute('SELECT way,kind,points FROM foot_cells JOIN footways USING(way) WHERE tx=? AND tz=? ORDER BY way',(tx,tz))
        return tuple((way,kind,tuple(map(tuple,json.loads(zlib.decompress(blob))))) for way,kind,blob in rows)


@lru_cache(maxsize=256)
def journey(path,way,points):
    route=list(points)
    if len(route)>2 and route[0]==route[-1]:
        # Treat a closed plaza perimeter as a trip to its far side.
        far=max(range(len(route)),key=lambda i:math.dist(route[0],route[i]))
        route=route[:far+1]
    visited=set(route)
    used={way}
    for reverse in (False,True):
        if reverse:route.reverse()
        for _ in range(6):
            end=route[-1]
            options=[]
            for other,kind,line in tile(path,math.floor(end[0]/512),math.floor(end[1]/512)):
                if other in used or kind in ('crossing','rail','cycleway'):continue
                if line[-1]==end:line=line[::-1]
                if line[0]==end and not any(p in visited for p in line[1:]):options.append((other,line))
            if not options:break
            other,line=options[way%len(options)]
            route.extend(line[1:]);used.add(other);visited.update(line)
    route.reverse()
    distances=[0.]
    for a,b in zip(route,route[1:]):distances.append(distances[-1]+math.dist(a,b))
    return route,distances


@lru_cache(maxsize=12)
def neighborhood_routes(path,cx,cz):
    candidates={}
    for i in range(cx-1,cx+2):
        for j in range(cz-1,cz+2):
            for way,kind,points in tile(path,i,j):
                if way%7 or kind in ('crossing','rail','cycleway') or way in candidates:continue
                candidates[way]=points
    return tuple((way,*journey(path,way,points)) for way,points in candidates.items())


def actors(x,z,age,ground,path=None,routes=None):
    from pnw.market_life import shopper
    if routes is None:routes=neighborhood_routes(path,math.floor(x/512),math.floor(z/512))
    walkers=[]
    for way,line,ends in routes:
        length=ends[-1]
        if length<14:continue
        speed=1.15+(way%19)*.025
        walking=length/speed
        dwell=6+way%13
        half=walking+dwell
        clock=(age+(way*2654435761)%65521)%(2*half)
        direction=1 if clock<half else -1
        progress=min(length,(clock%half)*speed)
        at=progress if direction==1 else length-progress
        k=min(len(line)-2,bisect_right(ends,at)-1)
        u,v=line[k];dx,dz=line[k+1][0]-u,line[k+1][1]-v
        span=math.hypot(dx,dz)
        if span<.01:continue
        dx/=span;dz/=span
        u+=dx*(at-ends[k])+direction*dz*.32
        v+=dz*(at-ends[k])-direction*dx*.32
        distance=math.hypot(u-x,v-z)
        if distance>135:continue
        pose=12.5 if progress>=length else progress*12/1.35%12
        walkers.append((distance,(0,u,ground(u,v),v,math.degrees(math.atan2(direction*dx,direction*dz)),pose,shopper('footway',way))))
    return [actor for _,actor in sorted(walkers)[:28]]


def draw_paths(path,cells,x,z,ground,face,limit):
    """Draw local mapped paths and ground-level tracks within the tile budget."""
    from pnw.carriageways import sidewalk
    used=set()
    for tx,tz in cells:
        for way,kind,line in tile(path,tx,tz):
            if way in used or kind=='crossing':continue
            used.add(way)
            for (ax,az),(bx,bz) in zip(line,line[1:]):
                if x<min(ax,bx)-460 or x>max(ax,bx)+460 or z<min(az,bz)-460 or z>max(az,bz)+460:continue
                dx,dz=bx-ax,bz-az
                length=math.hypot(dx,dz)
                if length<.1:continue
                nx,nz=dz/length,-dx/length
                steps=max(1,math.ceil(length/12))
                strips=((-1.45,1.45,.045,(.35,.32,.29)),(-.76,-.67,.13,(.52,.50,.46)),
                        (.67,.76,.13,(.52,.50,.46))) if kind=='rail' else ((-.85,.85,.085,(.63,.60,.55)),)
                if kind=='sidewalk':strips=((-1.0,1.0,.14,(.68,.66,.61)),)
                if kind=='cycleway':strips=((-1.65,1.65,.088,(.29,.32,.31)),)
                for step in range(steps):
                    for l,r,h,color in strips:
                        quad=[(ax+dx*t/steps+nx*w,az+dz*t/steps+nz*w)
                              for t,w in ((step,l),(step+1,l),(step+1,r),(step,r))]
                        for poly in ([quad] if kind=='rail' else sidewalk(quad,path)):
                            vs=[(u,ground(u,v)+h,v) for u,v in poly]
                            for i in range(1,len(vs)-1):
                                if limit<3:return
                                face((vs[0],vs[i],vs[i+1]),color,.249 if kind=='rail' else .260)
                                limit-=3
