"""Short service routes. Accept a fixed manifest, then work each real stop on foot."""
from dataclasses import dataclass
import math

from pnw import neighbors
from pnw.professions import Labor
from pnw.home_interior import Entry


@dataclass(frozen=True)
class Stop:
    site:object
    action:str
    point:tuple
    level:int=0
    station:int|None=None
    outside:bool=False
    path:bool=False
    slot:tuple|None=None

    def destination(self):
        e=self.site
        if self.path:return self.action
        if not isinstance(e,Entry):return e.name
        unit=f' · F{self.level+1}' if self.level else ''
        return e.label+unit

    def ready(self,v):
        e=self.site
        if not v.on_city_foot() or v.upper_room:return False
        x,z=v.camera[:2]
        if self.outside:
            return not neighbors.inside(v) and not v.shop_counter() and math.dist((x,z),self.point)<40
        if math.dist((x,z),self.point)>(.65 if self.station is not None else .8 if 'locker' in self.action else 1.45):return False
        if self.slot and not any(getattr(c,'garage_slot',None)==self.slot and
                math.hypot(c.x-x,c.z-z)<4.3 for c in v.parked_cars):return False
        if getattr(e,'delivery',None)==self.point:return e in v.neighborhood.counters
        if self.path:return not neighbors.inside(v) and not v.shop_counter()
        if not isinstance(e,Entry):
            return v.neighborhood.room==e and e.contains(x,z)
        home=neighbors.inside(v)
        if self.action in ('Deliver parcel','Deliver clothes','Deliver book'):
            return home and (home.x,home.z)==(e.x,e.z) and not v.neighborhood.downstairs and neighbors.unit(v,e)==self.level
        if self.point==e.post and e.contains(*e.post):
            return home and (home.x,home.z)==(e.x,e.z) and not v.neighborhood.downstairs and neighbors.unit(v,e)==0 and e.local(x,z)[0]>.45
        if home or v.shop_counter():return False
        if e.local(x,z)[1]>=0 and not self.action.startswith('Empty'):return False
        if self.action.startswith('Empty'):
            u=e.local(x,z)[0]-e.local(*e.bins)[0]
            return (u>0)==(self.action=='Empty recycling')
        return True


