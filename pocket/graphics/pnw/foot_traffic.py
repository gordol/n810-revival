"""Local foot trips along mapped paths, including stops at either end."""
from bisect import bisect_right
from functools import lru_cache
import json
import math
import sqlite3
import zlib
from typing import NamedTuple


@lru_cache(maxsize=48)
def tile(path,tx,tz):
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='foot_cells'").fetchone():return ()
        rows=db.execute('SELECT way,kind,points FROM foot_cells JOIN footways USING(way) WHERE tx=? AND tz=? ORDER BY way',(tx,tz))
        return tuple((way,kind,tuple(map(tuple,json.loads(zlib.decompress(blob))))) for way,kind,blob in rows)


@lru_cache(maxsize=48)
def path_ends(path,tx,tz):
    """Keep tile order so branching walks still follow the same seed."""
    links={}
    for way,kind,line in tile(path,tx,tz):
        if kind in ('crossing','rail','rail_bridge','cycleway'):continue
        links.setdefault(line[-1],[]).append((way,line))
        if line[0]!=line[-1]:links.setdefault(line[0],[]).append((way,line))
    return links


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
            links=path_ends(path,math.floor(end[0]/512),math.floor(end[1]/512))
            for other,line in links.get(end,()):
                if other in used:continue
                if line[-1]==end:line=line[::-1]
                if not any(p in visited for p in line[1:]):options.append((other,line))
            if not options:break
            other,line=options[way%len(options)]
            route.extend(line[1:]);used.add(other);visited.update(line)
    route.reverse()
    distances=[0.]
    for a,b in zip(route,route[1:]):distances.append(distances[-1]+math.dist(a,b))
    return route,distances


class Visit(NamedTuple):
    x: float
    z: float
    wait: float
    purpose: str = 'shop'
    partner: int = 0


def commute(line,k,close):
    """Link a transit stop to a workplace along the same mapped sidewalk."""
    stops=[row for row in close if row[0] or row[4]=='public_transport=platform']
    if not stops:return
    a,b=line[k:k+2]
    length=math.dist(a,b)
    def project(place):
        t=sum((u-v)*(w-v) for u,v,w in zip(place,a,b))/length**2
        return tuple(v+max(0.,min(1.,t))*(w-v) for v,w in zip(a,b))
    origin=project(stops[0][2:4])
    if math.dist(origin,stops[0][2:4])>20:return
    for terminal,_,x,z,kind in close:
        if terminal or kind=='public_transport=platform':continue
        end=project((x,z))
        distance=math.dist(origin,end)
        if 20<=distance<=120 and math.dist(end,(x,z))<20:
            return (end,origin),(0.,distance),Visit(x,z,65,'work')


