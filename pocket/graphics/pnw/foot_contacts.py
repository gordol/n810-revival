"""Resolve nearby street walkers against the same bodies used by traffic."""
import math

from pnw.vehicle_impact import Body, walk_past_obstacles


def separate(x,z,height,people):
    for body in people:
        dx,dz=x-body.x,z-body.z
        distance=math.hypot(dx,dz)
        if distance>=.64 or abs(height-body.elevation)>1.5:
            continue
        if distance<.001:
            dx,dz,distance=1.,0.,1.
        x,z=body.x+.64*dx/distance,body.z+.64*dz/distance
    return x,z


class FootContacts:
    def __init__(self):
        self.people={}
        self.phases={}
        self.age=None

    def update(self,poses,age,observer,height,layers,traffic,player):
        nearby={}
        dt=min(.25,max(0.,age-self.age)) if self.age is not None else 0.
        phases={}
        self.age=age
        for i,pose in enumerate(poses):
            kind,x,y,z,yaw,gait,identity=pose
            if kind not in (0,1) or math.hypot(x-observer[0],z-observer[1])>65:
                continue
            key=kind,identity
            old=self.people.get(key)
            if old and math.hypot(old.x-x,old.z-z)<12:
                dx,dz=x-old.x,z-old.z
                fraction=min(1.,2.2*dt/max(.0001,math.hypot(dx,dz)))
                x,z=old.x+dx*fraction,old.z+dz*fraction
            if player:
                x,z=separate(x,z,y,(player,))
            x,z=separate(x,z,y,nearby.values())
            x,z=traffic.separate_walker(x,z,y)
            if old and layers and math.hypot(x-old.x,z-old.z)<3:
                x,z=walk_past_obstacles((old.x,old.z),(x,z),height,layers)
            # Keep authored floor offsets on stairs and raised stalls.
            if (x,z)!=(pose[1],pose[3]):
                y+=height(x,z)-height(pose[1],pose[3])
            phase=self.phases.get(key,gait if gait<12 else 0.)
            if old and dt and (gait < 12 or gait == 12.5):
                travel=math.hypot(x-old.x,z-old.z)
                if travel<dt*.08:gait=12.5
                elif travel<3:
                    phase=(phase+travel*12/1.20)%12
                    gait=phase
            phases[key]=phase
            poses[i]=(kind,x,y,z,yaw,gait,identity)
            nearby[key]=Body(x,z,0.,0.,0.,0.,75.,.32,.32,elevation=y)
        self.people=nearby
        self.phases=phases
