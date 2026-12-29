"""Small emergency departments inside mapped hospital entrances."""
from functools import lru_cache
from pnw.professions import Labor
import math
from pnw.shop_floor import fixtures,INK,WHITE,STEEL
from pnw.market_life import shopper
from pnw.block_jobs import Round,Stop

TEAL=(.12,.42,.44)
RED=(.71,.10,.09)


def render(room,panel):
    w,end=room.width,room.depth
    box,label=fixtures(panel)
    box(0,.12,2.51,2*w,.34,.72,RED)
    label('EMERGENCY',0,-.08,2.70,2*w-.42,.33)
    for i in (-1,0,1):
        for d in (1.7,end*.62):
            box(i*2.5,d,3.17,.46,2.5,.07,WHITE,.247)
    # Reception, queue and waiting chairs, leaving a clear central corridor.
    box(-2.36,2.02,.03,2.38,.64,1.,TEAL)
    box(-2.36,2.02,1.03,2.46,.76,.08,WHITE)
    box(-2.83,2.,1.11,.49,.1,.32,INK)
    box(-2.36,2.1,2.35,2.6,.14,.51,TEAL)
    label('TRIAGE',-2.36,2.,2.48,2.26,.23)
    for i in range(4):
        u=1.24+.66*i
        box(u,2.35,.41,.57,.52,.10,TEAL)
        box(u,2.59,.48,.57,.08,.53,TEAL)
        for off in (-.21,.21):box(u+off,2.35,.02,.05,.46,.39,STEEL)
    for side in (-1,1):
        u=side*2.66
        d=end-2.0
        box(u,d-1.48,.04,.62,.52,.8,TEAL)
        box(u,d-1.48,.84,.66,.56,.04,WHITE)
        box(u,d,.21,.68,1.6,.36,STEEL)
        box(u,d,.58,1.,2.18,.12,INK)
        box(u,d,.70,.96,2.13,.18,WHITE)
        box(u,d+.73,.88,.73,.39,.13,(.78,.86,.88))
        box(u,d-.32,.88,.97,1.37,.065,(.40,.68,.72))
        for j in (-1,1):box(u+j*.51,d,.72,.045,1.1,.31,STEEL)
        box(u,d+1.83,.02,2.36,.09,1.86,(.66,.76,.74))
        box(u,d+1.72,1.33,.78,.14,.51,INK)
        for j in range(12):
            h=.19 if j%6==2 else -.09 if j%6==3 else 0.
            panel(((u-.30+j*.05,1.53,d+1.64),(u-.25+j*.05,1.53+h,d+1.64),
                   (u-.25+j*.05,1.55+h,d+1.64),(u-.30+j*.05,1.55,d+1.64)),(.28,.97,.62),.247)
        box(u,d-1.4,2.52,2.4,.1,.4,TEAL)
        label('01' if side<0 else '02',u,d-1.47,2.61,1.,.22)
        for i in range(7):
            box(side*(w-.2-i*.116),d-1.4+.05*(i%2),.16,.13,.09,2.35,(.58,.75,.73) if i%2 else (.45,.65,.66))
    box(0,end-.18,.04,2.1,.18,2.62,TEAL)
    box(0,end-.30,.05,.04,.07,2.6,STEEL)
    label('STAFF',0,end-.31,2.13,1.85,.23)


def patients(view,room):
    # The transport map often names the campus while the scenery only
    # labels its buildings "Hospital". Assign the admission to one door.
    contacts=view.foot_contacts
    beds=[]
    for key,(name,until) in contacts.admissions.items():
        if until<=view.age:continue
        point=contacts.destinations.get(key)
        if point is None:
            if name.casefold()!=room.name.casefold():continue
        else:
            def rank(r):
                return r.name.casefold()!=name.casefold(),math.dist((r.x,r.z),point),r.x,r.z
            doors=(r for r in view.neighborhood.doors if r.form=='hospital'
                   and r.name.casefold() in ('hospital',name.casefold()) and math.dist((r.x,r.z),point)<175)
            if min(doors,key=rank,default=None)!=room:continue
        beds.append(key)
        if len(beds)==2:break
    return beds


def actors(view,room,ground,worker):
    def person(u,d,identity,angle=0.,kind=0):
        x,z=room.point(u,d)
        return kind,x,room.floor(ground,x,z)+.03,z,math.degrees(math.atan2(room.nx,room.nz))+angle,12.5,identity
    yield rounds(room,view.age,ground)
    shift=view.career.mission
    stocked=view.foot_contacts.stocked.get((room.x,room.z),0)>view.age
    boxes=2 if stocked else 0
    if shift and isinstance(shift.route,WardRun) and shift.route.employer==room:
        if not shift.route.patient:boxes=max(0,shift.stage-1)
        if not shift.stage:
            x,z=room.point(-1.62,2.04)
            yield 73,x,room.floor(ground,x,z)+1.11,z,0,0,0
    for i in range(boxes):
        x,z=room.point(2.66 if i else -2.66,room.depth-3.48)
        yield 73,x,room.floor(ground,x,z)+.88,z,math.degrees(math.atan2(room.nx,room.nz)),0,0
    yield person(-2.31,2.77,worker[6] if worker else shopper(room.name,50))
    u,d=room.local(*view.camera[:2])
    alert=abs(u)<1.3 and d>room.depth-2.45
    yield person(.1 if alert else .82,room.depth-(1.42 if alert else .75),shopper(room.name,51))


