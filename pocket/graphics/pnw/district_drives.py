"""Plan cross-district shifts off the render thread, without building distant meshes."""
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from heapq import heappop, heappush
import json
from math import dist, floor, hypot
import sqlite3
import zlib

from pnw.traffic import make_route, point, traffic_tile
from pnw.local_drives import frontages


def vertex(x,z):
    # Resolve floating point reconstruction of shared, decimetre map nodes.
    return round(x,3),round(z,3)


def tip(span,end):
    x,z,dx,dz,start,*_=span
    return vertex(x+dx*(end-start),z+dz*(end-start))


class Streets:
    """Directed surface graph. Never join nearby lanes or geometric crossings."""
    def __init__(self,network):
        self.network=network
        self.by_cell=defaultdict(list)
        self.edges=defaultdict(list)
        for key,road in network.items():
            if road.motorway or road.multilane or road.center_buffer:continue
            for cell in road[2]:self.by_cell[cell].append(key)
            for s,end in zip(*road[:2]):
                if s[5] or s[6] not in (None,-1):continue
                a=vertex(*s[:2])
                b=tip(s,end)
                self.edges[a].append((end-s[4],b))

    def link(self,source,start,dest,finish,limit):
        """Join two exact lane stations through surveyed nodes, facing forward."""
        s=bisect_left(source[1],start)
        t=bisect_left(dest[1],finish)
        a=point(source,start,0.)[:2]
        b=point(dest,finish,0.)[:2]
        first=tip(source[0][s],source[1][s])
        last=vertex(*dest[0][t][:2])
        if source is dest and s==t and start<finish:return [a,b]
        queue=[(dist(a,first)+dist(first,b),dist(a,first),first,a)]
        prev={}
        while queue and len(prev)<6000:
            estimate,run,node,parent=heappop(queue)
            if estimate>limit:break
            if node in prev:continue
            prev[node]=parent
            if node==last:
                line=[b,node]
                while node!=first:
                    node=prev[node]
                    line.append(node)
                return [a,*reversed(line)]
            for length,nxt in self.edges.get(node,()):
                if nxt in prev:continue
                # No reversing direction at the departure or arrival node.
                if node==first or nxt==last:
                    dx,dz=(nxt[0]-node[0])/length,(nxt[1]-node[1])/length
                    if node==first and dx*source[0][s][2]+dz*source[0][s][3]<-.7:continue
                    if nxt==last and dx*dest[0][t][2]+dz*dest[0][t][3]<-.7:continue
                heappush(queue,(run+length+dist(nxt,b),run+length,nxt,node))

    def commute(self,origin,goal):
        best=min(frontages(self,origin,both=True),default=None)
        other=min(frontages(self,goal,both=True),default=None)
        if not best or not other:return
        for _,k,start in sorted(frontages(self,origin,both=True)):
            if k//2!=best[1]//2:continue
            for _,j,end in sorted(frontages(self,goal,both=True)):
                if j//2!=other[1]//2:continue
                line=self.link(self.network[k],start,self.network[j],end,3600.)
                if line:
                    path=lane(line)
                    if path and 450<path[1][-1]<3450:return path,0.,path[1][-1]


def lane(line):
    """Offset the route once, then round the right-lane corners for cab-over turns."""
    road=make_route(line)
    if not road[0]:return
    centers=[point(road,d,1.8)[:2] for d in (0.,*road[1])]
    curve=[centers[0]]
    bends=[]
    for a,b,c in zip(centers,centers[1:],centers[2:]):
        u,v=dist(a,b),dist(b,c)
        if min(u,v)<.05:continue
        dot=((b[0]-a[0])*(c[0]-b[0])+(b[1]-a[1])*(c[1]-b[1]))/(u*v)
        if dot<-.7:return
        if dot>.97:
            curve.append(b)
            continue
        r=min(4.8,.45*u,.45*v)
        left=tuple(y+(x-y)*r/u for x,y in zip(a,b))
        right=tuple(y+(x-y)*r/v for x,y in zip(c,b))
        bends.append(len(curve))
        for t in (0.,.2,.4,.6,.8,1.):
            curve.append(tuple((1-t)**2*x+2*t*(1-t)*y+t*t*z for x,y,z in zip(left,b,right)))
    curve.append(centers[-1])
    route=make_route(curve,lane_count=1)
    if not route[0]:return
    route.bends=tuple(route[1][i-1] for i in bends if i<=len(route[1]))
    return route


