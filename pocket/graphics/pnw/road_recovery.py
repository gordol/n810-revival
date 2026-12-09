"""Clear obstructions on the mapped road where the vehicle stopped."""
import math

from pnw.seattle_places import service_frontage
from pnw.vehicle_impact import Body,contact


def stage_test_car(truck, bridges, now):
    """Stage a disabled sedan behind the player's lift for a supervised pickup."""
    from copy import copy
    from pnw.outings import StreetRide
    from pnw.player_winch import end_point
    from pnw.traffic import BODY_SIZE

    car = StreetRide('car')
    car.actor_kind = 14
    car.heading = truck.heading
    car.x, car.z = end_point(truck, -(2.75 + BODY_SIZE[car.actor_kind][0] + 3.))
    car.bridge_roads = copy(bridges)
    car.damage = .65
    car.parked_at = now
    return car


def clear_lane(car,length,now,dt,ground,traffic,walls,*,elevation=None):
    bridges=getattr(car,'bridge_roads',None)
    if getattr(car,'garage_slot',None) is not None:return None
    job=getattr(car,'recovery',None)
    if job is None:
        if now-getattr(car,'parked_at',now)<25:return None
        sn,cs=math.sin(car.heading),math.cos(car.heading)
        # Require a stopped driver facing this obstruction on the same level.
        y=ground(car.x,car.z) if elevation is None else elevation
        if not any(0<(car.x-b.x)*math.sin(b.heading)+(car.z-b.z)*math.cos(b.heading)<length+14
                   and abs((car.x-b.x)*math.cos(b.heading)-(car.z-b.z)*math.sin(b.heading))<2.
                   and abs(b.elevation-y)<2. and math.hypot(b.vx,b.vz)<.6 for b in traffic):return None
        if bridges and bridges.deck is not None:
            car.needs_tow=True
            return None
        ahead=car.x+sn*(length+9),car.z+cs*(length+9)
        curb,(nx,nz)=service_frontage(ahead)
        goal=curb[0]-1.05*nx,curb[1]-1.05*nz
        if curb==ahead or math.dist(goal,ahead)>14 or abs(ground(*goal)-y)>4:
            car.needs_tow=True
            return None
        car.recovery=(now,(car.x,car.z),goal)
        job=car.recovery
    start,origin,goal=job
    if now-start<4:
        t=(now-start)/4
        dx,dz=math.sin(car.heading),math.cos(car.heading)
        door=origin[0]-1.45*dz,origin[1]+1.45*dx
        x,z=goal[0]+(door[0]-goal[0])*t,goal[1]+(door[1]-goal[1])*t
        return (0,x,ground(x,z),z,math.degrees(math.atan2(door[0]-goal[0],door[1]-goal[1])),
                (t*math.dist(goal,door)*12/1.35)%12,8190)
    dx,dz=goal[0]-car.x,goal[1]-car.z
    remaining=math.hypot(dx,dz)
    if remaining<.15:
        car.recovery=None
        car.parked_at=now
        return None
    fraction=min(1.,dt*2.2/remaining)
    x,z=car.x+dx*fraction,car.z+dz*fraction
    angle=math.atan2(dx,dz)
    heading=car.heading+max(-dt*.55,min(dt*.55,math.remainder(angle-car.heading,math.tau)))
    probe=Body(x,z,heading,0,0,0,1500,length,.95,elevation=ground(x,z))
    if any(abs(b.elevation-probe.elevation)<2. and contact(probe,b) for b in traffic):return None
    if any(w.contact(u,v,probe.elevation+.65,probe.radius) for u,v in probe.discs() for w in walls):
        car.recovery=None
        car.needs_tow=True
        return None
    car.x,car.z,car.heading=x,z,heading
    return None