class Round:
    def __init__(self,name,stops,labor,employer=None):
        self.trail=[]
        self.detour=None
        self.employer=employer
        self.name=name
        self.stops=tuple(stops)
        self.resident_stop=self.stops[-1] if isinstance(self.stops[-1].site,Entry) else None
        self.labor=labor
        self.pay=labor.pay if labor else 0

    def quote(self,v):
        if self.labor:
            point=(self.employer.x,self.employer.z) if self.employer else self.stops[0].point
            self.labor=self.labor.quote(v,point)
            self.pay=self.labor.pay
        return self

    def available(self,v):return True

    def label(self):
        count=len(self.stops)
        noun='stop' if count==1 else 'stops'
        return f'{self.name} · {count} {noun}   +${self.pay}'

    def vehicle(self,v):
        # Only a vehicle the player has already parked can carry a manifest.
        x,z=v.camera[:2]
        return next((c for c in v.parked_cars if hasattr(c,'parked_at')
                     and (self.name!='Fuel delivery' or c.actor_kind in (12,17))
                     and c.kind not in ('bicycle','scooter','motorcycle')
                     and math.hypot(c.x-x,c.z-z)<3.6 and not getattr(c,'needs_tow',False)
                     and abs(v.parked_level(c)-v.walk_height(x,z))<1.5),None)

    def ready(self,m,v):
        stop=self.stops[m.stage]
        if not stop.ready(v):return False
        if stop.outside:return self.vehicle(v) is not None
        if getattr(m,'cargo_car',None):
            car=m.cargo_car
            return car in v.parked_cars and math.dist((car.x,car.z),stop.point)<32 and car.parked_at>m.loaded_at
        return True

    def guide_return(self,m,v):
        """Retrace a walked out-and-back round, including turns around walls."""
        m.guide=None
        if not self.stops[0].path or self.stops[0].point!=self.stops[-1].point or not m.stage:return
        trail=self.trail
        if not v.on_city_foot() or not v.camera:
            trail.clear()
            return
        here=v.camera[:2]
        if m.stage<len(self.stops)-1:
            gap=math.dist(here,trail[-1]) if trail else 0
            if gap>3 or len(trail)>=384:trail.clear()
            elif gap>=.55:trail.append(here)
        else:
            # Advance past samples within reach, without jumping over bends.
            while trail and math.dist(here,trail[-1])<.38:trail.pop()
            if trail and math.dist(here,trail[-1])>4:trail.clear()
            if trail and math.dist(here,self.stops[-1].point)>1.45:
                m.guide=('Retrace route',*trail[-1])

    def update(self,m,v):
        self.guide_return(m,v)
        stop=self.stops[m.stage]
        letters=stop.action in ('Deliver letters','Pick up letter') and not stop.site.contains(*stop.point)
        goal=stop.point
        if letters:
            # Plan to open pavement in front of a wall-mounted box. A route
            # to the slot itself can cut across a corner or enter the home.
            u,d=stop.site.local(*goal)
            if d>-.95:goal=stop.site.point(u,-1.24)
        layers=tuple(w for w in getattr(v,'wall_layers',()) if w) if stop.path or letters else ()
        if layers and v.on_city_foot() and v.camera and 1.45<math.dist(v.camera[:2],goal)<120 and not (
                letters and (v.shop_counter() or neighbors.inside(v))):
            from pnw.walk_routes import Guide
            here=v.camera[:2]
            if not self.detour or self.detour.stale(here,goal,layers):
                self.detour=Guide(here,goal,v.walk_height,layers)
            sticks=getattr(v,'pad_sticks',None)
            if sticks and math.hypot(*sticks[:2])>.5:
                obstacle=self.detour.obstruction(here,v.age)
                if obstacle:
                    self.detour=Guide(here,goal,v.walk_height,layers,(*self.detour.avoid[-3:],obstacle))
            else:self.detour.since=None
            hint=self.detour.next(here)
            if hint:m.guide=hint
            elif goal!=stop.point:m.guide=('Approach mailbox',*goal)
            elif self.detour.avoid and self.detour.path:m.guide=None
        else:self.detour=None
        m.target=(stop.destination(),*stop.point)
        action=stop.action
        if stop.station is not None:
            action+=(' · left' if stop.station<0 else ' · right' if stop.station else ' · center')
        if action in ('Deliver parcel','Deliver clothes','Deliver book'):
            action+=f' F{stop.level+1}'
            home=neighbors.inside(v)
            if home and (home.x,home.z)==(stop.site.x,stop.site.z) and neighbors.unit(v,home)!=stop.level:
                action=f'Use lift to F{stop.level+1}'
            car=getattr(m,'cargo_car',None)
            if car and (car not in v.parked_cars or car.parked_at<=m.loaded_at or math.dist((car.x,car.z),stop.point)>=32):
                action='Park loaded vehicle within 32 m'
        prompt='E · ' if self.ready(m,v) else ''
        m.title=f'{m.stage+1}/{len(self.stops)} {prompt}{action}'

    def dog(self,m,v,ground):
        if self.name!='Dog walking' or not m.stage or v.shop_counter() or neighbors.inside(v):return
        from pnw.market_life import leashed_dog
        x,z,yaw=v.camera[:3]
        return leashed_dog((0,x,ground(x,z),z,math.degrees(yaw)),yaw,v.age*6,ground)

    def props(self,stage,x,z,ground,room):
        for i,stop in enumerate(self.stops):
            e=stop.site
            a,b=stop.point
            if e is None or math.hypot(a-x,b-z)>55:continue
            angle=math.degrees(math.atan2(e.nx,e.nz))
            if i==stage and stop.action=='Pick up library hold' and room==e:
                from pnw import workrooms
                yield workrooms.prop(e,ground,workrooms.fixtures(e)['Returns'],.99,33,1)
                continue
            if i==stage and mailroom(e) and room==e and (stop.station is not None or stop.action in ('Collect parcel','Collect letter bag')):
                from pnw import workrooms
                key='Local' if stop.station==-1 else 'Scale'
                model=37 if stop.action in ('Collect letter bag','Drop at scale') else 0
                yield workrooms.prop(e,ground,workrooms.fixtures(e)[key],.98 if key=='Local' else 1.15,model,2)
                continue
            if i==stage and stop.station is not None and room==e and e.kind in ('warehouse','post_office') and self.name!='Robot technician':
                a,b=e.point(stop.station*(e.width-.67),3.75)
                yield 73,a,e.floor(ground,a,b)+(1.23 if e.kind=='warehouse' and not stop.station else 1.06),b,angle,0,0
            if i>=stage:
                if stop.action=='Collect litter':
                    yield 73,a,ground(a,b)+.03,b,angle,2,0
                elif stop.action=='Meet dog':
                    yield 7,a,ground(a,b),b,angle,0,0
                elif stop.action.startswith('Empty') or stop.action=='Load bags':
                    yield 73,a,ground(a,b)+1.02,b,angle,2 if stop.action=='Empty recycling' else 1,0
                elif stop.action=='Collect parcel' and room==e:
                    a,b=e.point(-.72,3.76)
                    yield 73,a,e.floor(ground,a,b)+1.05,b,angle,0,0
                elif stop.action=='Take return' and e.floors==1:
                    a,b=e.point(.79,-.56)
                    yield 73,a,e.main-e.landing,b,angle,0,0

    def abandoned(self):
        pass

    def completed(self,v):
        return ''

    def work(self,m,v):
        if v.career.mission is not m or not self.ready(m,v):return False
        stop=self.stops[m.stage]
        if stop.action=='Deliver letters':
            from pnw.mail_service import walking_delivery
            walking_delivery(v,stop.site,self.employer)
        if stop.outside:
            m.cargo_car=self.vehicle(v)
            m.loaded_at=m.cargo_car.parked_at
        if stop.action in ('Water flowers','Prune plants'):
            gardens=v.career.gardens
            gardens[stop.point]=True
            if len(gardens)>32:del gardens[next(iter(gardens))]
        if not m.stage and v.camera:self.trail=[v.camera[:2]]
        m.stage+=1
        if m.stage==len(self.stops):
            if self.employer and isinstance(stop.site,Entry):
                memory=v.street.memory
                memory.delivered(self.employer,neighbors.staff(v,self.employer))
                memory.save()
            note=self.completed(v)
            if self.resident_stop:
                who=neighbors.settle(v,self.resident_stop.site,level=self.resident_stop.level)
                neighbors.bond(v,who)
            m.finish(v,True)
            if note:v.photo_hint+=' · '+note
        else:
            self.update(m,v)
            v.photo_hint='Next · '+m.target[0]
            v.hint_until=v.age+3
        return True


