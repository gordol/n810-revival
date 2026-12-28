"""Resolve nearby street walkers against the same bodies used by traffic."""
import math

from pnw.vehicle_impact import Body, walk_past_obstacles


def separate(x,z,height,people):
    radius=.64
    neighbors=[]
    for body in people:
        if abs(height-body.elevation)>1.5:continue
        dx,dz=x-body.x,z-body.z
        distance=math.hypot(dx,dz)
        if distance<radius:
            if distance<.001:dx,dz,distance=1.,0.,1.
            x,z=body.x+radius*dx/distance,body.z+radius*dz/distance
            # At a narrow gap, pushing away from one person can push us
            # back inside another. Try both intersections of their circles.
            for other in neighbors:
                if math.hypot(x-other.x,z-other.z)>=radius-1e-6:continue
                sx,sz=other.x-body.x,other.z-body.z
                span=math.hypot(sx,sz)
                if not .001<span<2*radius:continue
                lift=math.sqrt(radius*radius-(span*.5)**2)/span
                mx,mz=body.x+sx*.5,body.z+sz*.5
                options=((mx-sz*lift,mz+sx*lift),(mx+sz*lift,mz-sx*lift))
                valid=[p for p in options if all(math.hypot(p[0]-n.x,p[1]-n.z)>=radius-1e-6 for n in neighbors)]
                if valid:x,z=min(valid,key=lambda p:math.hypot(p[0]-x,p[1]-z))
        neighbors.append(body)
    return x,z


