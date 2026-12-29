"""Shared workstations for neighborhood staff and paid shifts."""
from dataclasses import dataclass
from pnw.professions import Labor
import math
from pnw.block_jobs import Round,Stop,collection_point


@dataclass(frozen=True)
class Shift:
    role:str
    places:tuple
    steps:tuple
    labor:Labor
    carry:bool=False


# Positions are fractions of the usable counter span, in street-facing order.
# A step references a real fixture in Room.render. The same itinerary drives
# the worker while the player is visiting, even with no mission accepted.
POST=('warehouse','post_office')
CLEAN=('cleaners','laundry')
SHIFTS=(
    Shift('Parcel sorter',('warehouse',),((-1,'Scan incoming'),(1,'Weigh parcel'),(0,'Seal carton'),(-1,'Sort to dispatch')),Labor('43-5053.00',30)),
    Shift('Robot technician',('warehouse',),((1,'Read fault'),(-1,'Collect drive belt'),(0,'Refit sorter'),(1,'Test rollers')),Labor('49-9041.00',90)),
    Shift('Laundry attendant',CLEAN,((-1,'Tag garments'),(1,'Run washer'),(0,'Fold and wrap')),Labor('51-6011.00',45)),
    Shift('Parcel driver',POST,((0,'Collect manifest'),(-1,'Pick up carton')),Labor('53-3033.00',40),True),
    Shift('Dry cleaning delivery',CLEAN,((1,'Check ticket'),(0,'Collect order')),Labor('53-3031.00',30),True),
)


def station(room,side):
    return collection_point(room,room.point(side*(room.width-.67),2.90),side)


def shifts(room):
    return tuple(s for s in SHIFTS if room.kind in s.places and room.width>=2.1)


