"""Last-block dispatch on loaded streets. Keep the approach through map reloads."""
from bisect import bisect_left
from dataclasses import dataclass
from math import atan2, cos, degrees, dist, floor, inf, radians, sin, sqrt
from pnw.vehicle_impact import Body, blocks_pull


def landing(fault):
    if not fault.clients:return fault.source
    site,point,_,_=fault.clients
    return site.point(.95 if fault.crew%2 else -.95,-2) if site else point


def walking_pose(start,meeting,walked,departing):
    a,b=start
    x,z=meeting
    length=dist(start,meeting)
    t=min(1.,walked/max(.01,length))
    yaw=degrees(atan2(x-a,z-b))+(180 if departing else 0)
    return a+t*(x-a),b+t*(z-b),yaw,1. if walked>=length else 2.+walked*7%12


@dataclass
class Visit:
    route:object
    stop:float
    at:float
    meeting:tuple
    truck:Body|None=None
    walked:float=0.
    blocked:float=0.
    departing:bool=False
    last:float|None=None

    def pose(self,at,ground):
        from pnw.traffic import point
        x,z,h=point(self.route,at,1.8)
        # Pull out of traffic gradually over the last 15 m.
        t=max(0.,1.-abs(at-self.stop)/15.)
        shift=3.25*t*t*(3-2*t)
        x+=cos(h)*shift
        z-=sin(h)*shift
        return Body(x,z,h,0.,0.,0.,2800.,2.95,1.,elevation=ground(x,z))

    def door(self):
        b=self.truck
        return b.x+cos(b.heading)*1.16,b.z-sin(b.heading)*1.16

    def arrived(self):
        return self.at==self.stop and self.walked>=dist(self.door(),self.meeting)

    def move(self,dt,ground,walls,others,signals):
        if self.at==self.stop and (not self.departing or self.walked>0):
            length=dist(self.door(),self.meeting)
            self.walked=max(0.,min(length,self.walked+(-1 if self.departing else 1)*dt*1.55))
            return True
        end=min(self.route[1][-1],self.stop+70.) if self.departing else self.stop
        speed=min(8.,2.5+abs(self.stop-self.at)*.34)
        if signals:
            from pnw.traffic import signal_clearance
            b=self.truck
            gap=signal_clearance(signals,b.x,b.z,b.elevation,b.heading,speed,b.length,0.,0.,inf)
            if gap<end-self.at:
                if gap<.15:return True
                speed=min(speed,sqrt(6.*gap))
        at=min(end,self.at+dt*speed)
        b=self.pose(at,ground)
        if occupied(b,self.truck,others) or any(w.contact(x,z,b.elevation+.65,b.radius)
                                                for x,z in b.discs() for w in walls):
            self.blocked+=dt
            return self.blocked<9.
        self.blocked=0.
        self.at,self.truck=at,b
        return not self.departing or at<end

    def worker(self):
        if self.at!=self.stop:return
        return walking_pose(self.door(),self.meeting,self.walked,self.departing)


@dataclass
class FootVisit:
    """Last few metres on foot when there is no safe curb for the van."""
    start:tuple
    meeting:tuple
    walked:float=0.
    departing:bool=False
    last:float|None=None
    truck=None

    def arrived(self):
        return self.walked>=dist(self.start,self.meeting)

    def move(self,dt,ground,walls,others,signals):
        length=dist(self.start,self.meeting)
        self.walked=min(length,self.walked+(-1 if self.departing else 1)*dt*1.55)
        return self.walked>=0

    def worker(self):
        return walking_pose(self.start,self.meeting,self.walked,self.departing)


def walk_in(fault,ground,walls,others):
    # Follow the frontage, never cut through the building or a parked car.
    site,a,_,b=fault.clients
    x,z=landing(fault)
    if site:dx,dz=site.nz,-site.nx
    else:
        length=max(.01,dist(a,b))
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    nearby=[o for o in others if abs(o.x-x)<o.length+10 and abs(o.z-z)<o.length+10]
    for side in (1,-1):
        y=ground(x,z)
        for i in range(33):
            u,v=x+side*dx*i*.25,z+side*dz*i*.25
            h=ground(u,v)
            if abs(h-y)>.2 or any(w.contact(u,v,h+.45,.32) for w in walls):break
            if any(abs(o.elevation-h)<2 and (u-p)**2+(v-q)**2<(o.radius+.32)**2
                   for o in nearby for p,q in o.discs()):break
            y=h
        else:return FootVisit((u,v),(x,z))


def occupied(b,old,others):
    return any(other is not old and abs(b.x-other.x)<other.length+4 and abs(b.z-other.z)<other.length+4
               and blocks_pull(old,b,other) for other in others)


