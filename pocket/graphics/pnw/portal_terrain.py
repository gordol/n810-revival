"""Fit surveyed pavement on surface streets and at tunnel approaches."""
from collections import defaultdict
from functools import lru_cache
from itertools import chain
import json
import math
import sqlite3

from pnw.regional_roads import tile


@lru_cache(maxsize=2)
def portal_cells(path,revision):
    cells=defaultdict(list)
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='passages'").fetchone():return cells
        mouths=defaultdict(list)
        for blob, in db.execute('SELECT points FROM passages'):
            points=json.loads(blob)
            if len(points)<2:continue
            for p,q in ((points[0],points[1]),(points[-1],points[-2])):
                mouths[tuple(round(v,1) for v in p)].append((p[0]-q[0],p[1]-q[1]))
        for p,directions in mouths.items():
            if len(directions)==1:
                cells[math.floor(p[0]/512),math.floor(p[1]/512)].append((p,directions[0]))
    return cells


@lru_cache(maxsize=64)
def local_mouths(path,revision,cx,cz):
    cells=portal_cells(path,revision)
    return tuple(row for i in range(cx-1,cx+2) for j in range(cz-1,cz+2)
                 for row in cells.get((i,j),()))


@lru_cache(maxsize=2)
def fixed_approach_cells(path,revision):
    """The bundled freeway ramps are drawn separately from the regional road tiles."""
    from pnw.seattle_places import road_lines,elevated_street_segments
    portals=portal_cells(path,revision)
    nearby={(cx+i,cz+j) for cx,cz in portals for i in (-1,0,1) for j in (-1,0,1)}
    decks=elevated_street_segments()
    cells=defaultdict(list)
    for _,_,points,width,_ in road_lines():
        for a,b in zip(points,points[1:]):
            cell=math.floor(a[0]/512),math.floor(a[1]/512)
            if cell not in nearby:continue
            if frozenset((a,b)) in decks:continue
            start,end=(tuple(round(n,1) for n in point) for point in (a,b))
            cells[cell].append((start,end,width))
    return cells


