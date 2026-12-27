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


@lru_cache(maxsize=1)
def narrow_freeway_edges():
    # Regional road tiles distinguish links from service roads by width.
    # The baked network instead records one lane with the same half-width
    # as a regional service road, so retain its actual classification.
    from pnw.seattle_places import freeway_lines
    return frozenset((a,b,w) for _,_,points,w,_ in freeway_lines() if w<4.2
                     for a,b in zip(points,points[1:]))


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
    coarse=step>=5. and width>=4.2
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


@lru_cache(maxsize=2)
def highway_landings(path):
    """Outward directions at mapped freeway abutments, keyed like ground tiles."""
    from pnw.seattle_places import overpasses
    ends={}
    for _,kind,_,points,lead,tail in overpasses(source_path=path):
        if kind not in ('motorway','motorway_link'):continue
        path_points=list(reversed(lead))+points+tail
        for a,b in ((path_points[0],path_points[1]),(path_points[-1],path_points[-2])):
            length=math.dist(a,b)
            if length:
                ends[round(a[0],1),round(a[1],1)]=((a[0]-b[0])/length,(a[1]-b[1])/length)
    return ends


def fit_divided_roads(profiles,step):
    """Opposing carriageways sharing survey triangles need one transverse grade."""
    cells=defaultdict(list)
    for (a,b,width),(levels,_) in profiles.items():
        length=math.dist(a,b)
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        # Index the swept width once per segment, not per terrain sample.
        for i in range(math.floor((min(a[0],b[0])-24)/64),math.floor((max(a[0],b[0])+24)/64)+1):
            for j in range(math.floor((min(a[1],b[1])-24)/64),math.floor((max(a[1],b[1])+24)/64)+1):
                cells[i,j].append((*a,dx,dz,length,width,levels))
    corrections=[]
    for (a,b,width),(levels,banks) in profiles.items():
        length=math.dist(a,b)
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        for k,h in enumerate(levels):
            at=k*length/(len(levels)-1)
            x,z=a[0]+dx*at,a[1]+dz*at
            limit=24.
            match=None
            for u,v,sn,cs,run,half,other in cells[math.floor(x/64),math.floor(z/64)]:
                if sn*dx+cs*dz>-.98:continue
                gap=(x-u)*dz-(z-v)*dx
                if not width+half-.5<gap<limit:continue
                f=((x-u)*sn+(z-v)*cs)/run
                if not 0.<=f<=1.:continue
                t=f*(len(other)-1)
                j=min(int(t),len(other)-2)
                y=other[j]+(t-j)*(other[j+1]-other[j])
                if not math.isfinite(y):continue
                strength=min(1.,max(0.,(width+half+1.5*step-gap)/step))
                bank=max(-.03,min(.03,(h-y)/gap))
                match=(k,h+strength*.5*(y+bank*gap-h),banks[k]+strength*(bank-banks[k]))
                limit=gap
            if match:corrections.append((levels,banks,*match))
    for heights,banks,i,h,slope in corrections:
        heights[i],banks[i]=h,slope


def limit_grade(stations,result):
    # Bound both cuts and fills. Averaging the upper and lower grade
    # envelopes shares the correction between sides of a short step.
    if stations[-1]>=150.:
        high,low=result[:],result[:]
        for order,delta in ((range(1,len(result)),1),(range(len(result)-2,-1,-1),-1)):
            for i in order:
                j=i-delta
                change=.075*abs(stations[i]-stations[j])
                high[i]=max(high[i],high[j]-change)
                low[i]=min(low[i],low[j]+change)
        return [(a+b)*.5 for a,b in zip(high,low)]
    return result