def approach(traffic,target,ground,walls,others):
    from pnw.road_recovery import verge_clear
    from pnw.street_games import obstructed
    a,b=target
    choices=[]
    for i in range(floor((a-32)/256),floor((a+32)/256)+1):
        for j in range(floor((b-32)/256),floor((b+32)/256)+1):
            cell=i,j
            for key in traffic.by_cell.get(cell,()):
                route=traffic.network[key]
                if route.motorway:continue
                spans,ends,index=route
                for k in index[cell]:
                    x,z,dx,dz,start,count,deck=spans[k]
                    if count>1 or deck not in (None,-1):continue
                    side=(a-x)*dz-(b-z)*dx
                    if not 4.5<=side<=32:continue
                    at=min(ends[k],max(start,start+(a-x)*dx+(b-z)*dz))
                    if at<18 or ends[-1]-at<18:continue
                    first=bisect_left(ends,at-65)
                    last=bisect_left(ends,at+77)
                    if any(s[5]>1 or s[6] not in (None,-1) for s in spans[first:last+1]):continue
                    choices.append((side,key,at))
    for _,key,at in sorted(set(choices))[:8]:
        route=traffic.network[key]
        for shift in (0.,-7.,7.):
            stop=at+shift
            if stop<18 or route[1][-1]-stop<18:continue
            visit=Visit(route,stop,max(.1,stop-58.),target)
            visit.truck=parked=visit.pose(stop,ground)
            gap=dist(visit.door(),target)
            if gap>28 or occupied(parked,None,others):continue
            if not verge_clear(parked,ground,walls) or obstructed(visit.door(),target,gap,ground,walls):continue
            # Check the approach as well as the bay. A clear parking space
            # can still have a parked car or a wall across the pull-in.
            for offset in range(2,16,2):
                probe=visit.pose(stop-offset,ground)
                if occupied(probe,None,others) or any(w.contact(x,z,probe.elevation+.65,probe.radius)
                                                      for x,z in probe.discs() for w in walls):break
            else:
                visit.truck=visit.pose(visit.at,ground)
                if not occupied(visit.truck,None,others):return visit


def advance(v,age,dt,ground,walls,stationary,observer,signals=()):
    from pnw.block_power import active
    faults=active(v)
    runs=v.crew_runs
    if not faults and not runs:return
    traffic=v.traffic
    others=[*stationary,*traffic.bodies.values(),*traffic.wrecks.values()]
    for tow in traffic.tows.values():
        others.extend(t for t in (tow.truck,tow.winch_anchor) if t)
    if traffic.control.cruiser:others.append(traffic.control.cruiser)
    if observer:others.append(observer)
    others.extend(run.truck for run in runs.values() if run.truck)
    # At most one curb search per tick. Never wait indefinitely for a
    # drivable approach on a pedestrian-only or disconnected street.
    for f in faults:
        if f.dispatched or f in runs:continue
        if not traffic.by_cell and age-f.started<2:continue
        f.dispatched=True
        run=approach(traffic,landing(f),ground,walls,others)
        if not run and f.clients:run=walk_in(f,ground,walls,others)
        if run:
            runs[f]=run
            if run.truck:others.append(run.truck)
        break
    for fault,run in tuple(runs.items()):
        run.departing=fault not in faults
        distant=observer and dist((observer.x,observer.z),run.meeting)>500
        # Several simulation polls can precede one traffic frame while
        # walking. Catch up in collision-sized steps, never across a pause.
        elapsed=dt if run.last is None else min(1.5,max(0.,age-run.last))
        run.last=age
        keep=not distant and not (run.departing and run.truck and run.at<run.stop)
        blockers=[b for b in others if b is not run.truck]
        while keep and elapsed>1.e-6:
            step=min(.125,elapsed)
            keep=run.move(step,ground,walls,blockers,signals)
            elapsed-=step
        if not keep:
            del runs[fault]
            continue
        if run.truck:
            others.append(run.truck)
            stationary.append(run.truck)


def truck_lights(packed,x,z,beams,fixtures):
    """Use the closest visible dispatch's fitted chassis, including road grade.

    Work in renderer coordinates. Keep the player beam and share the existing
    four beam / eight fixture limit with traffic and the neighborhood.
    """
    nearest=90.**2
    best=None
    for i in range(0,len(packed),9):
        if packed[i]!=5 or int(packed[i+5])>>14!=3:continue
        r2=(packed[i+1]-x)**2+(packed[i+3]-z)**2
        if r2<nearest:
            best=i
            nearest=r2
    if best is None:return
    _,a,y,b,yaw,flags,_,dx,dz=packed[best:best+9]
    lamps=int(flags)
    sn,cs=sin(radians(yaw)),cos(radians(yaw))
    grade=sn*dx+cs*dz
    if lamps&2:
        from pnw.traffic import beam_pattern
        spread,_=beam_pattern(5,0,radians(yaw),0.)
        if len(beams)<32 or nearest<(beams[-8]-x)**2+(beams[-6]-z)**2:
            beams[24:32]=[a+2.18*sn,y+.76+2.18*grade,b+2.18*cs,.58,sn,cs,grade,spread]
    if nearest>45.**2:return
    def lamp(side,height,along,kind):
        if len(fixtures)>=32:return
        u=cs*side+sn*along
        v=cs*along-sn*side
        fixtures.extend((a+u,y+height+dx*u+dz*v,b+v,kind))
    if lamps&8192:lamp(.94,1.96,-1.48,.75)
    if lamps&12:lamp(0,2.22,.29,-.875)
    if lamps&2:lamp(0,1.06,-2.24,-.9375)
