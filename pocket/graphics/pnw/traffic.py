"""Local traffic on the mapped northbound and southbound Seattle–Tacoma routes."""
from bisect import bisect_left, insort
from functools import lru_cache, partial
from itertools import chain
import math
from pnw.seattle_places import corridor_path, freeway_data, freeway_lines, street_lines, overpasses
from pnw.regional_scenery import database_path
from pnw.regional_roads import center_dividers
from pnw.terrain import location
from pnw.road_signals import GREEN,AMBER
from pnw.vehicle_impact import Body, blocks_pull, collide, contact, native_space

MAX_DRIVE_STEP=.1
ROUTE_MATCH_METERS=.5


def traffic_step(age,last,driver):
    return min(MAX_DRIVE_STEP if driver is not None else .15,max(0.,age-last)) if last is not None else 0.


@lru_cache(maxsize=1)
def mapped_decks():
    decks={}
    for deck,(_,kind,_,points,before,after) in enumerate(overpasses()):
        if kind=='footway':continue
        path=[tuple(round(v,1) for v in point) for point in (*reversed(before),*points,*after)]
        for i,(a,b) in enumerate(zip(path,path[1:])):
            decks[a,b]=decks[b,a]=deck
            if kind=='cut':
                # Paving splits long edges into tiles. Traffic can retain the
                # whole straight edge between two original map vertices.
                for j in range(i+2,len(path)):
                    end=path[j]
                    run=math.dist(a,end)
                    if run<.1 or run>192.:break
                    dx,dz=(end[0]-a[0])/run,(end[1]-a[1])/run
                    if any(not 0.<(u-a[0])*dx+(v-a[1])*dz<run or
                           abs((u-a[0])*dz-(v-a[1])*dx)>.16 for u,v in path[i+1:j]):break
                    decks[a,end]=decks[end,a]=deck
    return decks


@lru_cache(maxsize=1)
def highway_geometry():
    """Index the directed OSM pavement used to draw the freeway."""
    nodes={}
    profiles={}
    decks={}
    for bridge,(_,_,_,points,lead,tail) in enumerate(overpasses()):
        path=[*reversed(lead),*points,*tail]
        for a,b in zip(path,path[1:]):
            decks[a,b]=decks[b,a]=bridge
    for _,_,points,half,_ in freeway_lines():
        for index,p in enumerate(points):
            nodes.setdefault((round(p[0]),round(p[1])),[]).append((points,index))
        for a,b in zip(points,points[1:]):
            profiles[a,b]=round((half-.6)/1.8),decks.get((a,b),-1)
    return nodes,profiles


def pavement_path(points):
    # The bundled itinerary rounds coordinates and simplifies bends. Restore
    # intermediate road vertices before placing traffic on either carriageway.
    nodes,_=highway_geometry()
    def matches(p):
        x,z=map(round,p)
        return [(way,i) for u in range(x-1,x+2) for v in range(z-1,z+2)
                for way,i in nodes.get((u,v),()) if math.dist(way[i],p)<.25]
    result=[]
    prev=matches(points[0])
    result.append(prev[0][0][prev[0][1]] if prev else points[0])
    for p in points[1:]:
        curr=matches(p)
        part=next((way[i+1:j+1] for way,i in prev for other,j in curr if way is other and i<j),None)
        result.extend(part or [curr[0][0][curr[0][1]] if curr else p])
        prev=curr
    return result


@lru_cache(maxsize=1)
def routes():
    south=[(s[1],s[2]) for s in corridor_path()[0]]
    last=corridor_path()[0][-1]
    south.append((last[1]+last[3]*last[5],last[2]+last[4]*last[5]))
    north=[location('sound',lat/1e7,lon/1e7) for lon,lat in freeway_data()['north']]
    # Follow directed OSM links onto and off the through carriageway.
    network=freeway_lines()
    starts={};finishes={}
    for _,kind,points,_,_ in network:
        starts.setdefault(points[0],[]).append((kind,points))
        finishes.setdefault(points[-1],[]).append((kind,points))
    extras=[]
    for _,kind,points,_,_ in network:
        if kind!='motorway_link':continue
        adjoining=(*finishes.get(points[0],()),*starts.get(points[-1],()))
        if not any(k=='motorway' for k,_ in adjoining):continue
        path=list(points)
        for backwards,adjacency in ((True,finishes),(False,starts)):
            used={points}
            for _ in range(5):
                end=path[0] if backwards else path[-1]
                options=[(k,p) for k,p in adjacency.get(end,()) if p not in used]
                if not options:break
                k,extension=max(options,key=lambda item:(item[0]=='motorway',len(item[1])))
                used.add(extension)
                if backwards:path=list(extension[:-1])+path
                else:path.extend(extension[1:])
                if k=='motorway':break
        if sum(math.dist(a,b) for a,b in zip(path,path[1:]))>250:extras.append(path)
    return [make_route(points,highways=True) for points in (pavement_path(south),pavement_path(north),*extras,*local_streets())]


@lru_cache(maxsize=1)
def local_streets():
    from pnw.seattle_places import _city_streets
    return [points[::-1] if _city_streets(city)[1].get(points,(0,0))[1]==-1 else points for city in ('seattle','tacoma','airports')
            for _,kind,points,_,_ in street_lines(city)
            if kind in ('primary','secondary','tertiary','residential','unclassified') and len(points)>1]


class Route(tuple):
    def __new__(cls,spans,ends,cells,motorway=False,local=False):
        route=super().__new__(cls,(spans,ends,cells))
        route.center_buffer=0.
        route.multilane=any(span[5]>=2 for span in spans)
        route.continuation=None
        route.local=local
        route.motorway=motorway
        route.link_speed=0.
        return route


def make_route(points,highways=False,lane_count=0,decks=None,motorway=False,local=False):
    profiles=highway_geometry()[1] if highways else {}
    spans=[];ends=[];cells={};start=0.
    for a,b in zip(points,points[1:]):
        length=math.dist(a,b)
        if length<.01:continue
        profile=profiles.get((tuple(a),tuple(b)),(0,None)) if profiles else (lane_count,None)
        if decks is not None:profile=(lane_count,decks.get((tuple(a),tuple(b)),-1))
        spans.append((*a,(b[0]-a[0])/length,(b[1]-a[1])/length,start,*profile))
        for i in range(math.floor(min(a[0],b[0])/256),math.floor(max(a[0],b[0])/256)+1):
            for j in range(math.floor(min(a[1],b[1])/256),math.floor(max(a[1],b[1])/256)+1):
                cells.setdefault((i,j),[]).append(len(spans)-1)
        start+=length;ends.append(start)
    # Routes are shared across streamed windows. Freeze their numeric bins
    # so CPython can leave them out of subsequent cyclic GC traversals.
    for key,indices in cells.items():cells[key]=tuple(indices)
    return Route(spans,ends,cells,motorway,local)


@lru_cache(maxsize=1024)
def mapped_paths(way,directions,blob):
    import json,zlib
    points=json.loads(zlib.decompress(blob))
    count=directions&3
    total=(directions&255)>>2
    lanes=total if count==1 else 0
    points=[p for i,p in enumerate(points) if not i or p!=points[i-1]]
    decks=mapped_decks()
    # A sub-tolerance edge at a junction has no reliable tangent after map
    # quantization. Keep the endpoint for connectivity and the long edge's deck.
    if len(points)>2 and (math.dist(*points[:2])<=.25 or math.dist(*points[-2:])<=.25):
        aliases={}
        while len(points)>2 and math.dist(*points[:2])<=.25:
            a,b,c=map(tuple,points[:3])
            aliases[a,c]=aliases[c,a]=decks.get((b,c),-1)
            del points[1]
        while len(points)>2 and math.dist(*points[-2:])<=.25:
            a,b,c=map(tuple,points[-3:])
            aliases[a,c]=aliases[c,a]=aliases.get((a,b),decks.get((a,b),-1))
            del points[-2]
        from collections import ChainMap
        decks=ChainMap(aliases,decks)
    result=[]
    for i in range(count):
        line=points if i==0 else points[::-1]
        direction=10000000+2*way+i
        start=0
        # Packs can join a sharp return to a through road by street name.
        # Expose that node to the normal junction choice in either direction.
        cuts=[]
        for j,(a,b,c) in enumerate(zip(line,line[1:],line[2:]),1):
            dot=(b[0]-a[0])*(c[0]-b[0])+(b[1]-a[1])*(c[1]-b[1])
            if dot < -.65*math.dist(a,b)*math.dist(b,c):cuts.append(j)
        for end in (*cuts,len(line)-1):
            route=make_route(line[start:end+1],lane_count=lanes,decks=decks,
                             motorway=bool(directions&256),local=bool(directions&512))
            # Two-way routes keep span[5] == 0 (no passing). Offset each
            # direction half a lane away from the shared middle turn lane.
            split=(directions>>10)&15
            route.link_speed=(directions>>14)/3.6
            if count==2 and split and not route.local:
                opposing=total-split if i else split
                route.center_buffer=(opposing-total/2)*3.6
            elif count==2 and len(center_dividers(total))==2 and not route.local:
                route.center_buffer=1.8
            route.direction=direction if not start else (start<<40) | direction
            if end<len(line)-1:route.continuation=(end<<40) | direction
            result.append(route)
            start=end
    return result


@lru_cache(maxsize=4)
def pack_version(path):
    import sqlite3
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        return db.execute('PRAGMA user_version').fetchone()[0]


@lru_cache(maxsize=96)
def traffic_tile(path,tx,tz):
    import sqlite3
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='traffic_cells'").fetchone():return ()
        result=[]
        for way,dirs,blob in db.execute('SELECT way,directions,points FROM traffic_cells JOIN traffic_paths USING(way) WHERE tx=? AND tz=?',(tx,tz)):
            for route in mapped_paths(way,dirs,blob):
                result.append((route.direction,route))
        return result


@lru_cache(maxsize=1)
def road_cells():
    cells={}
    for direction,(_,_,by_cell) in enumerate(routes()):
        for cell in by_cell:cells.setdefault(cell,set()).add(direction)
    return cells

# Tickets in tenths of a percent, from 2022 NHTS Table 6-4 for household
# vehicles. Subdivisions within auto and SUV, and service traffic, are authored.
HOUSEHOLD_TYPES=((14,245),(22,98),(23,63),(18,35),(10,5),  # cars: 446
                 (15,222),(24,80),                         # SUVs: 302
                 (17,161),(25,47),(19,29))                  # pickups, vans, bikes
SERVICE_TYPES=((5,32),(12,17),(11,9),(9,7))
HOUSEHOLD_POOL=tuple(kind for kind,weight in HOUSEHOLD_TYPES for _ in range(weight))
TRAFFIC_POOL=HOUSEHOLD_POOL+tuple(kind for kind,weight in SERVICE_TYPES for _ in range(weight))

# Game meshes in metres: half-length and maximum roof height.
BODY_SIZE={62:(2.6,1.95),61:(2.05,1.54),5:(2.95,2.64),9:(2.33,1.61),10:(2.25,1.19),11:(5.83,3.44),
           12:(7.89,4.1),13:(.94,1.1),57:(.53,1.11),14:(2.35,1.51),15:(2.27,1.80),17:(2.60,1.90),
           18:(2.24,1.51),19:(1.02,1.),22:(2.04,1.54),23:(2.44,1.63),
           24:(2.61,1.95),25:(2.62,1.83),39:(1.1,1.25),40:(1.08,1.27),41:(1.78,1.52),42:(1.24,1.78),43:(.94,1.13)}

VEHICLE_MASS={9:1800.,11:10500.,12:18000.,5:2200.,17:2250.,62:3100.,18:1950.,19:260.,13:90.,57:85.}
# Unoccupied bicycle, scooter, motorcycle, dirt bike and moped masses in kg.
PARKED_CYCLE_MASS={13:16.,57:18.,19:195.,40:110.,43:85.}

@lru_cache(maxsize=2048)
def vehicle_type(identity,household=False):
    # Mix consecutive spawn IDs before indexing the weighted lookup.
    seed=identity & 0xffffffff
    seed=((seed ^ (seed >> 16))*0x45d9f3b) & 0xffffffff
    seed=((seed ^ (seed >> 16))*0x45d9f3b) & 0xffffffff
    pool=HOUSEHOLD_POOL if household else TRAFFIC_POOL
    return pool[(seed ^ (seed >> 16))%len(pool)]

def vehicle_paint(identity):
    # Stable fleet mix independent of the body-style draw.
    seed=((identity ^ 0x83721b)*2654435761)&0xffffffff
    ticket=(seed ^ (seed>>16))%100
    return (2 if ticket<25 else 7 if ticket<45 else 6 if ticket<62 else
            5 if ticket<75 else 1 if ticket<86 else 4 if ticket<92 else
            9 if ticket<96 else 8)

def half_length(identity):
    return BODY_SIZE[vehicle_type(identity)][0]

@lru_cache(maxsize=2048)
def cruise_factor(identity):
    ticket=((identity*2654435761)&0xffffffff)>>24
    return .84+.30*ticket/255.


def lane_offset(lane):
    return 1.8-3.6*lane


class LaneTraffic:
    """Track the nearest front and rear bumpers, including cars moving between lanes."""
    def __init__(self):
        self.lanes={}
        self.courtesy={}

    def request_gap(self,direction,lane,station,length,speed):
        """Ask just the following driver to ease off. Never grant right of way."""
        entries=self.lanes.get((direction,lane),())
        i=bisect_left(entries,(station,))
        if not i:return
        behind,key,pace,extent=entries[i-1]
        gap=station-behind-length-extent
        # Let a car alongside finish passing. Never stop a live lane for a
        # stationary queue or ask for an emergency braking manoeuvre.
        if gap<1. or min(pace,speed)<2. or pace-speed>max(2.,gap*.35):return
        target=max(pace-2.5,speed-2.)
        if target<pace:
            self.courtesy[key,lane]=min(target,self.courtesy.get((key,lane),pace))

    def reverse_space(self,key,lane,station,length):
        _,_,rear,speed=self.gaps(key,lane,station,length)
        return min(station,rear-2.-max(0.,speed)*1.5-speed**2/10.)

    def reserve(self,key,lane,station,speed):
        entry=(station,key,speed,half_length(key[0]+key[2]))
        insort(self.lanes.setdefault((key[0],lane),[]),entry)

    def gaps(self,key,lane,station,length,direction=None,entry=None):
        entries=self.lanes.get((key[0] if direction is None else direction,lane),())
        i=bisect_left(entries,(station,))
        ahead=bisect_left(entries,(entry,),i) if entry is not None and station<entry else i
        while ahead<len(entries) and entries[ahead][1]==key:ahead+=1
        rear=i-1
        while rear>=0 and entries[rear][1]==key:rear-=1
        front_gap=back_gap=front_speed=math.inf
        back_speed=0.
        if ahead<len(entries):
            other,_,front_speed,extent=entries[ahead]
            front_gap=other-station-length-extent
        if rear>=0:
            other,_,back_speed,extent=entries[rear]
            back_gap=station-other-length-extent
        return front_gap,front_speed,back_gap,back_speed


@lru_cache(maxsize=4096)
def lane_frame(previous, span, following):
    """Heading and offset-line intersections for a mapped road segment."""
    dx,dz=span[2:4]
    def tangent(neighbor):
        if neighbor is None:return 0.
        ex,ez=neighbor[2:4]
        return (ex*dz-ez*dx)/max(.35,1.+dx*ex+dz*ez)
    return math.atan2(dx,dz),tangent(previous),tangent(following)


_native_point=getattr(native_space,'lane_point',None)


def point(route,at,lane,taper=None,*,span_index=None):
    spans,ends,_=route
    i=min(bisect_left(ends,at),len(spans)-1) if span_index is None else span_index
    lane+=getattr(route,'center_buffer',0.)
    if _native_point and not taper and isinstance(spans,list):
        return _native_point(spans,i,ends[i],at,lane)
    x,z,dx,dz,start,lanes,_=spans[i]
    if lanes==1 and not taper:
        # No offset or bend correction on the centre of a single lane.
        return x+dx*(at-start),z+dz*(at-start),math.atan2(dx,dz)
    if lanes>0:
        # Align offsets with the mapped right edge as the carriageway changes width.
        if taper and taper[0]>0:lane-=3.6
        outer=(lanes-1)*1.8
        lane=max(-outer,min(outer,lane+outer-1.8))
        if not taper and i+1<len(spans):
            following=spans[i+1]
            if 0<following[5]<lanes and dx*following[2]+dz*following[3]>.94:
                run=min(45.,ends[i]-start)
                blend=max(0.,1.-(ends[i]-at)/run)
                last_through=outer-3.6*(following[5]-1)
                through=max(0.,min(1.,1.+(lane-last_through)/3.6))
                lane+=through*(following[5]-lanes)*1.8*blend*blend*(3.-2.*blend)
        if taper:
            side,tip,run=taper
            remaining=math.hypot(x+dx*(at-start)-tip[0],z+dz*(at-start)-tip[1])
            lane+=side*1.8*max(0.,1.-remaining/run)
    # Adjacent offset lines meet at the angle bisector, including at bends.
    # Interpolate those endpoints so the lane never jumps sideways at a node.
    length=ends[i]-start
    t=max(0.,min(1.,(at-start)/length))
    heading,entry,exit_tangent=lane_frame(spans[i-1] if i else None,spans[i],
                                          spans[i+1] if i+1<len(spans) else None)
    shift=-lane*entry*(1.-t)-lane*exit_tangent*t
    return x+dx*(at-start+shift)+dz*lane,z+dz*(at-start+shift)-dx*lane,heading