def neighboring_lanes(path,cx,cz,mouths):
    """Surface carriageways beside an entrance, including independent ramp ways."""
    from pnw.traffic import traffic_tile
    segments={}
    cells={(i,j) for i in range(2*cx-1,2*cx+3) for j in range(2*cz-1,2*cz+3)}
    routes={}
    for i,j in {(u//2,v//2) for u,v in cells}:
        routes.update(traffic_tile(path,i,j))
    for route in routes.values():
        indices={k for cell in cells.intersection(route[2]) for k in route[2][cell]}
        for k in indices:
            x,z,dx,dz,start,lanes,deck=route[0][k]
            if deck!=-1 or not lanes:continue
            length=route[1][k]-start
            a=(x,z)
            b=(round(x+dx*length,1),round(z+dz*length,1))
            segments[a,b]=1.8*lanes+.6
    for (a,b),width in segments.items():
        length=math.dist(a,b)
        if length<.01:continue
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        for (x,z),_ in mouths:
            along=(x-a[0])*dx+(z-a[1])*dz
            cross=(x-a[0])*dz-(z-a[1])*dx
            if abs(cross)>=160.:continue
            reach=math.sqrt(160.**2-cross**2)
            for direction in (-1,1):
                start=max(0.,min(length,along))
                end=max(0.,min(length,along+direction*reach))
                if (end-start)*direction<=.01:continue
                def point(t):
                    return a[0]+dx*t,a[1]+dz*t
                yield point(start),point(end),width,160.-reach+abs(start-along)


@lru_cache(maxsize=48)
def approaches(path,revision,cx,cz):
    mouths=local_mouths(path,revision,cx,cz)
    if not mouths:return ()
    fixed=fixed_approach_cells(path,revision)
    arms=defaultdict(dict)
    for i in range(cx-1,cx+2):
        for j in range(cz-1,cz+2):
            for a,b,w in fixed.get((i,j),()):
                arms[a][b]=arms[b][a]=w
            for x,z,dx,dz,_,w in tile(path,i,j):
                a,b=(x,z),(round(x+dx,1),round(z+dz,1))
                arms[a][b]=arms[b][a]=w
    segments={}
    for a,direction in mouths:
        frontier=[(a,*direction,0.)]
        while frontier:
            a,dx,dz,station=frontier.pop()
            for b,width in arms.get(a,{}).items():
                ex,ez=b[0]-a[0],b[1]-a[1]
                length=math.hypot(ex,ez)
                if not length or dx*ex+dz*ez<.75*math.hypot(dx,dz)*length:continue
                edge=(a,b)
                if edge in segments and segments[edge][1]<=station:continue
                segments[edge]=width,station
                if station+length<160.:frontier.append((b,ex,ez,station+length))
    traced=tuple((a,b,w,at) for (a,b),(w,at) in segments.items())
    return traced+tuple(neighboring_lanes(path,cx,cz,mouths))


def surface_streets(path,left,bottom,width):
    """Ground-level streets overlapping a survey, from the baked and regional networks."""
    from pnw.seattle_places import survey_road_cells
    baked=survey_road_cells()
    streets=set()
    # Regional segments are indexed by midpoint, up to 24 m from either end.
    margin=52.
    for i in range(math.floor((left-margin)/512),math.floor((left+width+margin)/512)+1):
        for j in range(math.floor((bottom-margin)/512),math.floor((bottom+width+margin)/512)+1):
            streets.update((a,b,w) for a,b,w,_ in baked.get((i,j),()))
            if path is not None:
                streets.update(((x,z),(x+dx,z+dz),w) for x,z,dx,dz,_,w in tile(path,i,j))
    return sorted((a,b,w) for a,b,w in streets if
                  min(a[0],b[0])-w-2<=left+width and max(a[0],b[0])+w+2>=left and
                  min(a[1],b[1])-w-2<=bottom+width and max(a[1],b[1])+w+2>=bottom)


def street_profile(sample,ax,az,dx,dz,width,length,count,step=1.):
    """Filter short returns along the carriageway while retaining sustained grades."""
    heights=[]
    banks=[]
    span=width*.6
    # Six metres can lie within one coarse DEM triangle. Use two symmetric
    # pairs on wide roads so that an isolated ridge does not become a ramp.
    coarse=step>=5. and width>=5.
    shifts=(-32.,-16.,0.,16.,32.) if coarse else (-6.,0.,6.)
    for k in range(count+1):
        at=length*k/count
        x,z=ax+at*dx,az+at*dz
        levels=[]
        slopes=[]
        for shift in shifts:
            u,v=x+shift*dx,z+shift*dz
            low=sample(u-span*dz,v+span*dx)
            high=sample(u+span*dz,v-span*dx)
            across=sorted(h for h in (low,sample(u,v),high) if -500<h<6000)
            if len(across)==3:level=across[1]
            elif len(across)==2:level=sum(across)/2
            else:level=math.nan
            levels.append(level)
            if -500<low<6000 and -500<high<6000:
                slopes.append((high-low)/(2*span))
        before,center,after=levels[1:4] if coarse else levels
        if coarse and all(map(math.isfinite,levels)):
            center=(levels[0]+2*before+3*center+2*after+levels[-1])/9
        elif math.isfinite(before) and math.isfinite(after):
            baseline=(before+after)/2
            if min(before,after)<=center<=max(before,after):center=(center+baseline)/2
            else:center=baseline
        heights.append(center)
        bank=sorted(slopes)[len(slopes)//2] if slopes else 0.
        banks.append(max(-.04,min(.04,bank)))
    return heights,banks


def approach_profile(sample,ax,az,dx,dz,width,length,n,direction):
    # Sample across the paved width. Discard a lone low return.
    # Bound the grade from adjacent samples on either side of a short high return.
    def floor(at):
        x,z=ax+at*dx,az+at*dz
        samples=(sample(x+n*dz,z-n*dx) for n in (-width*.72,-width*.36,0.,width*.36,width*.72))
        valid=[v for v in samples if -500<v<6000]
        return sorted(valid)[(len(valid)-1)//2] if len(valid)>=3 else math.inf
    # At a real mouth the next survey sample can be the top of the roof.
    # Carry the grade of the open pavement through the last few metres.
    outside=min(8.,length/2)
    threshold=None
    if direction and outside>=4. and dx*direction[0]+dz*direction[1]>.75*math.hypot(*direction):
        h1,h2=floor(outside),floor(2*outside)
        if math.isfinite(h1) and math.isfinite(h2):
            threshold=h1,max(-.085,min(.085,(h2-h1)/outside))
    heights=[]
    for k in range(n+1):
        at=k*length/n
        center=floor(at)
        before,after=floor(at-8.),floor(at+8.)
        if all(math.isfinite(h) for h in (before,center,after)):
            center=max(min(before,after)-.72,min(max(before,after)+.72,center))
        if threshold and at<outside:
            h,slope=threshold
            center=h+slope*(at-outside)
        heights.append(center)
    return heights


def fit_approaches(values,size,step,left,bottom,segments,mouths=(),streets=()):
    """Remove bank and overpass returns inside the pavement before building its mesh."""
    if not segments and not streets:return
    raw=values[:]
    def sample(x,z):
        i=round((x-left)/step)
        j=round((z-bottom)/step)
        if not (0<=i<size and 0<=j<size):return math.nan
        return raw[j*size+i]
    def street_sample(x,z):
        # Sample at the actual lane position so diagonal streets on a constant
        # grade do not inherit steps from rounding to the nearest DEM vertex.
        u,v=(x-left)/step,(z-bottom)/step
        # Never substitute a rounded edge vertex for the missing half of
        # a symmetric smoothing pair. That bends even a constant grade.
        if not (0<=u<=size-1 and 0<=v<=size-1):return math.nan
        i,j=min(int(u),size-2),min(int(v),size-2)
        f,g=u-i,v-j
        k=j*size+i
        a,b,c,d=raw[k],raw[k+1],raw[k+size],raw[k+size+1]
        if not all(-500<h<6000 for h in (a,b,c,d)):return sample(x,z)
        return (a+(b-a)*f)*(1-g)+(c+(d-c)*f)*g
    directions=dict(mouths)
    nearest={}  # In overlapping shoulders, fit each pixel to its nearest lane.
    for (ax,az),(bx,bz),width,station in chain(segments,((*road,None) for road in streets)):
        # At a mouth a single survey triangle can span the pavement and the
        # retaining wall or roof. Fit its outer support vertices as well, so
        # interpolation at the edge stripe still lands on the approach grade.
        mouth=directions.get((ax,az)) if station==0. else None
        # A coarse triangle may span the entire lane. Its outer vertices
        # must share the grade even when they are beyond the painted edge.
        margin=math.sqrt(2.)*step if mouth else step if step>=5 and station is None else 0.
        reach=width+margin+2.
        i0=max(0,math.ceil((min(ax,bx)-reach-left)/step))
        i1=min(size-1,math.floor((max(ax,bx)+reach-left)/step))
        j0=max(0,math.ceil((min(az,bz)-reach-bottom)/step))
        j1=min(size-1,math.floor((max(az,bz)+reach-bottom)/step))
        if i1<i0 or j1<j0:continue
        length=math.hypot(bx-ax,bz-az)
        dx,dz=(bx-ax)/length,(bz-az)/length
        if station is None:
            n=max(1,math.ceil(length/8.))
            heights,banks=street_profile(street_sample,ax,az,dx,dz,width,length,n,step)
        else:
            n=max(1,math.ceil(length/4.))
            heights=approach_profile(sample,ax,az,dx,dz,width,length,n,directions.get((ax,az)))
        for j in range(j0,j1+1):
            z=bottom+j*step-az
            for i in range(i0,i1+1):
                x=left+i*step-ax
                at=max(0.,min(length,x*dx+z*dz))
                gap=math.hypot(x-at*dx,z-at*dz)
                weight=max(0.,min(1.,(reach-gap)/2.))
                if station is not None:weight=min(weight,max(0.,(160.-station-at)/16.))
                if not weight:continue
                f=at*n/length
                k=min(n-1,int(f))
                if not math.isfinite(heights[k]) or not math.isfinite(heights[k+1]):continue
                level=heights[k]+(f-k)*(heights[k+1]-heights[k])
                if station is None:
                    bank=banks[k]+(f-k)*(banks[k+1]-banks[k])
                    level+=bank*(x*dz-z*dx)
                index=j*size+i
                old=raw[index]
                if not -500<old<6000:continue
                priority=(1.-weight,station is None,gap/width,level)
                if index in nearest and nearest[index]<=priority:continue
                nearest[index]=priority
                values[index]=old+(level-old)*weight
