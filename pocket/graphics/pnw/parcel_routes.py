"""Plan one continuous curb-to-depot-to-apartment drive on the district worker."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from math import atan2,cos,degrees,dist,floor,sin
import sqlite3
import zlib

from pnw import building_styles,homes,municipal,neighbors
from pnw.district_drives import Streets,lane
from pnw.foot_traffic import OUTDOOR_WALKER
from pnw.home_interior import STOREY
from pnw.local_drives import frontages
from pnw.street_memory import remember
from pnw.traffic import point,traffic_tile


def mapped_homes(path,tiles,*,depot=None):
    # Use the same entrance, floor count and resident IDs as the renderer.
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        for tile in tiles:
            models="('building','house')" if depot else "('building')"
            for kind,blob in db.execute(f"SELECT model,data FROM features WHERE tx=? AND tz=? AND model IN {models}",tile):
                height,ring,x,z,*extra=json.loads(zlib.decompress(blob))
                if len(extra)<2 or not extra[0] or len(ring)>250:continue
                tags=extra[1]
                if depot:
                    if not tags.get('number') or not tags.get('street'):continue
                    if dist((x/10,z/10),(depot.x,depot.z))>360:continue
                elif tags.get('use')!='apartments':continue
                pts=[((x+a)/10,(z+b)/10) for a,b in ring]
                if not building_styles.cottage(kind,tags,pts,height):continue
                entries=[]
                seed=building_styles.feature_seed(tags,x*73+z*19)
                homes.house(pts,(),lambda *_:0,None,height,seed,tags,False,entries,plan_only=True)
                if entries and (depot or entries[0].floors>1):yield entries[0]


def curbs(graph,e,goal):
    for _,key,d in sorted(set(frontages(graph,goal))):
        road=graph.network[key]
        x,z,_=point(road,d,1.8)
        if (x-e.x)*e.nx+(z-e.z)*e.nz>0:
            yield road,d


def district(e):
    code=e.postcode.partition(';')[0].strip()
    if len(code)==10 and code[5]=='-' and code[:5].isdigit() and code[6:].isdigit():return code[:5]
    return code


def connect(graph,a,b,limit):
    line=graph.link(*a,*b,limit)
    if line:
        road=lane(line)
        if road and road[1][-1]>18:return line,road[1][-1]


def circuit(graph,hub,senders,buildings,sequence):
    # Only dispatch a round when the truck can return to the same side
    # of the building after both collection and the delivery district.
    pickups=[]
    for e in senders:
        for curb in curbs(graph,e,e.post):
            there=connect(graph,hub,curb,2600.)
            if not there:continue
            back=connect(graph,curb,hub,2600.)
            if back:pickups.append((there[1]+back[1],e,there,back))
    if not pickups:return
    pickups.sort(key=lambda item:(not item[1].street,not district(item[1]),item[0]))
    _,sender,there,back=pickups[sequence%len(pickups)]
    center=point(*hub,1.8)[:2]
    zone=district(sender)
    def priority(e):
        gap=dist(center,(e.x,e.z))
        return (bool(zone) and district(e)!=zone,gap<600,not e.street,gap)
    stops=[]
    origin=hub
    for _ in range(2):
        choices=sorted(buildings,key=priority) if not stops else sorted(buildings,key=lambda e:
                       (district(e)!=district(stops[0][0]),dist((e.x,e.z),last)))
        if not stops and sequence and choices:
            # Rotate the first street within its postal district on later rounds.
            group=1
            while group<min(len(choices),32) and district(choices[group])==district(choices[0]):group+=1
            shift=sequence%group
            choices[:group]=choices[shift:group]+choices[:shift]
        for e in choices[:32]:
            if (e.x,e.z)==(sender.x,sender.z) or (stops and dist((e.x,e.z),last)<30):continue
            for curb in curbs(graph,e,(e.x,e.z)):
                leg=connect(graph,origin,curb,3000. if not stops else 1350.)
                if not leg:continue
                home=connect(graph,curb,hub,3200.)
                if not home:continue
                stops.append((e,leg))
                origin=curb
                last=e.x,e.z
                returning=home
                break
            else:continue
            break
        if not stops:return
    # All legs meet at identical lane stations. Retain each station when
    # rounding intersections, even when the van retraces a street.
    line=[]
    distances=[]
    total=0.
    for segment,length in (there,back,*(leg for _,leg in stops),returning):
        line.extend(segment[1:] if line else segment)
        total+=length
        distances.append(total)
    route=lane(line)
    if not route or abs(route[1][-1]-total)>.1:return
    distances[-1]=route[1][-1]
    targets=[(e,1+sequence%(e.floors-1) if e.floors>1 else 0) for e,_ in stops]
    return route,distances,sender,targets


def depot_homes(branch,entries):
    # Unfurnished lots beyond the current detail radius use porch collection.
    center=branch.x,branch.z
    close=sorted((e for e in entries if dist((e.x,e.z),center)<330),
                 key=lambda e:dist((e.x,e.z),center))
    return [e if e.post else replace(e,post=e.point(0,-.42)) for e in close[:32]]


def plan(path,branch,senders,sequence):
    tiles=[(floor(branch.x/512)+i,floor(branch.z/512)+j) for i in range(-3,4) for j in range(-3,4)]
    graph=Streets(dict(item for tile in tiles for item in traffic_tile(path,*tile)))
    if branch.category=='amenity=post_depot':
        # Warehouse yards can extend beyond the visible homes. Collect
        # addresses independently of camera detail, retaining loaded boxes.
        local={(e.x,e.z):e for e in mapped_homes(path,
               tiles=[t for t in tiles if dist((branch.x,branch.z),((t[0]+.5)*512,(t[1]+.5)*512))<730],
               depot=branch)}
        local.update({(e.x,e.z):e for e in senders})
        senders=depot_homes(branch,local.values())
        if not senders:return
    buildings=None
    offsets=(0,18,42,66,90) if branch.category=='amenity=post_depot' else (0,)
    for offset in offsets:
        gate=branch.x+branch.nx*offset,branch.z+branch.nz*offset
        for hub in curbs(graph,branch,gate):
            if buildings is None:
                buildings=[e for e in mapped_homes(path,tiles) if 180<dist((branch.x,branch.z),(e.x,e.z))<2200]
            if offset:
                # Do not walk through another warehouse on the way out of a large yard.
                from pnw.regional_scenery import inside_building
                revision=path.stat().st_mtime_ns
                a,b=point(*hub,1.8)[:2]
                n=int(dist((branch.x,branch.z),(a,b)))
                if any(inside_building(path,revision,branch.x+(a-branch.x)*i/n,
                                       branch.z+(b-branch.z)*i/n) for i in range(1,n)):continue
            for pool in (buildings,senders):
                if not pool:continue
                run=circuit(graph,hub,senders,pool,sequence)
                if run:return run


COURIER=OUTDOOR_WALKER|2108
PARCEL='parcel'


def carton(x,y,z,yaw=0):
    return 73,x,y,z,yaw,38,1


def porter(path,t,ground,key):
    for a,b in zip(path,path[1:]):
        seconds=max(.01,dist(a,b)/1.6)
        if t<=seconds:break
        t-=seconds
    else:t=seconds  # Hold at the destination during the handoff.
    f=min(t/seconds,1.)
    x,z=(u+f*(v-u) for u,v in zip(a,b))
    h=atan2(b[0]-a[0],b[1]-a[1])
    y=ground(x,z)
    yield 0,x,y,z,degrees(h),t*11%12 if f<1 else 12.5,key


class ParcelRun(municipal.Beat):
    def __init__(self,branch,route,distances,sender,targets):
        self.branch=branch
        self.targets=targets
        self.reached=set()
        self.sender=neighbors.address(sender,0)
        sites=[branch,sender,branch,*(e for e,_ in targets),branch]
        super().__init__(municipal.MAIL,route,list(zip([0.,*distances],sites)))
        self.name='Parcel truck'
        self.letters=()
        actions=['Load at depot','Collect outgoing','Sort and reload',
                 *(f'Deliver F{level+1}' if level else 'Porch delivery' for _,level in targets),'Return to depot']
        levels=[0,0,0,*(level for _,level in targets),0]
        self.stops=tuple(replace(s,action=a,level=i) for s,a,i in zip(self.stops,actions,levels))
        self.key=PARCEL

    def destination(self,stop):
        if stop.site is self.branch:return self.branch.name
        return ' · '.join(filter(None,(stop.destination(),district(stop.site)))) or stop.action

    def spawn(self,v,key=PARCEL):
        super().spawn(v,key)
        self.truck.chassis.payload=0.

    def path(self):
        c=self.truck
        e=self.rows[self.index][1]
        rear=c.x-3.16*sin(c.heading),c.z-3.16*cos(c.heading)
        side=rear[0]+1.7*cos(c.heading),rear[1]-1.7*sin(c.heading)
        if self.index==1:
            from pnw.mail_service import approach
            return rear,side,approach(e,True)
        return rear,side,e.point(0,-.72)

    def times(self):
        path=self.path()
        walk=sum(dist(a,b) for a,b in zip(path,path[1:]))/1.6
        if self.index<3:return walk,(3.8 if self.index==2 else 1.4)
        return walk,4.+2.8*self.targets[self.index-3][1]

    def dwell(self):
        if self.index==len(self.rows)-1:return 1.
        walk,work=self.times()
        return 2*walk+work

    def deliver(self):
        if self.index in self.reached:return
        e,level=self.targets[self.index-3]
        sender=self.sender if self.index==3 else neighbors.business(self.branch)
        remember(self.memory.parcels,neighbors.address(e,level),[sender,False])
        self.memory.dirty=True
        self.reached.add(self.index)
        self.truck.chassis.payload-=2.

    def progress(self):
        if 3<=self.index<len(self.rows)-1 and self.hold>=self.dwell()/2:
            self.deliver()

    def transfer(self):
        c=self.truck
        if self.index==0:c.chassis.payload=4. # dispatch tote
        elif self.index==1:c.chassis.payload+=2.
        elif self.index==2:c.chassis.payload=2.*len(self.targets)
        elif self.index<len(self.rows)-1:self.deliver()

    def boxes(self):
        if not self.truck.working or self.index>=len(self.rows)-1:return 0
        walk,work=self.times()
        if self.index<2:return int(self.hold>=walk+work)
        if self.index==2:return len(self.targets) if self.hold>=walk+work else int(self.hold<walk)
        return int(self.index not in self.reached)

    def props(self,stage,x,z,ground,room):
        c=self.truck
        if self.index==1:
            a,b=self.rows[1][1].post
            if dist((x,z),(a,b))<55 and (not c.working or self.hold<self.times()[0]):
                yield carton(a,ground(a,b)+.04,b)
        if not c.working or self.index>=len(self.rows)-1 or dist((x,z),(c.x,c.z))>85:return
        path=self.path()
        walk,work=self.times()
        t=self.hold
        if self.index in (0,2):
            a,b=self.branch.point(-1.05,-1.12)
            yaw=degrees(atan2(self.branch.nx,self.branch.nz))
            count=0 if t>=walk+work else 1+int(self.index==2 and t>=walk)
            yield 73,a,ground(a,b),b,yaw,39,count
        if self.index>=3 and walk<t<walk+work:
            e,level=self.targets[self.index-3]
            if not level:
                yield from porter(path,t,ground,COURIER)
                return
            # Walk through the door, ride the lift and step into the hall.
            u=t-walk
            lobby=e.point(0,.82)
            y=ground(*path[-1])
            if u<=1 or u>=work-1:
                yield from porter((path[-1],lobby) if u<=1 else (lobby,path[-1]),
                                 u if u<=1 else u-work+1,lambda *_:y,COURIER)
            elif abs(u-work/2)<=1:
                end=e.point(0,2.16)
                returning=u>=work/2
                yield from porter((end,lobby) if returning else (lobby,end),u-work/2+(not returning),
                                 lambda *_:y+level*STOREY,COURIER)
            return
        if t<walk+work:
            yield from porter(path,t,ground,COURIER)
        else:
            yield from porter(path[::-1],t-walk-work,ground,COURIER)


class Dispatch:
    def __init__(self):
        self.receiving={}
        self.pending=None
        self.next=0.
        self.sequence=0

    def receive(self,v,near,age):
        from pnw.mail_service import home
        memory=v.street.memory
        if not self.receiving and all(row[1] for row in memory.parcels.values()):return
        truck=v.municipal.get(PARCEL)
        homes=list(near)
        inside=neighbors.inside(v)
        if inside and inside not in homes:homes.append(inside)
        if truck:homes.extend(e for e,_ in truck.targets)
        for e in homes:
            for i in range(e.floors):
                who=neighbors.address(e,i)
                if who not in memory.parcels or who in self.receiving:continue
                if not memory.parcels[who][1] and home(v,who):
                    self.receiving[who]=e,i,age
        for who,(e,i,start) in tuple(self.receiving.items()):
            if who not in memory.parcels or not home(v,who):
                del self.receiving[who]
                continue
            if age-start>=5+e.depth/1.6 and not memory.parcels[who][1]:
                memory.parcels[who][1]=True
                memory.dirty=True
            if age-start>=6+2*e.depth/1.6:del self.receiving[who]

    def porches(self,v,x,z,ground,uniforms):
        for e in v.neighborhood.entries:
            if e.floors!=1 or dist((x,z),(e.x,e.z))>55:continue
            who=neighbors.address(e,0)
            row=v.street.memory.parcels.get(who)
            if not row:continue
            a,b=e.point(.42,-.72)
            if not row[1]:yield carton(a,ground(a,b)+.02,b)
            if who in self.receiving:
                key=neighbors.actor_key(who)
                path=[e.point(0,.28),e.point(0,-.54)]
                t=v.age-self.receiving[who][2]-5-e.depth/1.6
                if row[1]:
                    path.reverse()
                    uniforms[key]=9
                else:t+=.6
                if 0<=t<.6:yield from porter(path,t,ground,key)

    def actors(self,v,uniforms):
        e=neighbors.inside(v)
        if not e or e.floors==1 or v.neighborhood.downstairs:return
        level=neighbors.unit(v,e)
        who=neighbors.address(e,level)
        row=v.street.memory.parcels.get(who)
        if not row:return
        y=e.main+level*STOREY
        a,b=e.point(.42,2.16)
        if not row[1]:yield carton(a,y+.01,b)
        if who in self.receiving:
            key=neighbors.actor_key(who)
            v.street.activity[key]=('home',0,who)
            if row[1]:uniforms[key]=9
            t=v.age-self.receiving[who][2]-5.
            path=[e.point(-1.32,e.depth-.72),e.point(0,e.end+.25),e.point(0,2.32)]
            if row[1]:
                path.reverse()
                t-=e.depth/1.6
            yield from porter(path,max(0.,t),lambda *_:y,key)

    def update(self,v,x,z,age,near):
        self.receive(v,near,age)
        hood=v.neighborhood
        if not getattr(hood,'scenery_path',None) or not v.camera:return
        if age<self.next:return
        parked=v.municipal.get(PARCEL)
        if parked:
            # Reuse the same van for a later dispatch only after a proper return.
            c=parked.truck
            if (not parked.finished or parked.index!=len(parked.rows) or parked.claimed or
                    c is v.road or c.disabled or c.parked_motion or c not in v.parked_cars):return
            if age<getattr(c,'parked_at',age)+45:return
        if self.pending:
            branch,future=self.pending
            if not future.done():return
            self.pending=None
            self.next=age+45
            if future.cancelled() or branch not in hood.doors:return
            run=future.result()
            if not run:return
            job=ParcelRun(branch,*run)
            if parked:
                if branch!=parked.branch or dist((c.x,c.z),job.stops[0].point)>1.5:return
            elif not municipal.can_stage(v,job):return
            if any(not v.street.memory.parcels.get(neighbors.address(e,i),[None,True])[1]
                   for e,i in job.targets):
                self.sequence+=1
                return
            if parked:
                job.truck=c
                job.memory=v.street.memory
                del c.parked_at
                v.municipal[PARCEL]=job
            else:job.spawn(v)
            self.sequence+=1
            self.next=age+300
            return
        self.next=age+5
        choices=[b for b in hood.doors if (b.kind=='post_office' or b.category=='amenity=post_depot')
                 and dist((x,z),(b.x,b.z))<155 and (not parked or parked.branch==b)]
        if not choices:return
        branch=min(choices,key=lambda b:(b.category!='amenity=post_depot',dist((x,z),(b.x,b.z))))
        if branch.category=='amenity=post_depot':
            near=depot_homes(branch,hood.entries)
        elif not near:return
        if not hood.drive_planner:
            hood.drive_planner=ThreadPoolExecutor(max_workers=1,thread_name_prefix='district-drives')
        self.pending=branch,hood.drive_planner.submit(plan,hood.scenery_path,branch,tuple(near),self.sequence)
