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
    used={way}
    for reverse in (False,True):
        if reverse:route.reverse()
        for _ in range(2):
            end=route[-1]
            options=[]
            for other,kind,line in tile(path,math.floor(end[0]/512),math.floor(end[1]/512)):
                if other in used or kind=='crossing':continue
                if line[-1]==end:line=line[::-1]
                if line[0]==end:options.append((other,line))
            if not options:break
            other,line=options[way%len(options)]
            route.extend(line[1:]);used.add(other)
    distances=[0.]
    for a,b in zip(route,route[1:]):distances.append(distances[-1]+math.dist(a,b))
    return route,distances


def actors(x,z,age,ground,path):
    from pnw.market_life import shopper
    cx,cz=math.floor(x/512),math.floor(z/512)
    candidates={}
    for i in range(cx-1,cx+2):
        for j in range(cz-1,cz+2):
            for way,kind,points in tile(path,i,j):
                if way%7 or kind=='crossing' or way in candidates:continue
                if min(math.hypot(u-x,v-z) for u,v in points)>210:continue
                candidates[way]=points
    walkers=[]
    for way,points in candidates.items():
        line,ends=journey(path,way,points)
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
        walkers.append((distance,(0,u,ground(u,v)+.14,v,math.degrees(math.atan2(direction*dx,direction*dz)),pose,shopper('footway',way))))
    return [actor for _,actor in sorted(walkers)[:28]]
