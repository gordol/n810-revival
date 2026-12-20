"""Offline intermodal consists on connected Puget Sound freight tracks."""
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
from pnw.terrain import location


@lru_cache(maxsize=1)
def corridors():
    source=Path(__file__).resolve().parents[1]/'assets/seattle/port-rail.json'
    result=[]
    for rows in json.loads(source.read_text()).values():
        points=[location('sound',lat/1e6,lon/1e6) for lon,lat,_ in rows]
        distances=[0.]
        for a,b in zip(points,points[1:]):distances.append(distances[-1]+math.dist(a,b))
        result.append((points,distances,[row[2] for row in rows]))
    return tuple(result)


def point(route,at):
    points,distances,structure=route
    i=max(0,min(len(points)-2,bisect_right(distances,at)-1))
    a,b=points[i:i+2]
    f=max(0.,min(1.,(at-distances[i])/(distances[i+1]-distances[i])))
    return a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1]),math.atan2(b[0]-a[0],b[1]-a[1]),structure[i]==1


def deck_ends(points,ground):
    """Use the two banks, never a sample of the channel beneath the span."""
    return tuple(max(2.5,ground(*p)) for p in (points[0],points[-1]))


def bridge_height(route,at,ground):
    points,distances,structure=route
    i=max(0,min(len(points)-2,bisect_right(distances,at)-1))
    if structure[i]!=2:
        if at!=distances[i] or not i or structure[i-1]!=2:return None
        i-=1
    j=i+1
    while i and structure[i-1]==2:i-=1
    while j<len(points)-1 and structure[j]==2:j+=1
    lo,hi=deck_ends((points[i],points[j]),ground)
    return lo+(hi-lo)*(at-distances[i])/(distances[j]-distances[i])


@dataclass(frozen=True)
class Deck:
    """One moving container roof. Retain distance along the track across departure cycles."""
    route:int
    at:float
    age:float
    speed:float
    height:float

    def pose(self,now,ground,bridge):
        track=corridors()[self.route]
        at=self.at+(now-self.age)*self.speed
        if not 0<=at<=track[1][-1]:return None
        x,z,heading,tunnel=point(track,at)
        if tunnel:return None
        base=bridge_height(track,at,bridge)
        if base is None:base=ground(x,z)
        return x,z,heading,base+self.height

    def contact(self,pose,x,z,y,craft=None):
        if not pose:return False
        px,pz,heading,top=pose
        sn,cs=math.sin(heading),math.cos(heading)
        side=abs((x-px)*cs-(z-pz)*sn)
        along=abs((x-px)*sn+(z-pz)*cs)
        if not craft:
            return side<3.6 and along<6.2 and abs(y-(top-self.height))<1.25
        # Match the deck's velocity and approach from above. Loads and the
        # locomotive do not all have the same height or usable landing space.
        vx=craft.speed*math.sin(craft.heading)+craft.side_speed*math.cos(craft.heading)
        vz=craft.speed*math.cos(craft.heading)-craft.side_speed*math.sin(craft.heading)
        return (side<.95 and along<3. and top-.05<=y<=top+.45
                and math.hypot(vx-self.speed*sn,vz-self.speed*cs)<3.5)


def nearby(x,y,z,age,ground,deck_ground=None,*,decks=None):
    actors=[]
    rumble=0.
    for index,route in enumerate(corridors()):
        end=route[1][-1]
        # Synthetic departures start beyond the visible end, with enough time
        # for every car to clear the line before another service enters.
        speed=8.5 if index==0 else 13.
        spacing=speed*(540 if index==0 else 680)
        first=(age*speed+175.+index*110)%spacing
        for n in range(math.ceil((end+320-first)/spacing)):
            head=first+n*spacing
            hx,hz,_,_=point(route,head)
            if math.hypot(x-hx,z-hz)>2100:continue
            for car in range(16):
                at=head-car*19.
                if not 0<=at<=end:continue
                px,pz,heading,covered=point(route,at)
                if covered:continue
                distance=math.hypot(x-px,z-pz)
                if distance>1700:continue
                bed=bridge_height(route,at,deck_ground or ground)
                if bed is None:bed=ground(px,pz)
                distance=math.hypot(distance,y-bed)
                rumble=max(rumble,(1. if car==0 else .48)/(1.+distance/125.)**1.6)
                if decks is not None and car and distance<28:
                    # Same sill, stack count and container height as market_life.h.
                    decks.append(Deck(index,at,age,speed,.18+.48+2.591*(2 if car%5%3 else 1)))
                if distance<1350:
                    actors.append((30 if car==0 else 31,px,bed+.18,pz,math.degrees(heading),0.,car%5))
    return actors,rumble


def girders(a,b,nx,nz,quad):
    """Slab sides and soffit between two track sections."""
    def edge(p,w,h):
        x,y,z=p
        return x+w*nx,y+h,z+w*nz
    for left,right,top,bottom in ((-1.75,-1.75,.10,-.9),(1.75,1.75,.10,-.9),(-1.75,1.75,-.9,-.9)):
        quad((edge(a,left,top),edge(b,left,top),edge(b,right,bottom),edge(a,right,bottom)),(.23,.24,.23))


