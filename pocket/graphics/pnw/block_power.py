"""Bounded, session-local repair dispatches. Scenery is never modified."""
from dataclasses import dataclass
import math

MAX_CALLS=8  # one vertical stack of 256px masks on a 2048px texture
RESERVE=75.


@dataclass(eq=False)
class Fault:
    circuit:object
    started:float
    cause:str
    fallen:tuple|None
    ai:bool
    crew:int
    reserve_until:float
    clients:tuple|None=None
    dispatched:bool=False

    @property
    def source(self):return self.circuit.source

    def remaining(self,age):
        return max(0.,self.started+(300 if self.circuit.assigned else 120)-age)

    def backup(self,age):
        return self.circuit.backup and age<self.reserve_until

    def dark(self,age,x,z):
        return self.circuit.dark(x,z,self.backup(age))


def active(view):
    calls=getattr(view,'faults',())
    if not calls:return ()
    if any(view.age<f.started or not f.remaining(view.age) for f in calls):
        for f in calls:
            if not f.remaining(view.age):view.restored=(*f.source,view.age)
        view.faults=tuple(f for f in calls if f.started<=view.age and f.remaining(view.age))
    return view.faults


def can_trip(view,point):
    """Paid challenges require a fresh incident, even if dispatch changed mid-job."""
    calls=active(view)
    return len(calls)<MAX_CALLS and not any(math.dist(f.source,point)<1.5 or
                                            f.dark(view.age,*point) for f in calls)


def trip(view,x,z,*,ai=False,cause='local',circuit=None):
    from pnw.service_grid import Circuit
    calls=active(view)
    for f in calls:
        if math.dist(f.source,(x,z))<1.5:
            f.ai|=ai
            return f
    if len(calls)>=MAX_CALLS:return
    hood=getattr(view,'neighborhood',None)
    circuit=circuit or Circuit(hood,(x,z))
    fallen=next((p for p in getattr(hood,'utility_sites',()) if math.dist((x,z),p)<1.5),None)
    crew=min(set(range(1,MAX_CALLS+1))-{f.crew for f in calls})
    # A second fault cannot refill a generator already running on reserve.
    until=view.age+RESERVE
    for f in calls:
        if f.circuit.generators & circuit.generators:until=min(until,f.reserve_until)
    fault=Fault(circuit,view.age,cause,fallen,ai,crew,until)
    from pnw.utility_calls import clients
    fault.clients=clients(hood,fault.source,circuit)
    view.faults=(*calls,fault)
    view.outage_cause=cause
    return fault


def restore(view,fault):
    calls=active(view)
    if fault not in calls:return False
    view.restored=(*fault.source,view.age)
    view.faults=tuple(f for f in calls if f is not fault)
    return True


def restore_at(view,x,z):
    calls=(f for f in active(view) if f.circuit.dark(x,z))
    return restore(view,min(calls,key=lambda f:math.dist(f.source,(x,z)),default=None))


def damage(view,position):
    from pnw.street_jobs import mayhem_mode
    if not mayhem_mode():return False
    sites=getattr(view.neighborhood,'utility_sites',())
    site=next((p for p in sites if math.dist(position,p)<.75),None)
    return bool(site and trip(view,*site,cause='damage'))


def actors(view,x,z,ground,lights_on=True):
    runs=getattr(view,'crew_runs',{})
    for fault,run in runs.items():
        body=run.truck
        if body and math.hypot(body.x-x,body.z-z)<180:
            blink=12 if view.age%1<.5 else 0
            # The roof accessory bit denotes the curb flood on a utility van.
            lamps=blink | (2 if lights_on else 0)
            if lights_on and run.at==run.stop:lamps|=8192
            yield 5,body.x,body.elevation+.06,body.z,math.degrees(body.heading),(3<<14)|lamps,2
        worker=run.worker()
        if worker:
            a,b,heading,gait=worker
            if math.hypot(a-x,b-z)<65:yield 67,a,ground(a,b),b,heading,gait,fault.crew
    for f in active(view):
        if f.fallen and math.dist(f.fallen,(x,z))<100:
            a,b=f.fallen
            yield 80,a,ground(a,b),b,0.,view.age%1,0
        if f not in runs and f.clients and ((f.dispatched and f.circuit.assigned) or view.age-f.started>=10):
            from pnw.line_crew import landing
            a,b=landing(f)
            if math.hypot(a-x,b-z)>=60:continue
            heading=math.degrees(math.atan2(f.source[0]-a,f.source[1]-b))
            yield 67,a,ground(a,b),b,heading,1.,0


def zone(view):
    calls=active(view)
    return (*calls[0].source,True) if calls else (0.,0.,False)


def dark(view,x,z):
    return any(f.dark(view.age,x,z) for f in active(view))


def low_pressure(view,x,z):
    # A fictional local booster loses pressure after a sustained interruption.
    return any(view.age-f.started>=45 and f.dark(view.age,x,z) for f in active(view))


def offline(view,x,z):
    # Dependent services share a fictional 512 m game district, even at
    # addresses whose own lights are still powered.
    for f in active(view):
        if f.ai and f.dark(view.age,x,z):return True
        if not f.backup(view.age) and any((a//5120,b//5120)==(x//512,z//512)
                                          for a,b in f.circuit.exchanges):return True
    return False


def relay(room):
    return room.point(room.width-.52,-.47)


def nearby(view):
    if not view.camera or not view.neighborhood:return
    from pnw.street_jobs import mayhem_mode
    if not mayhem_mode():return
    for room in getattr(view.neighborhood,'doors',()):
        if room.kind=='bank' and math.dist(view.camera[:2],relay(room))<1.34:return room


def cabinet(room,ground,face):
    from pnw.roadside_places import furniture
    box=furniture(*relay(room),ground,face,-room.nz,room.nx)
    box(0,0,.64,.49,.04,1.36,(.24,.32,.30))
    box(0,0,.55,.52,.81,1.18,(.11,.15,.16))
    box(0,0,.24,.54,.91,1.05,(.95,.67,.19),.247)
