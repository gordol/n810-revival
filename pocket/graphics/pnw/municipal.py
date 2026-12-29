"""Mapped curb rounds shared by municipal workers and relief drivers."""
from math import cos, sin, dist, degrees, hypot, pi

from pnw.professions import Labor
from pnw.block_jobs import Round, Stop
from pnw.traffic import point
from pnw.local_drives import inferred_seconds, turn_signal, drive, frontages, pose, obstructed

REFUSE,SWEEPER,MAIL=4,5,6


class Chassis:
    """Compact cab-over. Dimensions follow the axles in city_truck."""
    def __init__(self,kind):
        self.sweep=kind==SWEEPER
        self.empty=5800. if self.sweep else 9100.
        self.offset=0.
        self.queued=False
        self.payload=0.
        self.wheelbase=3.43 if self.sweep else 2.96  # tandem centre
        self.mail=kind==MAIL
        self.limit=14. if self.sweep else 21.
        if self.mail:self.empty,self.wheelbase,self.limit=3300.,3.43,24.

    @property
    def mass(self):return self.empty+self.payload

    def steering(self,speed):
        from math import atan2
        lock=.69 if self.sweep else .55
        lateral=3.6 if self.sweep else 3.15
        return self.wheelbase,min(lock,atan2(lateral*self.wheelbase,speed**2))

    def acceleration(self,speed):
        power=89000. if self.sweep else 143000.
        force=min(power/max(abs(speed),1.),self.empty*(1.9 if self.sweep else 1.42))
        return force/self.mass

    def brakes(self):return (5.9 if self.sweep else 5.2)*self.empty/self.mass

    def load(self):
        if self.mail:
            self.payload=max(0.,self.payload-1.)
            return
        self.payload=min(self.payload+(16. if self.sweep else 58.),1200. if self.sweep else 3600.)


def beats(traffic,entries,here,*,reach=150,single=False):
    """Project frontages onto the right side of a continuous surface street."""
    groups={}
    for e in entries:
        if not e.post or dist(e.post,here)>reach:continue
        best=min(frontages(traffic,e.post),default=None)
        if best:
            _,key,at=best
            groups.setdefault(key,[]).append((at,e))
    choices=[]
    for key,rows in groups.items():
        road=traffic.network[key]
        rows.sort(key=lambda row:row[0])
        for i,(at,_) in enumerate(rows if single else rows[:-1]):
            stops=[rows[i]]
            for pos,e in rows[i+1:]:
                if pos-stops[-1][0]>52 or len(stops)==4:break
                if pos-stops[-1][0]>=10:stops.append((pos,e))
            if len(stops)<2 and not single:continue
            end=stops[-1][0]
            if any(s[6] not in (None,-1) or s[5] for s,b in zip(*road[:2]) if b>=at-12 and s[4]<=end+5):continue
            start=point(road,at-10,1.8)[:2]
            choices.append((dist(here,start)-6*len(stops),road,stops))
    return sorted(choices,key=lambda c:c[0])


