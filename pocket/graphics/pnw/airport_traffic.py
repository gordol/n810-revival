"""Offline ambient flights in runway-relative metres, shared by regional outings."""
import math
from functools import lru_cache
from pnw.outings import runway_geometry


@lru_cache(maxsize=1)
def circuits():
    return tuple(runway_geometry())


# Time, fraction of runway travelled, lateral offset in runway lengths, altitude
# in runway lengths. The final taxi returns to the apron before the loop repeats.
PATH=((0,.10,.075,0),(12,.10,.075,0),(26,.04,.070,0),(36,.03,0,0),
      (42,.03,0,0),(54,.17,0,0),(71,.65,0,0),(87,1.12,0,.055),
      (120,2.10,.12,.22),(154,2.20,.95,.31),(195,.55,1.25,.33),
      (237,-1.25,1.18,.28),(267,-1.85,.52,.18),(294,-1.38,0,.11),
      (325,-.28,0,.027),(339,.12,0,0),(357,.58,0,0),(370,.75,0,0),
      (381,.76,.065,0),(439,.12,.075,0),(445,.10,.075,0))


def sample(time):
    t=time%PATH[-1][0]
    i=next(i for i in range(len(PATH)-1) if t<PATH[i+1][0])
    a,b=PATH[i:i+2]
    before,after=PATH[max(0,i-1)],PATH[min(len(PATH)-1,i+2)]
    span=b[0]-a[0]
    f=(t-a[0])/span
    def tangent(slope,current):
        return 2*current*slope/(current+slope) if current*slope>0 else 0.
    values=[]
    for j in (1,2,3):
        delta=b[j]-a[j]
        m=tangent((a[j]-before[j])*span/max(1,a[0]-before[0]),delta)
        n=tangent((after[j]-b[j])*span/max(1,after[0]-b[0]),delta)
        values.append(a[j]+f*(m+f*(3*delta-2*m-n+f*(m+n-2*delta))))
    return values


def aircraft_near(x,z,time,ground):
    actors=[]
    for i,(rx,rz,heading,length,width) in enumerate(circuits()):
        if math.hypot(rx-x,rz-z)>12000:continue
        clock=time+i*91+52
        forward,side,altitude=sample(clock)
        ahead,lateral,climb=sample(clock+.2)
        sn,cs=math.sin(heading),math.cos(heading)
        px=rx+length*(forward*sn+side*cs)
        pz=rz+length*(forward*cs-side*sn)
        if math.hypot(px-x,pz-z)>6000:continue
        dx,dz=lateral-side,ahead-forward
        yaw=heading+math.atan2(dx,dz) if abs(dx)+abs(dz)>1e-7 else heading
        pitch=math.degrees(math.atan2(climb-altitude,max(.0001,math.hypot(dx,dz))))
        y=ground(px,pz)+altitude*length
        actors.append((28,px,y,pz,math.degrees(yaw),pitch,(2 if i>=2 else 0)+int(clock%1.3<.09)))
    return actors