def mirror_alerts(road,level,cars):
    """Adjacent traffic behind the driver's shoulder. Bit 0 left, bit 1 right."""
    sn,cs=math.sin(road.heading),math.cos(road.heading)
    tail=BODY_SIZE[road.actor_kind][0]
    mask=0
    for distance,x,z,heading,identity,_,incident,y,_,speed in cars:
        if distance>42.:break  # visible traffic is ordered nearest first
        if incident==2 or abs(y-level)>2.5:continue
        dx,dz=x-road.x,z-road.z
        lateral=dx*cs-dz*sn
        if not 1.55<abs(lateral)<5.3:continue
        alignment=math.cos(heading-road.heading)
        if alignment<.8:continue
        along=dx*sn+dz*cs
        length=half_length(identity)*alignment
        # Include the nose of an overtaking truck and allow a second for
        # a faster vehicle to enter the blind spot.
        closing=min(18.,max(0.,speed*alignment-road.speed))
        if -tail-4.-closing-length<=along<=length+.35:
            mask|=1 if lateral<0 else 2
            if mask==3:break
    return mask


def brake_lights(previous_speed,speed,dt,age,until):
    """Hold a brake application across simulation ticks and stopped queues."""
    if 0.<=speed<.25 or (dt>0 and abs(previous_speed)-abs(speed)>.8*dt):
        return age+.26
    return until


def spray_flags(speed):
    # The low byte contains the existing spray switch. Bits 9..12 carry
    # intensity above walking speed without adding another actor stream.
    if speed<=4.:return 0
    return 64 | (min(15,1+int((speed-4.)*.5))<<9)


ADAPTIVE_LIGHTS=(10,18,23)
BEAM_PATTERNS=('Factory','Narrow','Wide')


def beam_pattern(kind,setting,heading,steer):
    spread={19:.17,10:.21,11:.29,12:.29,15:.27,23:.29,24:.28}.get(kind,.24)
    if setting==1:spread*=.76
    elif setting==2:spread*=1.30
    swivel=max(-.24,min(.24,steer)) if kind in ADAPTIVE_LIGHTS else 0.
    return spread,heading+swivel


@lru_cache(maxsize=1)
def commute_centers():
    return tuple((*location('sound',lat,lon),radius) for lat,lon,radius in (
        (47.608,-122.332,6400),(47.252,-122.441,4700),(47.614,-122.201,3500),
        (47.445,-122.296,2600)))


def demand(x,z,hour,reach=0.):
    """Demand at a point, or its upper bound within a circular spawning area."""
    peak=max(0.,1.-abs(hour-8.)/2.5,1.-abs(hour-17.)/3.)
    overnight=max(0.,1.-min(abs(hour-2.),24.-abs(hour-2.))/4.)
    if not peak:return 1.-.65*overnight
    urban=max(max(0.,1.-max(0.,math.hypot(x-cx,z-cz)-reach)/radius) for cx,cz,radius in commute_centers())
    return (1.-.65*overnight)*(1.+urban*peak)


JUNCTION_TOLERANCE=.25


class RoadCells(dict):
    """Keep the 256 m road lookup and a finer index for junction searches."""
    STEP=4

    def __init__(self):
        super().__init__()
        self.starts={}

    def index_route(self,direction,route,remove=False):
        for cell in route[2]:
            if remove:self[cell].remove(direction)
            else:self.setdefault(cell,[]).append(direction)
        # A circle arc can only be entered at its first node.
        spans=route[0][:1] if hasattr(route,'circle_exit') else route[0]
        # A mapped way is shared by many windows. Reuse its immutable
        # start bins instead of allocating a pair for every span per shift.
        mapped=getattr(route,'direction',None)==direction and not hasattr(route,'circle_exit')
        starts=getattr(route,'junction_bins',None) if mapped else None
        if starts is None:
            starts=tuple(((math.floor(s[0]/self.STEP),math.floor(s[1]/self.STEP)),
                          ((direction,i),)) for i,s in enumerate(spans))
            if mapped:route.junction_bins=starts
        for key,entry in starts:
            if remove:
                entries=self.starts[key]
                at=entries.index(entry[0])
                self.starts[key]=entries[:at]+entries[at+1:]
            else:self.starts[key]=self.starts.get(key,())+entry

    def entries(self,x,z):
        r=JUNCTION_TOLERANCE
        for i in range(math.floor((x-r)/self.STEP),math.floor((x+r)/self.STEP)+1):
            for j in range(math.floor((z-r)/self.STEP),math.floor((z+r)/self.STEP)+1):
                yield from self.starts.get((i,j),())


def nearby_entries(x,z,network,by_cell):
    if isinstance(by_cell,RoadCells):
        yield from by_cell.entries(x,z)
        return
    # Projection can put an exact endpoint a few ulps across a tile seam.
    # Search the same quarter-metre tolerance used to match the node below.
    r=JUNCTION_TOLERANCE
    cells=[(i,j) for i in range(math.floor((x-r)/256),math.floor((x+r)/256)+1)
           for j in range(math.floor((z-r)/256),math.floor((z+r)/256)+1)]
    nearby=network if by_cell is None else {key for cell in cells for key in by_cell.get(cell,())}
    for outgoing in nearby:
        index_cells=network[outgoing][2]
        for i in {i for cell in cells for i in index_cells.get(cell,())}:
            yield outgoing,i


def road_options(direction,route,network,index,by_cell):
    spans,ends,_=route
    ax,az,dx,dz,start,_,_=spans[index]
    length=ends[index]-start
    x,z=ax+dx*length,az+dz*length
    candidates=[]
    for outgoing,i in nearby_entries(x,z,network,by_cell):
        parts,out_ends,_=network[outgoing]
        if network[outgoing].local and not route.local:continue
        u,v,ex,ez,station,lanes,_=parts[i]
        # A closed way continues through its first station, retaining
        # the same identity. Ignore its own internal continuation.
        if outgoing==direction and (index!=-1 or i!=0):continue
        if i and hasattr(network[outgoing],'circle_exit'):continue
        if outgoing<2 and not lanes:continue
        if math.hypot(x-u,z-v)>JUNCTION_TOLERANCE or out_ends[-1]-station<=.25:continue
        alignment=dx*ex+dz*ez
        # At the end of a two-way residential cul-de-sac the last
        # legal choice is to turn back onto the opposing lane.
        if alignment<-.65 and not (index==-1 and (
                outgoing==route.continuation and i==0 or route.local and alignment<-.99)):continue
        turn=math.atan2(dz*ex-dx*ez,alignment)
        candidates.append((-alignment,outgoing,station,turn,lanes))
    return candidates


def forward_lane_groups(direction,route,index,candidates,network):
    """Lanes feeding each forward branch; one option lane can serve both."""
    incoming=route[0][index][5]
    if not (route.motorway or direction<2) or incoming<2 or len(candidates)!=2:return ()
    if any(not 0<n<incoming or station!=0. or abs(turn)>=math.pi/4
           for _,_,station,turn,n in candidates):return ()
    right,left=sorted(candidates,key=lambda c:-c[3])
    overlap=right[4]+left[4]-incoming
    if right[3]-left[3]<=.001 or overlap not in (0,1):return ()
    # A shared exit lane needs a continuing highway. A highway ending at
    # two surface roads does not establish how their turn lanes are signed.
    if overlap and not any(network[c[1]].motorway for c in candidates):return ()
    return ((right[1],range(right[4])),(left[1],range(incoming-left[4],incoming)))


def road_connections(direction,route,network,index=-1,by_cell=None):
    if index==-1 and hasattr(route,'circle_exit'):return route.circle_exit,()
    candidates=road_options(direction,route,network,index,by_cell)
    if not candidates:return None,()
    default=min(candidates)[1:3]
    groups=forward_lane_groups(direction,route,index,candidates,network)
    if not groups:return default,()
    # Where one lane can take either branch, ambient through traffic follows
    # the straighter branch. A navigated vehicle uses its selected itinerary.
    lanes={}
    for outgoing,indices in sorted(groups,key=lambda group:group[0]==default[0]):
        for idx in indices:lanes[idx]=(outgoing,idx-indices.start)
    return default,tuple(lanes[i] for i in range(route[0][index][5]))


def next_road(direction,route,network,index=-1,by_cell=None):
    return road_connections(direction,route,network,index,by_cell)[0]


def fork_entrances(network,by_cell):
    entrances={}
    for direction,route in network.items():
        if not (route.motorway or direction<2) or not route[0] or route[0][-1][5]<2:continue
        _,lanes=road_connections(direction,route,network,by_cell=by_cell)
        if not lanes:continue
        # Both branch centrelines start at the same map node. Keep their
        # lanes side by side until the mapped roads are a carriageway apart.
        right,left=lanes[0][0],lanes[-1][0]
        right_road,left_road=network[right],network[left]
        right_count,left_count=right_road[0][0][5],left_road[0][0][5]
        width=1.8*(right_count+left_count)
        limit=min(200.,right_road[1][-1],left_road[1][-1])
        distance=0.
        while distance<limit:
            distance=min(limit,distance+4.)
            rx,rz,_=point(right_road,distance,lane_offset((right_count-1)/2))
            lx,lz,_=point(left_road,distance,lane_offset((left_count-1)/2))
            if math.hypot(rx-lx,rz-lz)>=width:break
        if distance>0:
            incoming=route[0][-1][5]
            entrances[right]=((incoming-right_count)*1.8,distance)
            entrances[left]=(-(incoming-left_count)*1.8,distance)
    return entrances


def merge_approaches(network,by_cell):
    """Assign incoming carriageways their lanes where the road gains all their lanes."""
    groups={}
    for direction,road in network.items():
        if not road[0] or not road[0][-1][5]:continue
        turn,fork=road_connections(direction,road,network,by_cell=by_cell)
        if not turn or fork or turn[1]!=0.:continue
        outgoing=turn[0]
        if not network[outgoing].motorway:continue
        receiving=network[outgoing][0][0]
        dx,dz=road[0][-1][2:4]
        ux,uz=receiving[2:4]
        if dx*ux+dz*uz>.8:
            groups.setdefault(outgoing,[]).append((dx*uz-dz*ux,direction))
    approaches={}
    for outgoing,entries in groups.items():
        if len(entries)!=2:continue
        (_,right),(_,left)=sorted(entries)
        a,b=network[right],network[left]
        ra,lb=a[0][-1][5],b[0][-1][5]
        if ra+lb!=network[outgoing][0][0][5]:continue
        # The mapped centrelines coincide at the join. Keep the approach lanes
        # side by side until their physical separation supplies the full width.
        ux,uz=network[outgoing][0][0][2:4]
        run=min(200.,a[1][-1],b[1][-1])
        distance=0.
        while distance<run:
            distance=min(distance+4.,run)
            rx,rz,_=point(a,a[1][-1]-distance,lane_offset((ra-1)/2))
            lx,lz,_=point(b,b[1][-1]-distance,lane_offset((lb-1)/2))
            if (rx-lx)*uz-(rz-lz)*ux>=1.8*(ra+lb):break
        if distance:
            approaches[right]=(outgoing,0,1.8*lb,distance)
            approaches[left]=(outgoing,ra,-1.8*ra,distance)
    return approaches


def motorway_warnings(network,by_cell,approaches):
    """Roadside lane-end and entering-traffic warnings on the affected approach."""
    from pnw.incident_control import sample
    signs={}
    feeders={}
    def place(direction,station,symbol):
        route=network[direction]
        if station<15.:return
        x,z,yaw,lanes,deck=sample(route,max(0.,station-180.))
        if not lanes:return
        shoulder=(lanes*1.8+1.)*(1 if symbol>0 else -1)
        site=(x+shoulder*math.cos(yaw),z-shoulder*math.sin(yaw))
        signs[site,direction]=(site,x,z,yaw,deck,symbol)
    for direction,route in network.items():
        if not route.motorway or not route[0]:continue
        for old,new in zip(route[0],route[0][1:]):
            if 0<new[5]<old[5]:place(direction,new[4],0)
        turn,fork=road_connections(direction,route,network,by_cell=by_cell)
        if not turn or fork or direction in approaches:continue
        outgoing,entry=turn
        receiving=network[outgoing]
        if not receiving.motorway:continue
        old=route[0][-1]
        new=receiving[0][min(len(receiving[0])-1,bisect_left(receiving[1],entry))]
        if old[2]*new[2]+old[3]*new[3]<.7:continue
        if not entry:
            feeders.setdefault(outgoing,[]).append(direction)
            if 0<new[5]<old[5]:place(direction,route[1][-1],0)
        elif entry and old[5]==1 and new[5]>=2:
            cross=old[2]*new[3]-old[3]*new[2]
            if abs(cross)>.01:place(outgoing,entry,1 if cross<0 else -1)
    for outgoing,incoming in feeders.items():
        receiving=network[outgoing][0][0]
        if receiving[5]<2:continue
        main=[d for d in incoming if network[d][0][-1][5]==receiving[5]]
        if len(main)!=1:continue
        through=main[0]
        for direction in incoming:
            if network[direction][0][-1][5]!=1:continue
            # Both centerlines end at the same node. Look back along each
            # approach to determine which side the entering traffic comes from.
            ramp,road=network[direction],network[through]
            back=min(30.,ramp[1][-1],road[1][-1])
            x,z,*_=sample(ramp,ramp[1][-1]-back)
            u,v,yaw,*_=sample(road,road[1][-1]-back)
            side=(x-u)*math.cos(yaw)-(z-v)*math.sin(yaw)
            if abs(side)>.5:place(through,road[1][-1],1 if side>0 else -1)
    return tuple(signs.values())


def connect_small_circles(network,by_cell):
    """Give each entry to a compact one-way circle a continuous trip to the far side."""
    for direction,ring in tuple(network.items()):
        spans,ends,_=ring
        if not spans or spans[0][5]!=1 or not 12.<ends[-1]<150.:continue
        nodes=[span[:2] for span in spans]
        if math.dist(nodes[0],point(ring,ends[-1],0.)[:2])>.15:continue
        exits={}
        for i in range(len(nodes)):
            turn,_=road_connections(direction,ring,network,(i-1)%len(nodes),by_cell)
            if turn:exits[i]=turn
        if len(exits)<3:continue
        center=tuple(round(sum(p[axis] for p in nodes)/len(nodes),1) for axis in (0,1))
        perimeter=ends[-1]
        # Entries may be one-way, separate from an exit. Match the mapped
        # centerline endpoint even if the incoming road has several lanes.
        nearby={d for cell in ring[2] for d in by_cell.get(cell,()) if d!=direction}
        incoming=set()
        for other in nearby:
            road=network[other]
            x,z,dx,dz,start,_,_=road[0][-1]
            length=road[1][-1]-start
            incoming.add((round(x+dx*length,1),round(z+dz*length,1)))
        for i,(x,z) in enumerate(nodes):
            if (round(x,1),round(z,1)) not in incoming:continue
            start=spans[i][4]
            end=min((j for j in exits if j!=i),
                    key=lambda j:abs((spans[j][4]-start)%perimeter-perimeter*.5))
            path=nodes[i:end+1] if end>i else nodes[i:]+nodes[:end+1]
            arc=make_route(path,lane_count=1,local=ring.local,
                           decks={(a,b):spans[(i+k)%len(nodes)][6] for k,(a,b) in enumerate(zip(path,path[1:]))})
            arc.circle_center=center
            arc.circle_exit=exits[end]
            key=direction+((i+1)<<52)
            network[key]=arc
            by_cell.index_route(key,arc)
        by_cell.index_route(direction,ring,remove=True)
        del network[direction]


