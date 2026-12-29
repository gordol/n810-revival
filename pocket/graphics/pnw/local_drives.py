"""Local and cross-district traffic for shifts and resident commutes."""
from bisect import bisect_left
from math import cos, sin, floor, hypot, inf, remainder, sqrt, tau

from pnw.traffic import point, junction_storage, signal_clearance, vehicle_type, BODY_SIZE, VEHICLE_MASS
from pnw.vehicle_impact import Body, blocks_pull


def frontages(traffic,location,*,both=False):
    """Curb projections on the right side of two-way surface streets."""
    a,b=location
    for i in range(floor((a-32)/256),floor((a+32)/256)+1):
        for j in range(floor((b-32)/256),floor((b+32)/256)+1):
            for key in traffic.by_cell.get((i,j),()):
                road=traffic.network[key]
                if road.motorway or road.multilane or road.center_buffer:continue
                spans,ends,index=road
                for k in index[i,j]:
                    x,z,dx,dz,start,count,deck=spans[k]
                    if count or deck not in (None,-1):continue
                    side=(a-x)*dz-(b-z)*dx
                    if both:side=abs(side)
                    if not 3.3<side<32:continue
                    at=start+(a-x)*dx+(b-z)*dz
                    if not start<=at<=ends[k] or at<13 or at>ends[-1]-6:continue
                    yield side,key,at


def pose(road,at,ground,length=2.8,offset=0.):
    x,z,h=point(road,at,1.8)
    if offset:
        x+=offset*cos(h)
        z-=offset*sin(h)
    return Body(x,z,h,0.,0.,0.,4600. if length>2.5 else 1500.,length,1.,elevation=ground(x,z))


def obstructed(b,old,walls,others):
    return (any(abs(o.x-b.x)<o.length+4 and abs(o.z-b.z)<o.length+4 and blocks_pull(old,b,o)
                for o in others) or
            any(w and w.contact(x,z,b.elevation+.65,b.radius) for x,z in b.discs() for w in walls))


def drive(road,start,end,speed,maximum,dt,ground,walls,others,signals,length=2.8,chassis=None):
    bends=getattr(road,'bends',())
    i=bisect_left(bends,start-9)
    if i<len(bends):maximum=min(maximum,sqrt(9+5*max(0.,bends[i]-start)))
    acceleration=chassis.acceleration(speed) if chassis else 2.
    speed=min(maximum,speed+acceleration*dt,sqrt(6*max(0.,end-start)))
    offset=chassis.offset if chassis else 0.
    old=pose(road,start,ground,length,offset)
    clearance=signal_clearance(signals,old.x,old.z,old.elevation,old.heading,
                               speed,length,0.,0.,inf) if signals else inf
    # Leave a turning gap behind queued traffic. Bumper-to-bumper stops
    # can prevent the lead vehicle rotating into a connecting street.
    sn,cs=sin(old.heading),cos(old.heading)
    margin=0.
    for other in others:
        dx,dz=other.x-old.x,other.z-old.z
        if abs(dx)>36 or abs(dz)>36 or abs(other.elevation-old.elevation)>=2.7:continue
        along=dx*sn+dz*cs
        across=dx*cs-dz*sn
        heading=old.heading-other.heading
        aligned=cos(heading)
        reach=abs(sin(heading))
        width=other.radius*abs(aligned)+other.length*reach
        depth=other.length*abs(aligned)+other.radius*reach
        if along>0 and abs(across)<old.radius+width+.15:
            gap=along-old.length-depth
            if aligned>.85:
                pace=max(0.,other.vx*sn+other.vz*cs)
                if signals and pace<1.:
                    clearance=min(clearance,junction_storage(signals,old.x,old.z,old.elevation,old.heading,length,gap))
                clearance=min(clearance,gap-2.25)
                # Solve for the safe speed including a .75s reaction time.
                # Using the last tick's speed here causes stop/start oscillation.
                buffer=3.*.75
                speed=min(speed,sqrt(buffer**2+pace**2+6.*max(0.,gap-2.25))-buffer)
            elif abs(aligned)<.45 and along<18:
                clearance=min(clearance,gap-1.25)
        # Only borrow the shoulder on a single-lane approach. Check the
        # actual walls and vehicles again at the shifted pose below.
        if chassis and aligned<-.45 and -4.<across+offset<-.55 and -6<along<12:
            edge=.7 if road.multilane else 1.38
            margin=max(margin,min(edge,across+offset+width+old.radius+.32))
    if chassis:chassis.queued=clearance<.05
    speed=min(speed,sqrt(6*max(0.,clearance)))
    target=min(end,start+dt*speed,start+max(0.,clearance))
    if target<=start:return
    if chassis and (margin or offset):
        # Ease back into lane only as fast as free space allows.
        shift=offset+max(-dt*.65,min(dt*.82,margin-offset))
        for side in (shift,offset):
            b=pose(road,target,ground,length,side)
            if abs(b.elevation-old.elevation)<.42 and not obstructed(b,old,walls,others):
                chassis.offset=side
                return target,speed,b
        return
    b=pose(road,target,ground,length)
    if not obstructed(b,old,walls,others):return target,speed,b


