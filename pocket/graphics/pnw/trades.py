"""House calls use fitted yards and work equipment. Work pauses away from the fixture."""
import math

from pnw.block_jobs import Round,Stop


# Native service models 4 through 8. The last step returns to the equipment.
TRADES=(
    ('HVAC service',86,'Collect gauge set','Replace condenser fan','Test airflow'),
    ('Cable installer',67,'Unwind cable reel','Connect house drop','Check signal'),
    ('Porch construction',92,'Cut timber','Fit porch railing','Finish top rail'),
    ('Home maintenance',62,'Mix paint','Coat entry trim','Seal trim'),
    ('Pressure washing',55,'Start washer','Wash front walk','Rinse path'),
)


class HouseCall(Round):
    started=None

    def __init__(self,home,model,sites):
        self.model=model
        name,rate,*tasks=TRADES[model-4]
        super().__init__(name,[Stop(home,label,p,path=True) for label,p in zip(tasks,sites)],rate)

    def ready(self,m,v):
        return self.started is None and super().ready(m,v)

    def work(self,m,v):
        if self.started is not None:return True
        if v.career.mission is not m or not self.ready(m,v):return False
        self.started=v.age
        return True

    def update(self,m,v):
        super().update(m,v)
        if self.started is None:return
        if not super().ready(m,v):
            self.started=None
            v.photo_hint='Work interrupted · return to the marker'
            v.hint_until=v.age+2
            return
        elapsed=v.age-self.started
        if elapsed>=2.4:
            self.started=None
            super().work(m,v)
        else:m.title+=f' · {elapsed/2.4:.0%}'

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
    sides=[e.point(s*min(e.width-.55,3.45),d) for s in (-1,1) for d in (-1.05,-2.75)]
    for model in range(4,4+len(TRADES)):
        fixture=max(sides,key=space)
        if model==8:fixture=e.point(0,-2.6)
        yield HouseCall(e,model,(kit,fixture,kit))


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
