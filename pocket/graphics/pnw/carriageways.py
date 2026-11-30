"""Ground-level road footprints shared by paving and vegetation placement."""
from collections import defaultdict
from functools import lru_cache
import math


def cells(points):
    xs,zs=zip(*points)
    for i in range(math.floor(min(xs)/32),math.floor(max(xs)/32)+1):
        for j in range(math.floor(min(zs)/32),math.floor(max(zs)/32)+1):
            yield i,j


def rectangle(x,z,dx,dz,width):
    scale=width/math.hypot(dx,dz)
    nx,nz=dz*scale,-dx*scale
    return ((x-nx,z-nz),(x+nx,z+nz),(x+dx+nx,z+dz+nz),(x+dx-nx,z+dz-nz))


@lru_cache(maxsize=1)
def streets():
    from pnw.seattle_places import road_lines,overpasses
    decks={frozenset((a,b)) for _,_,_,points,before,after in overpasses()
           for path in (tuple(reversed(before))+tuple(points)+tuple(after),)
           for a,b in zip(path,path[1:])}
    result=defaultdict(list)
    for _,_,points,width,_ in road_lines():
        for a,b in zip(points,points[1:]):
            if a==b or frozenset((a,b)) in decks:continue
            poly=rectangle(*a,b[0]-a[0],b[1]-a[1],width)
            for cell in cells(poly):result[cell].append(poly)
    return result


@lru_cache(maxsize=48)
def regional(path,tx,tz):
    from pnw.regional_roads import tile
    result=defaultdict(list)
    for x,z,dx,dz,_,w in tile(path,tx,tz):
        poly=rectangle(x,z,dx,dz,w)
        for cell in cells(poly):result[cell].append(poly)
    return result


def footprints(points,path):
    seen=set()
    for i,j in cells(points):
        seen.update(streets().get((i,j),()))
        # Packed segments are at most 48 m long and stored by midpoint.
        for tx in range((i-1)//16,(i+1)//16+1):
            for tz in range((j-1)//16,(j+1)//16+1):
                seen.update(regional(path,tx,tz).get((i,j),()))
    return sorted(seen)


def side(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def contains(x,z,path):
    p=(x,z)
    return any(all(side(a,b,p)>=0 for a,b in zip(poly,poly[1:]+poly[:1]))
               for poly in footprints([p],path))


def subtract(points,road):
    """Partition a convex face into the pieces outside a CCW carriageway."""
    remainder=points
    pieces=[]
    for a,b in zip(road,road[1:]+road[:1]):
        distances=[side(a,b,p) for p in remainder]
        if max(distances)<=1e-8:return [points]
        if min(distances)>=-1e-8:continue
        inner=[];outer=[]
        for i,p in enumerate(remainder):
            q=remainder[i-1]
            d,e=distances[i],distances[i-1]
            if d*e<0:
                t=e/(e-d)
                meet=(q[0]+t*(p[0]-q[0]),q[1]+t*(p[1]-q[1]))
                inner.append(meet);outer.append(meet)
            if d>=0:inner.append(p)
            if d<=0:outer.append(p)
        pieces.append(outer)
        remainder=inner
    return pieces


def sidewalk(points,path):
    pieces=[points]
    for road in footprints(points,path):
        pieces=[fragment for piece in pieces for fragment in subtract(piece,road)]
        if not pieces:break
    return pieces


def frontage_pavement(a,b,path):
    """Join a commercial building to a nearby parallel road at its curb."""
    from pnw.regional_roads import tile
    dx,dz=b[0]-a[0],b[1]-a[1]
    length=math.hypot(dx,dz)
    if length<2:return
    count=max(1,math.ceil(length/8))
    for i in range(count):
        middle=(i+.5)/count
        x,z=a[0]+dx*middle,a[1]+dz*middle
        chosen=None
        for rx,rz,ex,ez,l2,width in tile(path,math.floor(x/512),math.floor(z/512)):
            if l2<1 or abs(dx*ex+dz*ez)<.94*length*math.sqrt(l2):continue
            t=((x-rx)*ex+(z-rz)*ez)/l2
            if not 0<=t<=1:continue
            u,v=rx+t*ex-x,rz+t*ez-z
            distance=math.hypot(u,v)
            gap=distance-width
            if not .35<gap<7 or chosen and gap>=chosen[0]:continue
            chosen=gap,u/distance,v/distance
        if chosen:
            gap,u,v=chosen
            pts=[(a[0]+dx*k/count+u*w,a[1]+dz*k/count+v*w)
                 for k,w in ((i,0),(i+1,0),(i+1,gap),(i,gap))]
            yield from sidewalk(pts,path)