class Beat(Round):
    def __init__(self,kind,road,rows):
        self.key=self.kind=kind
        self.road=road
        self.rows=rows
        self.at=max(0.,rows[0][0]-10)
        self.truck=None
        self.claimed=False
        self.index=0
        self.cleaned=self.at
        self.guide=self.at
        self.strips=[]
        if kind==SWEEPER:
            at=self.at
            for end,_ in rows:
                if end-at>60:at=end-10
                while end-at>6:
                    at+=4.
                    self.strips.append(at)
                self.strips.append(end)
                at=end
        self.leaves=[]
        for pos in self.strips:
            # Sample once per shift. Sparse gaps, clumps and strays vary with
            # the street coordinate independently of the pickup checkpoints.
            a,b,h=point(road,pos,1.8)
            seed=(round(a*10)*73856093 ^ round(b*10)*19349663)&65535
            side=.86+.45*((seed>>4)&255)/255
            self.leaves.append((pos,a+side*cos(h),b-side*sin(h),h,seed))
        self.hold=0.
        self.last=None
        self.finished=False
        self.departure=None
        self.blocked=0.
        self.retreat=None
        self.idle=0.
        self.remote_since=None
        if kind==MAIL:
            from pnw.neighbors import address
            self.planned=True
            self.letters=[address(e,0) for _,e in rows]
            super().__init__('Mail truck',[Stop(e,'Deliver letters',point(road,d,1.8)[:2]) for d,e in rows],
                             self.estimate())
            return
        refuse=kind==REFUSE
        super().__init__('Garbage truck' if refuse else 'Street sweeping',
                         [Stop(e,'Collect' if refuse else 'Sweep',point(road,d,1.8)[:2]) for d,e in rows],
                         self.estimate())

    def estimate(self):
        # Credit only unfinished addresses, plus driving between those stops.
        rows=self.rows[self.index:]
        if not rows:return None
        minutes=round((rows[-1][0]-rows[0][0])/250)
        if self.kind==MAIL:return Labor('43-5052.00',minutes+4*len(rows))
        if self.kind==REFUSE:return Labor('53-7081.00',minutes+4*len(rows))
        return Labor('47-4051.00',minutes+3*len(rows))

    def remaining(self):
        work=self.estimate()
        return work._replace(floor=self.labor.floor,multiplier=self.labor.multiplier).pay if work else 0

    def destination(self,stop):return stop.site.label or stop.action

    def label(self):
        return f'{self.name} · {len(self.stops)-self.index} left · truck supplied   +${self.remaining()}'

    def ready(self,m,v):return False

    def available(self,v):
        if self.truck is None:
            return self.kind not in v.municipal and not assigned(v,self.kind,self.rows) and can_stage(v,self)
        return (v.municipal.get(self.key) is self and not self.claimed and not self.finished and self.truck in v.parked_cars
                and not self.truck.disabled and not self.truck.parked_motion)

    def spawn(self,v,key=None):
        from pnw.outings import StreetRide
        car=self.truck=StreetRide('car')
        car.service=self.kind
        car.service_name=self.name
        car.chassis=Chassis(self.kind)
        if self.kind==MAIL:
            self.memory=v.street.memory
            car.chassis.payload=float(len(self.rows))
        car.service_target=None
        car.working=False
        car.delivery_goal=None
        car.assist=False
        car.x,car.z,car.heading=point(self.road,self.at,1.8)
        car.chase_heading=car.heading
        car.overhead=True
        v.parked_cars.append(car)
        if key is not None:self.key=key
        v.municipal[self.key]=self

    def dwell(self):
        if self.kind!=MAIL:return 3. if self.claimed else 4.5
        from pnw.mail_service import duration,drop
        return 2*duration(*drop(self))+1.1

    def progress(self):
        pass

    def transfer(self):
        if self.kind==MAIL:
            from pnw.mail_service import advance,SORTED
            advance(self.memory,self.letters[self.index],SORTED)
        self.truck.chassis.load()

    def loaded(self):
        self.transfer()
        self.index+=1
        if not self.claimed:
            self.labor=self.estimate()
            self.pay=self.labor.pay if self.labor else 0
        self.hold=0.
        if self.index==len(self.rows):
            self.abandoned()
            # Don't park the first service truck in the next driver's stop.
            if not self.claimed and not hasattr(self.road,'bends'):
                self.departure=min(self.at+24,self.road[1][-1]-3)
                for seg,end in zip(*self.road[:2]):
                    if end<self.at:continue
                    if seg[4]>=self.departure:break
                    if seg[5] or seg[6] not in (None,-1):
                        self.departure=seg[4]-3
                        break

    def pace(self,end):
        transfer=self.index>0 and end-self.rows[self.index-1][0]>60 and self.at<end-18
        return transfer,8.5 if transfer else 4.2 if self.kind==SWEEPER else 6.

    def infer(self,seconds):
        """Skip the physics scene outside the active area, retaining route and loads."""
        c=self.truck
        if c.disabled or c.parked_motion:
            self.abandoned()
            return
        c.chassis.offset=0.
        self.retreat=None
        while seconds>0 and not self.finished:
            end=self.rows[self.index][0]
            transfer,speed=self.pace(end)
            limit=end-18 if transfer else end
            dt=min(seconds,(limit-self.at)/speed)
            self.at=min(limit,self.at+speed*dt)
            seconds-=dt
            c.speed=speed
            c.working=self.kind==SWEEPER and not transfer
            if self.kind==SWEEPER:self.cleaned=self.at
            if self.at>=end:
                if self.kind in (REFUSE,MAIL):
                    c.x,c.z,c.heading=point(self.road,self.at,1.8)
                    c.speed=0.
                    c.working=True
                    hold=min(self.dwell()-self.hold,seconds)
                    self.hold+=hold
                    self.progress()
                    seconds-=hold
                    if self.hold<self.dwell():break
                    c.working=False
                self.loaded()
        c.x,c.z,c.heading=point(self.road,self.at,1.8)
        c.chase_heading=c.heading

    def give_room(self,dt,ground,walls,others):
        """Back along the approach when a turning vehicle catches our bumper."""
        from pnw.vehicle_impact import blocks_pull
        c=self.truck
        if self.retreat is None:
            if self.blocked<3 or c.chassis.queued:return False
            here=pose(self.road,self.at,ground,offset=c.chassis.offset)
            ahead=pose(self.road,self.at+.06,ground,offset=c.chassis.offset)
            if not any(o.length>1.4 and cos(c.heading-o.heading)<.45 and
                       blocks_pull(here,ahead,o) for o in others):return False
            start=self.rows[self.index-1][0] if self.index else 0.
            self.retreat=max(start,self.at-4.)
        if self.at>self.retreat:
            here=pose(self.road,self.at,ground,offset=c.chassis.offset)
            target=max(self.retreat,self.at-min(.12,dt))
            back=pose(self.road,target,ground,offset=c.chassis.offset)
            if abs(back.elevation-here.elevation)>.42 or obstructed(back,here,walls,others):
                self.retreat=None
                return False
            c.x,c.z,c.heading=back.x,back.z,back.heading
            c.chase_heading=back.heading
            self.at=target
            c.speed=-1.
        else:
            c.speed=0.
            if self.blocked>=10:self.retreat=None
        return True

    def move(self,dt,ground,walls,others,signals):
        if dt<=0:return
        c=self.truck
        if c.disabled or c.parked_motion:
            self.abandoned()
            return
        if self.finished and (self.departure is None or self.at>=self.departure or self.blocked>12):
            self.departure=None
            c.speed=0.
            return
        at=self.departure if self.finished else self.rows[self.index][0]
        if self.kind in (REFUSE,MAIL) and self.at==at:
            c.speed=0.
            self.hold+=dt
            self.progress()
            c.working=True
            if self.hold>=self.dwell():
                c.working=False
                self.loaded()
            return
        transfer,maximum=(True,5.) if self.finished else self.pace(at)
        if self.retreat is not None:
            self.blocked+=dt
            if self.give_room(dt,ground,walls,others):return
            c.speed=0.
        result=drive(self.road,self.at,at,c.speed,maximum,
                     dt,ground,walls,others,signals,chassis=c.chassis)
        c.braking=not result or result[1]<c.speed-.01
        c.signal=turn_signal(self.road,self.at,c.speed)
        if not result:
            c.speed=0.
            c.working=False
            # Signals and queues can take multiple cycles to clear. Reserve
            # abandonment for physical obstructions, not normal traffic waits.
            self.blocked+=dt
            if self.blocked>35 and not c.chassis.queued:self.abandoned()
            elif transfer:self.give_room(dt,ground,walls,others)
            return
        target,speed,b=result
        self.blocked=0.
        c.x,c.z,c.heading=b.x,b.z,b.heading
        c.chase_heading=c.heading
        c.speed=speed
        c.working=self.kind==SWEEPER and not transfer
        self.at=target
        if self.kind==SWEEPER and not self.finished:
            self.cleaned=target
            if target==at:self.loaded()

    def abandoned(self):
        self.departure=None
        self.finished=True
        if not self.claimed:self.truck.speed=0.
        self.truck.working=False
        self.truck.service_target=None

    def update(self,m,v):
        if self.truck is None:self.spawn(v)
        car=self.truck
        if not self.claimed:
            self.claimed=True
            self.retreat=None
            car.service_target=None
            car.signal=0
            car.speed=0.
            car.working=False
            self.hold=0.
            m.stage=self.index
            self.guide=self.at
            # Relief pays only for the outstanding addresses.
            m.pay=self.remaining()
        if car.disabled or (car is not v.road and car not in v.parked_cars):
            return m.finish(v,False)
        dt=min(.2,max(0.,v.age-self.last)) if self.last is not None else 0.
        self.last=v.age
        car.working=False
        if v.road is not car:
            self.hold=0.
            m.target=('Assigned truck',car.x,car.z)
            m.title='E at cab · '+self.name
            return
        stop=self.stops[m.stage]
        end=self.rows[m.stage][0]
        at=next((pos for pos in self.strips if pos>self.cleaned),end)
        a,b,heading=point(self.road,at,1.8)
        destination=self.destination(stop)
        m.target=(destination,a,b)
        # Use a moving lane target on long transfers instead of a bearing
        # through buildings. Keep the actual address for stop validation.
        if m.stage and end-self.rows[m.stage-1][0]>60:
            self.guide=max(self.guide,self.rows[m.stage-1][0])
            while self.guide+6<at:
                u,w,_=point(self.road,self.guide,1.8)
                if hypot(car.x-u,car.z-w)>6:break
                self.guide+=2.
            if self.guide+6<at and hypot(car.x-a,car.z-b)>8:
                m.target=('Drive to '+destination,*point(self.road,self.guide,1.8)[:2])
        car.service_target=m.target
        dx,dz=car.x-a,car.z-b
        aligned=(not car.crossing and getattr(car.bridge_roads,'deck',None) in (None,-1)
                 and cos(car.heading-heading)>.76 and abs(dx*cos(heading)-dz*sin(heading))<1.65)
        close=aligned and hypot(dx,dz)<2.8
        if self.kind in (REFUSE,MAIL):
            car.working=close and abs(car.speed)<.3
            self.hold=self.hold+dt if car.working else 0.
            if car.working:self.progress()
            action=f'Loading {self.hold:.1f}/3 s' if car.working else 'Stop by bin'
            if self.kind==MAIL:
                action=f'{stop.action} · {max(0,self.dwell()-self.hold):.0f}s' if car.working else 'Stop · '+stop.action
            complete=self.hold>=self.dwell()
        else:
            car.working=aligned and hypot(dx,dz)<10 and .44<=car.speed<=5.37
            action='Sweep curb · 1–12 mph'
            if car.working and hypot(dx,dz)<1.8 and dx*sin(heading)+dz*cos(heading)>-.35:self.cleaned=at
            complete=self.cleaned>=end
        if m.target[1:]!=(a,b):action='Follow route'
        m.title=f'{m.stage+1}/{len(self.stops)} {action}'
        if complete:
            self.loaded()
            car.working=False
            m.stage=self.index
            if self.finished:m.finish(v,True)

    def props(self,stage,x,z,ground,room):
        if self.kind==MAIL:
            from pnw.mail_service import handoff
            yield from handoff(self,ground)
            return
        if self.kind==SWEEPER:
            c=self.truck
            for pos,u,w,h,seed in self.leaves:
                if hypot(x-u,z-w)>38:continue
                sn,cs=sin(h),cos(h)
                if pos<=self.cleaned and (not c or not c.working or self.cleaned-pos>3 or
                        hypot(c.x-u,c.z-w)>3 or (c.x-u)*sn+(c.z-w)*cs>=1.35):continue
                cut=0
                if c and c.working and hypot(c.x-u,c.z-w)<4:
                    cut=max(0,min(200,round(50*(2.65+(c.x-u)*sn+(c.z-w)*cs))))
                grade=(ground(u+sn,w+cs)-ground(u-sn,w-cs))*.5
                yield 73,u,ground(u,w)+.021,w,degrees(h),9.5+max(-.25,min(.25,grade)),seed+(cut<<16)
            return
        # A single wheeled cart stays at each stop, including after emptying.
        # During a stop the actual dwell timer drives the entire hydraulic cycle.
        c=self.truck
        for i,(pos,site) in enumerate(self.rows):
            a,b,h=point(self.road,pos,1.8)
            if hypot(x-a,z-b)>65:continue
            u,w=a+2.13*cos(h),b-2.13*sin(h)
            if site.post and dist((u,w),site.post)<1.55:
                u+=1.75*sin(h)
                w+=1.75*cos(h)
            if c and c.working and i==stage:
                phase=min(1.,self.hold/(3. if self.claimed else 4.5))
                reach=max(1.51,(u-c.x)*cos(h)-(w-c.z)*sin(h))
                yield 73,c.x,ground(c.x,c.z)+.05,c.z,degrees(h),31.+phase,reach
            else:
                yield 73,u,ground(u,w)+.02,w,degrees(h),30.,int(i<stage)