def shared_street(traffic,origin,goal):
    """Stay on one directed street. A crossing or a nearby parallel road won't do."""
    starts={key:at for _,key,at in frontages(traffic,origin,both=True)}
    for _,key,end in frontages(traffic,goal,both=True):
        start=starts.get(key)
        if start is None or not 150<end-start<480:continue
        road=traffic.network[key]
        if all(s[6] in (None,-1) and not s[5] for s,b in zip(*road[:2]) if b>=start and s[4]<=end):
            return road,start,end


def turn_signal(road,at,speed):
    # Use the tangent before and after a junction so the signal holds through a turn.
    ahead=min(road[1][-1],at+max(10.,speed*2.5))
    change=remainder(point(road,ahead,1.8)[2]-point(road,max(0.,at-4.),1.8)[2],tau)
    return 4 if change<-.46 else 8 if change>.46 else 0


class Commute:
    def __init__(self,path,age,ground,who=None):
        self.road,self.at,self.end=path
        self.kind=vehicle_type(int(who[:8],16),household=True) if who else 14
        if self.kind==19:self.kind=22  # this trip uses a four-wheel body
        self.length=BODY_SIZE[self.kind][0]
        self.body=pose(self.road,self.at,ground,self.length)
        self.body.mass=VEHICLE_MASS.get(self.kind,1500.)
        self.speed=0.
        self.started=age
        self.remote_since=None
        self.braking=False

    def lamps(self,age,night):
        signal=turn_signal(self.road,self.at,self.speed) if age%.78<.39 else 0
        return int(self.braking or self.speed<.1) | (2 if night else 0) | signal

    def move(self,dt,ground,walls,others,signals):
        if dt<=0:return self.at<self.end
        result=drive(self.road,self.at,self.end,self.speed,9.,dt,ground,walls,others,signals,self.length)
        self.braking=not result or result[1]<self.speed-.01
        if result:
            self.at,self.speed,self.body=result
            self.body.mass=VEHICLE_MASS.get(self.kind,1500.)
        else:self.speed=0.
        self.body.vx=self.speed*sin(self.body.heading)
        self.body.vz=self.speed*cos(self.body.heading)
        return self.at<self.end


def residents(v):
    """Cache the address join for this tile, invalidating on memory changes."""
    from pnw import neighbors
    hood=v.neighborhood
    memory=v.street.memory.locals
    key=tuple((who,row[0]) for who,row in memory.items())
    old=getattr(hood,'motorists',None)
    if old and old[0] is hood.entries and old[1] is hood.doors and old[2]==key:return old[3]
    offices={neighbors.business(d):d for d in hood.doors}
    matched=[]
    for e in hood.entries:
        for level in range(e.floors):
            who=neighbors.address(e,level)
            if who not in memory:continue
            room=offices.get(memory[who][0])
            if room and 180<hypot(room.x-e.x,room.z-e.z)<460:
                matched.append((who,e,room))
    hood.motorists=hood.entries,hood.doors,key,matched
    return matched


