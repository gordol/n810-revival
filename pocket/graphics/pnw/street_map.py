"""Offline street routing and location labels for the driving HUD."""
from functools import lru_cache
import heapq
import json
import math
from pathlib import Path

from pnw.terrain import GRIDS, layout, location

ASSETS=Path(__file__).resolve().parents[1]/'assets/seattle'


def coordinates(x,z):
    _,_,zoom,step,_,_=GRIDS['sound']
    cx,cy,spacing=layout('sound')
    scale=256*(1<<zoom)
    lon=(cx+x*step/spacing)/scale*360-180
    lat=math.degrees(math.atan(math.sinh(math.pi*(1-2*(cy-z*step/spacing)/scale))))
    return lat,lon


@lru_cache(maxsize=1)
def localities():
    return [(name,kind,location('sound',lat/1e7,lon/1e7)) for name,kind,lon,lat in
            json.loads((ASSETS/'localities.json').read_text())]


@lru_cache(maxsize=256)
def neighborhood(tile_x,tile_z):
    here=((tile_x+.5)*32,(tile_z+.5)*32)
    distance,name=min(((math.dist(here,pt),name) for name,kind,pt in localities()
                       if kind in ('suburb','neighbourhood','quarter')),default=(math.inf,''))
    if distance<1350:return name
    from pnw.town import district
    area,_=district(*here)
    if area:return area
    distance,name=min(((math.dist(here,pt),name) for name,kind,pt in localities()
                       if kind in ('city','town','village')),default=(math.inf,''))
    if distance<5000:return 'Near '+name
    from pnw.valley_link import local
    if max(map(abs,local(*here)))<=1024:return 'Ohanapecosh'
    from pnw.destination_search import routing_pack
    pack=routing_pack()
    if pack.parent.parent.name=='regions':
        return pack.parent.name.replace('-',' ').title()
    spacing=layout('sound')[2]
    nx,nz=GRIDS['sound'][-2:]
    if abs(here[0])<=nx//2*spacing and abs(here[1])<=nz//2*spacing:
        return 'Puget Sound region'
    return 'Regional map'


@lru_cache(maxsize=1)
def graph():
    from pnw.seattle_places import road_lines,street_lines
    edges={}
    for _,kind,points,_,_ in (*road_lines(),*street_lines('airports')):
        if kind=='pedestrian':continue
        for a,b in zip(points,points[1:]):
            if a==b:continue
            a,b=tuple(round(n,1) for n in a),tuple(round(n,1) for n in b)
            length=math.dist(a,b)
            edges.setdefault(a,{})[b]=length
            back=edges.setdefault(b,{})
            if kind not in ('motorway','motorway_link'):back[a]=length
    return edges


def road_route(origin,destination):
    from pnw.regional_roads import nearby
    local={}
    center=tuple((a+b)/2 for a,b in zip(origin,destination))
    radius=min(4500.,math.dist(origin,destination)*.65+500)
    def rounded(p):return tuple(round(n,1) for n in p)
    for x,z,dx,dz,l2,_ in nearby(*center,radius):
        a,b=(x,z),rounded((x+dx,z+dz))
        local.setdefault(a,{})[b]=math.sqrt(l2)
        local.setdefault(b,{})[a]=math.sqrt(l2)
    base=graph()
    edges=base.copy()
    for node,neighbors in local.items():
        edges[node]={**base.get(node,{}),**neighbors}
    start=min(edges,key=lambda p:math.dist(p,origin))
    goal=min(edges,key=lambda p:math.dist(p,destination))
    if math.dist(origin,start)>500:return ()
    best=start
    queue=[(0.,start)]
    costs={start:0.}
    prev={}
    while queue:
        cost,node=heapq.heappop(queue)
        if cost!=costs[node]:continue
        if math.dist(node,destination)<math.dist(best,destination):best=node
        if node==goal:break
        for point,length in edges[node].items():
            total=cost+length
            if total>=costs.get(point,math.inf):continue
            costs[point]=total
            prev[point]=node
            heapq.heappush(queue,(total,point))
    route=[best]
    while route[-1] in prev:route.append(prev[route[-1]])
    return tuple(reversed(route)) if math.dist(best,destination)<80 else ()


