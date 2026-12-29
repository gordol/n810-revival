"""Local, clock-driven walks for local residents on connected mapped footways."""
from bisect import bisect_right
import math

from pnw import neighbors
from pnw.home_interior import STOREY


def project(point,line,ends):
    best=(float('inf'),0.)
    for i,(a,b) in enumerate(zip(line,line[1:])):
        length=ends[i+1]-ends[i]
        if length<.01:continue
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        x,z=point[0]-a[0],point[1]-a[1]
        t=max(0.,min(length,x*dx+z*dz))
        best=min(best,(math.hypot(x-t*dx,z-t*dz),ends[i]+t))
    return best


def sidewalk(routes,home,work):
    """Keep both ends on a public path. Don't shortcut across an unmapped block."""
    best=None
    if hasattr(routes,'nearby'):routes=routes.nearby(*home)
    starts=[]
    for way,line,ends,*_ in routes:
        if way<0:continue
        left,a=project(home,line,ends)
        if left>16:continue
        starts.append((left,line,ends,a))
        right,b=project(work,line,ends)
        distance=abs(a-b)
        if right>16 or not 6<=distance<=150:continue
        score=left+right+.12*distance
        if not best or score<best[0]:best=score,(line,ends,a,b)
    if best:return best[1]
    if starts:return connected_walk(routes,starts,home,work)


def connected_walk(routes,starts,home,work):
    """Join split walks only at shared map vertices. Called once per commute."""
    from heapq import heappop,heappush
    from collections import defaultdict
    links=defaultdict(dict)
    targets={}
    def joins(line,ends,d):
        i=min(len(line)-2,bisect_right(ends,d)-1)
        a,b=map(tuple,line[i:i+2])
        t=(d-ends[i])/max(.001,ends[i+1]-ends[i])
        p=tuple(x+(y-x)*t for x,y in zip(a,b))
        for node in (a,b):yield node,p,math.dist(node,p)
    for way,line,ends,*_ in routes:
        if way<0 or len(line)<2:continue
        for a,b in zip(line,line[1:]):
            if math.dist(a,home)>166 and math.dist(b,home)>166:continue
            a,b=tuple(a),tuple(b)
            links[a][b]=links[b][a]=math.dist(a,b)
        right,d=project(work,line,ends)
        if right<=16:
            for node,p,run in joins(line,ends,d):
                targets[node]=min(targets.get(node,(math.inf,)),(right+.12*run,run,p))
    if not targets:return
    todo=[]
    for left,line,ends,d in starts:
        for node,p,run in joins(line,ends,d):
            heappush(todo,(left+.12*run,run,node,(p,)))
    visited=set()
    best=None
    while todo and len(visited)<256:
        score,run,node,path=heappop(todo)
        if node in visited or run>150:continue
        visited.add(node)
        path=path+(node,)
        if node in targets:
            cost,last,p=targets[node]
            if 6<=run+last<=150 and (not best or score+cost<best[0]):
                best=score+cost,path+(p,)
        for other,length in links[node].items():
            if other not in visited:heappush(todo,(score+.12*length,run+length,other,path))
    if best:
        line=[best[1][0]]
        ends=[0.]
        for p in best[1][1:]:
            if p!=line[-1]:
                ends.append(ends[-1]+math.dist(line[-1],p))
                line.append(p)
        return line,ends,0.,ends[-1]


def to_doors(path,e,d):
    line,ends,a,b=path
    def at(t):
        i=min(len(line)-2,bisect_right(ends,t)-1)
        u=(t-ends[i])/max(.001,ends[i+1]-ends[i])
        return tuple(x+(y-x)*u for x,y in zip(line[i],line[i+1]))
    middle=[p for p,t in zip(line,ends) if min(a,b)<t<max(a,b)]
    points=[e.point(0,-.7),at(a),*(middle if a<b else reversed(middle)),at(b),d.point(0,-.7)]
    return polyline(points)


def polyline(points):
    line=[points[0]]
    ends=[0.]
    for p in points[1:]:
        distance=math.dist(line[-1],p)
        if distance>.01:
            line.append(p)
            ends.append(ends[-1]+distance)
    return line,ends,0.,ends[-1]


def candidates(v,hood,memory):
    # Never evict a player relationship just to populate a sidewalk.
    from pnw.walk_routes import planner
    layers=tuple(w for w in getattr(v,'wall_layers',()) if w)
    here=v.camera[:2]
    homes=sorted(hood.entries,key=lambda e:math.dist(here,(e.x,e.z)))
    for index,e,level in ((i,e,level) for i,e in enumerate(homes) for level in range(e.floors)):
        who=neighbors.address(e,level)
        job=memory.locals.get(who)
        if not job and (level or index>=24 or len(memory.locals)>=192):continue
        yield
        used={row[0] for row in memory.locals.values()}
        choices=sorted((d for d in hood.doors if d.name and d.kind!='worship' and
                        math.dist((e.x,e.z),(d.x,d.z))<155 and
                        (neighbors.business(d)==job[0] if job else neighbors.business(d) not in used)),
                       key=lambda d:math.dist((e.x,e.z),(d.x,d.z)))
        for d in choices[:4]:
            yield
            path=sidewalk(hood.foot_routes,e.point(0,-2),d.point(0,-1))
            if not path:continue
            line=to_doors(path,e,d)[0]
            points=[line[0]]
            for p in line[1:]:
                part=(yield from planner(points[-1],p,v.walk_height,layers,limit=220)) if layers else [p]
                if not part:break
                points.extend(part)
            else:
                if not job:
                    if who in memory.locals:break
                    if any(row[0]==neighbors.business(d) for row in memory.locals.values()):continue
                    neighbors.settle(v,e,level,d)
                hood.commutes=None
                hood.door_paths[who]=(*polyline(points),d)
                break
        # Prefer the walkable jobs. Match a few more residents to workplaces
        # with a mapped drive in both directions, one candidate per tick.
        if level or who in memory.locals or not v.traffic.network:continue
        from pnw.local_drives import shared_street
        origin=e.post or e.point(0,-2.)
        distant=sorted((d for d in hood.doors if d.name and d.kind!='worship' and
                        180<math.hypot(d.x-e.x,d.z-e.z)<460 and neighbors.business(d) not in used),
                       key=lambda d:math.dist(origin,(d.x,d.z)))
        for d in distant[:6]:
            yield
            if who in memory.locals or len(memory.locals)>=192:break
            goal=d.point(0,-1.)
            if shared_street(v.traffic,origin,goal) and shared_street(v.traffic,goal,origin):
                if not any(row[0]==neighbors.business(d) for row in memory.locals.values()):
                    neighbors.settle(v,e,level,d)
                    break