def prepare_window(path,extent):
    left,right,bottom,top=extent
    nearby=[(i,j) for i in range(left,right+1) for j in range(bottom,top+1)]
    network={}
    version=pack_version(path)
    if version<18:
        end=len(routes())-len(local_streets()) if version>=13 else len(routes())
        network={d:routes()[d] for cell in nearby for d in road_cells().get(cell,()) if d<end}
    for i,j in {(cx//2,cz//2) for cx,cz in nearby}:
        network.update(traffic_tile(path,i,j))
    by_cell=RoadCells()
    near=set(nearby)
    for direction,route in sorted(network.items()):
        by_cell.index_route(direction,route)
    connect_small_circles(network,by_cell)
    sections=[]
    for direction,route in sorted(network.items()):
        indices={i for cell in near.intersection(route[2]) for i in route[2][cell]}
        if indices:
            # Adjacent visible spans share a station. Enumerate their arrivals
            # once per continuous interval, even on a finely surveyed curve.
            runs=[]
            for i in sorted(indices):
                start,end=route[0][i][4],route[1][i]
                if runs and runs[-1][1]==start:start=runs.pop()[0]
                runs.append((start,end))
            # Schedule virtual arrivals once on the scenery worker. Short
            # streets and roundabouts only receive cars from connecting ways.
            fast=direction<2 or getattr(route,'motorway',False)
            pace=route.link_speed or (7. if route.local else 12.)
            paces=(24.,29.) if fast else (pace,pace) if route.multilane else (pace,)
            if route[1][-1]<50. or hasattr(route,'circle_exit'):runs=()
            schedule=[]
            for lane,pace in enumerate(paces):
                spacing=(69.+lane*11)*.5 if fast else 390. if route.local else 156.
                if route.multilane and not fast:spacing*=2
                schedule.append((lane,pace,spacing,(direction%4096)*32))
            sections.append((direction,route,runs,fast,schedule))
    return network,by_cell,sections,frozenset(network)


def window_with_junctions(path,extent,*,previous_keys):
    # Run the fork searches and warning-sign placement on the same worker
    # that read the road tiles. Only one window request is in flight.
    prepared=prepare_window(path,extent)
    network,by_cell,_,keys=prepared
    if keys==previous_keys:return prepared,None
    entrances=fork_entrances(network,by_cell)
    approaches=merge_approaches(network,by_cell)
    return prepared,(entrances,approaches,motorway_warnings(network,by_cell,approaches))


def merge_clearance(speed,leader,follower):
    # Check the projected bumper gaps through one lane of lateral travel.
    # A fast car closing on a slow queue needs room to brake after joining.
    duration=3.6/2.2
    closing=max(0.,speed-leader)
    front=max(9.,speed*1.1,3.+closing*duration+closing**2/12.)
    rear=max(8.,follower*1.2+(follower-speed)*duration)
    return front,rear


def clear_of_turn(path,body,other):
    """Keep a padded vehicle envelope along the actual junction connector."""
    radius=math.hypot(body.length,body.radius)+math.hypot(other.length,other.radius)+.6
    for (x,z),(u,v) in zip(path,path[1:]):
        dx,dz=u-x,v-z
        a,b=other.x-x,other.z-z
        t=max(0.,min(1.,(a*dx+b*dz)/max(1.e-6,dx*dx+dz*dz)))
        if (a-t*dx)**2+(b-t*dz)**2<radius**2:return False
    return True


def stop_setback(phase,alignment):
    # The mast spans the widest road. Crossing approaches have to stop
    # outside that road even when it is wider than a standard intersection.
    if isinstance(phase,tuple) and len(phase)>2 and abs(alignment)<=.707:
        return max(5.,phase[2])
    return 1.8 if phase is None else 5.


def junction_storage(signals,x,z,height,angle,length,gap):
    """Distance to the near edge when a downstream queue leaves no exit.

    Gap is nose to rear bumper along the lane. Leave room for the entire
    vehicle beyond the far side, plus two metres to the stationary leader.
    Never strand a vehicle which has already entered the junction.
    """
    sn,cs=math.sin(angle),math.cos(angle)
    for u,v,bearing,phase,y in signals:
        if not isinstance(phase,tuple) or abs(y-height)>2.5:continue
        dx,dz=u-x,v-z
        if abs(dx*cs-dz*sn)>6.5:continue
        nose=dx*sn+dz*cs-length
        edge=stop_setback(phase,math.cos(bearing-angle))
        if edge-.05<=nose<55. and nose-edge<gap<nose+edge+2.*length+2.:
            gap=nose-edge
    return gap


def signal_clearance(signals,px,pz,py,angle,speed,length,left_edge,right_edge,clearance,*,clear_red=None):
    if not signals:return clearance
    # Reject distant junctions before testing their phase. This box contains
    # the full 85 m approach and both lane edges at every heading.
    reach=85.+6.5+max(abs(left_edge),abs(right_edge))
    sn,cs=math.sin(angle),math.cos(angle)
    for lx,lz,bearing,red,height in signals:
        if abs(py-height)>2.5:continue
        dx,dz=lx-px,lz-pz
        if abs(dx)>reach or abs(dz)>reach:continue
        along=dx*sn+dz*cs
        across=dx*cs-dz*sn
        if not (0.<along<85 and left_edge-6.5<across<right_edge+6.5):continue
        cosine=math.cos(bearing-angle)
        amber=False
        if isinstance(red,tuple):
            indication=red[0 if abs(cosine)>.707 else 1]
            if indication==GREEN:continue
            amber=indication==AMBER
        elif red=='meter':
            if cosine<=.707:continue
        else:
            aligned=abs(cosine)>.707
            if not (aligned if red is None else aligned==red):continue
        # Stop behind the mouth. Traffic already inside clears
        # the junction when the phase changes.
        bar=length+stop_setback(red,cosine)
        # Vehicles too close for comfortable braking clear the amber.
        if amber and along-bar<speed*speed/7.+.5*speed:continue
        if bar-.15<along:
            # Only paired lights qualify. Never bypass a pedestrian stop,
            # ramp meter or incident control, even at the same junction.
            if (clear_red and isinstance(red,tuple) and not amber and
                    along-bar<=6. and clear_red(lx,lz)):
                continue
            clearance=min(clearance,along-bar)
    return clearance


def same_traffic_level(deck,body,height):
    other=getattr(body,'deck',None)
    # Traffic tagged -1 follows terrain. Two vehicles on that surface can
    # be at very different altitudes within a single braking distance.
    if other is not None and (other==deck or (other==-1 and deck is None)):
        return True
    return abs(body.elevation-height)<=2.7


def following_speed(speed,pace,gap):
    closing=max(0.,speed-pace)
    safe=math.sqrt(max(0.,pace**2+5.*(gap-.65*closing)))
    if pace>0.:
        following=pace+max(-1.,(gap-1.2*speed)*.35)
        # Creating headway is a gradual speed adjustment. Only
        # the stopping-distance bound may demand hard braking.
        safe=min(safe,max(0.,speed-1.5,following))
    return safe


def crossing_speed(segment,body,sn,cs,speed,length,yield_at=math.inf):
    """Brake before a moving vehicle occupies the same part of the planned lane."""
    x,z,dx,dz,span,start=segment
    sine=dx*cs-dz*sn
    if abs(sine)<.45:return math.inf
    pace=body.vx*sn+body.vz*cs
    if pace<.5:return math.inf
    ux,uz=body.x-x,body.z-z
    along=(ux*cs-uz*sn)/sine
    if not 0.<=along<=span:return math.inf
    cross=(ux*dz-uz*dx)/sine
    cosine=abs(dx*sn+dz*cs)
    # Each bumper must clear the width projected onto its path.
    half=length+(body.radius+.95*cosine)/abs(sine)
    other_half=body.length+(.95+body.radius*cosine)/abs(sine)
    distance=start+along
    free=max(0.,distance-half)
    # Compare occupancy intervals, allowing time to start from rest.
    speed=max(0.,speed)
    # Compare with the start of the turn-in arc. At low speed the car
    # can swing into the other lane well before reaching its centerline.
    entry=max(0.,min(free,yield_at))
    arrival=2.*entry/(speed+math.sqrt(speed*speed+5.*entry)) if entry else 0.
    if (cross+other_half)/pace+.6<arrival:return math.inf
    clearing_speed=min(speed,5.) if math.isfinite(yield_at) else speed
    if clearing_speed>.5 and (distance+half)/clearing_speed+.6<(cross-other_half)/pace:return math.inf
    return math.sqrt(5.*max(0.,min(free,yield_at)-1.))


class Traffic:
    def __init__(self,submit=None):
        self.submit=submit
        self.curb=None
        self.pending=None
        self.signals=()
        self.network={}
        self.by_cell={}
        self.sections=[]
        self.cars={}
        self.formation=[]
        self.offsets={}
        self.lanes={}
        self.last=None
        self.center=None
        self.air_frame=None
        self.air_radius=None
        self.horn=False
        self.courtesy={}
        self.horn_target=None
        self.horn_until=0.
        self.visible=[]
        self.bodies={}
        self.wrecks={}
        self.pickup_space=()
        self.parked_projections={}
        self.projection_roads=None
        self.tows={}
        self.taken={}
        self.impact=0.
        self.turns={}
        self.departures={}
        self.pose_context=None
        self.entrances={}
        self.merge_signs=()
        self.approaches={}
        self.crossings={}
        self.turn_blockers={}
        self.blocked_pairs={}
        self.backing={}
        self.circle_wait={}
        from pnw.incident_control import PoliceControl
        self.control=PoliceControl()
        self.network_keys=None
        self.window=None
        self.yielding=set()

    @staticmethod
    def flight_focus(x,z,heading,altitude):
        """Spend the existing car budget ahead of the aircraft as it climbs.

        Follow the flight heading so looking around doesn't respawn traffic.
        Keep takeoffs and approaches centered on the aircraft.
        """
        lead=min(900.,max(0.,altitude-100.)*1.2)
        return x+lead*math.sin(heading),z+lead*math.cos(heading)

    def flight_frame(self,x,z,age,terrain):
        """Reuse only a recent distant observer sample on the same survey."""
        if self.air_frame:
            tick,survey,cx,cz,frame=self.air_frame
            if (tick==self.last and survey is terrain and 0<=age-tick<1/15
                    and math.hypot(cx-x,cz-z)<24):
                return frame,age-tick
        return None,0.

    def flight_radius(self,x,z,altitude,limit):
        """Keep a moving reserve beyond the last displayable vehicle."""
        reach=min(2400.,650.+altitude)
        if altitude<120 or not self.center or math.dist(self.center,(x,z))>256:
            self.air_radius=None
            return reach
        # In sparse country keep the full view. In a dense city the actor
        # budget is exhausted long before the outer simulation boundary.
        # Leave room for turns, new arrivals and travel between ticks.
        radius=self.air_radius or reach
        if len(self.visible)>=limit:
            target=max(650.,self.visible[limit-1][0]+180.)
            if abs(target-radius)>48:radius=target
        else:radius=reach
        # Grow through the arrival ring, so new lanes can populate normally.
        self.air_radius=min(reach,radius,(self.air_radius or reach)+24.)
        return self.air_radius

    def install_window(self,window,result):
        prepared,junctions=result
        self.parked_projections.clear()
        self.pose_context=None
        self.network,self.by_cell,self.sections,keys=prepared
        if junctions is not None:
            self.turns.clear()
            self.departures.clear()
            self.entrances,self.approaches,self.merge_signs=junctions
        self.network_keys=keys
        self.window=window

    @staticmethod
    def crossing_clearance(space,key,x,z,level,angle,speed,extent,clearance):
        # Yield upstream of a crossing trajectory. Once a driver
        # has committed, leave enough room for its tail to clear.
        sn,cs=math.sin(angle),math.cos(angle)
        ix,iz=math.floor(x/20),math.floor(z/20)
        for u in range(ix-1,ix+2):
            for v in range(iz-1,iz+2):
                for other_key,other in space.get((u,v),{}).items():
                    if other_key==key or abs(level-other.elevation)>2.7:continue
                    os,oc=math.sin(other.heading),math.cos(other.heading)
                    determinant=sn*oc-cs*os
                    if abs(determinant)<.45:continue
                    dx,dz=other.x-x,other.z-z
                    ahead=(dx*oc-dz*os)/determinant
                    approaching=(dx*cs-dz*sn)/determinant
                    margin=extent+other.radius+1.
                    if not margin-.2<ahead<22 or not -other.length-1<approaching<22:continue
                    other_speed=math.hypot(other.vx,other.vz)
                    committed=abs(approaching)<other.length+1.
                    if not committed:
                        if other_speed<=.35:continue
                        lead=ahead/max(1.,speed)-approaching/other_speed
                        if lead<-.25:continue
                        # Simultaneous arrivals must agree on one winner even
                        # when several through roads cross at the same node.
                        if lead<=.25 and isinstance(other_key,tuple) and isinstance(other_key[0],int) and key<other_key:
                            continue
                    clearance=min(clearance,ahead-margin)
        return clearance

    @staticmethod
    def merge_room(space,key,body,offset,lane_count,intended):
        """Choose a steady track beside a slow vehicle on a converging road."""
        lane=round((lane_offset(0)-offset)/3.6)
        if not 0<=lane<lane_count:return None
        center=lane_offset(lane)
        margin=min(.65,1.8-body.radius-.15)
        if margin<=0:return None
        sn,cs=math.sin(body.heading),math.cos(body.heading)
        cx,cz=math.floor(body.x/20),math.floor(body.z/20)
        for ix in range(cx-1,cx+2):
            for iz in range(cz-1,cz+2):
                for peer,other in space.get((ix,iz),{}).items():
                    if not isinstance(peer,tuple) or not isinstance(peer[0],int) or peer==key:continue
                    if abs(other.elevation-body.elevation)>2.7 or math.hypot(other.vx,other.vz)>3.:continue
                    delta=other.heading-body.heading
                    if math.cos(delta)<.85:continue
                    dx,dz=other.x-body.x,other.z-body.z
                    ahead,side=dx*sn+dz*cs,dx*cs-dz*sn
                    if not (abs(ahead)<body.length+other.length+1.5 and 1.<abs(side)<3.3):continue
                    if peer[0]==key[0]:
                        # Two stopped neighbors can try to exchange lanes.
                        # Withdraw the uncompleted move toward the peer,
                        # returning only when that increases separation.
                        if (intended!=lane and side*(lane_offset(intended)-offset)>0.
                                and side*(center-offset)<=0.):return lane,center
                        continue
                    if ahead<=.2:
                        # Finish returning to the occupied lane before a bend
                        # can swing the tail through the merging vehicle.
                        if side*(center-offset)<=0.:return lane,center
                        if side*(lane_offset(intended)-offset)>0.:return intended,offset
                    # An interrupted lane change can leave the driver on the
                    # stripe. Retreat into the occupied lane when that opens
                    # the gap, even when far from its center.
                    if ahead>.2 and (abs(offset-center)<=margin+.1 or side*(center-offset)<0.):
                        return lane,center-math.copysign(margin,side)
        return None

    @staticmethod
    def rejoining_lane(driver):
        """Target lane when the driver is still moving out of opposing traffic."""
        pilot=getattr(driver,'autopilot',None)
        if not pilot or abs(driver.speed)>4. or pilot.leg is None or pilot.pickup:return None
        a,b=pilot.route[pilot.leg:pilot.leg+2]
        span=math.dist(a,b)
        if not span:return None
        nx,nz=(b[1]-a[1])/span,(a[0]-b[0])/span
        side=(driver.x-a[0])*nx+(driver.z-a[1])*nz
        # At the start of a two-way turn lane the oncoming queue may
        # still straddle the map line. A stopped car that crossed that
        # line can still be more than a metre short of its through lane.
        if side>=0. and (pilot.pass_section or abs(driver.speed)>1.5 or pilot.lane_target-side<1.):return None
        if pilot.lane_target<=0. or nx*math.cos(driver.heading)-nz*math.sin(driver.heading)<.7:return None
        return nx,nz,a[0]+nx*pilot.lane_target,a[1]+nz*pilot.lane_target

    @staticmethod
    def committed_turn(driver):
        """A driver already inside a turn has to clear the box before the queue can move."""
        pilot=getattr(driver,'autopilot',None)
        if not pilot or abs(driver.speed)>1.5 or not pilot.leg or pilot.pickup or pilot.leg+1>=len(pilot.route):return None
        a,b=pilot.route[pilot.leg:pilot.leg+2]
        run=math.dist(a,b)
        if not run:return None
        dx,dz=(b[0]-a[0])/run,(b[1]-a[1])/run
        # Short map edges can end before a wide vehicle has straightened
        # out. Look back by distance, rather than just one instruction.
        distance=math.dist((driver.x,driver.z),a)
        for i in range(pilot.leg,0,-1):
            if distance>20.:return None
            prev,node=pilot.route[i-1:i+1]
            length=math.dist(prev,node)
            if length and (node[0]-prev[0])*dx+(node[1]-prev[1])*dz<.75*length:break
            distance+=length
        else:return None
        if dx*math.sin(driver.heading)+dz*math.cos(driver.heading)>.85 and (driver.x-a[0])*dz-(driver.z-a[1])*dx>=0.:return None
        return dx,dz,a[0]+dz*pilot.lane_offset,a[1]-dx*pilot.lane_offset

    def update(self,x,z,age,radius,driver=None,lane_height=None,parked=(),pedestrian=None,signals=(),driver_height=None,hour=12.,recovery_roads=None,recovery_walls=(),*,scenery_path=None):
        parked=tuple(parked)
        self.signals=signals
        first_frame=self.window is None
        dt=traffic_step(age,self.last,driver)
        old_center=self.center
        self.center=(x,z)
        old_radius=getattr(self,'last_radius',radius)
        self.last_radius=radius
        self.last=age
        visible=[];active={};offsets={};yielding=set()
        occupied=LaneTraffic()
        # Apply on the next tick, independently of lane iteration order.
        courtesy,self.courtesy=self.courtesy,occupied.courtesy
        lanes={}
        previous=self.bodies
        # The scene already opened this pack. Avoid stat and symlink walks
        # (and repeated waits on the scenery worker) on every physics tick.
        path=scenery_path if scenery_path is not None else database_path().resolve()
        extent=tuple(math.floor(v/256) for v in (x-radius,x+radius,z-radius,z+radius))
        window=path,extent
        if window!=self.window:
            if self.submit is None:
                keys=self.network_keys if self.window and self.window[0]==path else None
                self.install_window(window,window_with_junctions(*window,previous_keys=keys))
            else:
                if self.pending and self.pending.done():
                    prepared=self.pending.result()
                    self.pending=None
                    old_path,(a,b,c,d)=self.requested
                    left,right,bottom,top=extent
                    if old_path==path and a<=right and left<=b and c<=top and bottom<=d:
                        self.install_window(self.requested,prepared)
                if self.pending is None and self.window!=window:
                    self.requested=window
                    # Reuse derived geometry only within a single map pack.
                    keys=self.network_keys if self.window and self.window[0]==path else None
                    self.pending=self.submit(partial(window_with_junctions,previous_keys=keys),*window)
        network=self.network
        departures=self.departures
        def departure(direction,route,lane):
            # Fork lane assignments have the same lifetime as the junctions.
            key=direction,lane
            ready=departures.get(key)
            if ready is not None:return ready
            if direction not in self.turns:
                ends=route[1]
                station=ends[-1]
                turn,fork=road_connections(direction,route,network,by_cell=self.by_cell)
                # A through trip takes the last legal turn before a cul-de-sac.
                if turn is None or turn[0]==direction:
                    for i in range(len(ends)-2,-1,-1):
                        if station-ends[i]>180:break
                        exit_road,exit_fork=road_connections(direction,route,network,i,self.by_cell)
                        if exit_road:
                            station,turn,fork=ends[i],exit_road,exit_fork
                            break
                self.turns[direction]=(station,turn,fork)
            station,turn,fork=self.turns[direction]
            if 0<=lane<len(fork):
                outgoing,lane=fork[lane]
                turn=(outgoing,0.)
            merge=self.approaches.get(direction)
            if merge and turn==(merge[0],0.) and station==route[1][-1]:lane+=merge[1]
            departures[key]=station,turn,lane
            return departures[key]
        def turn_length(route,station,outgoing,entry):
            reach=3. if hasattr(route,'circle_exit') or hasattr(outgoing,'circle_exit') else 12.
            return min(reach,station*.45,(outgoing[1][-1]-entry)*.45)

        def taper(span):
            return recovery_roads.outgoing_lane_taper(span[6],span[5]) if recovery_roads else None

        def through_count(span):
            return span[5]-int(taper(span) is not None)

        def exit_lane(receiving,at,lane):
            span=min(bisect_left(receiving[1],at),len(receiving[0])-1)
            return min(lane,max(0,through_count(receiving[0][span])-1))

        def driving_point(direction,route,at,offset):
            # Keep the original sample for support on the mapped deck.
            i=min(bisect_left(route[1],at),len(route[0])-1)
            u,v,yaw=point(route,at,offset,taper(route[0][i]),span_index=i)
            shift,turn=self.carriageway_shift(direction,at,route[1][-1]-at)
            if self.control.shoulder and self.control.route==direction and offset>1.8:
                shift+=offset-1.8
            deck=route[0][i][6]
            if not shift and not turn:return u,v,yaw,deck,u,v
            x,z=u+shift*math.cos(yaw),v-shift*math.sin(yaw)
            return (x,z,yaw+turn,deck,x,z) if deck==-1 else (x,z,yaw+turn,deck,u,v)

        def lane_point(direction,route,at,offset,lane):
            if route[1][-1]-at<=200:
                station,turn,target_lane=departure(direction,route,lane)
                if turn:
                    outgoing,entry=turn
                    receiving=network[outgoing]
                    length=turn_length(route,station,receiving,entry)
                    if length>.1 and station-length<at<=station:
                        # Use both halves of the junction. Rotating a long bus
                        # on the approach sweeps its tail into oncoming traffic.
                        t=(at-station+length)/length
                        q=1.-t
                        a,b,h,_,_,_=driving_point(direction,route,station-length,offset)
                        exit_offset=lane_offset(exit_lane(receiving,entry+length,target_lane))
                        c,d,k,_,_,_=driving_point(outgoing,receiving,entry+length,exit_offset)
                        arm=length*2/3
                        e,f=a+arm*math.sin(h),b+arm*math.cos(h)
                        g,j=c-arm*math.sin(k),d-arm*math.cos(k)
                        u=q**3*a+3*q*q*t*e+3*q*t*t*g+t**3*c
                        v=q**3*b+3*q*q*t*f+3*q*t*t*j+t**3*d
                        yaw=math.atan2(q*q*(e-a)+2*q*t*(g-e)+t*t*(c-g),
                                       q*q*(f-b)+2*q*t*(j-f)+t*t*(d-j))
                        # Sample support on the lane under this half of the
                        # connector. Its old deck may already be far below or
                        # outside the footprint at the receiving end.
                        support,station_at,lateral=(route,station-length+2*t*length,offset) if t<.5 else (
                            receiving,entry+(2*t-1)*length,exit_offset)
                        span=min(bisect_left(support[1],station_at),len(support[0])-1)
                        ax,az,_=point(support,station_at,lateral,taper(support[0][span]),span_index=span)
                        deck=support[0][span][6]
                        return (u,v,yaw,deck,u,v) if deck==-1 else (u,v,yaw,deck,ax,az)
            return driving_point(direction,route,at,offset)
        for key,(at,speed,blocked) in tuple(self.cars.items()):
            direction,lane,n=key
            route=network.get(direction)
            if not route or at<route[1][-1]-180 or key not in previous:continue
            current_lane=self.lanes.get(key,lane)
            station,dest,target_lane=departure(direction,route,current_lane)
            if at<station:continue
            if at-station>max(.2,speed*.15+.1):
                # A vehicle may have entered this route beyond its last turn.
                if at<route[1][-1]:continue
                station=route[1][-1]
                dest,fork=road_connections(direction,route,network,by_cell=self.by_cell)
                target_lane=current_lane
                if current_lane<len(fork):
                    outgoing,target_lane=fork[current_lane]
                    dest=(outgoing,0.)
            if dest is None:
                body=previous[key]
                if math.hypot(body.x-x,body.z-z)<radius:
                    self.cars[key]=(route[1][-1],0.,True)
                continue
            outgoing,start=dest
            start+=turn_length(route,station,network[outgoing],start)
            receiving_lane=exit_lane(network[outgoing],start,target_lane)
            new=(outgoing,min(1,receiving_lane),n+direction-outgoing)
            # Spawn numbers are local to each lane. Two cars can therefore
            # bring the same number to a merge even when a kilometre apart.
            # Keep the low 32 bits used for the vehicle model and paint.
            while new!=key and (new in self.cars or new in self.wrecks or new in self.taken):
                new=(new[0],new[1],new[2]+(1<<32))
            who=(n+direction,lane)
            new_owner=(new[0]+new[2],new[1])
            if new_owner!=who:
                for node,owner in self.crossings.items():
                    if owner==who:self.crossings[node]=new_owner
            del self.cars[key]
            self.cars[new]=(min(network[outgoing][1][-1],start+min(at-station,speed*.15)),speed,blocked)
            previous[new]=previous.pop(key)
            if key in self.formation:self.formation[self.formation.index(key)]=new
            self.offsets.pop(key,None)
            self.lanes.pop(key,None)
            self.lanes[new]=receiving_lane
            if self.horn_target==key:self.horn_target=new
            if driver and getattr(driver,'stop_target',None)==key:driver.stop_target=new
        def cell(body):return math.floor(body.x/20),math.floor(body.z/20)
        if native_space:
            space=native_space.index_bodies(previous)
            reserve=partial(native_space.reserve,space)
            crossing_clearance=native_space.clearance
        else:
            space={}
            def reserve(key,body):space.setdefault(cell(body),{})[key]=body
            for key,body in previous.items():reserve(key,body)
            crossing_clearance=self.crossing_clearance
        if pedestrian:reserve("walker",pedestrian)
        for index,body in enumerate(parked):reserve(('parked',index),body)
        self.bodies={}
        self.taken={key:pos for key,pos in self.taken.items() if math.dist((x,z),pos)<radius+100}
        player=None
        if driver and driver_height is not None:
            player=Body(driver.x,driver.z,driver.heading,0,0,0,1500,
                        BODY_SIZE.get(getattr(driver,'actor_kind',None),(2.2,1.45))[0],.95,elevation=driver_height)
        # Dispatch sees the entire incident, including a second wreck or truck
        # that has not taken its turn yet in this update.
        for key,body in self.wrecks.items():reserve(key,body)
        for key,tow in self.tows.items():
            if tow.truck:reserve(('tow',key),tow.truck)
            if tow.winch_anchor:
                reserve(('winch',key),tow.winch_anchor)
                for i,b in tow.pickup_space:reserve(('cable',key,i),b)
        for key,body in list(self.wrecks.items()):
            space[cell(body)].pop(key,None)
            tow=self.tows.get(key)
            if tow and tow.truck:space[cell(tow.truck)].pop(('tow',key),None)
            if tow and tow.winch_anchor:
                space[cell(tow.winch_anchor)].pop(('winch',key),None)
                for i,b in tow.pickup_space:space[cell(b)].pop(('cable',key,i),None)
            if math.hypot(x-body.x,z-body.z)>radius+100:
                self.take(key,body)
                continue
            if tow is None and getattr(body,'dropped_by_driver',False) and age-body.parked_at>=12. and lane_height:
                from pnw.road_recovery import parked_dispatch
                tow=parked_dispatch(body,body,self,lane_height)
                body.dropped_by_driver=False
                if tow:self.tows[key]=tow
                else:body.recovered=True
            if (tow is None and key[0] in network and hasattr(body,'crash_station')
                    and not getattr(body,'recovered',False) and age-body.parked_at>=12. and math.hypot(body.vx,body.vz)<.25):
                from pnw.road_recovery import Tow
                station,lane=body.crash_station
                # Re-project after the car finishes sliding.
                route=network[key[0]]
                for j in route[2].get((math.floor(body.x/256),math.floor(body.z/256)),()):
                    ax,az,dx,dz,start,_,deck=route[0][j]
                    candidate=max(start,min(route[1][j],start+(body.x-ax)*dx+(body.z-az)*dz))
                    if deck==body.deck or (deck in (None,-1) and body.deck in (None,-1)):
                        station=min((station,candidate),key=lambda d:math.dist(point(route,d,lane_offset(lane))[:2],(body.x,body.z)))
                tow=Tow(route,station,lane,key[0],network,self.by_cell,body)
                self.tows[key]=tow
            if tow:
                def blocked(probe,previous_pose=None):
                    if player and blocks_pull(previous_pose,probe,player):return True
                    cx,cz=cell(probe)
                    return any(k!=key and blocks_pull(previous_pose,probe,other)
                               for u in range(cx-1,cx+2) for v in range(cz-1,cz+2)
                               for k,other in space.get((u,v),{}).items())
                staging=tow.truck is None
                # Work a pileup from one end. Two trucks reversing into
                # overlapping pickup areas otherwise block each other's hook.
                occupied_pickup=staging and any(other.truck and not other.driver and (not other.hauling or other.blocked_time<5.)
                    and abs(other.truck.elevation-body.elevation)<2.7
                    and math.hypot(other.truck.x-body.x,other.truck.z-body.z)<tow.hitch+30.
                    for other in self.tows.values())
                finished=False
                if recovery_roads and not tow.driver and (tow.winch_anchor or tow.blocked_time>=8. or
                        (staging and age-getattr(body,'parked_at',age)>=30.)):
                    from pnw.road_recovery import roadside_winch
                    finished=roadside_winch(tow,body,age,dt,recovery_roads.live_height,recovery_walls,blocked,lane_height=lane_height)
                if not tow.winch_anchor and not occupied_pickup:
                    finished=tow.step(body,dt,lane_height,blocked)
                # A boxed-in NPC wreck can have neither an accessible hook
                # nor a usable shoulder (e.g. on a viaduct). Complete the
                # impound off-scene after a full minute without load motion.
                if not finished and hasattr(body,'crash_station') and tow.stranded(body,dt):
                    self.take(key,body)
                    continue
                if staging and tow.truck and recovery_roads:
                    from pnw.road_recovery import drop_at_shoulder
                    drop_at_shoulder(tow,body,recovery_roads.live_height,recovery_roads,recovery_walls)
                if finished:
                    if tow.drop or tow.winch_anchor:
                        body.recovered=True
                        body.vx=body.vz=body.spin=0.
                        self.tows.pop(key)
                    else:
                        self.take(key,body)
                        continue
                else:
                    if tow.truck:reserve(('tow',key),tow.truck)
                    if tow.winch_anchor:
                        reserve(('winch',key),tow.winch_anchor)
                        for i,b in tow.pickup_space:reserve(('cable',key,i),b)
            else:
                old=getattr(body,"support_position",(body.x,body.z))
                body.coast(dt)
                if lane_height:
                    level=lane_height(body.x,body.z,getattr(body,'lane_heading',body.heading),getattr(body,'deck',None))
                    if abs(level-body.elevation)>.45+.4*math.dist(old,(body.x,body.z)):
                        # The streamed surface itself may have changed since impact.
                        # Anchor the wreck to its last supported point on this deck.
                        body.elevation=lane_height(*old,getattr(body,'lane_heading',body.heading),getattr(body,'deck',None))
                        body.x,body.z=old
                        body.vx=body.vz=body.spin=0.
                    else:body.elevation=level
                    body.support_position=(body.x,body.z)
            reserve(key,body)
            identity=key[0]+key[2]
            visible.append((math.hypot(x-body.x,z-body.z),body.x,body.z,body.heading,identity,True,2,body.elevation,0.,math.hypot(body.vx,body.vz)))
        # Let traffic and autopilot yield before entering a truck's short
        # backing path. Once it has hooked up, only the vehicles occupy space.
        self.pickup_space=tuple(probe for tow in self.tows.values() if not tow.driver
                                for _,probe in tow.pickup_space)
        for index,probe in enumerate(self.pickup_space):reserve(('pickup',index),probe)
        parked+=self.pickup_space+tuple(b for tow in self.tows.values() for b in (tow.truck,tow.winch_anchor) if b)
        # A turning vehicle occupies the crossing until its tail clears the
        # receiving lane, including after its route key changes at handoff.
        live={(k[0]+k[2],k[1]):b for k,b in previous.items()}
        crossings={node:who for node,who in self.crossings.items() if who in live and
                   math.dist(node, (live[who].x,live[who].z))<17.+live[who].length}
        gates={}
        circle_wait={}
        admissions={}
        for key,(at,speed,_) in self.cars.items():
            route=network.get(key[0])
            body=previous.get(key)
            if not route or not body or route[1][-1]-at>215:continue
            station,turn,_=departure(key[0],route,self.lanes.get(key,key[1]))
            # A mapped motorway fork assigns parallel lanes to each exit.
            # Reserving it as one intersection lets a stopped ramp queue
            # hold through lanes indefinitely, even after the ways diverge.
            if not turn or self.turns[key[0]][2]:continue
            outgoing,entry=turn
            receiving=network[outgoing]
            length=turn_length(route,station,receiving,entry)
            gap=station-at
            if not 0.<gap<length+body.length+16.:continue
            u,v,yaw=point(route,station,0.)
            _,_,exit_yaw=point(receiving,min(receiving[1][-1],entry+length),1.8)
            if hasattr(route,'circle_exit'):continue
            circle=getattr(receiving,'circle_center',None)
            if not circle and math.cos(exit_yaw-yaw)>.93:continue
            node=circle or (round(u,1),round(v,1))
            who=key[0]+key[2],key[1]
            if crossings.get(node)==who:continue
            bar=gap-length-body.length
            if circle and bar<6.:
                arrival=self.circle_wait.get(key,age)
                circle_wait[key]=arrival
                gates[key]=max(0.,bar)
                if node in crossings:continue
                # Wait outside if the far exit is occupied. Another approach
                # can use the circle while this driver waits for space.
                dest,entry=receiving.circle_exit
                ex,ez,h=point(network[dest],entry,lane_offset(0))
                sn,cs=math.sin(h),math.cos(h)
                cx,cz=math.floor(ex/20),math.floor(ez/20)
                blocked_exit=any(
                    abs(other.elevation-body.elevation)<2.7 and math.cos(other.heading-h)>.7
                    and abs((other.x-ex)*cs-(other.z-ez)*sn)<2.
                    and -1.<(other.x-ex)*sn+(other.z-ez)*cs<body.length*2+other.length+2.
                    for ix in range(cx-1,cx+2) for iz in range(cz-1,cz+2)
                    for other in space.get((ix,iz),{}).values())
                if not blocked_exit:
                    candidate=(arrival,bar,key,who)
                    if node not in admissions or candidate<admissions[node]:admissions[node]=candidate
            elif node not in crossings and bar<6.:
                clear=True
                connector=None
                for ix in range(math.floor((u-25)/20),math.floor((u+25)/20)+1):
                    for iz in range(math.floor((v-25)/20),math.floor((v+25)/20)+1):
                        for k,other in space.get((ix,iz),{}).items():
                            if k[0]==key[0] or abs(body.elevation-other.elevation)>2.7:continue
                            gap=math.hypot(u-other.x,v-other.z)
                            if gap>=length+other.length+4.:continue
                            # Opposing queues can both be inside the broad
                            # radius without either occupying the other's turn.
                            # Retain normal signal, priority and contact checks.
                            if k in previous and other.vx**2+other.vz**2<.35**2 and gap>other.length+4.:
                                if connector is None:
                                    lane=self.lanes.get(key,key[1])
                                    offset=self.offsets.get(key,lane_offset(lane))
                                    connector=[lane_point(key[0],route,station-length*i/6,offset,lane)[:2]
                                               for i in range(7)]
                                if clear_of_turn(connector,body,other):continue
                            clear=False
                if clear:crossings[node]=who
            if crossings.get(node)!=who and bar>-.25:gates[key]=bar
        for node,(_,_,key,who) in admissions.items():
            crossings[node]=who
            gates.pop(key,None)
        self.circle_wait=circle_wait
        self.crossings=crossings
        owners=set(crossings.values())
        self.turn_blockers={k:who for k,who in self.turn_blockers.items() if k in previous and who in owners}
        # A straight road can cross a short turn without a shared turn
        # reservation. Track only actual, sustained contacts in those queues.
        contacts={}
        self.backing={k:(peer,until) for k,(peer,until) in self.backing.items()
                      if k in previous and peer in previous and age<until}
        merging={}
        for key,(at,speed,_) in self.cars.items():
            route=network.get(key[0])
            if route and route[0][-1][5]==1 and 0<route[1][-1]-at<40:
                station,turn,_=departure(key[0],route,self.lanes.get(key,key[1]))
                if turn and 0<station-at<40:
                    outgoing,entry=turn
                    if entry>15:merging.setdefault(outgoing,set()).add(entry)
            lane=self.lanes.get(key,key[1])
            offset=self.offsets.get(key,lane_offset(lane))
            occupied.reserve(key,lane,at,speed)
            # Reserve the old lane until the body has cleared its divider.
            if abs(offset-lane_offset(lane))>.7:
                old_lane=lane+(1 if offset<lane_offset(lane) else -1)
                if old_lane>=0 and key not in self.control.borrowers:occupied.reserve(key,old_lane,at,speed)
        # A parked van occupies lane space just like a stopped driver. Include
        # it in both the approach gap and the gap checked before a lane change.
        closures={}
        crashes={}
        def project_parked(body):
            hits=[]
            tile=math.floor(body.x/256),math.floor(body.z/256)
            for direction in self.by_cell.get(tile,()):
                route=network[direction]
                for j in route[2][tile]:
                    ax,az,dx,dz,start,_,deck=route[0][j]
                    at=start+(body.x-ax)*dx+(body.z-az)*dz
                    if not start<=at<=route[1][j]:continue
                    for lane in range(max(1,through_count(route[0][j]))):
                        px,pz,h,surface,sx,sz=lane_point(direction,route,at,lane_offset(lane),lane)
                        gap=math.hypot(px-body.x,pz-body.z)
                        delta=h-body.heading
                        width=abs(math.cos(delta))*body.radius+abs(math.sin(delta))*body.length
                        if gap>width+1.:continue
                        extent=abs(math.cos(delta))*body.length+abs(math.sin(delta))*body.radius
                        hits.append((direction,lane,gap,at,extent,sx,sz,h,surface))
            return hits

        # Keep only horizontal matches for bodies present in this update.
        # A streamed survey can change their road level even while parked.
        same_roads=recovery_roads is self.projection_roads
        cached=self.parked_projections if same_roads else {}
        projections={}
        for index,body in enumerate((*parked,*self.wrecks.values())):
            if body.mass<200:continue
            pose=body.x,body.z,body.heading,body.radius,body.length
            hits=cached.get(pose)
            if hits is None:hits=project_parked(body)
            projections[pose]=hits
            nearest={}
            for direction,lane,gap,at,extent,sx,sz,h,surface in hits:
                level=lane_height(sx,sz,h,surface) if lane_height else 0.
                if abs(level-body.elevation)>2.7:continue
                road_lane=direction,lane
                nearest[road_lane]=min(nearest.get(road_lane,(math.inf,0.,0.)),(gap,at,extent))
            for road_lane,(_,at,extent) in nearest.items():
                entry=(at,(road_lane[0],-1,index),0.,extent)
                insort(occupied.lanes.setdefault(road_lane,[]),entry)
                closures.setdefault(road_lane,[]).append(at)
                if index>=len(parked) and not getattr(body,'recovered',False):
                    crashes.setdefault(road_lane,[]).append((at,index,body))
        self.parked_projections=projections
        self.projection_roads=recovery_roads
        control=self.control
        control.update(self,age,dt,closures,crashes,driver,driver_height,lane_height)
        control.check_shoulder(self,age,closures,crashes,recovery_roads,recovery_walls)
        if control.route is not None:
            control.position_cruiser(self,lane_height)
            reserve(('incident',0),control.cruiser)
        # Moving leaders still constrain a diversion, even when the closed
        # lane's stationary obstruction is temporarily outside the tire tracks.
        diverted=LaneTraffic()
        if control.arrived and (control.reverse or control.shoulder):
            for key,(pos,speed,_) in self.cars.items():
                if key[0]==control.route and (control.reverse or self.lanes.get(key,key[1])==0):
                    diverted.reserve(key,0,pos,speed)
        incident_signals=signals
        if control.arrived and control.junction:
            u,v,h=control.junction
            # Only take over the local vehicle signal. Crosswalk stops and
            # ramp meters continue to protect their own movements.
            incident_signals=[s for s in signals if not (isinstance(s[3],tuple)
                              and abs(s[4]-control.level)<2.5 and math.hypot(s[0]-u,s[1]-v)<12)]
            incident_signals.append((u,v,h,(age-control.since)%20>=13.,control.level))
        self.signals=incident_signals
        if driver and control.arrived and control.reverse and control.phase!='opposing':
            from pnw.incident_control import sample
            reverse,mid=control.reverse
            u,v,h,_,deck=sample(network[reverse],mid-53.)
            level=lane_height(u,v,h,deck) if lane_height else control.level
            self.signals=[*incident_signals,(u,v,h,'meter',level)]
        rejoining=self.rejoining_lane(driver)
        turning=self.committed_turn(driver)
        max_density=demand(x,z,hour,radius+30.)
        # Odd arrivals only enter at demand above one. Existing trips still
        # move when rush hour ends or the view moves.
        arrival_stride=1 if max_density>1. else 2
        # Carry the last horizontal lane sample forward one tick. Resample
        # height from the current survey, even for a stationary vehicle.
        context=(self.window,control.route if control.shoulder else None)
        reuse=same_roads and context==self.pose_context
        self.pose_context=context
        car_ids={}
        for direction,lane,n in self.cars:car_ids.setdefault((direction,lane),[]).append(n)
        trip_pace=getattr(getattr(driver,'trip',None),'traffic_pace',None)
        for direction,route,station_ranges,fast,schedule in self.sections:
            spans,ends,cells=route
            for lane,pace,gap,phase in schedule:
                live_ids=car_ids.get((direction,lane))
                if not live_ids and not station_ranges:continue
                shift=age*pace+phase+lane*48
                ids=set(live_ids) if live_ids else ()
                if max_density>0.:
                    for start,end in station_ranges:
                        first=math.ceil((start-shift)/gap)
                        if arrival_stride==2:first+=first%2
                        last=math.floor((end-shift)/gap)
                        if last<first:continue
                        arrivals=range(first,last+1,arrival_stride)
                        if not ids:
                            # Virtual cars are already ordered by station.
                            ids=arrivals[::-1]
                        else:
                            if not isinstance(ids,set):ids=set(ids)
                            ids.update(arrivals)
                if not ids:continue
                if len(ids)>1 and not isinstance(ids,range):
                    ids=sorted(ids,key=lambda n:self.cars.get((direction,lane,n),(n*gap+shift,))[0],reverse=True)
                for n in ids:
                    key=(direction,lane,n)
                    if key in self.wrecks or key in self.taken:continue
                    at,speed,blocked=self.cars.get(key,(n*gap+shift,pace,False))
                    if not 0<=at<=ends[-1]:continue
                    span_index=bisect_left(ends,at)
                    lane_count=through_count(spans[span_index])
                    # The itinerary includes local access streets. Their own
                    # traffic routes already serve those blocks.
                    if direction<2 and not lane_count:continue
                    if lane and key not in previous and lane_count<2:continue
                    if key not in previous:
                        # Reject out-of-demand arrivals before resolving their
                        # lane geometry. The exact local threshold still applies.
                        draw=((n*2654435761 ^ direction*2246822519 ^ lane*3266489917)&65535)/65536.
                        if draw+n%2>=max_density:continue
                    current_lane=min(self.lanes.get(key,lane),max(0,lane_count-1))
                    home=lane_offset(current_lane)
                    lateral=self.offsets.get(key,home)
                    initial_offset=lateral
                    initial_station,initial_lane=at,current_lane
                    last_pose=getattr(previous.get(key),'lane_pose',None) if reuse else None
                    if last_pose and last_pose[0]==(direction,at,lateral,current_lane):
                        sample=last_pose[1]
                    else:
                        sample=lane_point(direction,route,at,lateral,current_lane)
                    px,pz,angle,deck,ax,az=sample
                    distance=math.hypot(x-px,z-pz)
                    if distance>radius+30:continue
                    if key not in previous:
                        if not station_ranges or (not first_frame and distance<radius):continue
                        if route.local and vehicle_type(n+direction)==12:continue
                        if ends[-1]-at<2*radius:
                            station,turn,_=departure(direction,route,current_lane)
                            if at>station or (turn is None and math.dist(point(route,station,0)[:2],(x,z))<radius):
                                continue
                        density=demand(px,pz,hour)
                        if draw+n%2>=density:continue
                        if not first_frame:
                            # Admit incoming trips when they cross the outer simulation
                            # boundary. Retrying every virtual car throughout the ring
                            # creates new traffic alongside queues and at route ends.
                            prior=lane_point(direction,route,max(0.,at-dt*pace),lateral,current_lane)
                            if math.dist(prior[:2],old_center)<=old_radius+30:continue
                    identity=n+direction
                    kind=vehicle_type(identity)
                    length=BODY_SIZE[kind][0]
                    speed_target=25. if fast else pace
                    if trip_pace and not fast and not route.local and not route.link_speed and lane_count:
                        matched=trip_pace(spans[span_index],ends[span_index])
                        if matched:
                            speed_target=matched
                            if key not in self.cars:speed=matched
                    cruise=speed_target*cruise_factor(n+direction)
                    if control.arrived and direction==control.route and at<=control.at+18.:
                        cruise=min(cruise,math.sqrt(8.**2+5.*max(0.,control.at-at-30.)))
                    front,front_speed,_,_=occupied.gaps(key,current_lane,at,length)
                    stop,detour=control.movement(key,at,length,current_lane)
                    clearance=max(0.,stop)
                    if detour is not None:
                        home=detour
                        front,front_speed,_,_=diverted.gaps(key,0,at,length)
                        cruise=min(cruise,6.)
                    if current_lane==0 or lateral>0.:
                        for entry in merging.get(direction,()):
                            if 22<entry-at<48:clearance=min(clearance,entry-at-20.)
                    if ends[-1]-at<210:
                        station,turn,_=departure(direction,route,current_lane)
                        if turn and spans[-1][5]==1 and 20<station-at<46:
                            outgoing,start=turn
                            if any(-18<other-start<8 for other,*_ in occupied.lanes.get((outgoing,0),())):
                                clearance=min(clearance,station-at-18)
                    obstacle=driver or pedestrian
                    py=lane_height(ax,az,angle,deck) if lane_height else 0.
                    clearance=crossing_clearance(space,key,px,pz,py,angle,speed,length,clearance)
                    clearance=min(clearance,gates.get(key,math.inf))
                    for (u,v),who in crossings.items():
                        owner=live[who]
                        if who==(n+direction,lane) or abs(owner.elevation-py)>2.7:continue
                        along=(u-px)*math.sin(angle)+(v-pz)*math.cos(angle)
                        across=(u-px)*math.cos(angle)-(v-pz)*math.sin(angle)
                        bar=half_length(n+direction)+13.
                        if bar-.2<along<45 and abs(across)<8.:clearance=min(clearance,along-bar)
                    right_edge=lane_offset(0)-lateral
                    clearance=signal_clearance(incident_signals,px,pz,py,angle,speed,length,
                                               right_edge-3.6*max(0,lane_count-1),right_edge,clearance)
                    obstacle_height=driver_height if driver else pedestrian.elevation if pedestrian else None
                    control_clearance=clearance
                    player_ahead=False
                    nose_offset=None
                    obstacle_on_level=obstacle and (obstacle_height is None or abs(py-obstacle_height)<2.7)
                    if obstacle_on_level:
                        dx,dz=obstacle.x-px,obstacle.z-pz
                        along=dx*math.sin(angle)+dz*math.cos(angle)
                        across=dx*math.cos(angle)-dz*math.sin(angle)
                        if driver and key not in previous and first_frame:
                            # A trip may start in live traffic. Admit a new car only
                            # where both vehicles have time to avoid initial contact.
                            yaw=driver.heading-angle
                            reach=BODY_SIZE.get(driver.actor_kind,(2.2,1.45))[0]
                            if abs(across)<1.2+.95*abs(math.cos(yaw))+reach*abs(math.sin(yaw)):
                                relative=speed-driver.speed*math.cos(yaw)
                                closing=max(0.,relative if along>=0 else -relative)
                                room=length+reach*abs(math.cos(yaw))+.95*abs(math.sin(yaw))
                                if abs(along)<room+1.+.65*closing+closing**2/12.:continue
                        if -length-2.<along and abs(across)<10.:
                            # A bus can overhang the stop line by several metres.
                            # Project the player's footprint onto our lane, including
                            # a vehicle waiting diagonally across a merge.
                            width,reach=2.1,2.6
                            if player:
                                yaw=player.heading-angle
                                sn,cs=abs(math.sin(yaw)),abs(math.cos(yaw))
                                width=1.2+player.radius*cs+player.length*sn
                                reach=player.length*cs+player.radius*sn+.35
                                # Opposing queues and cars already crossing the
                                # player's nose can deadlock in the comfort margin.
                                # Creep only if the projected bodies clear. Keep
                                # the normal approach gap and full contact sweep.
                                crossing=cs<.25 and along<length+reach+1.
                                if ((crossing and abs(across)<width+.3 or
                                     along>=0 and abs(across)<width and math.cos(yaw)<-.9) and
                                        abs(driver.speed)<.35 and speed<=1. and key in previous):
                                    width=previous[key].radius+player.radius*cs+player.length*sn+.02
                                    cruise=min(cruise,1.)
                                    # Use a little of our own lane to clear a
                                    # bumper. Hold the line until the tail passes.
                                    center_gap=across+lateral-home
                                    if (crossing and detour is None and lane_count>1
                                            and (current_lane<lane_count-1 if across>0 else current_lane>0)
                                            and abs(lateral-home)<=.301
                                            and width-.3<=abs(center_gap)<width+.1):
                                        nose_offset=home-math.copysign(.3,across)
                            if along>=0 and abs(across)<width:clearance=min(clearance,along-length-reach)
                        player_ahead=(driver and abs(across)<2.1 and 10.<along<max(38.,speed*2.5)
                                      and getattr(driver,'speed',0.)+1.<cruise)
                    pulling_over=driver is not None and getattr(driver,'stop_target',None)==key
                    siren_near=(driver and getattr(driver,'siren',False) and distance<85
                                and (driver_height is None or abs(py-driver_height)<2.7)
                                and abs(across)<10 and
                                (-80<along<12 or (along>=0 and math.cos(driver.heading-angle)<-.7)))
                    horizon=max(35.,speed*2.5)
                    merge_space=None
                    if (speed<2. and lane_count>=2 and key in previous and
                            detour is None and not (pulling_over or siren_near or key in self.yielding)):
                        merge_space=self.merge_room(space,key,previous[key],lateral,lane_count,current_lane)
                    if nose_offset is not None and not (pulling_over or siren_near or key in self.yielding):
                        lateral+=max(-dt,min(dt,nose_offset-lateral))
                    elif merge_space:
                        current_lane,clear_offset=merge_space
                        home=lane_offset(current_lane)
                        occupied.reserve(key,current_lane,at,speed)
                        lateral+=max(-dt,min(dt,clear_offset-lateral))
                        front,front_speed,_,_=occupied.gaps(key,current_lane,at,length)
                        if lateral!=initial_offset:clearance=0.
                    elif pulling_over or siren_near:
                        yielding.add(key)
                        lateral+=max(0.,min(2.8-lateral,dt*1.4))
                    elif key in self.yielding:
                        lateral+=max(-dt*1.4,min(dt*1.4,home-lateral))
                        if abs(home-lateral)>.001:yielding.add(key)
                    else:
                        # Only plan a pass if the adjacent lane continues far
                        # enough to finish it before a narrowing or junction.
                        diversion=control.open_lane(direction,current_lane,at,lane_count,closures,occupied,key,length,speed)
                        directed=diversion is not None
                        passing=directed or player_ahead or (front<horizon and front_speed+1.<cruise)
                        if (detour is None and key in previous and lane_count>=2 and lateral==home
                                and (passing or current_lane>0)):
                            merge_horizon=max(150.,speed*7.)
                            ahead_span=min(len(spans)-1,bisect_left(ends,at+merge_horizon))
                            available=lane_count
                            lane_end=math.inf
                            for index in range(span_index+1,ahead_span+1):
                                available=min(available,max(1,through_count(spans[index])))
                                if current_lane>=available:
                                    taper_start=max(spans[index-1][4],ends[index-1]-45.)
                                    lane_end=min(lane_end,taper_start)
                            # A lane-count change is often stored as two ways.
                            # Yield before entering the turn connector in a lane
                            # that ceases to exist on the receiving carriageway.
                            if at+merge_horizon>=ends[-1] and direction not in self.approaches:
                                turn_at,turn,_=departure(direction,route,current_lane)
                                if turn and turn_at==ends[-1] and not self.turns[direction][2]:
                                    receiving,entry=turn
                                    other=network[receiving]
                                    first=other[0][min(len(other[0])-1,bisect_left(other[1],entry))]
                                    if (0<through_count(first)<lane_count and entry==0.
                                            and spans[-1][2]*first[2]+spans[-1][3]*first[3]>.94):
                                        available=min(available,through_count(first))
                                        if current_lane>=available:
                                            # The connector already guides a committed
                                            # car into its receiving lane. A stop line
                                            # behind it would trap it on that curve.
                                            start=turn_at-turn_length(route,turn_at,other,entry)
                                            if at<start:lane_end=min(lane_end,start)
                            merging_right=lane_end<math.inf
                            passing=passing and not merging_right
                            bypass=(passing and current_lane==available-1 and current_lane>0 and
                                    (directed or any(at<pos<at+horizon for pos in closures.get((direction,current_lane),()))))
                            other_lane=current_lane+(1 if passing and not bypass else -1)
                            if directed and not merging_right:other_lane=diversion
                            allowed=0<=other_lane<available or merging_right
                            if not merging_right and at+horizon>=ends[-1]-180:
                                turn_at,_,_=departure(direction,route,current_lane)
                                if at<=turn_at<=at+horizon:allowed=False
                            if allowed and control_clearance>horizon:
                                other_gap,other_speed,rear,rear_speed=occupied.gaps(key,other_lane,at,length)
                                front_room,rear_room=merge_clearance(speed,other_speed,rear_speed)
                                room=other_gap>front_room and rear>rear_room
                                if passing:
                                    useful=directed or other_gap>front+5. or other_speed>front_speed+1. or player_ahead
                                else:
                                    useful=merging_right or (front>horizon and other_gap>max(horizon,(cruise-other_speed)*5.))
                                if obstacle_on_level and abs(across-(lane_offset(other_lane)-lateral))<2.1:
                                    room=room and abs(along)>horizon
                                if merging_right and other_gap>front_room and rear<=rear_room:
                                    occupied.request_gap(direction,other_lane,at,length,speed)
                                if room and useful:
                                    current_lane=other_lane
                                    home=lane_offset(current_lane)
                                    occupied.reserve(key,current_lane,at,speed)
                                    front,front_speed=other_gap,other_speed
                                    lane_end=math.inf
                            clearance=min(clearance,lane_end-at-length)
                        lateral+=max(-2.2*dt,min(2.2*dt,home-lateral))
                    if detour is None and abs(lateral-home)>.7:
                        other_lane=current_lane+(1 if lateral<home else -1)
                        if other_lane>=0:
                            old_gap,old_speed,_,_=occupied.gaps(key,other_lane,at,length)
                            if old_gap<front:front,front_speed=old_gap,old_speed
                    offsets[key]=lateral
                    # The connector covers pavement on both sides of the
                    # junction while its station runs over the approach half.
                    turn_start=turn_end=math.inf
                    if ends[-1]-at<200:
                        station,turn,receiving_lane=departure(direction,route,current_lane)
                        if turn and at<=station:
                            outgoing,entry=turn
                            receiving=network[outgoing]
                            reach=turn_length(route,station,receiving,entry)
                            if reach>.1:
                                turn_start,turn_end=station-reach,station
                                # Follow the queue across the way boundary,
                                # including while our nose is still upstream.
                                projected=entry+at-station+max(0.,at-turn_start)
                                receiving_lane=exit_lane(receiving,entry+reach,receiving_lane)
                                exit_gap,pace_ahead,_,_=occupied.gaps(key,receiving_lane,projected,length,outgoing,entry)
                                if exit_gap<front:front,front_speed=exit_gap,pace_ahead
                    target=min(cruise,math.sqrt(2*6.*max(0.,clearance-2)))
                    if courtesy and not (pulling_over or siren_near):
                        target=min(target,courtesy.get((key,current_lane),target))
                    if front<math.inf:
                        # Allow for the leader's stopping distance and our reaction time.
                        standstill=3.
                        if front_speed<2.:
                            # Keep a repeatable pull-out gap in stopped queues, especially for long rigs.
                            variation=((direction+n)*2654435761%256)/128.
                            extra=1.5+min(2.,length*.27)+variation
                            standstill+=extra*(1.-front_speed/2.)
                            if key==self.horn_target and age<self.horn_until and speed<1.5:
                                standstill=4.
                                target=min(target,1.)
                        target=min(target,math.sqrt(max(0.,front_speed**2+12.*(front-standstill-speed*.9))))
                        if incident_signals and front_speed<1. and front<75.:
                            room=junction_storage(incident_signals,px,pz,py,angle,length,front)
                            if room<front:
                                clearance=min(clearance,room)
                                target=min(target,math.sqrt(7.*max(0.,room-.5)))
                        clearance=min(clearance,front-2.)
                    # Pace moving through traffic to our left. A stopped
                    # vehicle or a separate branch at a fork may be passed.
                    if fast and current_lane+1<lane_count and not (pulling_over or siren_near):
                        fork_ahead=ends[-1]-at<horizon
                        if not (fork_ahead and self.turns.get(direction,(0,None,()))[2]):
                            for left in range(current_lane+1,lane_count):
                                left_gap,pace_left,_,_=occupied.gaps(key,left,at,length)
                                if pace_left>.5 and left_gap<math.inf:
                                    target=min(target,pace_left+max(0.,left_gap-4.)*.35)
                            if driver and obstacle_on_level and along>=0 and getattr(driver,'speed',0.)>.5 and math.cos(driver.heading-angle)>.85:
                                across_left=across-(home-initial_offset)
                                if -3.6*(lane_count-current_lane-.5)<across_left<-2.1:
                                    target=min(target,driver.speed+max(0.,along-length-5.)*.35)
                    if pulling_over or siren_near:
                        # Clear the intersection before stopping at its far curb.
                        in_junction=any(abs(py-h)<2.5 and math.hypot(px-u,pz-v)<9
                                        for u,v,_,_,h in signals)
                        if not in_junction:target=0.
                        else:target=min(target,4.)
                    if (self.curb and kind in (5,17) and not fast and deck in (-1,None) and current_lane==0
                            and 14<at<ends[-1]-14 and distance<90 and not (pulling_over or siren_near or control.arrived)):
                        target=min(target,self.curb.approach(key,identity,kind,px,pz,angle,age,speed,signals))
                    prior_speed=speed
                    speed+=max(-8.*dt,min(3.*dt,target-speed))
                    travel=max(0.,min(clearance,dt*speed))
                    approach=max(0.,turn_start-at)
                    at=min(turn_end,at+travel-.5*max(0.,travel-approach))
                    stopped=clearance<5
                    if obstacle and stopped and not blocked and distance<14:self.horn=True
                    room_needed=0.
                    owner=live.get(self.turn_blockers.get(key))
                    if (owner and key in previous and self.cars[key][1]<.35 and
                            abs(initial_offset-lane_offset(current_lane))<.3 and lateral==initial_offset):
                        # The tail of a committed turn can swing across a
                        # stopped car's nose. Make room on its current lane.
                        ahead=(owner.x-px)*math.sin(angle)+(owner.z-pz)*math.cos(angle)
                        if ahead>0.:room_needed=length+owner.length+2.-ahead
                    if (rejoining and obstacle_on_level and key in previous and spans[span_index][5]==0
                            and self.cars[key][1]<.35 and 0.<along<15. and abs(across)<2.1
                            and math.cos(driver.heading-angle)<-.8 and not pulling_over and not siren_near):
                        nx,nz,tx,tz=rejoining
                        if (tx-px)*nx+(tz-pz)*nz>2.5:
                            room=along-length-BODY_SIZE.get(driver.actor_kind,(2.2,1.45))[0]
                            room_needed=max(room_needed,7.-room)
                    if (turning and player and obstacle_on_level and key in previous and self.cars[key][1]<.35
                            and 0.<along<14. and abs(across)<5. and not pulling_over and not siren_near):
                        dx,dz,u,v=turning
                        forward=(px-driver.x)*dx+(pz-driver.z)*dz
                        side=(px-u)*dz-(pz-v)*dx
                        closing=math.sin(angle)*dx+math.cos(angle)*dz
                        if 0.<forward<14. and abs(side)<length+2. and closing<.45:
                            room_needed=max(room_needed,length+player.length+8.-along)
                    yielding_to=self.backing.get(key)
                    if yielding_to and not pulling_over and not siren_near:
                        other=previous[yielding_to[0]]
                        ahead=(other.x-px)*math.sin(angle)+(other.z-pz)*math.cos(angle)
                        if 0.<ahead and math.hypot(other.x-px,other.z-pz)<length+other.length+5.:
                            room_needed=max(room_needed,length+other.length+4.-ahead)
                    giving_room=room_needed>0.
                    if giving_room:
                        station=self.cars[key][0]
                        space_behind=occupied.reverse_space(key,current_lane,station,length)
                        # Back along the same mapped way, including across
                        # short shape segments. The space test below still
                        # rejects contact with other lanes or the player.
                        if not (yielding_to or turning):space_behind=min(space_behind,station-spans[span_index][4])
                        retreat=max(0.,min(dt,room_needed,space_behind))
                        at=station-retreat
                        speed=-retreat/dt if dt else 0.
                        stopped=True
                    active[key]=(at,speed,stopped)
                    # A queued car still participates in contacts. Reuse its
                    # support only within this tick, while the survey is fixed.
                    moved=at!=initial_station or lateral!=initial_offset or current_lane!=initial_lane
                    if moved:
                        sample=lane_point(direction,route,min(at,ends[-1]),lateral,current_lane)
                        px,pz,angle,deck,ax,az=sample
                    body=Body(px,pz,angle,speed*math.sin(angle),speed*math.cos(angle),0.,
                              VEHICLE_MASS.get(kind,1500.),length,.36 if kind==19 else 1.2 if kind in (11,12) else .95)
                    body.lane_pose=((direction,at,lateral,current_lane),sample)
                    body.deck,body.lane_heading=deck,angle
                    body.elevation=lane_height(ax,az,angle,deck) if moved and lane_height else py
                    if native_space:
                        obstruction=native_space.obstruction(space,key,body)
                    else:
                        cx,cz=cell(body)
                        obstruction=next(((k,other,hit) for u in range(cx-1,cx+2) for v in range(cz-1,cz+2)
                            for k,other in space.get((u,v),{}).items() if k!=key and abs(body.elevation-other.elevation)<2.7
                            and (hit:=contact(body,other))),None)
                    # A turn or lane change can sweep into a stationary player
                    # even if they were outside the previous lane projection.
                    if (player and abs(px-player.x)<length+player.length+body.radius+player.radius
                            and abs(pz-player.z)<length+player.length+body.radius+player.radius
                            and blocks_pull(previous.get(key),body,player)):
                        obstruction=('player',player,contact(body,player))
                    if obstruction:
                        if key not in previous:
                            del active[key]
                            continue
                        peer,other,(_,nx,nz)=obstruction
                        closing=(body.vx-other.vx)*nx+(body.vz-other.vz)*nz
                        if peer in previous and peer not in self.wrecks and closing>=9.:
                            reservations=((key,body,cell(previous[key])),(peer,other,cell(other)))
                            collide(body,other)
                            for who,damaged,old_cell in reservations:
                                damaged.incident_position=damaged.support_position=(damaged.x,damaged.z)
                                damaged.parked_at=age
                                station=active.get(who,self.cars[who])[0]
                                damaged.crash_station=(station,lanes.get(who,self.lanes.get(who,who[1])))
                                self.wrecks[who]=damaged
                                self.bodies.pop(who,None)
                                active.pop(who,None)
                                space.get(old_cell,{}).pop(who,None)
                                reserve(who,damaged)
                            continue
                        who=n+direction,lane
                        if who in owners and peer in self.cars and peer[0]!=direction and abs(self.cars[peer][1])<.35:
                            self.turn_blockers[peer]=who
                        elif (peer in previous and peer in self.cars
                              and abs(self.cars[peer][1])<.35 and abs(self.cars[key][1])<.35
                              and ((peer[0]!=direction and abs(math.sin(angle-other.heading))>.45)
                                   or (peer[0]==direction and current_lane!=self.lanes.get(peer,peer[1])
                                       and at>=turn_start and math.cos(angle-other.heading)>.85))
                              and key not in self.backing and peer not in self.backing):
                            pair=tuple(sorted((key,peer)))
                            since=contacts[pair]=self.blocked_pairs.get(pair,age)
                            if age-since>=3.:
                                # Let one nose out. Prefer to back the driver
                                # with more usable lane behind the bumper.
                                best=0.
                                # Parallel lanes may feed a single exit. Only
                                # the trailing vehicle can open this gap.
                                candidates=pair if peer[0]!=direction else (min(pair,key=lambda k:self.cars[k][0]),)
                                for candidate in candidates:
                                    b=previous[candidate]
                                    pos=self.cars[candidate][0]
                                    current=self.lanes.get(candidate,candidate[1])
                                    room=min(3.,occupied.reverse_space(candidate,current,pos,b.length))
                                    if room>best:
                                        best=room
                                        give=candidate
                                if best>0.:
                                    self.backing[give]=(peer if give==key else key,age+6.)
                        body=previous[key]
                        body.lane_pose=None
                        px,pz,angle=body.x,body.z,body.heading
                        # The obstruction preserves position, but its survey
                        # might have changed while the queue was stationary.
                        if lane_height:body.elevation=lane_height(px,pz,angle,body.deck)
                        last=self.cars[key][0]
                        active[key]=(last,0.,True)
                        offsets[key]=initial_offset
                        body.vx=body.vz=speed=0.
                    if key in previous:space.get(cell(previous[key]),{}).pop(key,None)
                    lanes[key]=current_lane
                    if key not in previous:occupied.reserve(key,current_lane,at,speed)
                    reserve(key,body)
                    self.bodies[key]=body
                    curve=0.
                    if kind in ADAPTIVE_LIGHTS and distance<85 and speed>1.:
                        _,_,ahead=point(route,min(ends[-1],at+8.),lateral)
                        curve=math.remainder(ahead-angle,math.tau)*.5
                    until=getattr(previous.get(key),'brake_until',-1.)
                    body.brake_until=brake_lights(prior_speed,speed,dt,age,until)
                    visible.append((distance,px,pz,angle,identity,age<body.brake_until,
                                    (1 if lateral<home else -1) if abs(lateral-home)>.01 else 0,body.elevation,curve,speed))
        self.blocked_pairs=contacts
        self.yielding=yielding
        self.lanes=lanes
        self.offsets=offsets
        self.cars=active
        if driver and getattr(driver,"stop_target",None) not in active:driver.stop_target=None
        self.visible=sorted(visible)
        return self.visible

    def passing_section(self,pilot,roads,leg):
        """Find the stretch of the itinerary that follows this directed motorway."""
        a=pilot.route[leg]
        tolerance=ROUTE_MATCH_METERS
        nearby=[(i,j) for i in range(math.floor((a[0]-tolerance)/256),math.floor((a[0]+tolerance)/256)+1)
                for j in range(math.floor((a[1]-tolerance)/256),math.floor((a[1]+tolerance)/256)+1)]
        candidates={direction for cell in nearby for direction in self.by_cell.get(cell,())}
        for direction in sorted(candidates):
            path=self.network[direction]
            if not path.motorway and direction not in self.entrances:continue
            spans,ends,cells=path
            for first in sorted({i for cell in nearby for i in cells.get(cell,())}):
                x,z,_,_,_,lanes,deck=spans[first]
                if lanes<2 or math.dist(a,(x,z))>tolerance:continue
                if roads and roads.outgoing_lane_taper(deck,lanes):continue
                # End the passing zone before the itinerary branches, a lane
                # drops, or the mapped way ends. Never include a pullout.
                stop=first
                for j in range(first,len(spans)):
                    index=leg+j-first
                    if index+1>=len(pilot.route):break
                    u,v,sn,cs,at,count,level=spans[j]
                    length=ends[j]-at
                    ax,az=pilot.route[index]
                    bx,bz=pilot.route[index+1]
                    if count!=lanes or (bx-ax)*sn+(bz-az)*cs<=0:break
                    if math.dist((bx,bz),(u+sn*length,v+cs*length))>tolerance:break
                    if level!=deck and roads and roads.outgoing_lane_taper(level,count):break
                    stop=j+1
                if stop>first:
                    return path,range(leg,leg+stop-first),first,ends[stop-1],direction
        return None

    def carriageway_shift(self,direction,station,remaining):
        entrance=self.entrances.get(direction)
        if entrance and station<entrance[1]:
            shift,run=entrance
            return shift*(1.-max(0.,station)/run),-math.atan(shift/run)
        merge=self.approaches.get(direction)
        if merge and remaining<merge[3]:
            shift,run=merge[2:]
            return shift*(1.-max(0.,remaining)/run),math.atan(shift/run)
        return 0.,0.

    def continue_passing_section(self,pilot,roads,section,station):
        """Carry lanes across a map-way boundary when the driving lanes continue."""
        path,legs,first,end,direction=section
        source=self.network.get(direction)
        if not source or legs.stop>=len(pilot.route)-1 or end!=path[1][-1]:return section
        if direction in self.approaches:return section
        turn,fork=road_connections(direction,source,self.network,by_cell=self.by_cell)
        if not turn or fork or turn[1]!=0. or turn[0] in self.entrances:return section
        onward=self.passing_section(pilot,roads,legs.stop)
        if not onward:return section
        following,next_legs,index,next_end,next_direction=onward
        if index or next_direction!=turn[0]:return section
        old,new=path[0][-1],following[0][0]
        if old[5]!=new[5] or old[2]*new[2]+old[3]*new[3]<.94:return section
        if roads and old[6]!=new[6] and old[6] in roads.connected_decks and new[6] in roads.connected_decks:
            if new[6] not in roads.connected_decks[old[6]]:return section
        # Keep enough of the old road for passing_gaps to see approaching
        # traffic behind us, without copying the entire trip at every join.
        skip=min(first+pilot.leg-legs.start,bisect_left(path[1],station-200.))
        spans=path[0][skip:]+[(*row[:4],end+row[4],*row[5:]) for row in following[0]]
        ends=path[1][skip:]+[end+d for d in following[1]]
        retained=range(legs.start+max(0,skip-first),next_legs.stop)
        return (spans,ends,{}),retained,max(0,first-skip),end+next_end,next_direction

    def continuing_lanes(self,pilot,section):
        """Incoming lane indices that continue on the selected highway."""
        path,legs,first,_,direction=section
        if legs.stop>=len(pilot.route)-1:return None
        a,b=pilot.route[legs.stop:legs.stop+2]
        last=first+len(legs)-1
        old=path[0][last]
        if last+1<len(path[0]):
            new=path[0][last+1]
        else:
            source=self.network.get(direction)
            if not source:return None
            candidates=road_options(direction,source,self.network,-1,self.by_cell)
            groups=forward_lane_groups(direction,source,-1,candidates,self.network)
            if groups:
                for outgoing,lanes in groups:
                    branch=self.network[outgoing]
                    x,z,dx,dz,_,_,_=branch[0][0]
                    end=(x+dx*branch[1][0],z+dz*branch[1][0])
                    if math.dist(a,(x,z))<=ROUTE_MATCH_METERS and math.dist(b,end)<=ROUTE_MATCH_METERS:
                        return lanes,-lanes.start,True
                return None
            if not candidates:return None
            turn=min(candidates)[1:3]
            if turn[1]:return None
            outgoing=self.network[turn[0]]
            new=outgoing[0][0]
            merge=self.approaches.get(direction)
            mapped_merge=merge and merge[0]==turn[0]
            if mapped_merge or len(candidates)>1:
                # A shallow exit can run almost parallel to the mainline.
                # Carry lanes through a fork only onto the selected route.
                x,z,dx,dz=new[:4]
                run=outgoing[1][0]
                if math.dist(b,(x+dx*run,z+dz*run))>ROUTE_MATCH_METERS:return None
                if mapped_merge:return range(old[5]),merge[1],True
        length=math.dist(a,b)
        if (new[5]<1 or old[2]*new[2]+old[3]*new[3]<.94 or length<.01
                or math.dist(a,new[:2])>ROUTE_MATCH_METERS
                or (b[0]-a[0])*new[2]+(b[1]-a[1])*new[3]<.98*length):return None
        # A straight continuation that gains lanes keeps every incoming lane open.
        return range(min(old[5],new[5])),0,False

    def passing_gaps(self,road,height,parked,length,path,station,deck,centers,horizon):
        spans,ends,_=path
        front=[math.inf]*len(centers)
        rear=[math.inf]*len(centers)
        pace=[0.]*len(centers)
        rear_pace=[0.]*len(centers)
        rear_reach=max(125.,45.*1.1+(45.-road.speed)*3.)
        # Classify other vehicles against the curved road including its part
        # behind the player. A vehicle astride a stripe occupies both lanes.
        lo=bisect_left(ends,station-rear_reach)
        hi=min(len(spans),bisect_left(ends,station+horizon+35.)+1)
        for group in (self.bodies.values(),self.wrecks.values(),parked):
            for body in group:
                if math.hypot(body.x-road.x,body.z-road.z)>max(rear_reach,horizon+35.)+body.length:continue
                if not same_traffic_level(deck,body,height):continue
                best=math.inf
                candidate=None
                for j in range(lo,hi):
                    u,v,sn,cs,at,_,_=spans[j]
                    ux,uz=body.x-u,body.z-v
                    along=ux*sn+uz*cs
                    offset=ux*cs-uz*sn
                    beyond=max(-along,along-(ends[j]-at),0.)
                    distance=offset*offset+beyond*beyond
                    if distance<best:
                        best=distance
                        candidate=at+along-station,offset,sn,cs
                if candidate is None:continue
                ahead,offset,sn,cs=candidate
                alignment=body.heading-math.atan2(sn,cs)
                aligned,sideways=abs(math.cos(alignment)),abs(math.sin(alignment))
                lateral=aligned*body.radius+sideways*body.length
                gap=abs(ahead)-length-aligned*body.length-sideways*body.radius
                speed=body.vx*sn+body.vz*cs
                for i,center in enumerate(centers):
                    # Match the forward scan across the whole lane. A bike
                    # riding near the edge can otherwise limit our speed
                    # indefinitely without ever appearing in the pass check.
                    if abs(offset-center)>max(1.8,1.25+lateral):continue
                    if ahead>=0 and gap<front[i]:front[i],pace[i]=gap,speed
                    if ahead<0 and gap<rear[i]:rear[i],rear_pace[i]=gap,speed
        return front,pace,rear,rear_pace

    @staticmethod
    def lane_taper(remaining,speed,shift):
        blend=max(0.,min(1.,1.-remaining/max(35.,speed*3.5)))
        return shift*blend*blend*(3.-2.*blend)

    def lane_obstruction(self,road,path,station,remaining,lane,target,length,walls,ground,taper=0.):
        """Distance to a barrier in the lane change or the receiving lane."""
        if not walls:return math.inf
        speed=max(3.,road.speed)
        lateral_speed=road.autopilot.lateral_speed(speed)
        change_distance=speed*abs(target-lane)/lateral_speed
        # A pass can clear the nose of a median, then hit its side a
        # second later. Look through the braking distance as well. Once
        # settled, consecutive vehicle footprints can overlap less.
        reach=min(remaining,max(change_distance+length,min(150.,speed*speed/10.+speed*.5)))
        if reach<=0.:return 0.
        merge=min(reach,change_distance+length) if change_distance else 0.
        samples=math.ceil(merge)
        cruise=math.ceil((reach-merge)/2.)
        # point() takes a lane relative to the rightmost traffic lane.
        for i in range(samples+cruise+1):
            distance=merge*i/samples if i<samples else merge+(reach-merge)*(i-samples)/max(1,cruise)
            at=station+distance
            span=path[0][min(bisect_left(path[1],at),len(path[0])-1)]
            right=(span[5]-1)*1.8
            # Follow the narrowing through lane instead of projecting its
            # old center straight into the end of the guardrail.
            goal=target+self.lane_taper(remaining-distance,road.speed,taper) if taper else target
            offset=lane+(goal-lane)*min(1.,distance/max(.1,change_distance))
            shift,turn=self.carriageway_shift(road.autopilot.pass_section[-1],at,path[1][-1]-at)
            x,z,yaw=point(path,at,offset-shift-right+1.8)
            x+=shift*math.cos(yaw)
            z-=shift*math.sin(yaw)
            yaw+=turn
            cell=math.floor(x/16),math.floor(z/16)
            if any(cell in wall.cells for wall in walls):
                from pnw.vehicle_impact import vehicle_wall_contacts
                if next(vehicle_wall_contacts(road.actor_kind,x,z,ground(x,z)+.75,
                                              math.sin(yaw),math.cos(yaw),walls),None):
                    return distance
        return math.inf

    def through_lane(self,pilot):
        # A route leg can start halfway along a traffic span. Match its
        # centerline and travel direction, never a parallel frontage road.
        a,b=pilot.route[pilot.leg:pilot.leg+2]
        length=math.dist(a,b)
        if length<.01:return pilot.home_offset
        cell=tuple(math.floor((u+v)*.5/256) for u,v in zip(a,b))
        for direction in self.by_cell.get(cell,()):
            path=self.network[direction]
            if not getattr(path,'center_buffer',0.):continue
            for i in path[2].get(cell,()):
                x,z,sn,cs,start,_,_=path[0][i]
                if (b[0]-a[0])*sn+(b[1]-a[1])*cs<.995*length:continue
                if all(abs((u-x)*cs-(v-z)*sn)<=ROUTE_MATCH_METERS and
                       -ROUTE_MATCH_METERS<=(u-x)*sn+(v-z)*cs<=path[1][i]-start+ROUTE_MATCH_METERS
                       for u,v in (a,b)):
                    return lane_offset(0)+path.center_buffer
        return pilot.home_offset

    def choose_passing_lane(self,road,height,parked,length,load=None,walls=(),ground=None):
        pilot=road.autopilot
        section=pilot.pass_section
        entering=section is None or pilot.leg not in section[1]
        if entering:
            section=pilot.pass_section=self.passing_section(pilot,road.bridge_roads,pilot.leg)
        pilot.merge_speed=math.inf
        if section is None or pilot.pickup:
            pilot.passing=False
            pilot.lane_target=pilot.home_offset if pilot.pickup else self.through_lane(pilot)
            if road.bridge_roads and not pilot.pickup:
                deck=pilot.mapped_deck(road.bridge_roads)
                if deck is not None:
                    from pnw.seattle_places import bridge_stripes
                    lanes,backward,_=bridge_stripes().get(deck,(0,0,False))
                    if lanes==1 and not backward:
                        pilot.lane_target=0.
            return
        path,legs,first,end,_=section
        segment=first+pilot.leg-legs.start
        x,z,dx,dz,start,count,deck=path[0][segment]
        station=start+(road.x-x)*dx+(road.z-z)*dz
        # Short OSM ways can end in the middle of an ordinary freeway lane.
        # Include traffic and barrier clearance across those boundaries.
        shift,_=self.carriageway_shift(section[-1],station,path[1][-1]-station)
        merge_lookahead=max(180.,road.speed*8.)+35.*max(0,count-2)
        while not shift and end-station<merge_lookahead:
            onward=self.continue_passing_section(pilot,road.bridge_roads,section,station)
            if onward is section:break
            section=pilot.pass_section=onward
            path,legs,first,end,_=section
        remaining=end-station
        shift,_=self.carriageway_shift(section[-1],station,path[1][-1]-station)
        right=(count-1)*1.8+shift
        centers=[right-i*3.6 for i in range(count)]
        lateral=(road.x-x)*dz-(road.z-z)*dx
        if entering:
            pilot.lane_offset=max(centers[-1],min(right,lateral))
            next_leg,lane=pilot.continuing_lane
            pilot.lane_target=(centers[max(0,min(lane,count-1))] if next_leg==pilot.leg
                               else min(centers,key=lambda offset:abs(offset-lateral)))
            pilot.continuing_lane=(None,0)
        desired=road.maximum_speed()
        if not pilot.vehicle_max:desired=min(desired,pilot.limits[pilot.leg])
        eager=road.aggressive and not load
        horizon=max(40.,road.speed*(5.5 if eager else 4. if pilot.vehicle_max else 2.5))
        advantage=.75 if eager else 1.5
        settled=station>max(20.,road.speed*1.5) if eager else station>max(45.,road.speed*3.)
        front,pace,rear,rear_pace=self.passing_gaps(road,height,parked,length,path,station,deck,centers,horizon)
        if load:
            tail=math.hypot(road.x-load.x,road.z-load.z)+BODY_SIZE.get(load.actor_kind,(2.2,1.45))[0]
            rear=[gap-max(0.,tail-length) for gap in rear]
        def clear(i):
            # Vehicle max can use smaller gaps between speed-matched cars.
            # A closing vehicle still needs room for the whole lane change.
            if pilot.vehicle_max:
                ahead=max(10.,.8*road.speed)+max(0.,road.speed-pace[i])*3.
                behind=max(9.,.85*rear_pace[i])+max(0.,rear_pace[i]-road.speed)*3.
            else:
                ahead=max(10.,road.speed*1.1+(road.speed-pace[i])*2.)
                behind=max(9.,rear_pace[i]*1.1+(rear_pace[i]-road.speed)*3.)
            # A stopped queue can never open a highway-sized gap. Only
            # accept a smaller bumper gap behind a mandatory merge when
            # both vehicles are at rest. Keep full forward and wall checks.
            if required_merge and abs(road.speed)<.5 and abs(rear_pace[i])<.5:
                behind=3.+3.*max(0.,rear_pace[i]-road.speed)
            return (front[i]>ahead and rear[i]>behind and
                    self.lane_obstruction(road,path,station,remaining,lateral,centers[i],length,walls,ground,
                                          wall_taper if i in lanes else 0.)==math.inf)
        target=min(range(count),key=lambda i:abs(centers[i]-pilot.lane_target))
        queued=road.speed<3. and pace[target]<1. and front[target]<horizon
        # A slow queue needs less pavement to change lanes than a highway pass.
        finishing=remaining<max(35. if queued else 95.,road.speed*5.)
        early_merge=remaining<merge_lookahead
        transition=self.continuing_lanes(pilot,section) if early_merge else None
        # A future turn only restricts lanes on its approach. Farther
        # back the driver can still use an adjacent lane to avoid a wall.
        # A trip ending on this road may finish in the occupied lane.
        terminal=legs.stop==len(pilot.route)-1
        lanes,lane_change,joined=transition or (range(count if terminal or not finishing else 1),0,False)
        if transition:
            finishing=True
            if pilot.continuing_lane[0]==legs.stop:target=pilot.continuing_lane[1]-lane_change
        taper=(len(lanes)-count)*1.8 if transition and not joined else 0.
        # point() already tapers an internal span. Only supply the missing
        # continuation when the next lane count is on a separate map way.
        wall_taper=taper if end==path[1][-1] else 0.
        required_merge=finishing and target not in lanes
        # A long taper can start blocks before the lane drop. A stopped
        # queue may pass between surviving lanes while there is still
        # room, with the same forward, rear and barrier checks.
        queue_pass=queued and taper<0. and not shift and not load and remaining>35. and target+1 in lanes
        # A lane drop can put the entire approach in merge preparation.
        # Allow a pass between two continuing lanes before the taper starts,
        # with room for the steering sweep and a straight run afterwards.
        through_pass=(pilot.vehicle_max and transition and not joined and not shift and not load
                      and target in lanes and target+1 in lanes
                      and remaining>max(95.,road.speed*6.,front[target]+35.))
        # A vehicle already bumper-to-bumper cannot turn out of its lane
        # without sweeping its nose through the stopped leader.
        boxed_in=road.speed<1. and pace[target]<1. and front[target]<7.
        if required_merge:
            # Reserve room to steer through each intermediate lane. Otherwise
            # the car can wait 10 m from the split, gain a gap one lane over
            # and still have zero permitted speed until it crosses two lanes.
            changes=max(lanes.start-target,target-(lanes.stop-1))
            reserve=10.+35.*(changes-1)
            if taper:
                # A blocked lane needs room to steer from rest before the
                # shoulder ends, including the nose of a bus or trailer.
                reserve+=length+10.
            pilot.merge_speed=math.sqrt(5.*max(0.,remaining-reserve))
        # At a lane drop a stationary car cannot steer closer to the
        # center while it waits. Let it accept a gap from anywhere in its
        # current lane, still checking the sweep from the actual position.
        aligned=abs(lateral-centers[target])<.9
        if required_merge and abs(road.speed)<.5 and pilot.merge_speed==0.:
            aligned=abs(lateral-centers[target])<1.8
        if not boxed_in and abs(pilot.lane_offset-centers[target])<.3 and aligned:
            if required_merge:
                adjacent=target+(1 if target<lanes.start else -1)
                if clear(adjacent):target=adjacent
            elif not transition and not shift and target>0 and (front[target-1]>horizon or pace[target-1]>=desired) and clear(target-1):
                target-=1
            elif ((not finishing or queue_pass or through_pass) and target+1<count and (queued or settled) and
                  front[target]<horizon and pace[target]+advantage<desired and clear(target+1) and
                  (front[target+1]>horizon or pace[target+1]>pace[target]+advantage)):
                target+=1
        # Recheck a lane already occupied. The traffic graph and the
        # pavement mesh can be from different surveys, especially at merges.
        if walls and remaining>0 and abs(lateral-centers[target])<.9:
            gap=self.lane_obstruction(road,path,station,remaining,centers[target],centers[target],length,walls,ground,
                                      wall_taper if target in lanes else 0.)
            if gap<math.inf:
                for adjacent in (target-1,target+1):
                    if adjacent in lanes and not boxed_in and clear(adjacent):
                        target=adjacent
                        break
                else:pilot.merge_speed=min(pilot.merge_speed,math.sqrt(8.*max(0.,gap-3.)))
        if transition:pilot.continuing_lane=(legs.stop,target+lane_change)
        pilot.passing=target>0
        pilot.lane_target=centers[target]
        if taper and target in lanes:
            pilot.lane_target+=self.lane_taper(remaining,road.speed,taper)
            # After a late gap opens, both the steering guide and the car
            # lag the target. Budget time for the lateral move before the
            # bumper reaches the barrier. Keep creeping to allow steering.
            edge=(len(lanes)-1)*1.8
            drift=max(abs(lateral),abs(pilot.lane_offset))-edge
            if drift>.3:
                room=max(0.,remaining-length)
                pace_limit=room*pilot.lateral_speed(road.speed)/drift
                pilot.merge_speed=min(pilot.merge_speed,max(1.,pace_limit))
        if legs.stop==len(pilot.route)-1 and remaining<25. and not pilot.passing:
            pilot.lane_target=1.4+(right-1.4)*max(0.,remaining/25.)
        # Until we have crossed the stripe, the ordinary forward scan still
        # sees the old lane. Also brake for traffic in the receiving lane.
        if abs(pilot.lane_offset-centers[target])>.3 and front[target]<math.inf:
            safe=following_speed(road.speed,max(0.,pace[target]),front[target]-4.)
            pilot.merge_speed=min(pilot.merge_speed,safe)

    def open_junction(self,road,height,x,z,parked,walkers):
        """Only roll a red on a clear, straight approach with room to exit."""
        sn,cs=math.sin(road.heading),math.cos(road.heading)
        path=road.autopilot.lane_ahead(road.x,road.z,32.,road.speed)
        if not path or path[-1][4]+path[-1][5]<32.:return False
        if any(dx*sn+dz*cs<.96 for _,_,dx,dz,_,_ in path):return False
        if any(s[3] is None and abs(s[4]-height)<2.5 and math.hypot(s[0]-x,s[1]-z)<18.
               for s in self.signals):return False
        for body in walkers:
            if abs(body.elevation-height)<2.5 and math.hypot(body.x-x,body.z-z)<20.:return False
        for group in (self.bodies.values(),self.wrecks.values(),parked):
            for body in group:
                if abs(body.elevation-height)>2.7:continue
                # Reject anyone in the box or headed into it within six seconds.
                u,v=body.x-x,body.z-z
                t=max(0.,min(6.,-(u*body.vx+v*body.vz)/max(.01,body.vx**2+body.vz**2)))
                if math.hypot(u+t*body.vx,v+t*body.vz)<16.+body.length:return False
        return True

    def driving_speed_limit(self,road,height,parked,load=None,walls=(),ground=None,walkers=()):
        if self.pickup_space:parked=(*parked,*self.pickup_space)
        length=BODY_SIZE.get(road.actor_kind,(2.2,1.45))[0]
        pilot=road.autopilot
        if pilot.lane_check<=0:
            parked=tuple(parked)
            self.choose_passing_lane(road,height,parked,length,load,walls,ground)
            pilot.lane_check=.25
        control=self.control
        if control.shoulder and control.arrived and control.route in self.network:
            from pnw.incident_control import shoulder_offset
            route=self.network[control.route]
            a,b=pilot.route[pilot.leg:pilot.leg+2]
            tile=math.floor(a[0]/256),math.floor(a[1]/256)
            for i in route[2].get(tile,()):
                x,z,dx,dz,start,count,deck=route[0][i]
                end=route[1][i]-start
                if math.dist(a,(x,z))>.25 or math.dist(b,(x+end*dx,z+end*dz))>.25:continue
                at=start+(road.x-x)*dx+(road.z-z)*dz
                offset=shoulder_offset(at-control.at)
                outer=(count-1)*1.8
                lateral=(road.x-x)*dz-(road.z-z)*dx
                if offset and lateral>=outer-1.2 and deck in (None,-1):
                    pilot.lane_target=outer+offset
                    pilot.merge_speed=min(pilot.merge_speed,5.)
                break
        clear_red=None
        roll_limit=math.inf
        if (road.aggressive and self.signals and not load and not pilot.pickup and
                0.<=road.speed<=5. and not road.wetness and road.ice<.05 and not self.control.arrived):
            parked=tuple(parked)
            walkers=tuple(walkers)
            def clear_red(x,z):
                nonlocal roll_limit
                if not self.open_junction(road,height,x,z,parked,walkers):return False
                roll_limit=4.
                return True
        bar=signal_clearance(self.signals,road.x,road.z,height,road.heading,road.speed,length,0.,0.,math.inf,
                             clear_red=clear_red)
        limit=min(roll_limit,pilot.merge_speed,math.sqrt(5.*max(0.,bar-2.)))
        reach=max(35.,road.speed**2/5.+15.)
        lane=road.autopilot.lane_ahead(road.x,road.z,reach,road.speed)
        deck=getattr(road.bridge_roads,'deck',None)
        # Hold before steering into a turn across traffic. The car follows an
        # arc and its nose can enter the opposing lane before the map corner.
        bearing=math.sin(road.heading),math.cos(road.heading)
        turn_at=math.inf
        approach=[]
        hold_back=max(5.,length+3.)
        if pilot.bends[pilot.leg]:
            a,b=pilot.route[pilot.leg:pilot.leg+2]
            from pnw.road_autopilot import projection
            _,_,left=projection(a,b,road.x,road.z)
            _,look=pilot.turn_lookahead(left,road.speed)
            hold_back=max(hold_back,look)
        for i,segment in enumerate(lane):
            _,_,dx,dz,_,start=segment
            if bearing[0]*dx+bearing[1]*dz<.8:
                turn_at=min(turn_at,start-hold_back)
            approach.append((segment,turn_at,lane[i+1] if i+1<len(lane) else None))
        for moving,group in ((True,self.bodies.values()),(False,self.wrecks.values()),(False,parked)):
            for body in group:
                sight=reach+body.length
                if moving:sight+=min(85.,math.hypot(body.vx,body.vz)*3.)
                distance=math.hypot(body.x-road.x,body.z-road.z)
                if distance>sight:continue
                if not same_traffic_level(deck,body,height):continue
                sn,cs=math.sin(body.heading),math.cos(body.heading)
                for segment,yield_at,outgoing in approach:
                    if moving and abs(height-body.elevation)<2.7:
                        limit=min(limit,crossing_speed(segment,body,sn,cs,road.speed,length,yield_at))
                    if distance>reach+body.length:continue
                    x,z,dx,dz,span,start=segment
                    ux,uz=body.x-x,body.z-z
                    along=ux*dx+uz*dz
                    if along<0 or along>span+body.length+body.radius+1.:continue
                    aligned=abs(sn*dx+cs*dz)
                    sideways=abs(sn*dz-cs*dx)
                    width=aligned*body.radius+sideways*body.length
                    if along>span:
                        # On the outside of a bend the nearest lane point can be
                        # the shared endpoint, outside both segment projections.
                        if not outgoing:continue
                        ex,ez=body.x-outgoing[0],body.z-outgoing[1]
                        if ex*outgoing[2]+ez*outgoing[3]>=0:continue
                        if math.hypot(ex,ez)>max(1.8,1.+width):continue
                        along=span
                    # A motorcycle anywhere in our lane is a leader, even
                    # before its wheels intersect the predicted tire tracks.
                    side=ux*dz-uz*dx
                    pace=max(0.,body.vx*dx+body.vz*dz)
                    if abs(side)>max(1.8,1.+width):
                        # A shallow ramp can bring a slow vehicle alongside
                        # before either centerline crosses. Check whether its
                        # footprint enters our lane while we would pass it.
                        closing=road.speed-pace
                        drift=body.vx*dz-body.vz*dx
                        if (not moving or sn*dx+cs*dz<.9 or closing<=0. or
                                side*drift>=0. or abs(drift)<.15):continue
                        extent=length+aligned*body.length+sideways*body.radius
                        enter=(abs(side)-1.-width)/abs(drift)
                        leave=(abs(side)+1.+width)/abs(drift)
                        if (enter>min(3.,(start+along+extent)/closing) or
                                leave<(start+along-extent)/closing):continue
                    buffer=9. if pace<1. and pilot.pass_section else 4.
                    gap=start+along-length-(aligned*body.length+sideways*body.radius)
                    if self.signals and pace<1. and gap<75.:
                        room=junction_storage(self.signals,road.x,road.z,height,road.heading,length,gap)
                        if room<gap:limit=min(limit,math.sqrt(7.*max(0.,room-.5)))
                    gap-=buffer
                    # Match a moving leader. Open a short following gap gradually
                    # when speeds already match, and brake for actual closure.
                    limit=min(limit,following_speed(road.speed,pace,gap))
                    break
        return limit

    def car_ahead(self,road,elevation):
        sn,cs=math.sin(road.heading),math.cos(road.heading)
        choices=[]
        for key,body in self.bodies.items():
            dx,dz=body.x-road.x,body.z-road.z
            along=dx*sn+dz*cs
            if (0<along<65 and abs(dx*cs-dz*sn)<3.5 and abs(elevation-body.elevation)<2.7
                    and math.cos(road.heading-body.heading)>.75):
                choices.append((along,key))
        return min(choices)[1] if choices else None

    def nearest_car(self,x,z,elevation=None):
        return min(((min(math.hypot(u-x,v-z) for u,v in body.discs())-body.radius,key,body)
                    for rows in (self.bodies,self.wrecks) for key,body in rows.items()
                    if elevation is None or abs(elevation-body.elevation)<1.5),
                   key=lambda entry:entry[0],default=(math.inf,None,None))

    def separate_walker(self,x,z,elevation,stationary=(),previous=None):
        start=previous or (x,z)
        dx,dz=x-start[0],z-start[1]
        run=math.hypot(dx,dz)
        near=[b for group in (self.bodies.values(),self.wrecks.values(),stationary) for b in group
              if abs(elevation-b.elevation)<=2.7 and math.hypot(x-b.x,z-b.z)<=run+b.length+1.5]
        if not near:return x,z
        steps=max(1,math.ceil(run/.4))
        x,z=start
        for _ in range(steps):
            x+=dx/steps
            z+=dz/steps
            for body in near:
                sn,cs=math.sin(body.heading),math.cos(body.heading)
                u,v=x-body.x,z-body.z
                side,along=u*cs-v*sn,u*sn+v*cs
                width,length=body.radius+.32,body.length+.32
                if abs(side)>=width or abs(along)>=length:continue
                if width-abs(side)<length-abs(along):side=math.copysign(width,side)
                else:along=math.copysign(length,along)
                x,z=body.x+side*cs+along*sn,body.z-side*sn+along*cs
        return x,z

    def take(self,key,body):
        self.taken[key]=getattr(body,'incident_position',(body.x,body.z))
        self.bodies.pop(key,None)
        self.wrecks.pop(key,None)
        self.tows.pop(key,None)

    def strike(self,road,previous,elevation=None,damage=True,stationary=(),cycles=(),responders=()):
        sn,cs=math.sin(road.heading),math.cos(road.heading)
        player=Body(*previous,road.heading,road.speed*sn+road.slip*cs,road.speed*cs-road.slip*sn,
                    road.spin,road.chassis.mass if getattr(road,'chassis',None) else VEHICLE_MASS.get(road.actor_kind,1500.),
                    BODY_SIZE.get(road.actor_kind,(2.2,1.45))[0],.36 if road.actor_kind in (13,19,57) else .95,road.damage)
        dx,dz=road.x-player.x,road.z-player.z
        steps=max(1,math.ceil(math.hypot(dx,dz)/.7))
        # Traffic is stationary throughout this sweep. Preserve insertion
        # order and test only bodies that can reach the swept rectangle.
        if native_space:
            candidates=native_space.sweep(player,road.x,road.z,self.bodies,self.wrecks)
        else:
            left,right=sorted((player.x,road.x))
            low,high=sorted((player.z,road.z))
            candidates=[]
            for key,body in chain(self.bodies.items(),self.wrecks.items()):
                reach=player.length+body.length+player.radius+body.radius
                if left-reach<=body.x<=right+reach and low-reach<=body.z<=high+reach:
                    candidates.append((key,body))
        for _ in range(steps):
            player.x+=dx/steps
            player.z+=dz/steps
            for body in stationary:
                if elevation is not None and abs(elevation-body.elevation)>2.7:continue
                hit=contact(player,body)
                if hit:
                    depth,nx,nz=hit
                    road.x,road.z=player.x-depth*nx,player.z-depth*nz
                    closing=(player.vx-body.vx)*nx+(player.vz-body.vz)*nz
                    if closing>0:
                        vx,vz=player.vx-closing*nx,player.vz-closing*nz
                        road.speed,road.slip=vx*sn+vz*cs,vx*cs-vz*sn
                        road.cruise=False
                    return
            for parked,body in chain(cycles,responders):
                if elevation is not None and abs(elevation-body.elevation)>2.7:continue
                if not contact(player,body):continue
                impact=collide(player,body)
                self.impact=max(self.impact,min(1.,impact/18.))
                if parked is None:
                    body.displaced=True
                else:
                    parked.x,parked.z=body.x,body.z
                    parked.parked_motion=body
                road.x,road.z=player.x,player.z
                road.speed,road.slip=player.vx*sn+player.vz*cs,player.vx*cs-player.vz*sn
                road.spin=player.spin
                if damage:road.damage=player.damage
                return
            for key,body in candidates:
                tow=self.tows.get(key)
                if tow and tow.driver is road:continue
                if elevation is not None and abs(elevation-body.elevation)>2.7:continue
                if contact(player,body) is None:continue
                old_damage=body.damage
                before=body.x,body.z
                impact=collide(player,body)
                if not damage:body.damage=old_damage
                if impact<4.5 and key in self.cars and key not in self.wrecks:
                    # Keep a bumper tap on the traffic route. Coasting a new
                    # wreck here would force another, harder impact next tick.
                    station,_,blocked=self.cars[key]
                    fx,fz=math.sin(body.heading),math.cos(body.heading)
                    shift=(body.x-before[0])*fx+(body.z-before[1])*fz
                    speed=max(0.,body.vx*fx+body.vz*fz)
                    self.cars[key]=(max(0.,station+shift),speed,blocked)
                else:
                    if key not in self.wrecks:
                        body.support_position=body.incident_position=before
                        body.parked_at=self.last or 0.
                        if key in self.cars:body.crash_station=(self.cars[key][0],self.lanes.get(key,key[1]))
                    if impact>1. and key in self.tows:
                        self.tows.pop(key)
                        body.parked_at=self.last or 0.
                    self.wrecks[key]=body
                    self.bodies.pop(key,None)
                road.x,road.z=player.x,player.z
                road.speed=player.vx*sn+player.vz*cs
                road.slip=player.vx*cs-player.vz*sn
                road.spin=player.spin
                if damage:road.damage=player.damage
                self.impact=max(self.impact,min(1.,impact/18.))
                return