def station_index(age,identity,count):
    return int((age+identity%37)//10)%count


def worker(room,age,ground,identity):
    """Visit the same stations as a paid shift. Spend the spare time working."""
    from pnw import service_work,counter_trades,workrooms
    if room.width<2.1:return
    if room.form=='mall':
        from pnw.mall import counters
        points=[room.point(u,d+.66) for u,d,*_ in counters(room)]
        # Stay behind the collection desk rather than cutting through kiosks.
        x,z=points[-1]
        return 0,x,room.floor(ground,x,z),z,math.degrees(math.atan2(room.nx,room.nz)),12.5,identity
    if workrooms.fitted(room):return workrooms.employee(room,age,ground,identity)
    counter=counter_trades.ticket(room)
    if counter:
        points=[counter_trades.station(room,side) for side,_ in counter.steps]
    elif room.kind in ('office','farm','factory'):
        # Most of the minute at the assigned desk, then collect a printout
        # and hand it over at the other terminal.
        side=1 if identity%2 else -1
        points=[room.point(i*.44*room.width,2.9) for i in (side,side,side,side,0,-side)]
    elif room.kind=='school':
        sides=(0,-1,1,0) if identity%2 else (0,1,-1,0)
        points=[room.point(i*.44*room.width,2.9) for i in sides]
    elif room.kind in service_work.PLACES:
        points=service_work.stations(room,identity)
    else:
        jobs=shifts(room)
        if not jobs:return
        job=jobs[identity%len(jobs)]
        points=[station(room,side) for side,_ in job.steps]
    clock=age+identity%37
    slot=station_index(age,identity,len(points))
    a,b=points[slot],points[(slot+1)%len(points)]
    time_left=(10.-clock%10)*1.12
    if room.front_desk and room.kind in service_work.DINING:
        # Round the end of the till between the table and the back bench.
        # Corners are waypoints, not extra ten-second workstations.
        u,d=room.local(*a)
        v,e=room.local(*b)
        if (d<2.4)!=(e<2.4):
            corner=room.point(u if d<2.4 else v,2.9)
            last=math.dist(corner,b)
            if time_left<last:a=corner
            else:
                time_left-=last
                b=corner
    length=math.dist(a,b)
    remaining=max(0.,length-time_left)
    t=remaining/length if length else 0.
    x,z=a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
    heading=math.atan2(b[0]-a[0],b[1]-a[1]) if t else math.atan2(-room.nx,-room.nz)
    if room.front_desk and not t and abs(room.local(x,z)[0])<.1:heading+=math.pi
    return 0,x,room.floor(ground,x,z),z,math.degrees(heading),remaining*9%12 if t else 12.5,identity


class Utility(Round):
    def available(self,v):
        from pnw.street_jobs import mayhem_mode
        from pnw import block_power
        return self.name!='AI blackout' or (mayhem_mode() and
                block_power.can_trip(v,(self.employer.x,self.employer.z)))

    def work(self,m,v):
        if v.career.mission is not m:return False
        if not self.available(v):
            m.finish(v,False)
            v.photo_hint='Dispatch closed · no payout'
            return True
        return super().work(m,v)

    def completed(self,v):
        from pnw import block_power
        room=self.employer
        if self.name=='AI blackout':
            block_power.trip(v,room.x,room.z,ai=True,cause='damage')
            return 'Local AI offline' if block_power.offline(v,room.x,room.z) else 'Backup power active'
        if block_power.dark(v,room.x,room.z):
            block_power.restore_at(v,room.x,room.z)
            if block_power.dark(v,room.x,room.z):return 'Repair confirmed · another outage remains'
            return 'Block power restored'
        return 'Service checked'


class Training(Round):
    def completed(self,v):
        if v.career.repair_certificate:return ''
        v.career.repair_certificate=True
        return 'Repair certificate earned'


def offers(v,rooms,homes):
    from pnw import neighbors
    here=v.camera[:2]
    from pnw import service_work
    from pnw.opening_hours import interruption
    rooms=[r for r in rooms if not interruption(v,r)]
    from pnw.counter_trades import CounterShift,ticket as counter_ticket
    from pnw import workrooms
    counters={}
    for room in rooms:
        if (counter_ticket(room) or workrooms.fitted(room)) and (room.kind not in counters or
                math.dist(here,(room.x,room.z))<math.dist(here,(counters[room.kind].x,counters[room.kind].z))):
            counters[room.kind]=room
    for room in counters.values():
        if workrooms.fitted(room):
            yield workrooms.JOBS[room.kind](v,room)
            if room.kind=='post_office' and room.depth>=9:
                yield workrooms.BoxClerk(v,room)
                from pnw.block_jobs import carrier,Collection
                from pnw.mail_service import POSTED,BRANCH
                addresses={neighbors.address(e,0):e for e in homes}
                for to,(sender,state) in v.street.memory.letters.items():
                    if state==BRANCH and to in addresses:
                        yield workrooms.LetterSort(v,room,to,addresses[to])
                        break
                for to,(sender,state) in v.street.memory.letters.items():
                    if state==POSTED and sender in addresses:
                        yield Collection(room,to,addresses[sender])
                        break
                route=carrier(room,homes)
                if route:yield route
            if room.kind=='library' and homes:
                home=min(homes,key=lambda e:math.dist(e.post,(room.x,room.z)))
                who=neighbors.address(home,0)
                yield Round('Book delivery to '+neighbors.resident(who).name,
                            [Stop(room,'Pick up library hold',workrooms.stand(room,'Returns')),
                             Stop(home,'Deliver book',home.point(0,.82))],Labor('43-5021.00',18),room)
        else:yield CounterShift(room)
    from pnw.repair_bay import LiftShift
    bays=[r for r in rooms if getattr(r,'service_bay',False)]
    if bays:
        bay=min(bays,key=lambda r:math.dist(here,(r.x,r.z)))
        for name in LiftShift.orders:
            shift=LiftShift(bay,name)
            if shift.available(v):yield shift
    from pnw.emergency_room import ward_jobs
    offered=set()
    for hospital in sorted((r for r in rooms if getattr(r,'form','')=='hospital'),
                           key=lambda r:math.dist(here,(r.x,r.z))):
        for job in ward_jobs(v,hospital):
            if job.name not in offered:
                offered.add(job.name)
                yield job
    # Keep the neighborhood list short. A counter asks for its own location.
    venues=sorted((r for r in rooms if r.form!='mall' and (r.kind in ('school','office','farm','factory') or r.kind in service_work.PLACES) and r.width>=2.1),
                  key=lambda r:math.dist(here,(r.x,r.z)))
    seen=set()
    for room in venues:
        if room.kind not in seen:
            seen.add(room.kind)
            if room.kind in ('office','farm','factory'):
                from pnw.placements import openings
                yield from openings(v,room)
            elif room.kind=='school':
                if v.career.open_mode or not v.career.repair_certificate:
                    steps=((-1,'Inspect demo unit'),(0,'Fit practice belt'),(1,'Test conveyor'))
                    stops=[Stop(room,action,station(room,i),station=i) for i,action in steps]
                    yield Training('Repair class',stops,None,room)
            else:yield from service_work.offers(v,room)
    from pnw.parcel_flight import offer
    from pnw.street_jobs import mayhem_mode
    depots=sorted((d for d in rooms if d.width>=2.1 and d.kind in (*POST,'factory')),
                  key=lambda d:math.dist(here,(d.x,d.z)))
    for room in depots:
        if room.kind in POST:
            run=offer(room,homes)
            if run:
                yield run
                break
    for room in depots:
        if room.kind=='post_office':continue
        def panels(actions):
            return [Stop(room,label,station(room,i),station=i) for i,label in actions]
        yield Utility('Utility shift',panels(((-1,'Read meter'),(1,'Check status'),(0,'Confirm service'))),Labor('49-9051.00',30),room)
        if mayhem_mode():
            job=Utility('AI blackout',panels(((1,'Claim violet'),(-1,'Claim orange'),(0,'Play glitch card'))),Labor('15-1232.00',60),room)
            if job.available(v):yield job
        break
    from pnw.mall import pickup
    mall=min((r for r in rooms if r.form=='mall'),key=lambda r:math.dist(here,(r.x,r.z)),default=None)
    if mall:yield pickup(mall)
    from pnw.shop_orders import Shopping
    store=min((r for r in rooms if r.sales_floor),key=lambda r:math.dist(here,(r.x,r.z)),default=None)
    if store:yield Shopping(store,int(neighbors.business(store)[:6],16)+int(v.age//90))
    from pnw.shop_floor import customers
    for room in rooms:
        if getattr(room,'form','')=='grocery':
            cars=customers(v,room)
            if not cars:continue
            _,slot,car=cars[-1]
            u,d=room.local(car.x,car.z)
            curb=Stop(room,'Curbside pickup',room.point(u,d+2.7),path=True,slot=slot)
            yield Shopping(room,int(neighbors.business(room)[:6],16)+int(v.age//90),curb)
        if room.kind=='warehouse':
            site=min((e for e in getattr(v.neighborhood,'counters',()) if getattr(e,'delivery',None)),
                     key=lambda e:math.dist(e.delivery,(room.x,room.z)),default=None)
            if site:
                yield Round('Fuel delivery',[Stop(room,'Collect manifest',room.point(0,2.9)),
                      Stop(room,'Load delivery truck',room.point(0,-1),outside=True),
                      Stop(site,'Deliver fuel',site.delivery)],Labor('53-3032.00',75),employer=room)
    for job in SHIFTS:
        room=min((d for d in rooms if d.kind in job.places and d.width>=2.1),
                 key=lambda d:(math.dist(here,(d.x,d.z)),d.x,d.z),default=None)
        if not room:continue
        steps=list(job.steps)
        ticket=int(neighbors.business(room)[:6],16)+int(v.age//90)
        if job.role=='Parcel sorter':
            # A letter pouch skips the scale. A fragile load travels back to
            # the wrap bench before dispatch. Freeze the ticket on acceptance.
            if ticket%3==1:steps[1:3]=[(0,'Seal letter pouch')]
            if ticket%3==2:steps[2:3]=[(0,'Wrap fragile item'),(1,'Check packed weight')]
        if job.role=='Robot technician':
            fault=('drive belt','feed roller','sensor')[ticket%3]
            steps[1]=(-1,'Collect '+fault)
        stops=[Stop(room,action,station(room,side),station=side) for side,action in steps]
        if job.carry:
            driver=job.role=='Parcel driver'
            choices=sorted((e for e in homes if not driver or math.dist(e.post,(room.x,room.z))>=55),
                           key=lambda e:(e.x,e.z))
            if not choices:continue
            # Rotate through actual customers on subsequent paid shifts.
            index=int(neighbors.business(room)[:6],16)+v.street.memory.deliveries(room)
            e=choices[index%len(choices)]
            level=(index//len(choices))%e.floors
            if driver:stops.append(Stop(room,'Load your vehicle',room.point(0,-1),outside=True))
            stops.append(Stop(e,'Deliver parcel' if driver else 'Deliver clothes',e.point(0,.82),level))
        if job.role=='Robot technician':
            if v.career.open_mode or not v.career.repair_certificate:
                yield Training('Robot technician · trainee',stops,Labor('49-9041.00',60,0),room)
            if v.career.open_mode or v.career.repair_certificate:
                checks=[Stop(room,'Calibrate sorter',station(room,-1),station=-1),
                        Stop(room,'Sign off repair',station(room,0),station=0)]
                yield Round(job.role,stops+checks,job.labor,room)
        else:yield Round(job.role,stops,job.labor,employer=room)


def sidewalk_jobs(v,homes):
    """Anchor both jobs on an uninterrupted public footway near the door."""
    from bisect import bisect_right
    from pnw.routines import project
    from pnw.street_games import interpolate
    routes=getattr(v.neighborhood,'foot_routes',())
    for e in homes:
        start=e.point(0,-2)
        paths=routes.nearby(*start) if hasattr(routes,'nearby') else routes
        best=None
        for way,line,ends,*_ in paths:
            if way<0 or not ends or ends[-1]<36:continue
            dist,at=project(start,line,ends)
            length=max(at,ends[-1]-at)
            if dist>18 or length<36:continue
            if not best or (dist,way)<best[:2]:best=dist,way,at,line,ends
        if not best:continue
        _,_,at,line,ends=best
        step=min(22.,(ends[-1]-at)/3) if at<ends[-1]/2 else -min(22.,at/3)
        points=[]
        for j in (1,2,3):
            s=at+j*step
            i=max(0,min(len(line)-2,bisect_right(ends,s)-1))
            points.append(interpolate(line[i],line[i+1],(s-ends[i])/max(.001,ends[i+1]-ends[i])))
        if math.dist(points[-1],start)<18:continue
        yield Round('Sidewalk cleanup',[Stop(e,'Collect litter',p,path=True) for p in points],Labor('37-2011.00',30))
        yield Round('Dog walking',[Stop(e,'Meet dog',start,path=True),
                    Stop(e,'Walk to the bend',points[0],path=True),
                    Stop(e,'Turn back',points[-1],path=True),
                    Stop(e,'Return dog',start,path=True)],Labor('39-2021.00',30))
        return


def dress_staff(uniforms,room,poses):
    """Use the IDs of the actual shift roster, excluding customers and patients."""
    if room.form=='hospital':
        # Ward rounds and reception precede the staff-only door guard.
        people=[p[6] for p in poses if p[0]==0]
        for i,key in enumerate(people):uniforms[key]=3 if i==2 else 2
        return
    if room.kind in ('restaurant','cafe','bakery'):duty=5
    elif room.service_bay or room.kind in (*POST,'factory','farm','hardware'):duty=6
    elif room.sales_floor or room.kind in ('library','bank','dmv','gallery','museum','cinema',*CLEAN,'retail','clothing','garden'):duty=4
    else:return
    for pose in poses:
        if pose[0]==0:uniforms[pose[6]]=duty
