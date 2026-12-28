"""House calls use fitted yards and work equipment. Work pauses away from the fixture."""
import math
import time

from pnw import block_power,yard_state
from pnw.block_jobs import Round,Stop


# Native service models 4 through 8. The last step returns to the equipment.
TRADES=(
    ('HVAC service',86,'Collect gauge set','Replace condenser fan','Test airflow'),
    ('Cable installer',67,'Unwind cable reel','Connect house drop','Check signal'),
    ('Porch construction',92,'Cut timber','Fit porch railing','Finish top rail'),
    ('Home maintenance',62,'Mix paint','Coat entry trim','Seal trim'),
    ('Pressure washing',55,'Start washer','Wash front walk','Rinse path'),
)


class TimedRound(Round):
    started=None

    def ready(self,m,v):
        return self.started is None and self.at_site(m,v)

    def at_site(self,m,v):
        return super().ready(m,v)

    def work(self,m,v):
        if self.started is not None:return True
        if v.career.mission is not m or not self.ready(m,v):return False
        self.started=v.age
        return True

    def update(self,m,v):
        super().update(m,v)
        if self.started is None:return
        if not self.at_site(m,v):
            self.started=None
            v.photo_hint='Work interrupted · return to the marker'
            v.hint_until=v.age+2
            return
        elapsed=v.age-self.started
        if elapsed>=2.4:
            self.started=None
            super().work(m,v)
        else:m.title+=f' · {elapsed/2.4:.0%}'


class HouseCall(TimedRound):
    def __init__(self,home,model,sites):
        self.model=model
        name,rate,*tasks=TRADES[model-4]
        super().__init__(name,[Stop(home,label,p,path=True) for label,p in zip(tasks,sites)],rate)

    def outage(self,v):
        e=self.stops[0].site
        if self.model in (4,5) and block_power.dark(v,e.x,e.z):return 'Waiting for power'
        if self.model==5 and block_power.offline(v,e.x,e.z):return 'Waiting for network'

    def at_site(self,m,v):
        return super().at_site(m,v) and (m.stage!=2 or not self.outage(v))

    def update(self,m,v):
        super().update(m,v)
        if m.stage==2:m.title=self.outage(v) or m.title

    def completed(self,v):
        if self.model in (4,5):
            e=self.stops[0].site
            slot=yard_state.sockets(e).index(self.stops[1].point)+1
            key='condenser' if self.model==4 else 'cable'
            yard_state.install(v,e,**{key:slot})
            return 'Unit serviced' if self.model==4 else 'Drop installed'
        return ''

    def props(self,stage,x,z,ground,room):
        stop=self.stops[0]
        e=stop.site
        a,b=stop.point
        if math.hypot(a-x,b-z)>60:return
        angle=math.degrees(math.atan2(e.nx,e.nz))
        yield 73,a,ground(a,b),b,angle,self.model,stage+int(self.started is not None)*4
        if stage:
            # Work in progress stays at the installation point during the test.
            u,w=self.stops[1].point
            yield 73,u,ground(u,w),w,angle,self.model+10,stage+int(self.started is not None)*4


def calls(v,homes):
    e=next((h for h in homes if h.width>=2.5 and h.floors==1),None)
    if not e:return
    # Keep the steps, garden worker, bins, parked bikes and landing clear.
    occupied=[p for p in (e.post,e.bins,e.bed) if p]
    if e.bed:occupied.append(e.point(e.local(*e.bed)[0]-.85,-1.65))
    occupied.extend((c.x,c.z) for c in v.parked_cars if math.dist((e.x,e.z),(c.x,c.z))<10)
    def space(p):
        return min(math.dist(p,q) for q in occupied)
    kit=max((e.point(u,-4.3) for u in (-1.6,1.6)),key=space)
    occupied.append(kit)
    sides=yard_state.sockets(e)
    site=yard_state.get(v,e)
    for pos in (site.condenser,site.cable):
        if pos:occupied.append(sides[pos-1])
    for model in range(4,4+len(TRADES)):
        fixture=max(sides,key=space)
        if model==4 and site.condenser:fixture=sides[site.condenser-1]
        elif model==5 and site.cable:continue
        elif model in (4,5) and space(fixture)<1.1:continue
        if model==8:fixture=e.point(0,-2.6)
        call=HouseCall(e,model,(kit,fixture,kit))
        if not call.outage(v):yield call


class TruckRun(Round):
    def label(self):
        return super().label()+' · pickup required'

    def ready(self,m,v):
        if not super().ready(m,v):return False
        car=next((c for c in v.parked_cars if c.actor_kind==17
                  and hasattr(c,'parked_at') and not getattr(c,'needs_tow',False)
                  and math.dist((c.x,c.z),self.stops[m.stage].point)<26
                  and abs(v.parked_level(c)-v.walk_height(c.x,c.z))<1.5),None)
        return car is not None

    def update(self,m,v):
        super().update(m,v)
        if not self.ready(m,v):m.title+=' · park pickup within 26 m'