@lru_cache(maxsize=2)
def short_bridges(path):
    """Index short freeway crossings, retaining adjoining deck ends."""
    from pnw.seattle_places import overpasses
    cells=defaultdict(list)
    bridges=[pts for _,kind,_,pts,lead,tail in overpasses(source_path=path)
             if kind=='motorway' and not lead and not tail]
    joins=defaultdict(int)
    for pts in bridges:
        for p in (pts[0],pts[-1]):joins[p]+=1
    for points in bridges:
        length=sum(map(math.dist,points,points[1:]))
        if not 24.<=length<=150.:continue
        for a,b in zip(points,points[1:]):
            x,z=((p+q)*.5 for p,q in zip(a,b))
            cells[math.floor(x/256),math.floor(z/256)].append((points[0],points[-1],a,b,joins[points[0]],joins[points[-1]]))
    return cells


def crossing_adjustments(profiles,links,crossings):
    """Share missing relief between a lower street and both freeway approaches."""
    # A coarse DEM cannot measure two road levels in one pixel. Recover
    # separation along the connected streets before the deck clearance pass.
    limits=defaultdict(dict)
    def approach(p):
        arms=links.get((round(p[0],1),round(p[1],1)))
        if not arms or len(arms)!=1:return None
        road,sign,*_=arms[0]
        return road,0 if sign==1 else len(profiles[road][0])-1
    for first,last,a,b,lead,tail in crossings:
        # A way split on a continuous deck has no ground approach.
        ends=[approach(p) for p,count in ((first,lead),(last,tail)) if count==1]
        if lead>2 or tail>2 or not ends or not all(ends):continue
        landings=[profiles[r][0][i] for r,i in ends]
        if not all(map(math.isfinite,landings)):continue
        dx,dz=b[0]-a[0],b[1]-a[1]
        for road,(levels,_) in profiles.items():
            p,q,_=road
            if (max(p[0],q[0])<min(a[0],b[0]) or min(p[0],q[0])>max(a[0],b[0]) or
                max(p[1],q[1])<min(a[1],b[1]) or min(p[1],q[1])>max(a[1],b[1])):continue
            u,v=q[0]-p[0],q[1]-p[1]
            det=dx*v-dz*u
            if abs(det)<=.5*math.hypot(dx,dz)*math.hypot(u,v):continue
            x,z=p[0]-a[0],p[1]-a[1]
            t=(x*dz-z*dx)/det
            if not (0<=t<=1 and 0<=(x*v-z*u)/det<=1):continue
            pt=p[0]+u*t,p[1]+v*t
            if min(math.dist(pt,first),math.dist(pt,last))<12.:continue
            k=t*(len(levels)-1)
            i=min(int(k),len(levels)-2)
            lower=levels[i]+(k-i)*(levels[i+1]-levels[i])
            # Judge the missing clearance against the deck chord at the
            # crossing. The downhill landing may be a storey lower already.
            if len(ends)==2:
                f=math.dist(pt,first)/(math.dist(pt,first)+math.dist(pt,last))
                chord=landings[0]+f*(landings[1]-landings[0])
            else:chord=landings[0]
            delta=lower+5.8-chord
            if not .4<delta<=6.:continue
            # Share the cut with the lower road. Lift each landing only
            # enough to approach the resulting clearance at a normal grade.
            cut=.6*delta
            for (r,j),h in zip(ends,landings):
                run=max(0.,math.dist(pt,r[1 if j else 0])-10.)
                # Preserve a level crossing. Only spend grade where the
                # surveyed deck already descends toward this landing.
                descent=min(.075*run,max(0.,chord-h))
                lift=min(4.,lower+5.8-cut-h-descent)
                if lift>0.:limits[r][j]=max(limits[r].get(j,0.),lift)
            for j in (i,i+1):
                limits[road][j]=min(limits[road].get(j,0.),-cut)
    return limits