@lru_cache(maxsize=1)
def bundled_bridges():
    return tuple((a,b) for points,_,kinds in corridors()
                 for a,b,kind in zip(points,points[1:],kinds) if kind==2)


def rail_clearance(points,distances,ground,path):
    """Keep the entire girder above the street, including oblique crossings."""
    from pnw.seattle_places import crossing_cells,crossing_streets
    spans=[(None,None,1.75,a,b) for a,b in zip(points,points[1:])]
    streets=crossing_streets(spans,path)
    lo,hi=deck_ends(points,ground)
    rise=0.
    for (_,_,_,a,b),start,end in zip(spans,distances,distances[1:]):
        steps=math.ceil((end-start)/2.)
        candidates={row for cell in crossing_cells(a,b) for row in streets[cell]}
        if not candidates:continue
        dx,dz=(b[0]-a[0])/(end-start),(b[1]-a[1])/(end-start)
        for i in range(steps+1):
            d=(end-start)*i/steps
            x,z=a[0]+d*dx,a[1]+d*dz
            for (u,v),(r,s),width in candidates:
                ex,ez=r-u,s-v
                length2=ex*ex+ez*ez
                if not length2 or abs(dx*ez-dz*ex)<.15*math.sqrt(length2):continue
                t=max(0.,min(1.,((x-u)*ex+(z-v)*ez)/length2))
                if math.hypot(x-u-t*ex,z-v-t*ez)>width+2.75:continue
                # Include both edges of the 3.5 m track, the 0.9 m beam
                # and a small allowance above 4.8 m clear headroom.
                street=max(ground(x+w*dz,z-w*dx) for w in (-1.75,0.,1.75))
                rise=max(rise,street+5.95-(lo+(hi-lo)*(start+d)/distances[-1]))
                break
    return rise


def local_bridge(line,ground,face,x,z,limit,*,path=None,landings=None):
    # Regional vertices are rounded to decimeters, corridor vertices to
    # microdegrees. Avoid a second, separately fitted slab on the same rails.
    points=[line[0]]
    distances=[0.]
    for point in line[1:]:
        length=math.dist(points[-1],point)
        if length<.1:continue
        points.append(point)
        distances.append(distances[-1]+length)
    if len(points)<2:return limit
    a,b=points[:2]
    for u,v in bundled_bridges():
        if min(max(math.dist(a,u),math.dist(b,v)),max(math.dist(a,v),math.dist(b,u)))<.25:
            return limit
    def draw(vs,color,material):
        nonlocal limit
        if limit<6:return
        face((vs[0],vs[1],vs[2],vs[0],vs[2],vs[3]),color,material[0] if isinstance(material,tuple) else material)
        limit-=6
    rise=rail_clearance(points,distances,ground,path) if path else 0.
    if landings is not None:
        for p,y in zip((points[0],points[-1]),deck_ends(points,ground)):
            landings[p]=y+rise
    track_mesh(ground,draw,[(points,distances,[2]*(len(points)-1)+[0])],(x,z),rise=rise)
    return limit


def track_mesh(ground,quad,routes=None,viewer=None,*,rise=0.):
    from pnw.inland_water import wet
    for route in corridors() if routes is None else routes:
        points,distances,structure=route
        for i,(a,b) in enumerate(zip(points,points[1:])):
            if structure[i]==1:continue
            if viewer and any(p<min(u,v)-460 or p>max(u,v)+460 for p,u,v in zip(viewer,a,b)):continue
            length=math.dist(a,b)
            nx,nz=(b[1]-a[1])/length,(a[0]-b[0])/length
            bridge=structure[i]==2
            pieces=math.ceil(length/(22. if bridge else 50.))
            for j in range(pieces+1):
                x=a[0]+(b[0]-a[0])*j/pieces
                z=a[1]+(b[1]-a[1])*j/pieces
                at=distances[i]+length*j/pieces if j<pieces else distances[i+1]
                y=bridge_height(route,at,ground)
                if y is not None:y+=rise
                section=(x,ground(x,z) if y is None else y,z)
                row=[]
                for side,lift in ((-1.75,.10),(1.75,.10),(-.76,.18),(-.68,.18),(.68,.18),(.76,.18)):
                    u,v=x+nx*side,z+nz*side
                    row.append((u,(ground(u,v) if y is None else y)+lift,v))
                fixed=.191 if y is not None else 0.
                if j:
                    for k,color in ((0,(.30,.29,.27)),(2,(.54,.55,.54)),(4,(.54,.55,.54))):
                        quad((prev[k],prev[k+1],row[k+1],row[k]),color,(last,last,fixed,fixed))
                    if bridge:
                        girders(start,section,nx,nz,lambda vs,c:quad(vs,c,.190))
                        # No invented columns on streets or paths below.
                        if (j<pieces or structure[i+1]==2) and wet(x,z):
                            ring=[(x+nx*u-nz*v,z+nz*u+nx*v) for u,v in
                                  ((-1.1,-.5),(1.1,-.5),(1.1,.5),(-1.1,.5))]
                            base=min(-.4,ground(x,z)-.35)
                            for (u,v),(r,s) in zip(ring,ring[1:]+ring[:1]):
                                quad(((u,base,v),(r,base,s),(r,y-.9,s),(u,y-.9,v)),(.46,.45,.42),.190)
                prev,start,last=row,section,fixed