class Tow:
    """Back up to the disabled car, hook it, then haul it along its mapped lane."""
    def __init__(self,route,station,lane,direction,network,by_cell,wreck):
        from pnw.traffic import next_road
        # An impact can push the recorded station beyond the last mapped segment.
        station=max(0.,min(station,route[1][-1]))
        first,origin_station=route,station
        self.legs=[]
        self.length=0.
        seen=set()
        while direction not in seen and self.length<1200.:
            seen.add(direction)
            run=min(1200.-self.length,route[1][-1]-station)
            if run>0:
                self.legs.append((self.length,route,station,1.))
                self.length+=run
            onward=next_road(direction,route,network,by_cell=by_cell)
            if not onward:break
            direction,station=onward
            route=network[direction]
        self.lane=lane
        self.hitch=2.75+wreck.length
        # At a dead end the recovery truck can take the disabled car back
        # along the same pavement. Do not leave the job waiting for more road.
        if self.length<self.hitch+8. and origin_station>self.length:
            self.legs=[(0.,first,origin_station,-1.)]
            self.length=min(1200.,origin_station)
        self.reverse_approach=None
        if self.legs and self.legs[0][3]>0 and origin_station>self.hitch+8.:
            self.reverse_approach=([(0.,first,origin_station,-1.)],min(1200.,origin_station))
        self.station=min(self.length,self.hitch+25.)
        self.blocked_time=0.
        self.back_to=None
        self.loading=0.
        self.hauling=False
        self.origin=wreck.x,wreck.z,wreck.heading
        self.driver=None
        self.truck=None
        self.pickup_space=[]
        self.drop=None
        self.staging_delay=0.

    def sample(self,at):
        from bisect import bisect_left
        from pnw.traffic import lane_offset,point
        for start,route,entry,sign in reversed(self.legs):
            if at>=start:break
        station=max(0.,min(route[1][-1],entry+sign*(at-start)))
        x,z,angle=point(route,station,lane_offset(self.lane))
        if sign<0:angle+=math.pi
        if self.hauling and self.drop:
            stop,offset=self.drop
            t=min(1.,max(0.,(at-stop+16.)/16.))
            x+=math.cos(angle)*offset*t*t*(3.-2.*t)
            z-=math.sin(angle)*offset*t*t*(3.-2.*t)
        return x,z,angle,route[0][bisect_left(route[1],station)][6]

    def follow_driver(self,wreck,height):
        # Pull along the line between the lift and the wreck. Either end
        # can be hooked, including when the truck reverses with its load.
        driver=self.driver
        lift_x=driver.x-2.75*math.sin(driver.heading)
        lift_z=driver.z-2.75*math.cos(driver.heading)
        dx,dz=lift_x-wreck.x,lift_z-wreck.z
        gap=math.hypot(dx,dz)
        travel=math.dist(self.last_lift,(lift_x,lift_z))
        self.last_lift=(lift_x,lift_z)
        if gap>.001 and travel:
            change=max(-travel,min(travel,gap-wreck.length))
            wreck.x+=change*dx/gap
            wreck.z+=change*dz/gap
            angle=math.atan2(dx,dz)+self.hook_angle
            turn=math.remainder(angle-wreck.heading,math.tau)
            limit=travel/max(1.,wreck.length)
            wreck.heading+=max(-limit,min(limit,turn))
            deck=driver.bridge_roads.deck if driver.bridge_roads else None
            wreck.elevation=height(wreck.x,wreck.z,driver.heading,deck) if height else wreck.elevation
            wreck.deck,wreck.lane_heading=deck,driver.heading
            wreck.support_position=(wreck.x,wreck.z)

    def step(self,wreck,dt,height,blocked):
        if self.driver:
            self.follow_driver(wreck,height)
            return False
        if self.length<=self.hitch:return False
        def truck_at(station):
            x,z,h,deck=self.sample(station)
            y=height(x,z,h,deck) if height else wreck.elevation
            truck=Body(x,z,h,0,0,0,3100,2.6,1.05,elevation=y)
            truck.deck=deck
            return truck
        if self.truck is None:
            # Stage on the wreck's side of a queue. A free space beyond a
            # stopped car is useless if the truck cannot reverse to the hook.
            self.staging_delay-=dt
            if self.staging_delay>0:return False
            self.staging_delay=1.
            route=self.legs[0][1]
            from bisect import bisect_left
            count=route[0][bisect_left(route[1],self.legs[0][2])][5]
            original=self.lane
            forward=self.legs,self.length
            approaches=[forward]
            if self.reverse_approach:approaches.append(self.reverse_approach)
            for self.legs,self.length in approaches:
                for lane in dict.fromkeys((original,*range(max(1,count)))):
                    self.lane=lane
                    probe=truck_at(self.hitch)
                    if blocked(probe):continue
                    at=self.hitch
                    approach=[(at,probe)]
                    stage=min(self.length,self.hitch+8.)
                    while at<stage:
                        ahead=min(stage,at+1.5)
                        candidate=truck_at(ahead)
                        if blocked(candidate):break
                        at,probe=ahead,candidate
                        approach.append((at,probe))
                    # Check there is room to pull away after the hook catches.
                    # Where oncoming traffic is nose-to-nose, stage at the
                    # other bumper and haul back along the occupied pavement.
                    if at<min(self.length,self.hitch+6.):continue
                    self.pickup_space=approach
                    self.station,self.truck=at,probe
                    break
                if self.truck is not None:break
            if self.truck is None:
                self.legs,self.length=forward
                self.lane=original
                return False
        at=self.station
        if self.back_to is not None:at=max(self.back_to,at-dt*2.5)
        elif self.hauling:at=min(self.length,at+dt*6.)
        elif at>self.hitch:at=max(self.hitch,at-dt*3.)
        truck=truck_at(at)
        if blocked(truck):
            self.blocked_time+=dt
            if self.hauling and self.drop is None and self.back_to is None and self.blocked_time>=5.:
                _,first,origin,sign=self.legs[0]
                to_end=origin if sign>0 else first[1][-1]-origin
                # A short approach can be cleared by backing the coupled vehicles
                # to its mapped end if the forward escape has filled with traffic.
                if self.station-self.hitch+to_end<=120.:self.back_to=self.hitch-to_end
            return False
        self.blocked_time=0.
        if not self.hauling and at==self.hitch:
            self.loading+=dt
            self.hauling=self.loading>=3.
            if self.hauling:
                self.hook_angle=math.pi if math.cos(wreck.heading-truck.heading)<0. else 0.
                self.origin=wreck.x,wreck.z,wreck.heading
        if self.hauling:
            distance=at-self.hitch
            x,z,h,deck=self.sample(distance)
            # Take up the cable smoothly even when the impact left the car across its lane.
            t=max(0.,1.-abs(distance)/8.)
            ox,oz,oh=self.origin
            sx,sz,_,_=self.sample(0.)
            x,z=x+t*(ox-sx),z+t*(oz-sz)
            target=h+self.hook_angle
            angle=target+t*math.remainder(oh-target,math.tau)
            level=height(x,z,h,deck) if height else truck.elevation
            if self.back_to is not None and blocked(Body(x,z,angle,0.,0.,0.,wreck.mass,wreck.length,wreck.radius,elevation=level)):
                return False
            wreck.x,wreck.z=x,z
            wreck.heading+=math.remainder(angle-wreck.heading,math.tau)
            wreck.deck,wreck.lane_heading=deck,h
            wreck.elevation=level
            wreck.support_position=(wreck.x,wreck.z)
        # Keep the checked backing path clear until the truck reaches the hook.
        while self.pickup_space and (self.hauling or self.pickup_space[-1][0]>=at):
            self.pickup_space.pop()
        self.truck=truck
        self.station=at
        return self.hauling and (at>=self.length or at==self.back_to)