def corridor_profiles(streets,sample,step,landings,crossings=()):
    """Filter survey noise along the road, including across mapped way splits."""
    from bisect import bisect_right
    links=defaultdict(list)
    profiles={}
    for road in streets:
        a,b,width=road
        length=math.dist(a,b)
        if length<.01:continue
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        count=math.ceil(length/8.)
        heights,banks=street_profile(sample,*a,dx,dz,width,length,count,step)
        profiles[road]=heights,banks
        for p,sign in ((a,1),(b,-1)):
            links[round(p[0],1),round(p[1],1)].append((road,sign,dx*sign,dz*sign))

    # Only follow unambiguous continuations. A ramp or cross street must
    # not propagate its elevation down an unrelated carriageway.
    next_edge={}
    for arms in links.values():
        if len(arms)!=2:continue
        (a,i,dx,dz),(b,j,ex,ez)=arms
        if dx*ex+dz*ez<-.85:
            next_edge[a,-i]=b,j
            next_edge[b,-j]=a,i
    seen=set()
    corridors=[]
    for road in profiles:
        if road in seen:continue
        if (road,-1) in next_edge and (road,1) in next_edge:continue
        edge=(road,1 if (road,-1) not in next_edge else -1)
        stations=[0.]
        levels=[]
        targets=[]
        while edge and edge[0] not in seen:
            part,sign=edge
            seen.add(part)
            heights=profiles[part][0]
            targets.append((part,sign,len(stations)-1))
            count=len(heights)-1
            length=math.dist(*part[:2])
            start=stations[-1]
            stations.extend(start+length*i/count for i in range(1,count+1))
            levels.extend(heights[::sign][1 if levels else 0:])
            edge=next_edge.get(edge)
        # Ignore incomplete samples at the survey boundary. Smooth in metres
        # rather than point counts so a cluster of short ways has no extra weight.
        def at(d):
            i=min(len(levels)-2,bisect_right(stations,d)-1)
            f=(d-stations[i])/(stations[i+1]-stations[i])
            return levels[i]+f*(levels[i+1]-levels[i])
        result=levels[:]
        for i,d in enumerate(stations):
            if not math.isfinite(levels[i]):continue
            radius=min(72.,d,stations[-1]-d)
            if radius<8.:continue
            samples=[at(d+radius*j/3) for j in (-3,-2,-1,1,2,3)]
            if all(map(math.isfinite,samples)):
                result[i]=(sum(samples)+levels[i])/7
        # DEM returns near a bridge include the valley below it. Continue
        # the outside road grade to the joint instead of following the drop.
        if landings and stations[-1]>=64.:
            for sign in (1,-1):
                part,direction,_=targets[0 if sign==1 else -1]
                node,other=part[:2] if direction*sign==1 else part[1::-1]
                outward=landings.get((round(node[0],1),round(node[1],1)))
                if not outward:continue
                length=math.dist(node,other)
                dx,dz=(other[0]-node[0])/length,(other[1]-node[1])/length
                if dx*outward[0]+dz*outward[1]<.9:continue
                origin=0. if sign==1 else stations[-1]
                # Sample outside the footprint of the low return. Reusing
                # the smoothed centre here would include the hollow again.
                near,far=(sample(node[0]+dx*d,node[1]+dz*d) for d in (36.,64.))
                if not (math.isfinite(near) and math.isfinite(far)):continue
                rise=max(-.06,min(.06,(far-near)/28.))
                for i,d in enumerate(stations):
                    along=abs(d-origin)
                    if along<64.:
                        blend=min(1.,(64.-along)/28.)
                        target=near+rise*(along-36.)
                        result[i]+=blend*max(0.,target-result[i])
        result=limit_grade(stations,result)
        if stations[-1]>=72. or crossings:corridors.append((stations,targets))
        for part,sign,start in targets:
            heights=profiles[part][0]
            heights[:]=result[start:start+len(heights)][::sign]
    fit_divided_roads(profiles,step)
    limits=crossing_adjustments(profiles,links,crossings)
    # A parallel road may leave the ground earlier. Bound the change
    # where its shared grade begins or ends, across way splits too.
    for stations,targets in corridors:
        levels=[]
        changes=[]
        for part,sign,start in targets:
            heights=profiles[part][0]
            levels.extend(heights[::sign][1 if levels else 0:])
            if part in limits:
                for j,delta in limits[part].items():
                    index=start+(j if sign==1 else len(heights)-1-j)
                    changes.append((stations[index],delta))
        # Taper through way splits. Two parallel decks can cover the same
        # street, so use their envelope rather than excavating twice.
        if changes:
            # A short approach may end at a fork before the normal
            # taper runs out. Ease to zero by the next junction.
            def correction(at,v,d):
                run=min(72.,at if d<at else stations[-1]-at)
                if d==at:run=min(72.,max(at,stations[-1]-at))
                return math.copysign(min(abs(v),.075*run),v)*max(0.,1.-abs(d-at)/run)
            for i,d in enumerate(stations):
                levels[i]+=max((correction(at,v,d) for at,v in changes),key=abs)
        result=limit_grade(stations,levels)
        for part,sign,start in targets:
            heights=profiles[part][0]
            heights[:]=result[start:start+len(heights)][::sign]
    return profiles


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