def approach(line,k,place):
    """Follow the mapped path away from the entrance, including its bends."""
    a,b=line[k:k+2]
    if math.dist(a,place)>math.dist(b,place):
        points=range(k+1,-1,-1)
    else:
        points=range(k,len(line))
    # Start opposite the destination, even on a long straight segment.
    # Keep enough of the approach for a short walk and the return turn.
    a,b=line[points[0]],line[points[1]]
    dx,dz=b[0]-a[0],b[1]-a[1]
    length=math.hypot(dx,dz)
    along=((place[0]-a[0])*dx+(place[1]-a[1])*dz)/length
    t=max(0.,min(length-15.,along))/length
    route=[(a[0]+dx*t,a[1]+dz*t)]
    ends=[0.]
    for i in points[1:]:
        step=math.dist(route[-1],line[i])
        if step<.01:continue
        if len(route)>1 and math.dist(line[i],place)<math.dist(route[0],place):break
        if ends[-1]+step>=120:
            t=(120-ends[-1])/step
            route.append(tuple(a+t*(b-a) for a,b in zip(route[-1],line[i])))
            ends.append(120.)
            break
        route.append(line[i])
        ends.append(ends[-1]+step)
    return tuple(route),tuple(ends)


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
                    sites[i,j].append((x,z,radius,terminal,category))
    if not sites:return ()
    blocks={}
    for way,kind,line in tile(path,tx,tz):
        if kind not in ('sidewalk','footway','pedestrian','path','steps'):continue
        for k,(a,b) in enumerate(zip(line,line[1:])):
            length=math.dist(a,b)
            if length<15:continue
            x,z=(a[0]+b[0])/2,(a[1]+b[1])/2
            if (math.floor(x/512),math.floor(z/512))!=(tx,tz):continue
            close=[(terminal,math.dist((u,v),(x,z)),u,v,category) for u,v,r,terminal,category in
                   sites.get((math.floor(x/96),math.floor(z/96)),()) if math.dist((u,v),(x,z))<=r]
            if not close:continue
            close.sort(key=lambda item:(not item[0],item[1]))
            terminal,distance=close[0][:2]
            block=math.floor(x/64),math.floor(z/64)
            rank=(not terminal,-min(5,len(close)),distance,-length,way,k)
            if block not in blocks or rank<blocks[block][0]:
                blocks[block]=(rank,way,k,line,close)
    routes=[]
    for _,way,k,line,close in blocks.values():
        terminal=close[0][0]
        if terminal:
            from pnw.ferries import SERVICES
            u,v=close[0][2:4]
            points,ends=approach(line,k,(u,v))
            stop=tuple((key,end) for key,service in SERVICES.items() for end in (0,1)
                       if math.dist(points[0],service.landside(end)[:2])<190)
        pair=way+k
        base=-1-4*(pair*(pair+1)//2+k)
        link=commute(line,k,close)
        if link:routes.append((base-3,*link))
        # A second visitor arrives a few seconds later at some food stops.
        friends=not terminal and close[0][4] in ('amenity=cafe','amenity=restaurant') and pair%3==0
        count=3 if terminal else min(3,len(close)+int(friends))
        for i in range(count):
            if not terminal:
                _,_,u,v,category=close[max(0,i-int(friends))]
                points,ends=approach(line,k,(u,v))
                wait=35 if category in ('amenity=restaurant','tourism=museum','amenity=theatre') else 12
                purpose='food' if category in ('amenity=cafe','amenity=restaurant') else 'shop'
                if category in ('amenity=school','amenity=university','public_transport=platform'):purpose='work'
                partner=base-(1-i) if friends and i<2 else 0
                stop=Visit(u,v,wait,purpose,partner)
            routes.append((base-i,points,ends,stop))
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
                if way%7 or kind in ('crossing','rail','rail_bridge','cycleway') or way in candidates:continue
                candidates[way]=points
    trips=tuple((way,*journey(path,way,points)) for way,points in candidates.items())
    return WalkingRoutes(trips+tuple(route for i in range(cx-1,cx+2) for j in range(cz-1,cz+2)
                      for route in destination_paths(path,i,j)))


def actors(x,z,age,ground,path=None,routes=None,sailing=None,activity=None,delays=None,origins=None):
    from pnw.market_life import shopper
    if routes is None:routes=neighborhood_routes(path,math.floor(x/512),math.floor(z/512))
    if isinstance(routes,WalkingRoutes):routes=routes.nearby(x,z)
    walkers=[]
    for route in routes:
        way,line,ends=route[:3]
        if way<0 and len(line)==2 and (
                max(line[0][0],line[-1][0])<x-136 or min(line[0][0],line[-1][0])>x+136
                or max(line[0][1],line[-1][1])<z-136 or min(line[0][1],line[-1][1])>z+136):continue
        extra=route[3] if len(route)>3 else None
        visit=extra if isinstance(extra,Visit) else None
        wave=None if visit else extra
        length=ends[-1]
        if length<14:continue
        speed=1.15+(way%19)*.025
        # Shoppers sharing an approach need separate places to stand at both
        # ends. Shorten their walk so the feet stop when they reach the spot.
        inset=((-1-way)%4)*1.35 if visit else 0.
        travel=length-2*inset
        walking=travel/speed
        dwell=6+way%13
        half=walking+dwell
        # Wait longer at a destination than at the far end. The cycle can
        # be sampled directly even when the player returns from another tile.
        stop=visit.wait if visit else 0.
        local_age=age-delays.get(way,0.) if delays else age
        clock=(local_age+(way*2654435761)%65521)%(2*half+stop)
        if visit and visit.partner:
            # Share the appointment clock. The second friend's shorter
            # walk leaves them a little more time to wait at the far end.
            group=max(way,visit.partner)
            half=length/(1.15+(group%19)*.025)+6+group%13
            clock=(local_age+(group*2654435761)%65521-5*(group-way))%(2*half+stop)
        if wave is not None:
            # Travellers wait at the terminal end, then walk out in small groups.
            # An active sailing uses its arrival clock at the matching port.
            member=(-1-way)%4
            group=(-1-way)//4
            clock=(local_age+group%31-member*1.5)%(2*half)
            if sailing:
                from pnw.ferries import SERVICES,DOCK_TIME
                for key,end in wave:
                    if key==sailing[0]:
                        leg=SERVICES[key].crossing+DOCK_TIME
                        elapsed=(sailing[1]-end*leg)%(2*leg)
                        clock=min(2*half-1e-6,max(0.,elapsed-member*1.5))
                        break
        direction=1 if clock<half else -1
        phase=clock if direction==1 else clock-half
        progress=min(travel,phase*speed)
        at=inset+progress if direction==1 else length-inset-progress
        if wave is not None:
            # Keep waiting passengers apart on a narrow approach at both ends.
            at=max(member*1.35,min(length-member*1.35,at))
        k=min(len(line)-2,bisect_right(ends,at)-1)
        u,v=line[k];dx,dz=line[k+1][0]-u,line[k+1][1]-v
        span=math.hypot(dx,dz)
        if span<.01:continue
        dx/=span;dz/=span
        cx,cz=u+dx*(at-ends[k]),v+dz*(at-ends[k])
        if abs(cx-x)>WALK_RANGE+1 or abs(cz-z)>WALK_RANGE+1:continue
        # Turn on the spot before setting out in the opposite direction.
        # Ease across the path during the turn instead of jumping 64 cm.
        duration=half if direction==1 else half+stop
        turn=max(0.,min(1.,(phase-duration+1.2)/1.2))
        turn=turn*turn*(3.-2.*turn)
        # Blend the walking direction across corners. The centre stays on
        # the mapped path and the lateral offset follows the turn continuously.
        angle=math.atan2(dx,dz)
        bend=min(1.,span*.5)
        if k and at-ends[k]<bend:
            other=math.atan2(u-line[k-1][0],v-line[k-1][1])
            blend=.5*(1.-(at-ends[k])/bend)
            angle-=((angle-other+math.pi)%math.tau-math.pi)*blend
        elif k+2<len(line) and ends[k+1]-at<bend:
            other=math.atan2(line[k+2][0]-line[k+1][0],line[k+2][1]-line[k+1][1])
            blend=.5*(1.-(ends[k+1]-at)/bend)
            angle+=((other-angle+math.pi)%math.tau-math.pi)*blend
        offset=direction*(1.-2.*turn)*.32
        u=cx+offset*math.cos(angle)
        v=cz-offset*math.sin(angle)
        distance=math.hypot(u-x,v-z)
        if distance>WALK_RANGE:continue
        pose=12.5 if progress>=travel else progress*12/1.35%12
        heading=math.degrees(angle)+(180 if direction<0 else 0)
        if visit and direction<0 and phase>walking:
            # Look towards the storefront while stopped, then finish turning
            # back onto the sidewalk. Interpolate along the shorter arc.
            look=math.degrees(math.atan2(visit.x-cx,visit.z-cz))
            delta=(look-heading+180)%360-180
            heading+=delta*min(1.,(phase-walking)/.8)*(1.-turn)+math.copysign(180.,delta)*turn
        else:heading+=180*turn
        heading=(heading+180)%360-180
        if activity is not None and distance<14:
            key=OUTDOOR_WALKER|shopper('footway',way)
            partner=0
            purpose='walk'
            if visit:
                purpose=visit.purpose
                if purpose=='work' and direction>0:purpose='home'
                if direction<0 and progress>=travel and visit.partner:
                    partner=OUTDOOR_WALKER|shopper('footway',visit.partner)
                    purpose='wait'
            elif wave is not None:purpose='wait'
            activity[key]=purpose,partner,way
            if origins is not None:origins[key]=line[0]
        walkers.append((distance,way,u,v,heading,pose))
    return [(0,u,ground(u,v),v,heading,pose,OUTDOOR_WALKER|shopper('footway',way))
            for _,way,u,v,heading,pose in sorted(walkers)[:28]]


def draw_paths(path,cells,x,z,ground,face,limit):
    """Draw local mapped paths and ground-level tracks within the tile budget."""
    from pnw.carriageways import sidewalk
    # Establish rail abutments before drawing either connecting track.
    from pnw.freight import local_bridge
    used=set()
    landings={}
    cells=tuple(cells)
    for tx,tz in cells:
        for way,kind,line in tile(path,tx,tz):
            if kind!='rail_bridge' or way in used:continue
            used.add(way)
            limit=local_bridge(line,ground,face,x,z,limit,path=path,landings=landings)
    for tx,tz in cells:
        for way,kind,line in tile(path,tx,tz):
            if way in used or kind=='crossing':continue
            used.add(way)
            approach=kind=='rail' and (line[0] in landings or line[-1] in landings)
            if approach:
                length_along=sum(math.dist(a,b) for a,b in zip(line,line[1:]))
                station=0.
                room=length_along/2 if line[0] in landings and line[-1] in landings else length_along
                ends=[]
                for p,d in ((line[0],0.),(line[-1],length_along)):
                    if p in landings:
                        run=max(24.,25.*abs(landings[p]-ground(*p)))
                        ends.append((d,landings[p],min(run,room)))
            for (ax,az),(bx,bz) in zip(line,line[1:]):
                if approach:
                    start=station
                    station+=math.hypot(bx-ax,bz-az)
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
                if approach:
                    strips=((-1.75,1.75,.10,(.30,.29,.27)),(-.76,-.68,.18,(.54,.55,.54)),(.68,.76,.18,(.54,.55,.54)))
                for step in range(steps):
                    if approach:
                        levels=[]
                        for t in (step,step+1):
                            d=start+length*t/steps
                            level=ground(ax+dx*t/steps,az+dz*t/steps)
                            for at,y,run in ends:
                                w=max(0.,1.-abs(d-at)/run)
                                level+=(y-level)*w*w*(3.-2.*w)
                            levels.append(level)
                    for l,r,h,color in strips:
                        quad=[(ax+dx*t/steps+nx*w,az+dz*t/steps+nz*w)
                              for t,w in ((step,l),(step+1,l),(step+1,r),(step,r))]
                        for poly in ([quad] if kind=='rail' else sidewalk(quad,path)):
                            if approach:
                                vs=[(u,levels[i]+h,v) for (u,v),i in zip(poly,(0,1,1,0))]
                            else:vs=[(u,ground(u,v)+h,v) for u,v in poly]
                            for i in range(1,len(vs)-1):
                                if limit<3:return
                                face((vs[0],vs[i],vs[i+1]),color,.249 if kind=='rail' else .260)
                                limit-=3
