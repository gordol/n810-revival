"""Local dispatch tickets, shared by weather, street damage and the jobs board."""
from pnw.professions import Labor
import math
from pnw import block_power
from pnw.block_jobs import Round,Stop


def street_checks(hood,center,circuit):
    """When few buildings have doors, inspect two lights on one public walk."""
    from bisect import bisect_right
    from pnw.routines import project
    from pnw.street_games import interpolate
    lamps=[(x,z) for x,_,z,_ in getattr(hood,'lamps',())
           if (x,z) not in getattr(hood,'solar_lamps',()) and
           math.dist((x,z),center)<120 and circuit.dark(x,z)]
    if len(lamps)<2:return
    routes=getattr(hood,'foot_routes',())
    if hasattr(routes,'nearby'):routes=routes.nearby(*center)
    lamps=sorted(lamps,key=lambda p:math.dist(p,center))[:12]
    for way,line,ends,*_ in routes:
        if way<0 or not ends or ends[-1]<6:continue
        checks=[]
        for lamp in lamps:
            gap,at=project(lamp,line,ends)
            if gap>12:continue
            i=min(len(line)-2,bisect_right(ends,at)-1)
            point=interpolate(line[i],line[i+1],(at-ends[i])/max(.001,ends[i+1]-ends[i]))
            if math.dist(point,center)<5:continue
            for station,first in checks:
                if abs(at-station)<=70 and math.dist(first,point)>=6:
                    return None,first,None,point
            checks.append((at,point))


def clients(hood,center,circuit):
    # Work from existing, walkable front approaches. Never send a player to
    # the damaged prop itself. Keep the route stable over a tile reload.
    candidates=[]
    for sites in (getattr(hood,'doors',()),getattr(hood,'entries',())):
        for site in sites:
            point=site.point(0,-2)
            distance=math.dist(point,center)
            if 9<=distance<=155 and circuit.dark(site.x,site.z):candidates.append((distance,point,site))
    candidates.sort(key=lambda t:t[0])
    for i,(_,a,one) in enumerate(candidates):
        for _,b,two in candidates[i+1:]:
            if 6<=math.dist(a,b)<=70:return one,a,two,b
    return street_checks(hood,center,circuit)


def storm(v):
    # Check at most once every five simulated seconds. Space out storm calls and skip sections already visited.
    if v.weather!=5:
        v.storm_start=None
        return
    if getattr(v,'storm_start',None) is None:
        v.storm_start=v.age+8
        v.storm_cursor=0
        v.storm_sections=set()
    if v.age<v.storm_start or not v.camera or not v.neighborhood:return
    v.storm_start=v.age+5
    calls=block_power.active(v)
    if len(calls)>=block_power.MAX_CALLS or not (v.road or v.on_city_foot()):return
    here=v.camera[:2]
    sites=getattr(v.neighborhood,'utility_sites',())
    links=getattr(v.neighborhood,'service_links',())
    if not links and not getattr(v.neighborhood,'wires',()):return
    close=sorted((d,p) for p in sites if (d:=math.dist(here,p))<=110)
    from pnw.service_grid import Circuit
    # Retain the scan cursor when the nearest section is already out.
    # Never rasterize more than one prospective circuit per weather tick.
    if not close and links:
        close=sorted((d,p) for p in {a for edge in links for a in edge} if (d:=math.dist(here,p))<=110)
    if not close:return
    offset=getattr(v,'storm_cursor',0)%len(close)
    for i in range(offset,offset+len(close)):
        point=close[i%len(close)][1]
        if any(math.dist(point,f.source)<1.5 for f in calls):continue
        v.storm_cursor=i+1
        circuit=Circuit(v.neighborhood,point)
        if (circuit.cut and not circuit.cut.intersection(v.storm_sections)
                and not any(circuit.cut & f.circuit.cut for f in calls) and clients(v.neighborhood,point,circuit)):
            v.storm_sections.update(circuit.cut)
            block_power.trip(v,*point,cause='storm',circuit=circuit)
            v.storm_start=v.age+35
            v.photo_hint='Storm outage · Missions → Restore power'
            v.hint_until=v.age+6
            return
        break


def offers(v):
    if not v.neighborhood or not v.camera:return
    here=v.camera[:2]
    for event in sorted(block_power.active(v),key=lambda f:math.dist(here,f.source)):
        if math.dist(here,event.source)>200:break
        if not event.clients:event.clients=clients(v.neighborhood,event.source,event.circuit)
        pair=event.clients
        if pair:
            one,a,two,b=pair
            check='Check on neighbors' if two else 'Check street lighting'
            yield Restore(event,[Stop(one,'Meet line crew',a,path=True),
                                 Stop(two,check,b,path=True),
                                 Stop(one,'Confirm crew repair',a,path=True)])


def offer(v):
    return next(offers(v),None)


class Restore(Round):
    def __init__(self,event,stops):
        super().__init__('Restore power',stops,Labor('49-9051.00',120))
        self.event=event
        # A resident at the check-in or meeting point can remember the visit.
        from pnw.home_interior import Entry
        self.resident_stop=next((s for s in stops[:2][::-1] if isinstance(s.site,Entry)),None)

    def abandoned(self):
        self.event.circuit.assigned=False

    def available(self,v):
        return self.event in block_power.active(v)

    def label(self):
        return super().label()+f' · Crew {self.event.crew}'

    def traveling(self,m,v):
        run=getattr(v,'crew_runs',{}).get(self.event)
        return m.stage==0 and run is not None and not run.arrived()

    def ready(self,m,v):
        return not self.traveling(m,v) and super().ready(m,v)

    def update(self,m,v):
        if not self.available(v):
            if v.career.mission is m:
                m.finish(v,False)
                v.photo_hint='Dispatch closed · outage no longer active'
            return
        self.event.circuit.assigned=True
        super().update(m,v)
        if self.traveling(m,v):m.title=f"1/3 Crew {self.event.crew} en route"
        minutes,seconds=divmod(math.ceil(self.event.remaining(v.age)),60)
        m.title+=f' · {minutes}:{seconds:02}'

    def work(self,m,v):
        if not self.available(v):
            self.update(m,v)
            return False
        return super().work(m,v)

    def completed(self,v):
        block_power.restore(v,self.event)
        if self.resident_stop:
            from pnw.neighbors import address
            v.street.memory.helped(address(self.resident_stop.site,self.resident_stop.level),self.name)
        points=[(s.site.x,s.site.z) for s in self.stops[:2] if s.site] or [self.event.source]
        if any(block_power.dark(v,*p) for p in points):return 'Repair confirmed · another outage remains'
        return 'Lights back on'
