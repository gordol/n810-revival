"""Player-operated rear lift and portable winch cable."""
import math
from copy import copy

from pnw.traffic import vehicle_type,vehicle_paint
from pnw.vehicle_impact import Body,contact


def end_point(car,offset):
    return car.x+offset*math.sin(car.heading),car.z+offset*math.cos(car.heading)


def targets(view,truck,x,z,level):
    for car,body in view.service_bodies(x,z,10.):
        if car is truck or abs(level-body.elevation)>1.5:continue
        if car is None:continue  # Dispatched trucks still belong to their incident.
        job=getattr(car,'tow_job',None)
        if (job and (job.truck or job.driver)) or abs(car.speed)>.35:continue
        yield car,None,body,car.actor_kind
    for pool in (view.traffic.wrecks,view.traffic.bodies):
        for key,b in pool.items():
            if abs(level-b.elevation)>1.5 or math.hypot(b.vx,b.vz)>.35:continue
            job=view.traffic.tows.get(key)
            if job and (job.truck or job.driver):continue
            if math.hypot(x-b.x,z-b.z)<=b.length+3.:
                yield None,key,b,vehicle_type(key[0]+key[2])


def blocks_pull(current, proposed, other):
    if abs(other.elevation-proposed.elevation)>=2.7:return False
    hit=contact(proposed,other)
    if not hit:return False
    # A disabled car may already be touching the vehicle behind it.
    old=contact(current,other) if abs(other.elevation-current.elevation)<2.7 else None
    return old is None or hit[0]>=old[0]


class PlayerWinch:
    reach=18.

    def __init__(self,truck):
        self.truck=truck
        self.load=None
        self.carrying=False
        self.reeling=False
        self.offset=0.
        self.slack=0.

    @property
    def lift(self):
        return end_point(self.truck,-2.75)

    def attach(self,view,x,z,level,from_cab,target=None):
        best=None
        lift=self.lift
        for car,key,body,kind in targets(view,self.truck,x,z,level):
            if target is not None and car is not target:continue
            for offset in (-body.length,body.length):
                end=end_point(body,offset)
                gap=math.dist(end,(x,z))
                if gap>(1.65 if from_cab else 2.1) or math.dist(lift,end)>self.reach:continue
                if from_cab:
                    along=(body.x-lift[0])*math.sin(self.truck.heading)+(body.z-lift[1])*math.cos(self.truck.heading)
                    if along>-.25:continue
                if best is None or gap<best[0]:best=(gap,car,key,body,kind,offset,end)
        if best is None:return False
        _,car,key,b,kind,offset,end=best
        # Check the line itself as well as the two endpoints at a stacked crossing.
        if not self.clear_line(view,end,b.elevation+.55):return False
        if car is None:
            from pnw.outings import StreetRide
            car=StreetRide('sports-car')
            car.x,car.z,car.heading,car.chase_heading=b.x,b.z,b.heading,b.heading
            car.actor_kind,car.paint,car.damage=kind,vehicle_paint(key[0]+key[2]),b.damage
            car.bridge_roads=copy(self.truck.bridge_roads)
            if car.bridge_roads:
                deck=getattr(b,'deck',car.bridge_roads.deck)
                car.bridge_roads.deck=deck if deck is not None and deck>=0 else None
                car.bridge_roads.last_height=b.elevation
                car.bridge_roads.last_position=(b.x,b.z)
            view.traffic.take(key,b)
            view.parked_cars.append(car)
        slot=getattr(car,'garage_slot',None)
        if slot is not None:
            view.garage_taken.add(slot)
            car.garage_slot=None
        car.recovery=car.tow_job=None
        car.parked_at=view.age
        self.load,self.offset=car,offset
        self.slack=math.dist(lift,end)
        self.reeling=from_cab
        self.carrying=False
        return True

    def clear_line(self,view,end,end_y):
        lift=self.lift
        level=view.parked_level(self.truck)+.75
        count=max(1,math.ceil(math.dist(lift,end)/.4))
        for i in range(1,count):
            t=i/count
            x,z=(a+(b-a)*t for a,b in zip(lift,end))
            y=level+(end_y-level)*t
            if any(w and w.contact(x,z,y,.25) for w in (view.street_walls,view.nearby_walls)):return False
        return True

    def release(self,now):
        if self.load:self.load.parked_at=now
        self.load=None
        self.carrying=self.reeling=False

    def advance(self,view,dt):
        car=self.load
        if not car or dt<=0:return
        x,z=self.lift
        available=self.slack
        if self.reeling:self.slack=max(.25,self.slack-2.*dt)
        dx,dz=x-car.x,z-car.z
        gap=math.hypot(dx,dz)
        if gap<.001:return
        angle=math.atan2(dx,dz)+(math.pi if self.offset<0 else 0.)
        hx,hz=end_point(car,self.offset)
        length=math.hypot(x-hx,z-hz)
        if length>self.reach:
            self.release(view.age)
            view.photo_hint='Cable released at full length'
            view.hint_until=view.age+2.
            return
        tension=length-self.slack
        if tension<.005:return
        # Small swept steps keep the load behind a moving truck and let a wall stop the pull.
        distance=min(tension,max(2.,abs(self.truck.speed)+2.)*dt)
        steps=max(1,math.ceil(distance/.3))
        for _ in range(steps):
            travel=distance/steps
            turn=math.remainder(angle-car.heading,math.tau)
            heading=car.heading+max(-travel/abs(self.offset),min(travel/abs(self.offset),turn))
            probe=Body(car.x,car.z,heading,0,0,0,1500,abs(self.offset),.95)
            tx,tz=end_point(probe,self.offset)
            ex,ez=x-tx,z-tz
            run=max(.001,math.hypot(ex,ez))
            probe.x+=travel*ex/run
            probe.z+=travel*ez/run
            u,v=probe.x,probe.z
            floor=view.parked_level(car)
            roads=car.bridge_roads
            bed=view.terrain_height(u,v)
            height=roads.sample(u,v,bed) if roads else bed
            blocked=abs(height-floor)>.5 or any(
                w and w.contact(px,pz,height+.65,probe.radius)
                for px,pz in probe.discs() for w in (view.street_walls,view.nearby_walls))
            if not blocked:
                others=(b for other,b in view.service_bodies(u,v,probe.length+2.)
                        if other is not car and other is not self.truck)
                current=Body(car.x,car.z,car.heading,0,0,0,1500,probe.length,probe.radius,elevation=floor)
                probe.elevation=height
                blocked=any(blocks_pull(current,probe,b)
                            for bodies in (others,view.traffic.bodies.values(),view.traffic.wrecks.values())
                            for b in bodies)
            if blocked:
                # The drum can only take up cable the load actually yielded.
                # Leave the motor engaged so a passing vehicle can clear the pull.
                hook=end_point(car,self.offset)
                separation=math.dist((x,z),hook)
                self.slack=min(available,separation)
                outward=(x-hook[0])*math.sin(self.truck.heading)+(z-hook[1])*math.cos(self.truck.heading)
                if separation>available and outward*self.truck.speed>0:
                    self.truck.speed=0.
                    self.truck.cruise=False
                view.photo_hint='Winch waiting for clearance'
                view.hint_until=view.age+2.
                return
            car.x,car.z,car.heading=u,v,heading
            if roads:roads.sample(u,v,bed,update=True)