@dataclass(frozen=True)
class Address:
    label:str
    post:tuple


def sites(path,tiles,center,employment,collection):
    """Use real house numbers and the same doors as nearby shop interiors."""
    from pnw.storefronts import Frontages
    from pnw.regional_scenery import inside_building
    revision=path.stat().st_mtime_ns
    shops=Frontages(lambda x,z:inside_building(path,revision,x,z))
    houses=[]
    doors=[]
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        for i,j in tiles:
            if hypot(i*512+256-center[0],j*512+256-center[1])<420:continue
            def rows(kind):
                for blob, in db.execute('SELECT data FROM features WHERE tx=? AND tz=? AND model=?',(i,j,kind)):
                    yield json.loads(zlib.decompress(blob))
            for row in rows('house') if collection else ():
                if len(row)<6:continue
                tags=row[5]
                if tags.get('street') and tags.get('number'):
                    houses.append(Address(f"{tags['number']} {tags['street']}",(row[2]/10,row[3]/10)))
            if not employment:continue
            for x,z,name,*tags in rows('place'):
                if name and tags:
                    shops.add(x/10,z/10,name,tags[0],brand=tags[2] if len(tags)>2 else '',
                              hours=tags[4] if len(tags)>4 else '')
            for height,ring,x,z,*rest in rows('building'):
                if height<=3.4 or not 3<=len(ring)<=250:continue
                if not any((floor((x+u)/640),floor((z+v)/640)) in shops.cells for u,v in ring):continue
                tags=rest[1] if len(rest)>1 else {}
                shops.draw([((x+u)/10,(z+v)/10) for u,v in ring],lambda *_:0.,None,False,
                           doors,use=tags.get('use'),doors_only=True)
    return houses,doors


def section(road,start,end):
    return [point(road,start,0.)[:2],*(s[:2] for s in road[0] if start<s[4]<end),point(road,end,0.)[:2]]


def extend(graph,road,rows,choices):
    """Follow a connected street to another residential run. Leave transit streets clean."""
    start=rows[0][0]-10
    end=rows[-1][0]
    for _,other,extra in choices:
        if other is road:continue
        goal=extra[0][0]-10
        link=graph.link(road,end,other,goal,2650.)
        if not link:continue
        route=lane(section(road,start,end)+link[1:-1]+section(other,goal,extra[-1][0]))
        if not route or route[1][-1]<650:continue
        # The first ten metres of the route are reserved for staging.
        stops=[]
        for street,group in ((road,rows),(other,extra)):
            for at,e in group:
                x,z=point(street,at,1.8)[:2]
                best=(float('inf'),0)
                for s,b in zip(*route[:2]):
                    a,c,dx,dz,d=s[:5]
                    t=max(0.,min(b-d,(x-a)*dx+(z-c)*dz))
                    best=min(best,(hypot(x-a-dx*t,z-c-dz*t),d+t))
                if best[0]>1. or (stops and best[1]<stops[-1][0]+6):break
                stops.append((best[1],e))
        if len(stops)==len(rows)+len(extra) and abs(stops[0][0]-10)<.2:
            return route,stops


