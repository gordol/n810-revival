"""Pedestrian trips across the same zebra stripes drawn by the street mesh."""
from functools import lru_cache
import math
from pnw.foot_traffic import OUTDOOR_WALKER
from pnw.market_life import shopper
from pnw.seattle_places import street_lines


@lru_cache(maxsize=1)
def marked_crossings():
    cells={}
    seen=set()
    for city in ('seattle','tacoma'):
        for name,kind,points,half,marks in street_lines(city):
            if kind in ('motorway','motorway_link','connector','pedestrian'):continue
            for a,b,marked in zip(points,points[1:],marks):
                length=math.dist(a,b)
                if not marked or length<.2 or a in seen:continue
                seen.add(a)
                dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                x,z=a[0]+dx*min(1.4,length/2),a[1]+dz*min(1.4,length/2)
                identity=shopper(name,round(x)*31+round(z))
                cells.setdefault((math.floor(x/128),math.floor(z/128)),[]).append(
                    (x,z,dx,dz,half+.55,identity))
    return cells


def nearby_crossings(x,z):
    i,j=math.floor(x/128),math.floor(z/128)
    rows=(row for u in range(i-1,i+2) for v in range(j-1,j+2)
          for row in marked_crossings().get((u,v),()) if math.hypot(row[0]-x,row[1]-z)<100)
    return sorted(rows,key=lambda row:math.hypot(row[0]-x,row[1]-z))[:4]


@lru_cache(maxsize=1)
def junction_cells():
    links={}
    for city in ('seattle','tacoma'):
        for _,kind,points,_,_ in street_lines(city):
            if kind=='pedestrian':continue
            for a,b in zip(points,points[1:]):
                links.setdefault(a,set()).add(b)
                links.setdefault(b,set()).add(a)
    cells={}
    for (x,z),neighbors in links.items():
        if len(neighbors)>=3:
            cells.setdefault((math.floor(x/32),math.floor(z/32)),[]).append((x,z))
    return cells


def midblock(x,z):
    i,j=math.floor(x/32),math.floor(z/32)
    return not any(math.hypot(x-u,z-v)<16 for a in range(i-1,i+2) for b in range(j-1,j+2)
                   for u,v in junction_cells().get((a,b),()))


def pedestrian_trip(row,age,signals,ground,fixtures=None,raining=False):
    x,z,dx,dz,curb,identity=row
    bearing=math.atan2(dx,dz)
    level=ground(x,z)
    nearby=[s for s in signals if math.hypot(x-s[0],z-s[1])<15 and abs(level-s[4])<2.]
    if nearby:
        sx,sz,signal_angle,_,_=min(nearby,key=lambda s:math.hypot(x-s[0],z-s[1]))
        aligned=abs(math.cos(signal_angle-bearing))>.707
        # Cross during the stopped half of this signal's 32-second cycle.
        clock=age+int(sx/90)+int(sz/90)-(16 if aligned else 0)
        period=64
    else:
        period=68+identity%21
        clock=age+identity
    cycle=math.floor(clock/period)
    t=clock%period
    speed=(1.45+identity%5*.06)*(1.24 if raining else 1.)
    duration=2*curb/speed
    start=2.
    if fixtures is not None and (nearby or midblock(x,z)):
        # A white walk icon opens every protected phase, even if no one arrives.
        # The flashing hand gives walkers already on the stripes time to finish.
        signal_time=clock%32
        walk=1 if signal_time<5 else 2 if signal_time<16 and int(age*2)%2 else 0
        for side in (-1,1):
            px,pz=x+side*dz*(curb+.45),z-side*dx*(curb+.45)
            if nearby:
                yaw=math.degrees(math.atan2(-side*dz,side*dx))
                fixtures.append((26,px,ground(px,pz),pz,yaw,walk,0))
            else:
                amber=t<start+duration and int(age*4)%2==0
                fixtures.append((27,px,ground(px,pz),pz,math.degrees(bearing)+(180 if side<0 else 0),int(amber),0))

    sign=1 if (cycle+identity)%2 else -1
    travel=max(0.,min(2*curb,(t-start)*speed))
    side=(travel-curb)*sign
    px,pz=x+dz*side,z-dx*side
    yaw=math.degrees(math.atan2(sign*dz,-sign*dx))
    pose=travel*12/1.1%12 if 0<travel<2*curb else 12.5
    # Keep the same person on the receiving sidewalk between protected phases.
    # Walk to a destination, pause, then approach the curb for the return trip.
    elapsed=t-start-duration-1.5
    if elapsed>0:
        remaining=period-t
        distance=min(17.+identity%9,elapsed*speed,remaining*speed)
        px+=dx*distance
        pz+=dz*distance
        returning=remaining*speed<=distance
        yaw=math.degrees(bearing)+(180 if returning else 0)
        pose=(distance*(-1 if returning else 1)*12/1.1)%12 if distance<17.+identity%9 else 12.5
    walker=(0,px,ground(px,pz)+.13,pz,yaw,pose,identity|OUTDOOR_WALKER)
    # Reserve the crossing while a pedestrian waits and walks. Approaching
    # traffic on this street can brake before the first step off the curb.
    stop=(x,z,bearing,None,level) if t<start+duration else None
    return walker,stop
