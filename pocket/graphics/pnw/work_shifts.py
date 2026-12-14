"""Shared workstations for neighborhood staff and paid shifts."""
from dataclasses import dataclass
import math
from pnw.block_jobs import Round,Stop


@dataclass(frozen=True)
class Shift:
    role:str
    places:tuple
    steps:tuple
    rate:int
    carry:bool=False


# Positions are fractions of the usable counter span, in street-facing order.
# A step references a real fixture in Room.render. The same itinerary drives
# the worker while the player is visiting, even with no mission accepted.
POST=('warehouse','post_office')
CLEAN=('cleaners','laundry')
SHIFTS=(
    Shift('Parcel sorter',POST,((-1,'Scan incoming'),(1,'Weigh parcel'),(0,'Seal carton'),(-1,'Sort to dispatch')),54),
    Shift('Robot technician',('warehouse',),((1,'Read fault'),(-1,'Collect drive belt'),(0,'Refit sorter'),(1,'Test rollers')),81),
    Shift('Laundry attendant',CLEAN,((-1,'Tag garments'),(1,'Run washer'),(0,'Fold and wrap')),42),
    Shift('Parcel driver',POST,((0,'Collect manifest'),(-1,'Pick up carton')),92,True),
    Shift('Dry cleaning delivery',CLEAN,((1,'Check ticket'),(0,'Collect order')),58,True),
)


def station(room,side):
    return room.point(side*(room.width-.67),2.90)


def shifts(room):
    return tuple(s for s in SHIFTS if room.kind in s.places and room.width>=2.1)


def worker(room,age,ground,identity):
    """Walk the service bench, pausing at each machine to work."""
    if room.kind=='office' and room.width>=2.1:
        span=.44*room.width
        positions=(0,-1,1,0) if identity%2 else (0,1,-1,0)
    else:
        jobs=shifts(room)
        if not jobs:return
        job=jobs[identity%len(jobs)]
        positions=tuple(side for side,_ in job.steps)
        span=room.width-.67
    clock=age+identity%37
    slot=int(clock//10)%len(positions)
    a=positions[slot]
    b=positions[(slot+1)%len(positions)]
    dx=(b-a)*span
    remaining=max(0.,abs(dx)-(10.-clock%10)*1.12)
    x,z=room.point(a*span+math.copysign(remaining,dx),2.9)
    heading=math.atan2(-room.nx,-room.nz)
    if remaining:heading+=math.copysign(math.pi/2,dx)
    return 0,x,room.floor(ground,x,z),z,math.degrees(heading),remaining*9%12 if remaining else 12.5,identity


class Training(Round):
    def completed(self,v):
        if v.career.repair_certificate:return ''
        v.career.repair_certificate=True
        return 'Repair certificate earned'


def offers(v,rooms,homes):
    from pnw import neighbors
    here=v.camera[:2]
    from pnw import service_work
    # Keep the neighborhood list short. A counter asks for its own location.
    venues=sorted((r for r in rooms if (r.kind in ('school','office') or r.kind in service_work.PLACES) and r.width>=2.1),
                  key=lambda r:math.dist(here,(r.x,r.z)))
    seen=set()
    for room in venues:
        if room.kind not in seen:
            seen.add(room.kind)
            if room.kind=='office':
                from pnw.placements import openings
                yield from openings(v,room)
            elif room.kind=='school':
                if v.career.open_mode or not v.career.repair_certificate:
                    steps=((-1,'Inspect demo unit'),(0,'Fit practice belt'),(1,'Test conveyor'))
                    stops=[Stop(room,action,station(room,i),station=i) for i,action in steps]
                    yield Training('Repair class',stops,0,room)
            else:yield from service_work.offers(v,room)
    from pnw.shop_floor import customers
    for room in rooms:
        if getattr(room,'form','')=='grocery':
            cars=customers(v,room)
            if not cars:continue
            _,slot,car=cars[-1]
            u,d=room.local(car.x,car.z)
            stops=[Stop(room,'Pick apples',room.point(-.85,4.55)),
                   Stop(room,'Pick milk',room.point(.85,4.55)),
                   Stop(room,'Bag order',room.point(0,.94)),
                   Stop(room,'Curbside pickup',room.point(u,d+2.7),path=True,slot=slot)]
            yield Round('Grocery pickup',stops,12,employer=room)
        if room.kind=='warehouse':
            site=min((e for e in getattr(v.neighborhood,'counters',()) if getattr(e,'delivery',None)),
                     key=lambda e:math.dist(e.delivery,(room.x,room.z)),default=None)
            if site:
                yield Round('Fuel delivery',[Stop(room,'Collect manifest',room.point(0,2.9)),
                      Stop(room,'Load delivery truck',room.point(0,-1),outside=True),
                      Stop(site,'Deliver fuel',site.delivery)],75,employer=room)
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
                yield Training('Robot technician · trainee',stops,38,room)
            if v.career.open_mode or v.career.repair_certificate:
                checks=[Stop(room,'Calibrate sorter',station(room,-1),station=-1),
                        Stop(room,'Sign off repair',station(room,0),station=0)]
                yield Round(job.role,stops+checks,job.rate,room)
        else:yield Round(job.role,stops,job.rate,employer=room)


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
        yield Round('Sidewalk cleanup',[Stop(e,'Collect litter',p,path=True) for p in points],39)
        yield Round('Dog walking',[Stop(e,'Meet dog',start,path=True),
                    Stop(e,'Walk to the bend',points[0],path=True),
                    Stop(e,'Turn back',points[-1],path=True),
                    Stop(e,'Return dog',start,path=True)],44)
        return
