"""Local mail. Letters and delivered parcels persist in the neighborhood save."""
from math import atan2, cos, degrees, dist, sin

from pnw import neighbors
from pnw.foot_traffic import OUTDOOR_WALKER
from pnw.street_memory import identity,remember

CARRIER=OUTDOOR_WALKER|2107
POSTED,BRANCH,SORTED,DELIVERED,READ=range(5)
STATUS=('Outgoing','At branch','Sorted','In mailbox','Read')
SUBJECTS=('Birthday card','Dinner invitation','Wedding invitation','Thank you note',
          'School reunion','Garden club','Holiday card','Game night')


def send(memory,sender,to):
    if sender==to or to in memory.letters:return False
    if len(memory.letters)>=256:
        old=next((k for k,r in memory.letters.items() if r[1]==READ),None)
        if not old:return False
        del memory.letters[old]
    remember(memory.letters,to,[sender,POSTED])
    memory.dirty=True
    return True


def advance(memory,to,state):
    letter=memory.letters.get(to)
    if not letter or letter[1]!=state or state>=READ:return False
    letter[1]+=1
    memory.dirty=True
    return True


def held_by_truck(v,to):
    from pnw.municipal import MAIL
    truck=getattr(v,'municipal',{}).get(MAIL)
    return bool(truck and not truck.finished and to in truck.letters[truck.index:])


def walking_delivery(v,site,branch):
    """Foot rounds also bring pre-sorted outside mail to empty boxes."""
    to=neighbors.address(site,0)
    memory=v.street.memory
    if held_by_truck(v,to):return
    if to not in memory.letters or memory.letters[to][1]==READ:
        sender=identity(0,branch,None) if branch else identity(0,-101,(site.x,site.z))
        memory.letters.pop(to,None)
        if send(memory,sender,to):
            advance(memory,to,POSTED)
            advance(memory,to,BRANCH)
    advance(memory,to,SORTED)


def home(v,who):
    if who in v.commuters:return False
    return who not in v.street.memory.locals or neighbors.home_now(v,who)


def describe(v,e):
    who=neighbors.address(e,0)
    letter=v.street.memory.letters.get(who)
    if not letter:return 'No incoming mail'
    sender,state=letter
    subject=SUBJECTS[int(sender[:2],16)%len(SUBJECTS)]
    return f'{STATUS[state]} · {subject} from {neighbors.resident(sender).name}'


def approach(e,curb):
    u,d=e.local(*e.post)
    if d<-2:return e.point(u,d+(-.52 if curb else .58))
    if d>0:return e.point(u-.46,d)
    return e.point(u,d-.65)


def trip(e):
    _,d=e.local(*e.post)
    door=e.point(0,.46 if d>0 else -.46)
    return door,approach(e,False)


def duration(a,b):
    return max(.65,dist(a,b)/1.6)


def walk(a,b,elapsed,ground,key,outward):
    leg=duration(a,b)
    returning=elapsed>=leg+1.1
    if returning:
        elapsed-=leg+1.1
        a,b=b,a
    t=min(1.,elapsed/leg)
    x,z=(p+(q-p)*t for p,q in zip(a,b))
    yaw=atan2(b[0]-a[0],b[1]-a[1])
    y=ground(x,z)
    yield 0,x,y,z,degrees(yaw),elapsed*11%12 if t<1 else 12.5,key
    if returning!=outward:
        yield 73,x+.19*sin(yaw)+.26*cos(yaw),y+.91,z+.19*cos(yaw)-.26*sin(yaw),degrees(yaw),37,1


def drop(job):
    c=job.truck
    door=c.x+1.38*cos(c.heading),c.z-1.38*sin(c.heading)
    return door,approach(job.rows[job.index][1],True)


def foot_path(e):
    # No eligible vehicle frontage, e.g. an internal apartment walkway.
    return (e.approach[-1] if e.approach else e.point(0,-5.)),approach(e,True)


def handoff(job,ground):
    if job.truck and job.truck.working and job.index<len(job.rows):
        yield from walk(*drop(job),job.hold,ground,CARRIER,True)


