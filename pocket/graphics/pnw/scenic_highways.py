"""Offline Olympic Peninsula and Cascades extension in Sound world coordinates."""
from array import array
from functools import lru_cache
import math
import os
from pathlib import Path
import sqlite3
import sys
from threading import Lock
import zlib

_read_lock=Lock()

LIMITS=(-202000,76000,-60000,116000)
STEP=256
TILE=4096
STARTS={'olympic-drive':('US 101 · Hood Canal',47.54262,-123.04227),
        'mountain-drive':('SR 410 · Greenwater',47.1532,-121.6512)}

def path():
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'pocket/rainier-walk/scenic-highways.sqlite'

@lru_cache(maxsize=1)
def connection():
    target=path()
    return sqlite3.connect(target.resolve().as_uri()+'?mode=ro',uri=True,check_same_thread=False) if target.is_file() else None

@lru_cache(maxsize=64)
def heights(i,j):
    db=connection()
    with _read_lock:
        row=db.execute('SELECT samples FROM elevations WHERE i=? AND j=?',(i,j)).fetchone() if db else None
    if row:
        grid=array('h')
        grid.frombytes(zlib.decompress(row[0]))
        if sys.byteorder!='little':grid.byteswap()
        return grid

def height(x,z):
    i,j=math.floor(x/TILE),math.floor(z/TILE)
    grid=heights(i,j)
    if grid is None:return 0.
    fx,fz=(x-i*TILE)/STEP,(z-j*TILE)/STEP
    a,b=int(fx),int(fz)
    u,v=fx-a,fz-b
    k=b*17+a
    l,r,t,s=(max(0,grid[k+n]) for n in (0,1,17,18))
    return l+(r-l)*u+(t-l)*v if u+v<=1 else s+(t-s)*(1-u)+(r-s)*(1-v)

@lru_cache(maxsize=128)
def segments(i,j):
    db=connection()
    with _read_lock:
        return tuple(db.execute('SELECT x,z,u,v,ref FROM roads WHERE i=? AND j=?',(i,j))) if db else ()

def nearby(x,z):
    i,j=math.floor(x/512),math.floor(z/512)
    return (row for a in range(i-1,i+2) for b in range(j-1,j+2) for row in segments(a,b))

def start(key):
    from pnw.terrain import location
    _,lat,lon=STARTS[key]
    x,z=location('sound',lat,lon)
    rows=list(nearby(x,z))
    if not rows:raise ValueError('Prepare scenic highways with make scenic-highways')
    a,b,u,v,_=min(rows,key=lambda r:math.hypot(x-(r[0]+r[2])/2,z-(r[1]+r[3])/2))
    return (a,b),(u,v)

def mesh(x,z,field,ground,face,bridges=None):
    west,south=field.origin.x,field.origin.z
    east,north=west+(field.nx-1)*field.dx,south+(field.nz-1)*field.dz
    def outside(u,v):return u<west or u>east or v<south or v>north
    if not outside(x-2300,z-2300) and not outside(x+2300,z+2300):return
    cx,cz=math.floor(x/STEP),math.floor(z/STEP)
    for i in range(cx-9,cx+10):
        for j in range(cz-9,cz+10):
            a,b=i*STEP,j*STEP
            corners=((a,b),(a+STEP,b),(a,b+STEP),(a+STEP,b+STEP))
            if not any(outside(*p) for p in corners):continue
            pts=[(u,ground(u,v)-.04,v) for u,v in corners]
            shade=min(.12,abs(pts[0][1]-pts[2][1])/900)
            color=(.17,.30+shade,.19) if max(p[1] for p in pts)>1 else (.13,.29,.32)
            face(tuple(pts[n] for n in (0,1,2,2,1,3)),color,.197)
    if not connection():return
    road_segments=list(nearby(x,z))
    for a,b,u,v,ref in road_segments:
        if not outside((a+u)/2,(b+v)/2):continue
        length=math.hypot(u-a,v-b)
        dx,dz=(v-b)/length,(a-u)/length
        for l,r,lift,color in ((-4.6,4.6,.17,(.27,.28,.28)),(-.08,.08,.21,(.86,.66,.22)),(-4.25,-4.14,.21,(.85,.83,.74)),(4.14,4.25,.21,(.85,.83,.74))):
            points=[(m+dx*w,ground(m+dx*w,n+dz*w)+lift,n+dz*w) for m,n,w in ((a,b,l),(u,v,l),(u,v,r),(a,b,r))]
            face(tuple(points[n] for n in (0,1,2,0,2,3)),color,.249)
    # Low roadside vegetation outside the detailed county inventory. Keep
    # sight lines and pavement clear, and avoid placing conifers on water.
    import random
    from pnw.carriageways import canopy_over_road
    from pnw.regional_scenery import database_path
    road_pack=database_path().resolve()
    for i in range(math.floor(x/96)-5,math.floor(x/96)+6):
        for j in range(math.floor(z/96)-5,math.floor(z/96)+6):
            rng=random.Random(i*73856093 ^ j*19349663)
            cx,cz=(i+rng.random())*96,(j+rng.random())*96
            for _ in range(rng.randrange(2,17)):
                px,pz=cx+rng.gauss(0.,23.),cz+rng.gauss(0.,23.)
                if not outside(px,pz):continue
                y=ground(px,pz)
                if not 8.<y<1900.+90.*math.sin(px*.001+pz*.0007):continue
                if any(min(a,u)-10<=px<=max(a,u)+10 and min(b,v)-10<=pz<=max(b,v)+10
                       for a,b,u,v,_ in road_segments):continue
                h=rng.uniform(9.,31.)
                if canopy_over_road(px,pz,h*.21,h,road_pack,ground,bridges):continue
                for layer in range(2):
                    radius=h*(.21-.06*layer)
                    base=y+1+layer*h*.34
                    ring=[(px+dx*radius,base,pz+dz*radius) for dx,dz in ((-1,0),(0,1),(1,0),(0,-1))]
                    tip=(px,y+h*(.74+layer*.26),pz)
                    for n in range(4):face((ring[n],ring[(n+1)%4],tip),(.10,.19+.016*n,.13),.512)