def blend_parallel_edges(values,size,step,axes):
    """Limit ridges where two parallel grade fits share a coarse triangle."""
    edges=[]
    junctions={}
    for i,(dx,dz,offset,grade) in axes.items():
        for j,along,across in ((i+1,dx,dz),(i+size,dz,dx)):
            if j not in axes or (j==i+1 and j%size==0):continue
            u,v,other,slope=axes[j]
            # Leave the embankment alone when a full cell fits in the median.
            if offset+other>step and min(offset,other)>0.:continue
            if abs(dx*u+dz*v)<.94:
                # At a junction preserve the original rise across the street.
                # Otherwise relaxing the adjacent carriageway alone can fill
                # the lower approach by metres. Leave distinct levels alone.
                rise=values[j]-values[i]
                if abs(rise)<=.20*step:
                    edges.append((i,j,rise,.025*step))
                    junctions[i]=values[i]
                    junctions[j]=values[j]
                continue
            # Preserve the measured rise along a diagonal carriageway.
            # Using an absolute grade limit on both axes permits the two
            # slopes to add up sideways instead of along the road.
            rise=step*.5*(along*grade+(u if j==i+1 else v)*slope)
            limit=step*(.025*abs(along)+.04*abs(across))
            edges.append((i,j,rise,limit))
    # A small bounded relaxation shares cuts and fills. Most of the grid
    # already meets the limits and exits on the first pass.
    for _ in range(32):
        changed=False
        for i,j,rise,limit in edges:
            delta=values[j]-values[i]-rise
            if abs(delta)<=limit+.001:continue
            adjust=.5*(delta-math.copysign(limit,delta))
            values[i]+=adjust
            values[j]-=adjust
            changed=True
        if not changed:break
        # Resist fill at a crossing without undoing cuts for clearance.
        for i,h in junctions.items():
            if values[i]>h:values[i]=.5*(values[i]+h)


def fit_approaches(values,size,step,left,bottom,segments,mouths=(),streets=(),landings=None,crossings=()):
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
    profiles={}
    if step>=5. and streets:
        profiles=corridor_profiles(streets,street_sample,step,landings,crossings)
        streets=profiles
    directions=dict(mouths)
    axes={}
    nearest={}  # In overlapping shoulders, fit each pixel to its nearest lane.
    for (ax,az),(bx,bz),width,station in chain(segments,((*road,None) for road in streets)):
        # At a mouth a single survey triangle can span the pavement and the
        # retaining wall or roof. Fit its outer support vertices as well, so
        # interpolation at the edge stripe still lands on the approach grade.
        mouth=directions.get((ax,az)) if station==0. else None
        # A coarse triangle may span the entire lane. Its outer vertices
        # must share the grade even when they are beyond the painted edge.
        margin=math.sqrt(2.)*step if mouth or (step>=5 and station is None) else 0.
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
            if profiles:heights,banks=profiles[(ax,az),(bx,bz),width]
            else:heights,banks=street_profile(street_sample,ax,az,dx,dz,width,length,n,step)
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
                if profiles:
                    if station is None and weight==1.:
                        grade=(heights[k+1]-heights[k])*n/length
                        axes[index]=dx,dz,gap-width,max(-.075,min(.075,grade))
                    else:axes.pop(index,None)
    if axes:blend_parallel_edges(values,size,step,axes)