class FootContacts:
    def __init__(self):
        self.people={}
        self.phases={}
        self.incidents={}
        self.admissions={}
        self.destinations={}
        self.visited=set()
        self.returned=set()
        self.stocked={}
        self.status = ''
        self.dodges={}
        self.age=None
        self.reaction=None
        self.next_warning=0.

    def approach(self,road,level,age):
        """Predict a close pass in the direction of travel, including reverse."""
        from pnw.traffic import BODY_SIZE
        speed=abs(road.speed)
        if speed<3.:return
        heading=road.heading+(math.pi if road.speed<0 else 0)
        sn,cs=math.sin(heading),math.cos(heading)
        nose=BODY_SIZE.get(road.actor_kind,(2.2,))[0]
        radius=.85 if road.actor_kind in (13,19,57) else 1.55
        soonest=min(24.,speed*1.15+nose)
        for key,body in self.people.items():
            if key in self.dodges or abs(level-body.elevation)>1.5:continue
            dx,dz=body.x-road.x,body.z-road.z
            ahead=dx*sn+dz*cs
            cross=dx*cs-dz*sn
            if not 0<ahead<=min(24.,speed*1.15+nose) or abs(cross)>radius:continue
            side=math.copysign(1.,cross) if abs(cross)>.05 else (1 if key[1]%2 else -1)
            self.dodges[key]=(age+1.4,body.x+side*cs*3.,body.z-side*sn*3.)
            if ahead<=soonest and age>=self.next_warning and not (self.reaction and self.reaction[0]=='impact'):
                self.reaction=('warning' if ahead>nose+.6*speed else 'startle',key[1],body.x,body.z)
                soonest=ahead
        if self.reaction:self.next_warning=age+2.

    def horn(self,x,z,heading,level,age):
        sn,cs=math.sin(heading),math.cos(heading)
        for key,body in self.people.items():
            dx,dz=body.x-x,body.z-z
            if math.hypot(dx,dz)>14 or abs(level-body.elevation)>1.5:continue
            ahead=sn*dx+cs*dz
            across=cs*dx-sn*dz
            if ahead<-.7 or abs(across)>3.2:continue
            side=math.copysign(1.,across) if abs(across)>.05 else (1 if key[1]%2 else -1)
            self.dodges[key]=(age+1.4,body.x+side*cs*3.3,body.z-side*sn*3.3)

    def hit(self,body,speed,heading):
        from pnw.street_rescue import Casualty
        key=body.walker_key
        if speed<2.:
            # A walking-speed nudge gives the walker room to step aside.
            side=1 if key[1]%2 else -1
            self.dodges.setdefault(key,((self.age or 0.)+1.4,body.x+side*math.cos(heading)*2.,
                                        body.z-side*math.sin(heading)*2.))
            return
        if key not in self.incidents:
            self.reaction=('impact',key[1],body.x,body.z)
            self.incidents[key]=Casualty(body,speed,heading,self.age or 0.)
            self.people.pop(key,None)
            return True

    def update(self,poses,age,observer,height,layers,traffic,player,wheel_owners=None):
        if self.age is not None and age<self.age:
            self.incidents.clear()
            self.admissions.clear()
            self.destinations.clear()
            self.visited.clear()
            self.returned.clear()
            self.stocked.clear()
            self.next_warning=0.
            self.reaction=None
        self.dodges={key:dodge for key,dodge in self.dodges.items() if age<=dodge[0]<=age+1.41}
        # Wrecks and moving traffic can strike an exposed pedestrian between frames.
        from pnw.vehicle_impact import contact
        from copy import copy
        dt=min(.25,max(0.,age-self.age)) if self.age is not None else 0.
        for vehicle in (*getattr(traffic,'bodies',{}).values(),*getattr(traffic,'wrecks',{}).values()):
            speed=math.hypot(vehicle.vx,vehicle.vz)
            if speed<2. or math.dist(observer,(vehicle.x,vehicle.z))>80:continue
            for body in tuple(self.people.values()):
                if (abs(vehicle.elevation-body.elevation)>1.5 or
                    math.hypot(vehicle.x-body.x,vehicle.z-body.z)>vehicle.length+1+speed*dt):continue
                probe=copy(vehicle)
                steps=max(1,math.ceil(speed*dt/.4))
                for step in range(steps+1):
                    probe.x=vehicle.x-vehicle.vx*dt*step/steps
                    probe.z=vehicle.z-vehicle.vz*dt*step/steps
                    if contact(probe,body):
                        self.hit(body,speed,math.atan2(vehicle.vx,vehicle.vz))
                        break
        for site,until in tuple(self.stocked.items()):
            if age>=until:del self.stocked[site]
        for key,(_,until) in tuple(self.admissions.items()):
            if age>=until:
                del self.admissions[key]
                self.destinations.pop(key,None)
                self.visited.discard(key)
                self.returned.discard(key)
        # Remove the authored walking pose while its owner is down or in care.
        seen={(p[0],p[6]) for p in poses if p[0] in (0,1)}
        poses[:]=[p for p in poses if (p[0],p[6]) not in self.incidents and (p[0],p[6]) not in self.admissions]
        nearby={}
        phases={}
        self.age=age
        for i,pose in enumerate(poses):
            kind,x,y,z,yaw,gait,identity=pose
            if kind not in (0,1) or math.hypot(x-observer[0],z-observer[1])>65:
                continue
            key=kind,identity
            old=self.people.get(key)
            dodge=self.dodges.get(key)
            if old and dodge:x,z=dodge[1:]
            if old and math.hypot(old.x-x,old.z-z)<12:
                dx,dz=x-old.x,z-old.z
                fraction=min(1.,(3.8 if dodge else 2.2)*dt/max(.0001,math.hypot(dx,dz)))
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
            if old and dodge and math.hypot(x-old.x,z-old.z)>.005:
                yaw=math.degrees(math.atan2(x-old.x,z-old.z))
                phase=(self.phases.get(key,0.)+math.hypot(x-old.x,z-old.z)*8.)%12
                gait=60.+phase
            phases[key]=phase
            poses[i]=(kind,x,y,z,yaw,gait,identity)
            nearby[key]=Body(x,z,0.,0.,0.,0.,75.,.32,.32,elevation=y)
            nearby[key].walker_key=key
        self.ragdolls=[]
        emergency=[]
        self.status = ''
        nearest_report = 180.
        for key,incident in list(self.incidents.items()):
            incident.advance(age,height)
            responders,carried,loaded=incident.service(age,height)
            distance = math.dist((incident.x,incident.z), observer)
            if incident.status and distance < nearest_report:
                self.status, nearest_report = incident.status, distance
            if loaded and not responders and not incident.fatal and incident.destination:
                self.admissions[key]=incident.destination,age+900.
                self.destinations[key]=getattr(incident,'destination_point',None)
                del self.incidents[key]
                continue
            if loaded and not responders and key not in seen:
                del self.incidents[key]
                continue
            for p in responders:
                if math.dist((p[1],p[3]),observer)>=420:continue
                emergency.append(p)
                if p[0]==60 and wheel_owners is not None:wheel_owners[60,p[1],p[3]]=('medical',key,p[6])
            px,pz=incident.position(incident.joints[0][1])
            if loaded or math.dist((px,pz),observer)>180 or len(self.ragdolls)>=96:continue
            x,y,z=incident.x,incident.base,incident.z
            if carried:
                x+=carried[0]-px;y=carried[1];z+=carried[2]-pz
            emergency.append((key[0],x,y,z,math.degrees(incident.heading),100.+len(self.ragdolls),key[1]))
            self.ragdolls.append(incident.joints)
        poses[:]=poses[:max(0,92-len(emergency))]+emergency[:92] if emergency else poses
        self.people=nearby
        self.phases=phases
