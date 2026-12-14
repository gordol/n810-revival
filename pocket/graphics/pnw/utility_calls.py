"""One local dispatch ticket, shared by weather, street damage and the jobs board."""
import math
from pnw import block_power
from pnw.block_jobs import Round,Stop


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


def storm(v):
    # Check at most once every five simulated seconds. One fault per front.
    if v.weather!=5:
        v.storm_start=None
        return
    if getattr(v,'storm_start',None) is None:v.storm_start=v.age+8
    if v.age<v.storm_start or not v.camera or not v.neighborhood:return
    v.storm_start=v.age+5
    if block_power.zone(v)[2] or not (v.road or v.on_city_foot()):return
    here=v.camera[:2]
    sites=getattr(v.neighborhood,'utility_sites',())
    if not getattr(v.neighborhood,'wires',()):return
    close=sorted((d,p) for p in sites if (d:=math.dist(here,p))<=110)
    from pnw.service_grid import Circuit
    for _,point in close[:4]:
        circuit=Circuit(v.neighborhood,point)
        if circuit.cut and clients(v.neighborhood,point,circuit):
            block_power.trip(v,*point,cause='storm',circuit=circuit)
            v.storm_start=math.inf
            v.photo_hint='Storm outage · Missions → Restore power'
            v.hint_until=v.age+6
            return


def offer(v):
    x,z,active=block_power.zone(v)
    if not active or not v.neighborhood or not v.camera or math.dist(v.camera[:2],(x,z))>200:return
    pair=clients(v.neighborhood,(x,z),v.circuit)
    if pair:
        one,a,two,b=pair
        return Restore(v.outage,[Stop(one,'Meet line crew',a,path=True),
                                 Stop(two,'Check on neighbors',b,path=True),
                                 Stop(one,'Confirm crew repair',a,path=True)])


class Restore(Round):
    def __init__(self,event,stops):
        super().__init__('Restore power',stops,115)
        self.event=event

    def available(self,v):
        return getattr(v,'outage',None) is self.event and bool(block_power.zone(v)[2])

    def update(self,m,v):
        if not self.available(v):
            if v.career.mission is m:
                m.finish(v,False)
                v.photo_hint='Dispatch closed · outage no longer active'
            return
        v.circuit.assigned=True
        super().update(m,v)
        minutes,seconds=divmod(math.ceil(block_power.remaining(v)),60)
        m.title+=f' · {minutes}:{seconds:02}'

    def work(self,m,v):
        if not self.available(v):
            self.update(m,v)
            return False
        return super().work(m,v)

    def completed(self,v):
        block_power.restore(v)
        return 'Lights back on'

    def props(self,stage,x,z,ground,room):
        first=self.stops[0]
        a,b=first.site.point(.95,-2)
        if math.hypot(a-x,b-z)<60:
            heading=math.degrees(math.atan2(first.point[0]-a,first.point[1]-b))
            yield 67,a,ground(a,b),b,heading,1.,0