class Post:
    def __init__(self):
        self.next=0.
        self.walks={}
        self.wait={}
        self.homes={}
        self.sorting=None
        self.foot=self.collection=None
        self.batch_at=0.
        self.customer=None
        from pnw.parcel_routes import Dispatch
        self.parcels=Dispatch()

    def branch(self,v,room,age,route,reserved):
        """Use one clock for the clerk's actual walk and the bin handoff."""
        from pnw.opening_hours import open_now
        if not room or not open_now(v,room):
            self.sorting=None
            return
        # Only accept one envelope from the customer at the front of the
        # queue. Use the lobby clock, including any paused interaction.
        from pnw.branch_layout import counter_clock
        from pnw.market_life import shopper
        number,t=counter_clock(room,age-v.street.delays.get(room,0.))
        if 5<=t<7 and self.customer!=(room,number):
            self.customer=room,number
            sender=identity(shopper(room.name,int(number)%8+51),room,None)
            for to in self.homes:
                if (to not in reserved and to not in v.street.memory.letters
                        and not any(w[2]==to for w in self.walks.values())):
                    if send(v.street.memory,sender,to):
                        advance(v.street.memory,to,POSTED)
                    break
        if room==getattr(route,'employer',None):
            self.sorting=None
            return
        if self.sorting:
            site,to,start=self.sorting
            if site!=room or to in reserved:self.sorting=None
            elif age-start>=6.:
                advance(v.street.memory,to,BRANCH)
                if age-start<9.:return
                self.sorting=None
            else:return
        for to in self.homes:
            row=v.street.memory.letters.get(to)
            if row and row[1]==BRANCH and to not in reserved:
                self.sorting=room,to,age
                break

    def actors(self,v,x,z,ground):
        if self.collection:
            e,start,_=self.collection
            if dist((x,z),e.post)<65:
                yield from walk(*foot_path(e),v.age-start,ground,CARRIER,False)
        if self.foot:
            e,start=self.foot
            if dist((x,z),e.post)<65:
                yield from walk(*foot_path(e),v.age-start,ground,CARRIER,True)
        for who,(e,start,to) in self.walks.items():
            if v.age<start:continue
            if dist((x,z),e.post)>65:continue
            key=neighbors.actor_key(who)
            v.street.activity[key]=('home',0,who)
            yield from walk(*trip(e),v.age-start,ground,key,to is not None)

    def update(self,v,x,z,age):
        if age<self.next:return
        self.next=age+.5
        from pnw import municipal
        memory=v.street.memory
        for who,(e,start,to) in list(self.walks.items()):
            elapsed=age-start
            leg=duration(*trip(e))
            if elapsed>=leg+.6:
                if to:
                    if to in memory.letters and memory.letters[to][1]==READ:del memory.letters[to]
                    send(memory,who,to)
                else:advance(memory,who,DELIVERED)
            if elapsed>=2*leg+1.1:del self.walks[who]
        if not 7<=neighbors.hour(v)<20:
            self.parcels.receive(v,getattr(v.neighborhood,"entries",()),age)
            self.sorting=self.foot=self.collection=None
            return
        entries=getattr(v.neighborhood,'entries',()) or self.homes.values()
        near=sorted((e for e in entries if e.post and dist(e.post,(x,z))<145),
                    key=lambda e:dist(e.post,(x,z)))[:18]
        self.homes={neighbors.address(e,0):e for e in near}
        self.parcels.update(v,x,z,age,near)
        room=getattr(v.neighborhood,'room',None)
        inside=room and room.kind=='post_office' and room.depth>=9
        route=getattr(v.career.mission,'route',None)
        reserved=set()
        if route and not isinstance(route,municipal.Beat):
            reserved.update(getattr(route,'letters',()))
            reserved.update(neighbors.address(s.site,0) for s in getattr(route,'stops',())[v.career.mission.stage:]
                            if getattr(s,'action',None)=='Deliver letters')
        self.branch(v,room if inside else None,age,route,reserved)
        if self.collection:
            site,start,to=self.collection
            if to in reserved:self.collection=None
            elif age-start>=2*duration(*foot_path(site))+1.1:
                advance(memory,to,POSTED)
                self.collection=None
            else:reserved.add(to)
        if self.foot:
            site,start=self.foot
            to=neighbors.address(site,0)
            if to in reserved:self.foot=None
            elif age-start>=2*duration(*foot_path(site))+1.1:
                advance(memory,to,SORTED)
                self.foot=None
            else:reserved.add(to)
        truck=v.municipal.get(municipal.MAIL)
        if truck and not truck.finished:reserved.update(truck.letters[truck.index:])
        if not reserved:self.start_batch(v,near,x,z,age)
        ready=self.process(v,age,inside,reserved)
        if ready and not inside and not truck and v.camera and not self.foot and not self.collection:
            self.dispatch(v,x,z,age,ready)

    def start_batch(self,v,near,x,z,age):
        from pnw import municipal
        memory=v.street.memory
        # Prefer a group with a continuous driveable frontage. A sender and
        # recipient may be the same resident on different letters in a batch.
        if len(near)>=2 and not self.walks and age>=self.batch_at and all(
                k not in memory.letters or memory.letters[k][1]==READ for k in self.homes):
            self.batch_at=age+300
            routes=municipal.beats(v.traffic,near,(x,z))
            group=[e for _,e in routes[0][2]] if routes else near[:3]
            keys=[neighbors.address(e,0) for e in group]
            for i,who in enumerate(keys):
                if home(v,who):
                    self.walks[who]=group[i],age+i*1.4,keys[i-1]

    def process(self,v,age,inside,reserved):
        memory=v.street.memory
        ready=[]
        self.wait={k:t for k,t in self.wait.items() if k in memory.letters and memory.letters[k][1]<READ}
        for to,e in self.homes.items():
            if to in reserved or to not in memory.letters:continue
            sender,state=memory.letters[to]
            if state==READ:continue
            if to not in self.wait or self.wait[to][0]!=state:self.wait[to]=state,age
            elapsed=age-self.wait[to][1]
            if state==POSTED and elapsed>=8:
                if sender not in self.homes:advance(memory,to,POSTED)
                elif not self.foot and not self.collection:
                    self.collection=self.homes[sender],age,to
            elif state==BRANCH and not inside and elapsed>=10:
                advance(memory,to,BRANCH)
                ready.append(e)
            elif state==SORTED:ready.append(e)
            elif state==DELIVERED and elapsed>=3 and to not in self.walks:
                if home(v,to):
                    self.walks[to]=e,age,None
        return ready

    def dispatch(self,v,x,z,age,ready):
        from pnw import municipal
        memory=v.street.memory
        # Give the last collected letter time to clear the sorting bench.
        if any(k in memory.letters and memory.letters[k][1]<SORTED and
               k in self.wait and age-self.wait[k][1]<15 for k in self.homes):return
        choices=municipal.beats(v.traffic,ready,(x,z),single=True)
        if not choices:
            self.foot=ready[0],age
            return
        # Keep the largest batch together. If the normal staging point is
        # occupied, try the same lane farther upstream before deferring.
        _,road,rows=min(choices,key=lambda c:(-len(c[2]),c[0]))
        # Keep a headway even if a relief driver takes over immediately.
        if any(j.road is road and not j.claimed and not j.finished
               and rows[0][0]-18<=j.at<=rows[0][0]+10 for j in v.municipal.values()):return
        for offset in (0,7,14):
            job=municipal.Beat(municipal.MAIL,road,rows)
            if v.road and dist((x,z),job.stops[0].point)<max(40,abs(v.road.speed)*3):continue
            if job.at<offset:break
            if offset and any(s[6] not in (None,-1) or s[5] for s,b in zip(*road[:2])
                              if b>=job.at-offset and s[4]<=job.at):break
            job.at-=offset
            if not municipal.can_stage(v,job):continue
            job.spawn(v)
            job.idle=age+8
            break