def plan(path,center,starts,homes):
    """Return only a handful of sampled drives. Drop the graph after planning."""
    from pnw.municipal import beats
    from pnw import neighbors,town
    x,z=center
    tiles=[(floor(x/512)+i,floor(z/512)+j) for i in range(-3,4) for j in range(-3,4)]
    graph=Streets(dict(item for tile in tiles for item in traffic_tile(path,*tile)))
    if not graph.edges:return {},[]
    houses,doors=sites(path,tiles,center,bool(homes),bool(starts))
    choices=beats(graph,[e for e in houses if 700<dist(e.post,center)<1750],center,reach=1800)
    district=town.district(x,z)[0] if choices else ''
    if district:
        choices.sort(key=lambda row:town.district(*row[2][0][1].post)[0]==district)
    shifts={}
    used=set()
    for kind,road,rows in starts:
        options=[c for c in choices if id(c[1]) not in used][:64]
        result=extend(graph,road,rows,options)
        if result:
            shifts[kind]=result
            for _,street,group in options:
                if group[-1][1]==result[1][-1][1]:used.add(id(street))
    commutes=[]
    filled=set()
    for who,origin,employer in homes:
        options=sorted((d for d in doors if 720<dist(origin,(d.x,d.z))<2050 and
                       (not employer or neighbors.business(d)==employer)),key=lambda d:dist(origin,(d.x,d.z)))
        for d in options[:24]:
            key=neighbors.business(d)
            if key in filled:continue
            goal=d.point(0,-1.)
            there=graph.commute(origin,goal)
            if not there:continue
            back=graph.commute(goal,origin)
            if back:
                commutes.append((who,d,there,back))
                filled.add(key)
                break
        if len(commutes)>=3:break
    return shifts,commutes


def prepare(v,x,z):
    """One background request at a time. Never rewrite a shift after acceptance."""
    from pnw import neighbors,municipal
    hood=v.neighborhood
    if not getattr(hood,'scenery_path',None) or not hood.entries:return
    memory=v.street.memory.locals
    pending=getattr(hood,'trip_planning',None)
    if pending:
        future,jobs,addresses=pending
        if not future.done():return
        hood.trip_planning=None
        shifts,commutes=future.result()
        for kind,(road,rows) in shifts.items():
            job=jobs[kind]
            if (v.municipal.get(kind) is not job or job.finished or job.claimed or
                    job.at!=job.rows[0][0]-10 or job.truck.disabled or job.truck.parked_motion):continue
            beat=municipal.Beat(kind,road,rows)
            beat.truck=job.truck
            beat.idle=job.idle
            v.municipal[kind]=beat
        routes=hood.city_routes
        for who,d,there,back in commutes:
            key=neighbors.business(d)
            if who not in memory and len(memory)<192 and all(row[0]!=key for row in memory.values()):
                neighbors.settle(v,addresses[who],0,d)
            if who in memory and memory[who][0]==key:
                routes[who]=d,there,back
        while len(routes)>18:del routes[next(iter(routes))]
    jobs={k:j for k,j in v.municipal.items() if not j.claimed and not j.finished
          and not getattr(j,'planned',False) and not hasattr(j.road,'bends')}
    cell=floor(x/512),floor(z/512)
    enlist=v.time_mode==3 and getattr(hood,'commute_cell',None)!=cell
    if not enlist and not jobs:return
    if not hasattr(hood,'city_routes'):hood.city_routes={}
    addresses={}
    homes=[]
    if enlist:
        hood.commute_cell=cell
        for e in sorted(hood.entries,key=lambda e:hypot(e.x-x,e.z-z)):
            who=neighbors.address(e,0)
            if who in hood.city_routes:continue
            employer=memory[who][0] if who in memory else ''
            if who in memory and not employer:continue
            addresses[who]=e
            homes.append((who,e.post or e.point(0,-2.),employer))
            if len(homes)==10:break
    starts=[]
    for k,j in jobs.items():
        j.planned=True
        starts.append((k,j.road,j.rows))
    if starts or homes:
        # Never queue route searches ahead of traffic tiles, voices or player meshes.
        if not hood.drive_planner:
            hood.drive_planner=ThreadPoolExecutor(max_workers=1,thread_name_prefix='district-drives')
        future=hood.drive_planner.submit(plan,hood.scenery_path,(x,z),starts,homes)
        hood.trip_planning=future,jobs,addresses