def flags(car,age,night=False):
    if not getattr(car,'service',0):return 0
    signal=getattr(car,'signal',0) if age%.78<.39 else 0
    return (car.service<<14 | (8192 if car.working else 0) | signal
            | int(car.braking or abs(car.speed)<.1) | (2 if night and not car.disabled else 0))


def near(v):
    if not v.camera:return
    x,z=v.camera[:2]
    candidates=[]
    for job in v.municipal.values():
        c=job.truck
        if v.career.target and not job.claimed:continue
        gap=hypot(c.x-x,c.z-z)
        if (gap<4.2 and not job.finished and c in v.parked_cars
                and abs(v.walk_height(x,z)-v.parked_level(c))<1.5):
            candidates.append((gap,job))
    if candidates:return min(candidates,key=lambda row:row[0])[1]


def assigned(v,kind,rows):
    labels={site.label for _,site in rows if getattr(site,'label','')}
    return any(getattr(site,'label','') in labels for job in v.municipal.values() if job.kind==kind
               for _,site in job.rows)


def can_stage(v,job):
    """Menu reservations must recheck the live lane at acceptance."""
    x,z=v.camera[:2]
    b=pose(job.road,job.at,v.terrain_height)
    if not 3.5<hypot(x-b.x,z-b.z)<160:return False
    if any(hypot(b.x-a,b.z-d)<12 for a,d,*_ in v.traffic.signals):return False
    others=[o for _,o in v.service_bodies(b.x,b.z,10)]
    others.extend(v.traffic.bodies.values())
    others.extend(v.foot_contacts.people.values())
    return not obstructed(b,None,v.wall_layers,others)