def parked_dispatch(car,body,traffic,height):
    """Find the occupied lane on the parked vehicle's own road level."""
    from pnw.traffic import lane_offset,point
    cell=math.floor(car.x/256),math.floor(car.z/256)
    candidates=[]
    occupied=getattr(car,'deck',getattr(getattr(car,'bridge_roads',None),'deck',None))
    for direction in traffic.by_cell.get(cell,()):
        route=traffic.network[direction]
        for j in route[2].get(cell,()):
            ax,az,dx,dz,start,count,deck=route[0][j]
            if deck is not None and deck!=(-1 if occupied is None else occupied):continue
            at=max(start,min(route[1][j],start+(car.x-ax)*dx+(car.z-az)*dz))
            for lane in range(max(1,count)):
                x,z,h=point(route,at,lane_offset(lane))
                gap=math.hypot(x-car.x,z-car.z)
                if gap>5. or abs(height(x,z,h,deck)-body.elevation)>2.:continue
                candidates.append((gap+2*(1.-math.cos(h-car.heading)),direction,at,lane))
    if not candidates:return None
    _,direction,at,lane=min(candidates)
    return Tow(traffic.network[direction],at,lane,direction,traffic.network,traffic.by_cell,body)


def drop_at_shoulder(tow,body,ground,bridges,walls):
    """Choose a reachable shoulder or tunnel bay and steer into it over the last 16 m."""
    from pnw.regional_roads import nearby
    for stop in range(28,int(tow.length-tow.hitch),12):
        x,z,h,deck=tow.sample(stop)
        nx,nz=math.cos(h),-math.sin(h)
        if deck is not None and deck>=0:
            spans=bridges.regional_spans.get(deck,()) if bridges else ()
            if not spans or spans[0][1]!='tunnel':continue
            span=min((s for s in bridges.cells.get((math.floor(x/32),math.floor(z/32)),()) if s[0]==deck),
                     key=lambda s:math.dist(s[3],(x,z)),default=None)
            if not span:continue
            ax,az=span[3]
            bx,bz=span[4]
            outward=((x-ax)*(bz-az)-(z-az)*(bx-ax))/span[5]
            sign=1 if (bz-az)*nx-(bx-ax)*nz>=0 else -1
            offset=sign*(span[2]+1.35-outward)
            # The whole truck and disabled car must fit in the widened bay.
            if not all(bridges.on_footprint(deck,x+side*nx-along*nz,z+side*nz+along*nx)
                       for side in (offset-.95,offset+.95) for along in (-body.length,tow.hitch+3.)):continue
        else:
            # Find the right pavement edge along the normal to this lane.
            edges=[]
            for ax,az,dx,dz,length2,width in nearby(x,z,1.):
                length=math.sqrt(length2)
                if not length or abs(dx*nx+dz*nz)>.2*length:continue
                t=((x-ax)*dx+(z-az)*dz)/length2
                if not 0<=t<=1:continue
                lateral=(x-ax-t*dx)*nx+(z-az-t*dz)*nz
                if abs(lateral)<=width:edges.append(width-lateral+body.radius+.4)
            if not edges:continue
            offset=max(edges)
            if offset>12 or abs(ground(x+offset*nx,z+offset*nz)-ground(x,z))>1.:continue
        # Check the approach and the far end, including the truck's front.
        clear=True
        for along in range(-16,math.ceil(tow.hitch+3.),2):
            u,v,angle,surface=tow.sample(stop+along)
            if surface!=deck:
                clear=False
                break
            side=offset*min(1.,(along+16)/16.)
            u+=side*math.cos(angle)
            v-=side*math.sin(angle)
            level=ground(u,v)
            if deck is not None and deck>=0:level=bridges.lane_height(u,v,angle,level,deck)
            if any(w.contact(u,v,level+.65,body.radius) for w in walls):
                clear=False
                break
        if clear:
            tow.drop=(stop,offset)
            tow.length=stop+tow.hitch
            return True
    return False


def recover_parked(car,body,traffic,now,dt,height,ground,walls,stationary,observer):
    if now-car.parked_at<12. or now<getattr(car,'tow_retry',0.):return None
    tow=getattr(car,'tow_job',None)
    if tow is None:
        tow=parked_dispatch(car,body,traffic,height)
        if not tow:
            car.tow_retry=now+3.
            return None
        car.recovery=None
        car.tow_job=tow
    def blocked(truck):
        others=(*traffic.bodies.values(),*traffic.wrecks.values(),*stationary,observer)
        return any(b is not None and b is not body and abs(b.elevation-truck.elevation)<2.7 and
                   contact(truck,b) for b in others)
    staging=tow.truck is None
    finished=tow.step(body,dt,height,blocked)
    if staging and tow.truck:drop_at_shoulder(tow,body,ground,car.bridge_roads,walls)
    car.x,car.z,car.heading=body.x,body.z,body.heading
    if car.bridge_roads and hasattr(body,'deck'):
        car.bridge_roads.deck=body.deck if body.deck is not None and body.deck>=0 else None
        car.bridge_roads.last_position=(body.x,body.z)
        car.bridge_roads.last_height=body.elevation
    if finished:
        car.tow_job=None
        car.recovered=True
        return None
    return tow.truck