def visitors(view,room,ground):
    for i,(kind,identity) in enumerate(patients(view,room)):
        # Ambulatory patients wait beside their assigned treatment bay.
        x,z=room.point(1.65 if i else -1.65,room.depth-2.)
        yaw=math.degrees(math.atan2(room.nx,room.nz))+(-90 if i else 90)
        yield kind,x,room.floor(ground,x,z)+.03,z,yaw,12.5,identity


def action(view,room,visit=False):
    u,d=room.local(*view.camera[:2])
    if abs(u)<1.3 and d>room.depth-2.45:return 'Security · staff only'
    beds=patients(view,room)
    for i,key in enumerate(beds):
        if math.hypot(u-(1.65 if i else -1.65),d-room.depth+2.)<1.45:
            if visit:view.foot_contacts.visited.add(key)
            return 'Visited · bay 0'+str(i+1) if key in view.foot_contacts.visited else 'Visit bay 0'+str(i+1)
    task=view.career.mission
    if task and isinstance(task.route,WardRun) and task.route.employer==room:
        if task.route.ready(task,view):return task.route.stops[task.stage].action
    elif not task and any(ward_jobs(view,room)):return 'Jobs · Missions'
    return f'Triage · {len(beds)} in care'


@lru_cache(maxsize=4)
def itinerary(depth):
    end=depth-2.9
    points=((-1.55,2.88,4.),(-.45,2.88,0.),(-.45,end,0.),
            (-1.4,end,5.),(1.4,end,5.),(-.45,end,0.),(-.45,2.88,0.))
    legs=[]
    duration=0.
    for (u,d,pause),(a,b,_) in zip(points,points[1:]+points[:1]):
        length=math.hypot(a-u,b-d)
        duration+=length+pause
        legs.append((u,d,pause,a-u,b-d,length))
    return duration,legs


def rounds(room,age,ground):
    """Visit both beds via the centre aisle, pausing at triage and each bay."""
    duration,legs=itinerary(room.depth)
    t=age%duration
    for u,d,pause,du,dd,length in legs:
        if t<pause:
            heading=0 if d==2.88 else math.pi
            gait=12.5
            break
        t-=pause
        if t<length:
            heading=math.atan2(-du,-dd)
            u,d=u+du*t/length,d+dd*t/length
            gait=t*10%12
            break
        t-=length
    x,z=room.point(u,d)
    yaw=math.degrees(math.atan2(room.nx,room.nz)+heading)
    return 0,x,room.floor(ground,x,z)+.03,z,yaw,gait,shopper(room.name,52)


def bay(room,i,action):
    return Stop(room,action+f' · bay 0{i+1}',room.point(1.38 if i else -1.38,room.depth-2.86))


def ward_jobs(view,room):
    desk=room.point(-1.65,1.19)
    contacts=view.foot_contacts
    for i,key in enumerate(patients(view,room)):
        if key not in contacts.returned:
            yield WardRun(room,[Stop(room,'Collect belongings',desk),bay(room,i,'Return belongings')],key)
            break
    if contacts.stocked.get((room.x,room.z),0)<=view.age:
        yield WardRun(room,[Stop(room,'Collect supplies',desk),bay(room,0,'Stock'),bay(room,1,'Stock'),
                            Stop(room,'Report to triage',desk)])


class WardRun(Round):
    def __init__(self,room,stops,key=None):
        self.patient=key
        self.index=None
        super().__init__('Patient belongings' if key else 'Hospital porter',stops,Labor('31-1132.00',20),room)

    def available(self,v):
        contacts=v.foot_contacts
        if not self.patient:
            return contacts.stocked.get((self.employer.x,self.employer.z),0)<=v.age
        return self.patient in patients(v,self.employer) and self.patient not in contacts.returned

    def update(self,m,v):
        if not self.available(v):
            m.finish(v,False)
            v.photo_hint='Patient discharged · return cancelled'
            return
        if self.patient and m.stage:
            # Keep following the same admission when a bed opens up.
            i=patients(v,self.employer).index(self.patient)
            if i!=self.index:
                self.index=i
                self.stops=(self.stops[0],bay(self.employer,i,'Return belongings'))
        super().update(m,v)

    def ready(self,m,v):
        # The centre aisle must not reach both bays from one spot.
        return super().ready(m,v) and math.dist(v.camera[:2],self.stops[m.stage].point)<1.

    def work(self,m,v):
        if v.career.mission is not m:return False
        self.update(m,v)
        if v.career.mission is not m:return True
        return super().work(m,v)

    def completed(self,v):
        contacts=v.foot_contacts
        if self.patient:
            contacts.returned.add(self.patient)
            contacts.visited.add(self.patient)
            return 'Belongings returned'
        room=self.employer
        contacts.stocked[room.x,room.z]=v.age+180
        return 'Both bays stocked'
