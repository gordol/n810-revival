"""Use the same georeferenced 8 m shoreline contours as the regional renderer."""
from functools import lru_cache
import math
from pathlib import Path
import zlib


@lru_cache(maxsize=1)
def contours():
    path=Path(__file__).resolve().parents[1]/'assets/seattle/water-contours.zlib'
    return zlib.decompress(path.read_bytes())


def tile_id(atlas,col,row):
    offset=2*(row*1024+col)
    return atlas[offset] | atlas[offset+1]<<8


def inside(code,u,v):
    corner=1 << (int(u>=.5)+2*int(v>=.5))
    if code in (0,15,3,12,5,10) or abs(u-.5)+abs(v-.5)>=.5:
        return bool(code & corner)
    return code in (7,11,13,14)


def water_class(x,z):
    u,v=(x+65536)/8,(z+49152)/8
    if not (0<=u<16384 and 0<=v<16384):return 0
    u,v=max(0.,u-.5),max(0.,v-.5)
    i,j=int(u),int(v)
    atlas=contours()
    tile=tile_id(atlas,i//16,j//16)
    if tile<3:return (0,160,255)[tile]
    code=atlas[2**21+tile*256+(j%16)*16+i%16]
    if inside(code>>4,u-i,v-j):return 255
    return 160 if inside(code&15,u-i,v-j) else 0


def wet(x,z):
    return bool(water_class(x,z))


def shore_stop(start,end,has_support):
    """Return the last land position on a movement across unsupported water."""
    if start==end or wet(*start) and not has_support(*start):return None
    steps=max(1,math.ceil(math.dist(start,end)/5))
    previous=start
    for i in range(1,steps+1):
        t=i/steps
        point=tuple(a+(b-a)*t for a,b in zip(start,end))
        if wet(*point) and not has_support(*point):return previous
        previous=point
    return None


def shore_banks(height,quad):
    """Slope the bank out to a shared submerged toe along each tidal contour."""
    import re
    from struct import iter_unpack
    # Each tidal edge lies between two 8 m samples. Join straight runs within
    # a tile so long wharves and straight banks only need one quad per run.
    sides=((1,2,(4,0)),(2,8,(8,4)),(8,4,(4,8)),(4,1,(0,4)))
    segments={}
    for code in range(1,15):
        points=[p for a,b,p in sides if bool(code&a)!=bool(code&b)]
        if code==9:points=points[1:]+points[:1]
        segments[code]=list(zip(points[::2],points[1::2]))
    crossings=re.compile(b'[\x10-\xef]')
    atlas=contours()
    @lru_cache(maxsize=4096)
    def bank_lines(tile):
        start=2**21+tile*256
        edges={}
        toes={}
        for match in crossings.finditer(atlas,start,start+256):
            j,i=divmod(match.start()-start,16)
            code=match[0][0]>>4
            # The two cells sharing a crossing agree on which sample is
            # seaward. Keep the toe inside that half cell, even at inlets.
            for a,b,(dx,dz) in sides:
                if bool(code&a)==bool(code&b):continue
                bit=a if code&a else b
                toes[8*i+dx,8*j+dz]=(8*int(bit in (2,8))-dx,8*int(bit in (4,8))-dz)
            for p,q in segments[code]:
                (x,z),(u,v)=sorted((p,q))
                direction=(u-x,v-z)
                edges.setdefault(direction,{})[(8*i+x,8*j+z)]=(8*i+u,8*j+v)
        lines=[]
        for runs in edges.values():
            for first in runs.keys()-set(runs.values()):
                end=runs[first]
                while end in runs:end=runs[end]
                lines.append((first,end,toes[first],toes[end]))
        return lines
    for n,(tile,) in enumerate(iter_unpack('<H',memoryview(atlas)[:2**21])):
        if tile<3:continue
        row,col=divmod(n,1024)
        x,z=col*128-65536+4,row*128-49152+4
        for (dx,dz),(du,dv),n,m in bank_lines(tile):
            # Long merged edges must still follow relief and survey changes.
            steps=math.ceil(math.hypot(du-dx,dv-dz)/20.)
            for i in range(steps+1):
                t=i/steps
                a,b=x+dx+t*(du-dx),z+dz+t*(dv-dz)
                top=(a,height(a,b),b)
                toe=(a+.8*(n[0]+t*(m[0]-n[0])),-.3,b+.8*(n[1]+t*(m[1]-n[1])))
                if i:
                    quad((last_toe,toe,top,last_top),(.38,.34,.27),(.193,.193,.194,.194))
                last_toe,last_top=toe,top
