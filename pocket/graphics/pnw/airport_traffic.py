"""Offline ambient flights in runway-relative metres, shared by regional outings."""
import math
from functools import lru_cache
from pnw.outings import runway_geometry


@lru_cache(maxsize=1)
def circuits():
    return tuple(runway_geometry())


# Time, fraction of runway travelled, lateral offset in runway lengths, altitude
# in runway lengths. The final taxi returns to the apron before the loop repeats.
PATH=((0,.10,.075,0),(12,.10,.075,0),(26,.025,.058,0),(33,.018,.006,0),(36,.03,0,0),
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
    for i,(rx,rz,heading,length,_) in enumerate(circuits()):
        if math.hypot(rx-x,rz-z)>12000:continue
        clock=time+i*91+52
        forward,side,altitude=sample(clock)
        ahead,lateral,climb=sample(clock+.2)
        sn,cs=math.sin(heading),math.cos(heading)
        px=rx+length*(forward*sn+side*cs)
        pz=rz+length*(forward*cs-side*sn)
        if math.hypot(px-x,pz-z)>6000:continue
        dx,dz=lateral-side,ahead-forward
        if abs(dx)+abs(dz)>1e-7:yaw=heading+math.atan2(dx,dz)
        else:yaw=heading+(math.pi if clock%PATH[-1][0]<12 else 0.)

        pitch=math.degrees(math.atan2(climb-altitude,max(.0001,math.hypot(dx,dz))))
        bed=ground(px,pz)
        if altitude:
            # A circuit holds height relative to the airfield. Blend out local
            # taxiway relief after liftoff and back into it during the flare.
            field=ground(rx,rz)
            blend=min(1.,altitude*length/40.)
            y=max(bed,bed+(field-bed)*blend+altitude*length)
        else:y=bed
        gear=altitude*length<55
        bank=0
        if altitude>.025:
            later,offset,_=sample(clock+1.)
            heading_change=math.remainder(math.atan2(offset-lateral,later-ahead)-math.atan2(dx,dz),math.tau)
            speed=length*math.hypot(dx,dz)/.2
            bank=round(max(-28.,min(28.,math.degrees(math.atan(speed*heading_change/(.5*9.81))))))
        flags=((bank+32)<<6)+(i<<3)+2*int(i>=2)+int(clock%1.3<.09)+4*int(gear)
        actors.append((28,px,y,pz,math.degrees(yaw),pitch,flags))
        # A baggage tractor runs a short apron loop behind the jet stands.
        if i==3:
            phase=time/18.
            along=(.13+.035*math.sin(phase))*length
            across=(.092+.004*math.cos(phase))*length
            gx,gz=rx+along*sn+across*cs,rz+along*cs-across*sn
            if math.hypot(gx-x,gz-z)<450:
                turn=math.atan2(-.004*math.sin(phase),.035*math.cos(phase))
                actors.append((29,gx,ground(gx,gz),gz,math.degrees(heading+turn),0.,0))
    return actors
