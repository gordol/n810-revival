"""Short service routes. Accept a fixed manifest, then work each real stop on foot."""
from dataclasses import dataclass
import math

from pnw import neighbors
from pnw.home_interior import Entry


@dataclass(frozen=True)
class Stop:
    site:object
    action:str
    point:tuple
    level:int=0

    def destination(self):
        e=self.site
        if not isinstance(e,Entry):return e.name
        unit=f' · F{self.level+1}' if self.level else ''
        return e.label+unit

    def ready(self,v):
        e=self.site
        if not v.on_city_foot() or v.upper_room:return False
        x,z=v.camera[:2]
        if math.dist((x,z),self.point)>1.45:return False
        if not isinstance(e,Entry):
            return v.neighborhood.room==e and e.contains(x,z)
        home=neighbors.inside(v)
        if self.action=='Deliver parcel':
            return home and (home.x,home.z)==(e.x,e.z) and not v.neighborhood.downstairs and neighbors.unit(v,e)==self.level
        if home or v.shop_counter() or e.local(x,z)[1]>=0:return False
        if self.action.startswith('Empty'):
            u=e.local(x,z)[0]-e.local(*e.bins)[0]
            return (u>0)==(self.action=='Empty recycling')
        return True


class Round:
    def __init__(self,name,stops,rate):
        self.name=name
        self.stops=tuple(stops)
        self.pay=rate*len(self.stops)+round(sum(math.dist(a.point,b.point)
                                               for a,b in zip(self.stops,self.stops[1:]))*.4)

    def label(self):
        count=len(self.stops)
        noun='stop' if count==1 else 'stops'
        return f'{self.name} · {count} {noun}   +${self.pay}'

    def update(self,m,v):
        stop=self.stops[m.stage]
        m.target=(stop.destination(),*stop.point)
        action=stop.action
        if action=='Deliver parcel':
            action+=f' F{stop.level+1}'
            home=neighbors.inside(v)
            if home and (home.x,home.z)==(stop.site.x,stop.site.z) and neighbors.unit(v,home)!=stop.level:
                action=f'Use lift to F{stop.level+1}'
        prompt='E · ' if stop.ready(v) else ''
        m.title=f'{m.stage+1}/{len(self.stops)} {prompt}{action}'

    def props(self,stage,x,z,ground,room):
        for i,stop in enumerate(self.stops):
            e=stop.site
            a,b=stop.point
            if math.hypot(a-x,b-z)>55:continue
            angle=math.degrees(math.atan2(e.nx,e.nz))
            if i>=stage:
                if stop.action.startswith('Empty'):
                    yield 73,a,ground(a,b)+1.02,b,angle,1 if stop.action=='Empty trash' else 2,0
                elif stop.action=='Collect parcel' and room==e:
                    a,b=e.point(-.72,3.76)
                    yield 73,a,e.floor(ground,a,b)+1.05,b,angle,0,0
                elif stop.action=='Take return':
                    a,b=e.point(.79,-.56)
                    yield 73,a,e.main-e.landing,b,angle,0,0

    def work(self,m,v):
        if v.career.mission is not m or not self.stops[m.stage].ready(v):return False
        stop=self.stops[m.stage]
        if stop.action in ('Water flowers','Prune plants'):
            gardens=v.career.gardens
            gardens[stop.point]=True
            if len(gardens)>32:del gardens[next(iter(gardens))]
        m.stage+=1
        if m.stage==len(self.stops):
            if isinstance(stop.site,Entry):
                who=neighbors.settle(v,stop.site,level=stop.level)
                neighbors.bond(v,who)
            m.finish(v,True)
        else:
            self.update(m,v)
            v.photo_hint='Next · '+m.target[0]
            v.hint_until=v.age+3
        return True


def offers(v,origin=None):
    if not v.on_city_foot() or not v.camera:return
    here=v.camera[:2]
    homes=[e for e in getattr(v.neighborhood,'entries',()) if e.post and math.dist(here,e.post)<120]
    if not homes:return
    route=[]
    while homes and len(route)<4:
        e=min(homes,key=lambda e:(e!=origin,math.dist(here,e.post),e.x,e.z))
        route.append(e)
        homes.remove(e)
        here=e.post
    if len(route)>1:
        yield Round('Mail route',[Stop(e,'Deliver letters',e.post) for e in route],32)
    depot=min((d for d in v.neighborhood.doors
               if d.kind in ('post_office','market','retail','travel_center','hardware')),
              key=lambda d:(d.kind!='post_office',math.dist(route[0].post,(d.x,d.z))),default=None)
    if depot:
        e=route[0]
        level=int(neighbors.address(e,0)[:4],16)%e.floors
        recipient=neighbors.resident(neighbors.address(e,level)).name
        yield Round('Parcel for '+recipient,[Stop(depot,'Collect parcel',depot.point(0,2.85)),
                    Stop(e,'Deliver parcel',e.point(0,.82),level)],75)
        yield Round('Ship a return',[Stop(e,'Take return',e.post),
                    Stop(depot,'Ship at counter',depot.point(0,2.85))],60)
    for side,name in ((-1,'trash'),(1,'recycling')):
        stops=[Stop(e,'Empty '+name,e.point(e.local(*e.bins)[0]+side*.375,e.local(*e.bins)[1]))
               for e in route if e.bins]
        if stops:yield Round(name.title()+' collection',stops,44)
    task='Prune plants' if v.weather in (2,5,6) else 'Water flowers'
    beds=[Stop(e,task,e.bed) for e in route if e.bed]
    if beds:yield Round('Garden care',beds,55)


def near_box(v):
    if not v.on_city_foot() or not v.camera or neighbors.inside(v) or v.shop_counter():return
    x,z=v.camera[:2]
    return next((e for e in getattr(v.neighborhood,'entries',()) if e.post
                 and math.dist((x,z),e.post)<1.55 and e.local(x,z)[1]<0),None)
