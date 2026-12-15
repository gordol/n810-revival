"""Local, clock-driven walks for known residents on connected mapped footways."""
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
    for way,line,ends,*_ in routes:
        if way<0:continue
        left,a=project(home,line,ends)
        if left>16:continue
        right,b=project(work,line,ends)
        distance=abs(a-b)
        if right>16 or not 6<=distance<=150:continue
        score=left+right+.12*distance
        if not best or score<best[0]:best=score,(line,ends,a,b)
    return best and best[1]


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
            path=sidewalk(hood.foot_routes,e.point(0,-2),d.point(0,-1))
            if path:paths[who]=(*path,d)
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
    relative=neighbors.relative(host)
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