def locker_run(room,e):
    return Round('Locker transfer · '+e.label,[Stop(room,'Collect at left locker',room.locker()),
                 Stop(e,'Deliver to lobby locker',e.post)],Labor('43-5021.00',20))


def offers(v,origin=None):
    for job in routes(v,origin):yield job.quote(v)


def routes(v,origin):
    if not v.on_city_foot() or not v.camera:return
    here=v.camera[:2]
    homes=[e for e in getattr(v.neighborhood,'entries',()) if e.post and math.dist(here,e.post)<120]
    from pnw import work_shifts,utility_calls,municipal
    yield from utility_calls.offers(v)
    yield from work_shifts.offers(v,getattr(v.neighborhood,'doors',()),homes)
    yield from municipal.offers(v)
    if not homes:return
    route=[]
    while homes and len(route)<4:
        e=min(homes,key=lambda e:(e!=origin,math.dist(here,e.post),e.x,e.z))
        route.append(e)
        homes.remove(e)
        here=e.post
    yield from work_shifts.sidewalk_jobs(v,route)
    from pnw import trades
    yield from trades.calls(v,route)
    yield from trades.yard_jobs(v,route)
    if len(route)>1:
        yield Round('Mail route',[Stop(e,'Deliver letters',e.post) for e in route],Labor('43-5052.00',10+4*len(route)))
    if route[0].floors>1:
        store=min((d for d in v.neighborhood.doors if d.locker()),
                  key=lambda d:math.dist(route[0].post,d.locker()),default=None)
        if store:yield locker_run(store,route[0])
    depot=min((d for d in v.neighborhood.doors
               if d.kind in ('post_office','warehouse','market','fuel','retail','travel_center','hardware')),
              key=lambda d:(d.kind!='post_office',math.dist(route[0].post,(d.x,d.z))),default=None)
    if depot:
        e=route[0]
        level=int(neighbors.address(e,0)[:4],16)%e.floors
        recipient=neighbors.resident(neighbors.address(e,level)).name
        pickup=collection_point(depot,depot.point(0,2.85))
        yield Round('Parcel for '+recipient,[Stop(depot,'Collect parcel',pickup),
                    Stop(e,'Deliver parcel',e.point(0,.82),level)],Labor('43-5021.00',25))
        yield Round('Ship a return',[Stop(e,'Take return',e.post),
                    Stop(depot,'Ship at counter',depot.point(0,2.85))],Labor('43-5021.00',20))
    for side,name in ((-1,'trash'),(1,'recycling')):
        stops=[Stop(e,'Empty '+name,e.point(e.local(*e.bins)[0]+side*.375,e.local(*e.bins)[1]))
               for e in route if e.bins]
        if stops:yield Round(name.title()+' collection',stops,Labor('53-7081.00',5+5*len(stops)))
    task='Prune plants' if v.weather in (2,5,6) else 'Water flowers'
    beds=[Stop(e,task,e.bed) for e in route if e.bed]
    if beds:yield Round('Garden care',beds,Labor('37-3011.00',15*len(beds)))


