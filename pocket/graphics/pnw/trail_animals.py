"""Short-lived disturbance responses for animals near the walker."""
from dataclasses import dataclass
import math

from pnw.river_walk import channel

# Flight distance in metres and retreat speed for a quiet approach.
FLIGHT={'fox':(6.,3.8),'bear':(15.,3.),'goat':(8.,2.6),'marmot':(4.,1.9),
        'pika':(2.,1.4),'squirrel':(2.,2.2),'chipmunk':(2.,1.7)}


@dataclass
class Response:
    dx:float=0.
    dz:float=0.
    alarm:float=0.
    heading:float=0.


class Reactions:
    def __init__(self):
        self.responses={}
        self.dive=self.submerged=0.

    def update(self,camera,step,elapsed,subjects):
        if elapsed<=0:return
        dt=min(.3,elapsed)
        x,z=camera[:2]
        noise=min(1.,step/elapsed/4.)
        self.submerged=max(0.,self.submerged-dt)
        for key,px,_,pz,_ in subjects:
            if key=='north_american_river_otter':
                if math.hypot(x-px,z-pz)<4.+6*noise:self.submerged=3.
                continue
            if key not in FLIGHT:continue
            radius,speed=FLIGHT[key]
            dist=math.hypot(x-px,z-pz)
            trigger=radius*(1.+.95*noise)
            if dist>=trigger and key not in self.responses:continue
            if key not in self.responses:self.responses[key]=Response()
            state=self.responses[key]
            state.alarm=max(0.,state.alarm-dt)
            if dist<trigger:
                state.alarm=2.5
                state.heading=math.atan2(pz-z,px-x)
            if state.alarm>1:
                reach=min(speed*dt,max(0.,radius-math.hypot(state.dx,state.dz)))
                state.dx+=reach*math.cos(state.heading)
                state.dz+=reach*math.sin(state.heading)
            elif not state.alarm:
                scale=max(0.,1.-dt*.6)
                state.dx*=scale
                state.dz*=scale
                if math.hypot(state.dx,state.dz)<.02:del self.responses[key]
        self.dive+=max(-dt*.38,min(dt*.74,(.72 if self.submerged else 0.)-self.dive))

    def pose(self,key,x,z,dx,dz,heading,moving,observer):
        state=self.responses[key]
        # Reject a retreat into the channel, including a jump to its far bank.
        for t in (.33,.66,1.):
            if channel().water_height(x+dx+t*state.dx,z+dz+t*state.dz) is not None:
                state.dx=state.dz=0.
                break
        if state.alarm>1:heading,moving=-math.degrees(state.heading),True
        elif state.alarm:
            heading=-math.degrees(math.atan2(observer[1]-z-dz-state.dz,observer[0]-x-dx-state.dx))
        return dx+state.dx,dz+state.dz,heading,moving