def departures(v):
    """Use residents' saved employer and schedule in the advancing clock mode."""
    from pnw import neighbors,opening_hours
    if not v.street.memory.locals:return
    hour=neighbors.hour(v)
    for who,(room,there,back) in getattr(v.neighborhood,'city_routes',{}).items():
        if (who in v.commuters or who not in v.street.memory.locals or
                v.street.memory.locals[who][0]!=neighbors.business(room)):continue
        duration=there[2]/9.+len(there[0].bends)*1.7+2.25
        for start,end in opening_hours.shifts(v,who,room):
            if -2<(start-hour)*30-duration<=0:yield who,there
            if 0<=(hour-end)*30<2:yield who,back
    for who,e,room in residents(v):
        if who in v.commuters:continue
        for start,end in opening_hours.shifts(v,who,room):
            inbound=0<(start-hour)*30<=60
            if not inbound and not 0<=(hour-end)*30<2:continue
            origin,goal=e.post or e.point(0,-2.),room.point(0,-1.)
            if not inbound:origin,goal=goal,origin
            path=shared_street(v.traffic,origin,goal)
            if not path:continue
            _,a,b=path
            until=(start-hour)*30-((b-a)/9+2.25)
            if inbound and not -2<until<=0:continue
            yield who,path


def flat(x,z):return 0.


def inferred_seconds(vehicle,nearby,age,dt):
    """Use game time even when the local physics step is capped at low FPS."""
    if vehicle.remote_since is None:
        if nearby:return 0.
        vehicle.remote_since=age-dt
    # Leave this frame's detailed physics step to the caller on re-entry.
    elapsed=age-vehicle.remote_since-(dt if nearby else 0.)
    if not nearby and 0<=elapsed<1.:return 0.
    vehicle.remote_since=None if nearby else age
    return max(0.,elapsed)


def advance(v,x,z,age,dt,ground,walls,stationary,observer,signals):
    if v.time_mode!=3 or not v.neighborhood:
        v.commuters.clear()
        return
    if not v.commuters and age<v.next_commute:return
    def obstacles():
        result=list(v.traffic.bodies.values())
        if observer:result.append(observer)
        return result
    others=None
    active=[]
    for who,trip in list(v.commuters.items()):
        nearby=hypot(trip.body.x-x,trip.body.z-z)<480
        elapsed=inferred_seconds(trip,nearby,age,dt)
        if elapsed:
            trip.at=min(trip.end,trip.at+9.*elapsed)
            trip.speed=9.
            body=trip.body
            body.x,body.z,body.heading=point(trip.road,trip.at,1.8)
            if nearby:body.elevation=ground(body.x,body.z)
        arrived=trip.at>=trip.end or not 0<=age-trip.started<trip.end/5+100
        if nearby and not arrived:
            if others is None:others=obstacles()
            arrived=not trip.move(dt,ground,walls,stationary+others+
                                  [t.body for t in v.commuters.values() if t is not trip],signals)
        if arrived:del v.commuters[who]
        elif nearby:active.append(trip.body)
    stationary.extend(active)
    capacity=14 if getattr(getattr(v,"quality",None),"high",False) else 8
    if age<v.next_commute or len(v.commuters)>=capacity:return
    v.next_commute=age+1.
    for who,path in departures(v):
        a,b,_=point(path[0],path[1],1.8)
        nearby=hypot(a-x,b-z)<480
        trip=Commute(path,age,ground if nearby else flat,who)
        if nearby:
            if others is None:others=obstacles()
            if obstructed(trip.body,None,walls,stationary+others):continue
        v.commuters[who]=trip
        if nearby:stationary.append(trip.body)
        if len(v.commuters)>=capacity:break