def populate(v):
    hood=v.neighborhood
    if v.time_mode!=3 or not hood or not (getattr(hood,'foot_routes',()) or v.traffic.network):return
    memory=v.street.memory
    state=getattr(hood,'staffing',None)
    layers=tuple(w for w in getattr(v,'wall_layers',()) if w)
    if (not state or state[0] is not hood.entries or state[1] is not hood.foot_routes
            or state[2] is not memory or state[4]!=layers or state[5] is not hood.doors):
        hood.door_paths={}
        hood.staffing=hood.entries,hood.foot_routes,memory,candidates(v,hood,memory),layers,hood.doors
        hood.commutes=None
    next(hood.staffing[3],None)


def links(v):
    hood=v.neighborhood
    memory=v.street.memory
    cache=getattr(hood,'commutes',None)
    if cache and cache[0] is hood.entries and cache[1] is hood.foot_routes and cache[2] is memory:
        return cache[3]
    doors={neighbors.business(d):d for d in hood.doors}
    paths={}
    for e in hood.entries:
        for level in range(e.floors):
            who=neighbors.address(e,level)
            job=memory.locals.get(who)
            if not job or job[0] not in doors:continue
            d=doors[job[0]]
            if math.hypot(d.x-e.x,d.z-e.z)>180:continue
            saved=getattr(hood,'door_paths',{}).get(who)
            if saved and saved[-1]==d:paths[who]=saved
            elif not any(getattr(v,'wall_layers',())):
                path=sidewalk(hood.foot_routes,e.point(0,-2),d.point(0,-1))
                if path:paths[who]=(*to_doors(path,e,d),d)
    hood.commutes=hood.entries,hood.foot_routes,memory,paths
    return paths


def transit(v,with_direction=False):
    if v.time_mode!=3 or not v.neighborhood or not v.street.memory.locals:return
    hour=neighbors.hour(v)
    from pnw.opening_hours import shifts
    for who,(line,ends,a,b,room) in links(v).items():
        speed=1.25+int(who[1],16)*.015
        distance=abs(a-b)
        schedule=shifts(v,who,room)
        if not schedule or any(start<=hour<end for start,end in schedule):continue
        arrival=min((start-hour for start,end in schedule if hour<start),default=24)
        departure=min((hour-end for start,end in schedule if hour>=end),default=24)
        inbound=arrival<departure
        if inbound:elapsed=distance/speed-arrival*30
        else:
            elapsed=departure*30
            a,b=b,a
        if 0<=elapsed<distance/speed:
            direction=1 if b>a else -1
            at=a+direction*elapsed*speed
            i=min(len(line)-2,bisect_right(ends,at)-1)
            x,z=line[i]
            dx,dz=line[i+1][0]-x,line[i+1][1]-z
            t=(at-ends[i])/max(.001,ends[i+1]-ends[i])
            row=who,(x+t*dx,z+t*dz,math.degrees(math.atan2(dx*direction,dz*direction)),
                       elapsed*speed*12/1.35%12)
            yield (*row,inbound) if with_direction else row


def walkers(v,ground):
    populate(v)
    x,z=v.camera[:2]
    for who,(a,b,yaw,phase),inbound in transit(v,True):
        if math.hypot(a-x,b-z)>90:continue
        key=neighbors.actor_key(who)
        v.street.activity[key]=('work' if inbound else 'home',0,who)
        yield 0,a,ground(a,b),b,yaw,phase,key


def family_actor(v):
    e=neighbors.inside(v)
    if not e or not e.wings or v.neighborhood.downstairs:return
    level=neighbors.unit(v,e)
    host=neighbors.settle(v,e)
    relative=neighbors.relative(host,e)
    if not relative:return
    role,who=relative
    memory=v.street.memory
    if who not in memory.locals:
        neighbors.keep_customer(v)
        memory.locals.move_to_end(host)
        neighbors.remember(memory.locals,who,('','Home studio',0,''))
        memory.dirty=True
        v.neighborhood.commutes=None
    # From the bookcase to the kitchen through the actual passage. Dwell
    # at each end so there's time to have a conversation.
    clock=(v.age+int(who[:2],16))%68
    travel=e.depth-.96-1.65
    toward=clock<34
    t=min(travel,(clock%34)*1.1)
    d=e.depth-.96-t if toward else 1.65+t
    x,z=e.point(e.passage,d)
    yaw=math.degrees(math.atan2(e.nx,e.nz))+(0 if toward else 180)
    if t==travel:yaw+=90
    key=neighbors.actor_key(who)
    v.street.activity[key]='home',0,who
    return 0,x,e.main+level*STOREY,z,yaw,12.5 if t==travel else t*12/1.35%12,key