class Sweep(Round):
    def label(self):
        return super().label()+' · pickup required'

    def update(self,m,v):
        super().update(m,v)
        car=v.road
        m.title=f'Sweep {m.stage+1}/{len(self.stops)} · pickup · 1–12 mph'
        if (car and car.actor_kind==17 and .44<=car.speed<=5.37 and
                not car.disabled and not car.crossing and
                math.dist((car.x,car.z),self.stops[m.stage].point)<5):
            m.stage+=1
            if m.stage==len(self.stops):m.finish(v,True)
            else:super().update(m,v)

    def ready(self,m,v):return False

    def props(self,stage,x,z,ground,room):
        for stop in self.stops[stage:]:
            a,b=stop.point
            if math.hypot(x-a,z-b)<65:yield 73,a,ground(a,b)+.03,b,0,9,0


def sanitation(homes):
    bins=[Stop(e,'Load bags',e.bins,path=True) for e in homes if e.bins]
    if len(bins)>1:yield TruckRun('Garbage truck',bins,93)
    curb=[Stop(e,'Sweep curb',e.curb,path=True) for e in homes if e.curb]
    if len(curb)>1:yield Sweep('Street sweeping',curb,67)


class YardWork(TimedRound):
    """Work from a supply box to fitted anchors. Install only after sign-off."""
    def __init__(self,e,name,rate,steps,tool):
        self.tool=tool
        self.home=e
        super().__init__(name,[Stop(e,action,p,path=True) for action,p in steps],rate)

    def label(self):
        return f'{self.name} · {self.home.label or "Front yard"}   +${self.pay}'

    @property
    def benefit(self):
        return {21:'Automatic lights at dusk',22:'Unlock a nursery job at this house',
                23:'Harvest tomatoes in three minutes',24:'Keep one tomato for cooking'}[self.tool]

    def available(self,v):
        site=yard_state.get(v,self.home)
        if self.tool==21:return not site.solar
        if self.tool==22:return not site.trellis
        if self.tool==23:return site.trellis and not site.planted
        return site.growth()==100

    def facing(self,m,v):
        x,z,yaw=v.camera[:3]
        a,b=self.stops[m.stage].point
        return math.hypot(a-x,b-z)<.35 or (a-x)*math.sin(yaw)+(b-z)*math.cos(yaw)>.55*math.hypot(a-x,b-z)

    def at_site(self,m,v):
        return super().at_site(m,v) and self.facing(m,v)

    def update(self,m,v):
        super().update(m,v)
        if v.career.mission is m and Round.ready(self,m,v) and not self.facing(m,v):
            m.title='Face the marker · '+self.stops[m.stage].action

    def props(self,stage,x,z,ground,room):
        e=self.home
        if math.hypot(e.x-x,e.z-z)>55:return
        angle=math.degrees(math.atan2(e.nx,e.nz))
        a,b=self.stops[0].point
        if self.tool!=24 or stage==0:
            yield 73,a,ground(a,b),b,angle,25 if self.tool==21 else self.tool,stage
        if self.tool==21:
            for a,y,b in e.stakes[:max(0,stage-1)]:
                yield 73,a,y,b,angle,21,1
        elif self.tool==22 and stage>=2:
            a,b=e.bed
            yield 73,a,ground(a,b)+.4,b,angle,20,0
        elif self.tool==23 and stage==2 and self.started is not None:
            a,b=e.bed
            yield 73,a,ground(a,b)+.4,b,angle,26,0
        elif self.tool==24 and stage:
            a,b=self.stops[stage].point
            if stage==1:a,b=a+.68*e.nx,b+.68*e.nz
            yield 73,a,ground(a,b),b,angle,24,stage

    def completed(self,v):
        if self.tool==21:
            yard_state.install(v,self.home,solar=True)
            return 'Solar lights on at dusk'
        if self.tool==22:
            yard_state.install(v,self.home,trellis=True)
            return 'Nursery job unlocked'
        if self.tool==23:
            yard_state.install(v,self.home,planted=int(time.time()))
            return 'Pick in 3 min'
        from pnw.domestic import INDEX
        yard_state.install(v,self.home,planted=0)
        stock=v.career.household.stock
        if stock[INDEX['Tomato']]>=99:return 'All donated to neighbor'
        stock[INDEX['Tomato']]+=1
        return 'Tomato in your pack'


def yard_jobs(v,homes):
    offered=set()
    # Offer the nearest eligible home for each stage.
    for e in homes:
        if e.floors!=1:continue
        site=yard_state.get(v,e)
        # Stage supplies on the driveway-side end of a verified walk.
        # An arbitrary offset can put the kit inside a neighboring garage.
        kit=e.approach[-1] if e.approach else e.point(0,-2.85)
        if len(e.stakes)==2 and not site.solar and 21 not in offered:
            steps=[('Collect solar kit',kit),('Set left light',e.stakes[0][::2]),
                   ('Set right light',e.stakes[1][::2]),('Test both sensors',kit)]
            offered.add(21)
            yield YardWork(e,'Solar installer',84,steps,21)
        if not e.bed:continue
        if not site.trellis:
            job=YardWork(e,'Garden carpenter',75,[('Collect cedar',kit),('Set posts',e.bed),
                          ('Fasten lattice',e.bed)],22)
        elif not site.planted:
            job=YardWork(e,'Nursery gardener',58,[('Take seedlings',kit),('Plant tomatoes',e.bed),
                          ('Water roots',e.bed)],23)
        elif site.growth()==100:
            job=YardWork(e,'Produce picker',51,[('Take crate',kit),('Pick tomatoes',e.bed),
                          ('Deliver to porch',e.point(0,-.9))],24)
        else:continue
        if job.tool not in offered:
            offered.add(job.tool)
            yield job
