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


@lru_cache(maxsize=48)
def destination_paths(path,tx,tz):
    """Short public walking routes near mapped entrances, owned by one tile."""
    from collections import defaultdict
    from contextlib import closing
    sites=defaultdict(list)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        places=db.execute("SELECT data FROM features WHERE tx BETWEEN ? AND ? AND tz BETWEEN ? AND ? AND model='place'",
                          (tx-1,tx+1,tz-1,tz+1))
        for blob, in places:
            x,z,_,*tags=json.loads(zlib.decompress(blob))
            if not tags:continue
            category=tags[0]
            terminal=category in ('amenity=ferry_terminal','amenity=bus_station','public_transport=station')
            if not terminal and not (category.startswith('shop=') or category in (
                    'public_transport=platform','amenity=cafe','amenity=restaurant','amenity=marketplace',
                    'amenity=school','amenity=university','amenity=theatre','tourism=museum','leisure=stadium')):continue
            x,z=x/10,z/10
            radius=110 if terminal else 45
            for i in range(math.floor((x-radius)/96),math.floor((x+radius)/96)+1):
                for j in range(math.floor((z-radius)/96),math.floor((z+radius)/96)+1):
                    sites[i,j].append((x,z,radius,terminal))
    if not sites:return ()
    blocks={}
    for way,kind,line in tile(path,tx,tz):
        if kind not in ('sidewalk','footway','pedestrian','path','steps'):continue
        for k,(a,b) in enumerate(zip(line,line[1:])):
            length=math.dist(a,b)
            if length<15:continue
            x,z=(a[0]+b[0])/2,(a[1]+b[1])/2
            if (math.floor(x/512),math.floor(z/512))!=(tx,tz):continue
            close=[(terminal,math.dist((u,v),(x,z)),u,v) for u,v,r,terminal in
                   sites.get((math.floor(x/96),math.floor(z/96)),()) if math.dist((u,v),(x,z))<=r]
            if not close:continue
            terminal,distance,u,v=min(close,key=lambda item:(not item[0],item[1]))
            if math.dist(a,(u,v))>math.dist(b,(u,v)):a,b=b,a
            block=math.floor(x/64),math.floor(z/64)
            rank=(not terminal,-min(5,len(close)),distance,-length,way,k)
            if block not in blocks or rank<blocks[block][0]:
                blocks[block]=(rank,way,k,a,b,length,terminal,3 if terminal else min(3,len(close)))
    routes=[]
    for _,way,k,a,b,length,terminal,count in blocks.values():
        wave=()
        if terminal:
            from pnw.ferries import SERVICES
            services=tuple((key,end) for key,service in SERVICES.items() for end in (0,1)
                           if math.dist(a,service.landside(end)[:2])<190)
            wave=(services,)
        for i in range(count):
            # Pair the way and segment without colliding with ordinary positive way IDs.
            pair=way+k
            identity=-1-4*(pair*(pair+1)//2+k)-i
            routes.append((identity,(a,b),(0.,length),*wave))
    return tuple(routes)


# The high bit marks an outdoor walking trip independently of the weather.
# Keep the same identity for collision tracking when a shower starts or ends.
OUTDOOR_WALKER=1<<17
WALK_RANGE=135.

# Bits 18-19 are render-only. Leave the simulated contact identity intact.
UMBRELLA,RAINCOAT,PONCHO=1<<18,2<<18,3<<18


@lru_cache(maxsize=1)
def northwest_bounds():
    from pnw.terrain import location
    # Approximate the Pacific Northwest in the shared regional projection.
    return location('sound',42.,-128.),location('sound',51.,-116.)


def rainwear(identity,x,z,weather):
    """Choose gear from the walker seed, independent of camera and gait."""
    if weather not in (2,5) or not identity & OUTDOOR_WALKER:return identity
    (west,south),(east,north)=northwest_bounds()
    roll=(((identity & 32767)*40503+17311)&65535)/65536.
    heavy=weather==5
    if west<=x<=east and south<=z<=north:
        # Keep existing umbrellas open and keep coats on as rain intensifies.
        if roll<(.08 if heavy else .04):return identity|UMBRELLA
        if roll<.08:return identity
        if roll<.25:return identity|PONCHO
        if heavy or roll<.86:return identity|RAINCOAT
    elif roll<(.75 if heavy else .50):return identity|UMBRELLA
    return identity


class WalkingRoutes(tuple):
    """Build on the scenery worker. A frame only visits routes near its cell."""
    CELL=192

    def __new__(cls,routes):
        result=super().__new__(cls,routes)
        cells={}
        long_routes=[]
        for route in result:
            line=route[1]
            # Include the lateral walking offset. Bound entire polylines,
            # including long segments with both ends outside the view.
            xs,zs=zip(*line)
            margin=WALK_RANGE+1
            left,right=math.floor((min(xs)-margin)/cls.CELL),math.floor((max(xs)+margin)/cls.CELL)
            near,far=math.floor((min(zs)-margin)/cls.CELL),math.floor((max(zs)+margin)/cls.CELL)
            if (right-left+1)*(far-near+1)>64:
                long_routes.append(route)
                continue
            for i in range(left,right+1):
                for j in range(near,far+1):cells.setdefault((i,j),[]).append(route)
        result.cells={key:tuple(rows) for key,rows in cells.items()}
        result.long_routes=tuple(long_routes)
        return result

    def nearby(self,x,z):
        cell=math.floor(x/self.CELL),math.floor(z/self.CELL)
        return self.cells.get(cell,())+self.long_routes


@lru_cache(maxsize=12)
def neighborhood_routes(path,cx,cz):
    candidates={}
    for i in range(cx-1,cx+2):
        for j in range(cz-1,cz+2):
            for way,kind,points in tile(path,i,j):
                if way%7 or kind in ('crossing','rail','cycleway') or way in candidates:continue
                candidates[way]=points
    trips=tuple((way,*journey(path,way,points)) for way,points in candidates.items())
    return WalkingRoutes(trips+tuple(route for i in range(cx-1,cx+2) for j in range(cz-1,cz+2)
                      for route in destination_paths(path,i,j)))


def actors(x,z,age,ground,path=None,routes=None,sailing=None):
    from pnw.market_life import shopper
    if routes is None:routes=neighborhood_routes(path,math.floor(x/512),math.floor(z/512))
    if isinstance(routes,WalkingRoutes):routes=routes.nearby(x,z)
    walkers=[]
    for way,line,ends,*wave in routes:
        if way<0 and (max(line[0][0],line[-1][0])<x-136 or min(line[0][0],line[-1][0])>x+136
                      or max(line[0][1],line[-1][1])<z-136 or min(line[0][1],line[-1][1])>z+136):continue
        length=ends[-1]
        if length<14:continue
        speed=1.15+(way%19)*.025
        walking=length/speed
        dwell=6+way%13
        half=walking+dwell
        clock=(age+(way*2654435761)%65521)%(2*half)
        if wave:
            # Travellers wait at the terminal end, then walk out in small groups.
            # An active sailing uses its arrival clock at the matching port.
            member=(-1-way)%4
            group=(-1-way)//4
            clock=(age+group%31-member*1.5)%(2*half)
            if sailing:
                from pnw.ferries import SERVICES,DOCK_TIME
                for key,end in wave[0]:
                    if key==sailing[0]:
                        leg=SERVICES[key].crossing+DOCK_TIME
                        elapsed=(sailing[1]-end*leg)%(2*leg)
                        clock=min(2*half-1e-6,max(0.,elapsed-member*1.5))
                        break
        direction=1 if clock<half else -1
        progress=min(length,(clock%half)*speed)
        at=progress if direction==1 else length-progress
        if wave:
            # Keep waiting passengers apart on a narrow approach at both ends.
            at=max(member*1.35,min(length-member*1.35,at))
        k=min(len(line)-2,bisect_right(ends,at)-1)
        u,v=line[k];dx,dz=line[k+1][0]-u,line[k+1][1]-v
        span=math.hypot(dx,dz)
        if span<.01:continue
        dx/=span;dz/=span
        # Turn on the spot before setting out in the opposite direction.
        # Ease across the path during the turn instead of jumping 64 cm.
        turn=max(0.,min(1.,(clock%half-half+1.2)/1.2))
        turn=turn*turn*(3.-2.*turn)
        offset=direction*(1.-2.*turn)*.32
        u+=dx*(at-ends[k])+offset*dz
        v+=dz*(at-ends[k])-offset*dx
        distance=math.hypot(u-x,v-z)
        if distance>WALK_RANGE:continue
        pose=12.5 if progress>=length else progress*12/1.35%12
        heading=math.degrees(math.atan2(direction*dx,direction*dz))+180*turn
        walkers.append((distance,way,u,v,heading,pose))
    return [(0,u,ground(u,v),v,heading,pose,OUTDOOR_WALKER|shopper('footway',way))
            for _,way,u,v,heading,pose in sorted(walkers)[:28]]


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