def offers(v):
    if not hasattr(v,'municipal'):return
    for job in v.municipal.values():
        if job.available(v) and dist((job.truck.x,job.truck.z),v.camera[:2])<160:yield job
    if REFUSE in v.municipal and SWEEPER in v.municipal or not v.traffic.network:return
    choices=beats(v.traffic,v.neighborhood.entries,v.camera[:2])
    for kind in (REFUSE,SWEEPER):
        if kind in v.municipal:continue
        for _,road,rows in choices[:12]:
            job=Beat(kind,road,rows)
            if job.available(v):
                yield job
                break


def advance(v,x,z,age,dt,ground,walls,stationary,observer,signals,*,indoors=False):
    """Keep the relief trucks and nearby scheduled runs across tile swaps."""
    from pnw.street_jobs import mayhem_mode
    fleet=v.municipal
    for kind,job in list(fleet.items()):
        c=job.truck
        if indoors and job.kind!=MAIL:continue
        if job.claimed and not job.finished:continue
        if c is v.road:continue
        gap=hypot(c.x-x,c.z-z)
        if c not in v.parked_cars or (job.finished and gap>60):
            if c in v.parked_cars:v.parked_cars.remove(c)
            del fleet[kind]
            continue
        if job.finished and job.departure is None:
            if not hasattr(c,'parked_at'):c.parked_at=age
            continue
        if job.idle>age:continue
        previous=c.x,c.z
        # A pedestrian at the cab can flag down a driver for a legal handoff.
        if (not job.finished and not v.road and gap<4.2 and not mayhem_mode() and not v.career.target
                and abs(v.walk_height(x,z)-v.parked_level(c))<1.5):
            c.speed=0.
            c.working=False
            continue
        elapsed=inferred_seconds(job,gap<=400,age,dt)
        if elapsed:
            job.infer(elapsed)
            if job.finished:continue
        if gap>400:continue
        others=[o for o in stationary if (o.x,o.z)!=previous]
        if observer:others.append(observer)
        others.extend(v.traffic.bodies.values())
        job.move(dt,ground,walls,others,signals)
        for body in stationary:
            if (body.x,body.z)==previous:
                body.x,body.z,body.heading=c.x,c.z,c.heading
                body.elevation=ground(c.x,c.z)
                break
    if indoors:return
    if REFUSE in fleet and SWEEPER in fleet or age<v.next_dispatch or not v.traffic.network or not v.neighborhood:return
    if not getattr(v.neighborhood,'entries',()):return
    v.next_dispatch=age+6.
    choices=beats(v.traffic,v.neighborhood.entries,(x,z))
    occupied=stationary+list(v.traffic.bodies.values())
    if observer:occupied.append(observer)
    for kind in (REFUSE,SWEEPER):
        if kind in fleet:continue
        for _,road,rows in choices[:12]:
            if any(other.road is road for other in fleet.values()) or assigned(v,kind,rows):continue
            job=Beat(kind,road,rows)
            b=pose(road,job.at,ground)
            if v.road and hypot(b.x-x,b.z-z)<max(28.,abs(v.road.speed)*3):continue
            if obstructed(b,None,walls,occupied):continue
            if any(hypot(b.x-a,b.z-d)<12 for a,d,*_ in signals):continue
            job.spawn(v)
            job.idle=age+7
            occupied.append(b)
            stationary.append(b)
            break
