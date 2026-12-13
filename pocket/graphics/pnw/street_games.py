"""Local, fictional radio games. No real transmissions or device radio access."""
from bisect import bisect_right
from dataclasses import dataclass
import math
import random

from pnw.street_memory import Reply

WORDS=('echo','lima','tango')


class RadioCheck:
    """Copy a spoken call sign, one word at a time."""
    def __init__(self):
        self.code=random.choices(WORDS,k=3)
        if len(set(self.code))==1:
            self.code[-1]=random.choice([word for word in WORDS if word!=self.code[0]])
        self.index=0

    def copy(self,word):
        if word!=self.code[self.index]:return 'miss'
        self.index+=1
        if self.index==len(self.code):return 'copy'


def hide_beacon(origin,routes,seed):
    """Pick a point along a path the player is standing beside, never across town."""
    if hasattr(routes,'nearby'):routes=routes.nearby(*origin)
    choices=[]
    for _,line,ends,*_ in routes:
        for i,(a,b) in enumerate(zip(line,line[1:])):
            length=ends[i+1]-ends[i]
            if length<.1:continue
            along=sum((p-u)*(v-u) for p,u,v in zip(origin,a,b))/length
            along=max(0.,min(length,along))
            if math.dist(origin,interpolate(a,b,along/length))>8:continue
            for direction in (-1,1):
                at=max(0.,min(ends[-1],ends[i]+along+direction*(40+seed%51)))
                j=min(len(line)-2,bisect_right(ends,at)-1)
                if ends[j+1]<=ends[j]:continue
                point=interpolate(line[j],line[j+1],(at-ends[j])/(ends[j+1]-ends[j]))
                if math.dist(point,origin)>=20:choices.append(point)
            break
    if choices:return choices[seed%len(choices)]


def interpolate(a,b,t):
    return tuple(u+(v-u)*t for u,v in zip(a,b))


def obstructed(start,end,distance,ground,walls):
    a,b=ground(*start)+1.5,ground(*end)+1.5
    steps=min(128,math.ceil(distance))
    for i in range(1,steps):
        x,z=interpolate(start,end,i/steps)
        y=a+(b-a)*i/steps
        if ground(x,z)>y or any(w.contact(x,z,y,.15) for w in walls):return True
    return False


@dataclass
class FoxHunt:
    start: tuple
    beacon: tuple
    host: str
    returning: bool=False
    elapsed: float=0.
    sampled: tuple | None=None
    obstructed: bool=False

    def signal(self,position,yaw):
        x,z=self.start if self.returning else self.beacon
        dx,dz=x-position[0],z-position[1]
        distance=math.hypot(dx,dz)
        angle=math.remainder(math.atan2(dx,dz)-yaw,math.tau)
        return distance,angle

    def hint(self,position,yaw):
        _,angle=self.signal(position,yaw)
        if abs(angle)>2.3:return Reply('behind')
        if abs(angle)<.45:return Reply('ahead')
        return Reply('left' if angle<0 else 'right')

    def blocked(self,position,distance,ground,walls):
        # Keep the receiver responsive to turns. A ray only changes after
        # walking, and a building attenuates the signal without silencing it.
        if self.sampled and math.dist(self.sampled,position)<1.:return self.obstructed
        self.sampled=position
        self.obstructed=obstructed(position,self.beacon,distance,ground,walls)
        return self.obstructed

    def update(self,position,yaw,dt,ground=None,walls=()):
        self.elapsed+=dt
        distance,angle=self.signal(position,yaw)
        if distance<=4:
            if self.returning:return 'Fox found · Round trip complete',True
            self.returning=True
            return 'Signal locked · Return to start',False
        if self.returning:
            return f'Back to start · {distance:.0f} m · {self.hint(position,yaw).cue}',False
        # A directional receiver. Sweep the camera to peak the reading.
        strength=(.5+.5*math.cos(angle))**2/(1+distance/45)
        blocked=ground and self.blocked(position,distance,ground,walls)
        if blocked:strength*=.42
        tip='Obstructed' if blocked else 'Sweep for peak'
        return f'Fox hunt · {strength*100:.0f}% · {tip}',False