@lru_cache(maxsize=64)
def directed_tile(path,tx,tz):
    """Index directed traffic edges by their start in this 512 m square."""
    from pnw.traffic import traffic_tile
    edges={}
    crossing=set()
    for _,(spans,ends,cells) in traffic_tile(path,tx,tz):
        indices={i for x in (2*tx,2*tx+1) for z in (2*tz,2*tz+1)
                 for i in cells.get((x,z),())}
        for i in indices:
            x,z,dx,dz,start,_,deck=spans[i]
            length=ends[i]-start
            a=(x,z)
            b=(round(x+length*dx,1),round(z+length*dz,1))
            crossing.add((a,b,deck))
            if math.floor(x/512)==tx and math.floor(z/512)==tz:
                edges.setdefault(a,set()).add((b,deck))
    return edges,crossing


def route_from_deck(origin,destination,roads,heading):
    """Snap to the occupied deck and follow directed roads to a surface curb."""
    from pnw.regional_scenery import database_path
    from pnw.road_autopilot import projection
    path=database_path().resolve()
    def nearby(point,radius):
        x,z=point
        for tx in range(math.floor((x-radius)/512),math.floor((x+radius)/512)+1):
            for tz in range(math.floor((z-radius)/512),math.floor((z+radius)/512)+1):
                yield from directed_tile(path,tx,tz)[1]

    starts=[]
    for a,b,deck in nearby(origin,20):
        if deck!=roads.deck:continue
        x,z,left=projection(a,b,*origin)
        gap=math.dist(origin,(x,z))
        facing=math.sin(heading)*(b[0]-a[0])+math.cos(heading)*(b[1]-a[1])
        if gap<=20 and facing>0:starts.append((gap,a,b,(x,z),left))
    if not starts:return ()
    _,a,b,entry,left=min(starts)
    goals={}
    for u,v,deck in nearby(destination,35):
        if deck!=-1:continue
        x,z,_=projection(u,v,*destination)
        gap=math.dist(destination,(x,z))
        if gap<=35:
            goals.setdefault(u,set()).add(((x,z),gap))
    if not goals:return ()

    # Preserve the deck on stacked crossings. A change of level can happen
    # only at a shared deck terminal or an actual approach to the ground.
    def joined(node,old,new):
        if old==new:return True
        if -1 in (old,new):
            endpoints=roads.entries.get(max(old,new),())
        else:
            spans=roads.regional_spans[old]
            endpoints=(p for p in (spans[0][3],spans[-1][4]) if new in roads.joins[p])
        return any((round(x,1),round(z,1))==node for x,z in endpoints)

    start=(b,roads.deck)
    queue=[(left+math.dist(b,destination),left,start)]
    costs={start:left}
    prev={}
    finish=None
    # Places offers local destinations. Bound the search when the chosen
    # frontage belongs to a disconnected component of a regional pack.
    shortest=2*math.dist(origin,destination)+12000.
    while queue:
        bound,cost,state=heapq.heappop(queue)
        if bound>=shortest:break
        if costs[state]!=cost:continue
        node,deck=state
        if node in goals and joined(node,deck,-1):
            for curb,gap in goals[node]:
                total=cost+math.dist(node,curb)+gap
                if total<shortest:
                    shortest=total
                    finish=state,curb
        edges,_=directed_tile(path,math.floor(node[0]/512),math.floor(node[1]/512))
        for point,new in edges.get(node,()):
            if not joined(node,deck,new):continue
            step=cost+math.dist(node,point)
            successor=(point,new)
            if step>=costs.get(successor,math.inf):continue
            costs[successor]=step
            prev[successor]=state
            heapq.heappush(queue,(step+math.dist(point,destination),step,successor))
    if finish is None:return ()
    state,curb=finish
    route=[curb]
    while True:
        if state[0]!=route[-1]:route.append(state[0])
        if state==start:break
        state=prev[state]
    # Keep the original first edge so a driver exactly at its end can engage.
    if route[-1]!=entry:route.append(entry)
    elif entry!=a:route.append(a)
    return tuple(reversed(route))