def near_box(v):
    if not v.on_city_foot() or not v.camera or v.upper_room or v.shop_counter():return
    home=neighbors.inside(v)
    if home:
        if (home.floors>1 and home.post and neighbors.unit(v,home)==0
                and home.local(*v.camera[:2])[0]>.45 and math.dist(v.camera[:2],home.post)<.8):
            return home
        return
    x,z=v.camera[:2]
    return next((e for e in getattr(v.neighborhood,'entries',()) if e.post and e.floors==1
                 and math.dist((x,z),e.post)<1.55 and e.local(x,z)[1]<0),None)


def mailroom(room):
    return getattr(room,'kind',None)=='post_office' and room.depth>=9 and not room.form


def collection_point(room,default,side=0):
    if not mailroom(room):return default
    from pnw.workrooms import stand
    return stand(room,'Local' if side==-1 else 'Scale')


def carrier(room,homes):
    """Pick up a round at the branch, then walk mailbox to mailbox."""
    from pnw.workrooms import stand
    start=here=stand(room,'Scale')
    stops=[Stop(room,'Collect letter bag',start,station=0)]
    available={e.post:e for e in homes if e.post and math.dist((room.x,room.z),e.post)<=120}
    while available and len(stops)<5:
        here=min(available,key=lambda p:(math.dist(here,p),p))
        stops.append(Stop(available.pop(here),'Deliver letters',here))
    if len(stops)>=3:
        return Carrier('Postal carrier',stops,Labor('43-5052.00',10+4*(len(stops)-1)),room)


class Carrier(Round):
    def available(self,v):
        from pnw.opening_hours import open_now
        return open_now(v,self.employer)

    def ready(self,m,v):
        return (m.stage>0 or self.available(v)) and super().ready(m,v)

    def update(self,m,v):
        super().update(m,v)
        if not m.stage:
            if not self.available(v):m.title='Mailroom closed'
            elif not self.ready(m,v):m.title='Use staff aisle on right · Collect letters by scale'
            else:m.title='E · Collect letters at scale'


class Collection(Carrier):
    """A cancelled pickup leaves the letter available for the next round."""
    def __init__(self,room,to,home):
        from pnw.workrooms import stand
        self.letters=(to,)
        super().__init__('Collect outgoing mail',[Stop(home,'Pick up letter',home.post),
                         Stop(room,'Drop at scale',stand(room,'Scale'),station=0)],Labor('43-5052.00',10),room)

    def available(self,v):
        from pnw.mail_service import POSTED
        row=v.street.memory.letters.get(self.letters[0])
        return bool(row and row[1]==POSTED and super().available(v))

    def update(self,m,v):
        Round.update(self,m,v)

    def ready(self,m,v):
        return self.available(v) and Round.ready(self,m,v)

    def completed(self,v):
        from pnw.mail_service import advance,POSTED
        advance(v.street.memory,self.letters[0],POSTED)
        neighbors.log_shift(v,self.employer)
        return 'Letter ready for sorting'
