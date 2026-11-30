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


# A missed approach climbs over the runway and rejoins the departure leg.
MISSED=((0,-.28,0,.027),(8,-.04,0,.030),(23,.50,0,.045),(40,1.12,0,.055))


class RunwayTraffic:
    def __init__(self):
        self.flights={}
        self.reservation=None

    def request(self,x,z,now,arrival):
        """Optional game radio. Thun uses position calls on a common frequency."""
        def range_to_strip(item):
            _,(rx,rz,yaw,length,_)=item
            dx,dz=x-rx,z-rz
            along=min(length,max(0.,dx*math.sin(yaw)+dz*math.cos(yaw)))
            return math.hypot(dx-along*math.sin(yaw),dz-along*math.cos(yaw))
        item=min(enumerate(circuits()),key=range_to_strip)
        index,_=item
        if range_to_strip(item)>(18000 if arrival else 2500):
            return 'Outside local airfield radio range'
        operation='landing' if arrival else 'takeoff'
        if index==0:return 'Thun CTAF: '+('inbound' if arrival else 'departing')+' call broadcast'
        clock,missed=self.advance(index,now,False)
        if not missed and (33<clock%445<87 or 307<clock%445<381):
            return 'Runway traffic: '+('extend approach' if arrival else 'hold short')
        self.reservation=(index,now+(100 if arrival else 65))
        field=('Narrows' if index==1 else 'Sea-Tac')
        strip=('17','17','16C','16L','16R')[index]
        return f'{field} {strip}: cleared for {operation}'

    def advance(self,index,now,occupied):
        if index in self.flights:
            last,clock,missed=self.flights[index]
        else:
            last,clock,missed=now,(now+index*91+52)%PATH[-1][0],False
            if occupied and 33<=clock<71:clock=33.
            elif occupied and 325<=clock<365:clock,missed=clock-325,True
        elapsed=max(0.,now-last)
        phase=clock%445
        if missed:
            clock+=elapsed
            if clock>=40:clock,missed=87+clock-40,False
        elif occupied and phase<=33 and phase+elapsed>=33:
            clock+=33-phase
        elif occupied and 294<=phase<=325 and phase+elapsed>=325:
            clock,missed=phase+elapsed-325,True
        else:clock+=elapsed
        self.flights[index]=(now,clock,missed)
        return clock,missed


def sample(time,path=PATH):
    t=time%path[-1][0] if path is PATH else min(time,path[-1][0]-.000001)
    i=next(i for i in range(len(path)-1) if t<path[i+1][0])
    a,b=path[i:i+2]
    before,after=path[max(0,i-1)],path[min(len(path)-1,i+2)]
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


def aircraft_near(x,z,time,ground,traffic=None,player_y=None):
    actors=[]
    for i,(rx,rz,heading,length,width) in enumerate(circuits()):
        if math.hypot(rx-x,rz-z)>12000:continue
        if i==2 and traffic is not None:
            from datetime import datetime
            from pnw.timetables import pacific,seconds
            now=datetime.now(pacific())
            phase=seconds(now)%1800
            slot=now.date(),now.hour,now.minute//30
            if not 6<=now.hour<22 or phase>=PATH[-1][0]:
                traffic.flights.pop(i,None)
                continue
            if getattr(traffic,'central_slot',None)!=slot:
                traffic.flights[i]=(time,phase,False)
                traffic.central_slot=slot
        sn,cs=math.sin(heading),math.cos(heading)
        if traffic is None:clock,missed=time+i*91+52,False
        else:
            u,v=x-rx,z-rz
            occupied=(-10<u*sn+v*cs<length+10 and abs(u*cs-v*sn)<width*.5+3
                      and player_y is not None and abs(player_y-ground(x,z))<15)
            reserved=traffic.reservation
            clock,missed=traffic.advance(i,time,occupied or bool(reserved and reserved[0]==i and time<reserved[1]))
        path=MISSED if missed else PATH
        forward,side,altitude=sample(clock,path)
        ahead,lateral,climb=sample(clock+.2,path)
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
            later,offset,_=sample(clock+1.,path)
            heading_change=math.remainder(math.atan2(offset-lateral,later-ahead)-math.atan2(dx,dz),math.tau)
            speed=length*math.hypot(dx,dz)/.2
            bank=round(max(-28.,min(28.,math.degrees(math.atan(speed*heading_change/(.5*9.81))))))
        flags=((bank+32)<<6)+(i<<3)+2*int(i>=2)+int((time+i*.3)%1.3<.09)+4*int(gear)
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
