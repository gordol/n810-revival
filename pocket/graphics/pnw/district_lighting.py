"""Local light sources shared by the street and aerial scenery workers."""
from contextlib import closing
from functools import lru_cache
from itertools import chain,zip_longest
import json
import math
import sqlite3
from typing import NamedTuple
import zlib

from pnw.regional_roads import available,tile

# One byte per pavement segment, in road_tiles order. Old packs have only
# widths and lane counts. A surveyed negative always overrides inference.
DARK,LOCAL,ARTERIAL,FREEWAY,RAMP,LIT=1,2,3,4,5,8


def road_code(kind,lit):
    if lit in ('no','disused'):return DARK
    code=(FREEWAY if kind in ('motorway','trunk') else RAMP if kind.endswith('_link')
          else ARTERIAL if kind in ('primary','secondary','tertiary') else LOCAL)
    return code | (LIT if lit in ('yes','automatic','24/7','sunset-sunrise') else 0)


# Mast height and spacing in metres for inferred roadside fixtures.
ROAD_PROFILE={FREEWAY:(13.,34),RAMP:(10.,30),ARTERIAL:(9.,39),LOCAL:(6.,34)}


# A fork can move an outside lane one lane width from its mapped center.
# Allow 3.6 m of shift plus a 1 m half-body and 40 cm margin, less
# the 1.8 m half-lane and 60 cm already included in the road footprint.
FREEWAY_SETBACK=2.6


class Fixture(NamedTuple):
    x:float
    z:float
    height:float
    tone:float
    dx:float=1.
    dz:float=0.
    freeway:bool=False

    def light(self):
        arm=1.15 if self.height>=4.5 else 0.
        return self.x+arm*self.dx,self.z+arm*self.dz,self.height,self.tone


def verge_fixture(p,segments):
    """Fit a mapped post to the generated curb, keeping its arm over the road."""
    move=0.
    for ax,az,dx,dz,l2,half in segments:
        if not l2:continue
        u,v=p.x-ax,p.z-az
        edge=half+(FREEWAY_SETBACK if half>=7.5 or p.freeway else .45)
        if abs(u)>abs(dx)+edge or abs(v)>abs(dz)+edge:continue
        t=max(0.,min(1.,(u*dx+v*dz)/l2))
        u-=t*dx
        v-=t*dz
        d=math.hypot(u,v)
        if edge-d>move:
            if d<.01:return None
            move=edge-d
            nx,nz=u/d,v/d
    if move<1e-6:return p
    # A point in the middle of an interchange has no reliable verge.
    if move>5.:return None
    arm=bool(p.dx or p.dz)
    return p._replace(x=p.x+nx*move,z=p.z+nz*move,dx=-nx if arm else 0.,dz=-nz if arm else 0.)


def site_profile(category):
    """Mount height and lamp color for the public side of a venue."""
    if category in ('amenity=fuel','highway=services','shop=convenience'):return 7.,.74
    if category in ('public_transport=station','railway=station','amenity=bus_station',
                    'amenity=ferry_terminal','aeroway=terminal','amenity=hospital'):return 10.,.74
    if category in ('leisure=park','leisure=playground'):return 3.4,.90
    if category in ('leisure=stadium','leisure=sports_centre','shop=mall',
                    'shop=supermarket','shop=department_store','shop=wholesale'):return 11.,.78
    if category in ('amenity=restaurant','amenity=cafe','amenity=fast_food','amenity=bar',
                    'amenity=pub','tourism=hotel','amenity=cinema','amenity=theatre'):return 4.,.90
    if category.startswith(('shop=','office=','healthcare=')) and category!='shop=vacant':return 5.,.78


def spread(rows,limit):
    n=min(limit,len(rows))
    return tuple(rows[i*len(rows)//n] for i in range(n))


def lamp_sample(lamps,limit):
    """Keep freeway runs when sampling dense residential tiles."""
    if len(lamps)<=limit:return lamps
    main=spread([p for p in lamps if p.freeway],limit*3//5)
    chosen=set(main)
    return main+spread([p for p in lamps if p not in chosen],limit-len(main))


def roadside(segments,codes,urban,sites):
    # Index only this tile's short segments. Anchor spacing to world axes
    # so that splitting a way into smaller spans doesn't add extra lamps.
    streets={}
    roads={FREEWAY:[],ARTERIAL:[],LOCAL:[]}
    venues=[]
    for i,(x,z,dx,dz,l2,w) in enumerate(segments):
        if not l2:continue
        flags=codes[i] if i<len(codes) else 0
        if flags==DARK:continue
        road=flags&7 if flags else FREEWAY if w>=7.5 else ARTERIAL if w>=4.5 else LOCAL
        if sites:
            streets.setdefault((math.floor((x+dx*.5)/64),math.floor((z+dz*.5)/64)),[]).append((x,z,dx,dz,l2,w))
        if not flags&LIT and (not urban or road==LOCAL):continue
        # Overlap tall freeway pools across lanes. Shorter ramp masts
        # need tighter intervals around the merge.
        h,spacing=ROAD_PROFILE[road]
        a,d=(x,dx) if abs(dx)>=abs(dz) else (z,dz)
        for j in range(math.ceil(min(a,a+d)/spacing),math.ceil(max(a,a+d)/spacing)):
            f=(j*spacing-a)/d
            sign=-1. if road==FREEWAY else math.copysign(1,d)*(1 if j%2 else -1)
            nx,nz=sign*dz/math.sqrt(l2),-sign*dx/math.sqrt(l2)
            offset=w+(FREEWAY_SETBACK if road==FREEWAY else 1.4)
            p=Fixture(x+dx*f-nx*offset,z+dz*f-nz*offset,h,.90 if road==FREEWAY else .78,nx,nz,road==FREEWAY)
            roads[ARTERIAL if road==RAMP else road].append(p)
    # POI coordinates are often inside the building. Put lights on the
    # nearest verge on that side of the street, never at the centroid.
    for x,z,h,tone in sites:
        ix,iz=math.floor(x/64),math.floor(z/64)
        best=None
        limit=56.**2
        for a in range(ix-2,ix+3):
            for b in range(iz-2,iz+3):
                for u,v,dx,dz,l2,w in streets.get((a,b),()):
                    f=max(0.,min(1.,((x-u)*dx+(z-v)*dz)/l2))
                    px,pz=u+dx*f,v+dz*f
                    dist=(px-x)**2+(pz-z)**2
                    if dist>=limit:continue
                    limit=dist
                    k=math.copysign(1/math.sqrt(l2),(px-x)*dz-(pz-z)*dx)
                    best=Fixture(px-k*dz*(w+1.6),pz+k*dx*(w+1.6),h,tone,k*dz,-k*dx)
        if best:venues.append(best)
    return roads[FREEWAY],venues,roads[ARTERIAL],roads[LOCAL]


def rim(ring,spacing):
    """Space fixtures by arc length, independent of survey node density."""
    if len(ring)<3:return
    line=ring if ring[0]==ring[-1] else [*ring,ring[0]]
    length=sum(math.dist(a,b) for a,b in zip(line,line[1:]))
    if length<spacing*2:return
    gap=length/min(48,int(length/spacing))
    due=gap*.5
    for (x,z),(u,v) in zip(line,line[1:]):
        run=math.hypot(u-x,v-z)
        while due<run:
            yield x+(u-x)*due/run,z+(v-z)*due/run
            due+=gap
        due-=run


@lru_cache(maxsize=1)
def bundled():
    """These streets and rail terminals are omitted from regional road packs."""
    from pnw.seattle_places import freeway_data,freeway_lines,street_lines
    from pnw.street_furniture import inventory
    cells={}
    def cell(x,z):
        return cells.setdefault((math.floor(x/512),math.floor(z/512)),([],[],[],[]))
    for key,rows in inventory().items():
        if key=='yard_outlines':
            for ring in rows:
                for x,z in rim(ring,90):cell(x,z)[1].append(Fixture(x,z,15.,.74))
        else:
            for row in rows:
                if row[0]=='street_lamp':
                    x,z=row[1:3]
                    cell(x,z)[0].append(Fixture(x,z,7.8,.78))
    freeway=zip(freeway_lines(),(row[2] for row in freeway_data()['roads']))
    streets=((line,{}) for city in ('seattle','tacoma') for line in street_lines(city))
    for (_,kind,points,w,_),tags in chain(freeway,streets):
        if kind=='pedestrian' or tags.get('tunnel')=='yes' or tags.get('bridge')=='yes':continue
        code=road_code(kind,tags.get('lit'))
        for (x,z),(u,v) in zip(points,points[1:]):
            dx,dz=u-x,v-z
            _,_,roads,codes=cell(x+dx*.5,z+dz*.5)
            roads.append((x,z,dx,dz,dx*dx+dz*dz,w))
            codes.append(code)
    return cells


@lru_cache(maxsize=192)
def district(path,revision,tx,tz):
    from pnw.roadside_places import lamp_profile
    mapped=[]
    sites=[]
    perimeter=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute("""SELECT model,data FROM features WHERE tx=? AND tz=?
            AND model IN ('street_lamp','place','signal','parking_lot','yard_light') ORDER BY rowid""",(tx,tz))
        for kind,blob in rows:
            row=json.loads(zlib.decompress(blob))
            if kind=='street_lamp':
                x,z,mount,bulb,height=row[:5]
                h,arm=lamp_profile(mount,height)
                mapped.append(Fixture(x/10,z/10,h,1. if len(row)>5 and row[5] else .90 if 'sodium' in bulb else .78,
                                      1. if arm else 0.))
            elif kind=='yard_light':
                perimeter.append(Fixture(row[0]/10,row[1]/10,15.,.74))
            elif kind=='parking_lot':
                for x,z in rim(row[0],600):perimeter.append(Fixture(x/10,z/10,9.,.78))
            elif kind=='signal':
                sites.append((row[0]/10,row[1]/10,9.,.90))
            elif len(row)>=4 and not (len(row)>8 and row[8]=='no'):
                profile=site_profile(row[3])
                if profile:sites.append((row[0]/10,row[1]/10,*profile))
        urban=bool(mapped or perimeter or len(sites)>=3 or db.execute(
            "SELECT 1 FROM features WHERE tx=? AND tz=? AND model IN ('house','building') LIMIT 1 OFFSET 11",(tx,tz)).fetchone())
        codes=()
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='road_lighting'").fetchone():
            data=db.execute('SELECT data FROM road_lighting WHERE tx=? AND tz=?',(tx,tz)).fetchone()
            if data:codes=zlib.decompress(data[0])
    # A features-only pack (e.g. an isolated survey) has no road network.
    lamps,yard,roads,flags=bundled().get((tx,tz),((),(),(),())) if available(path) else ((),(),(),())
    for p in lamps:
        if not any(math.hypot(p.x-q.x,p.z-q.z)<2 for q in mapped):mapped.append(p)
    segments=tile(path,tx,tz)
    if roads:
        codes=(*codes,*([0]*(len(segments)-len(codes))),*flags)
        segments=(*segments,*roads)
    if segments and mapped:
        mapped=[q for p in mapped if (q:=verge_fixture(p,segments)) is not None]
    additions=[]
    taken={(math.floor(p.x/20),math.floor(p.z/20)) for p in mapped}
    # OSM often lists carriageways consecutively. Reserve room for up
    # to three runs across a cell before filling in the other sources.
    main,*groups=roadside(segments,codes,urban or bool(yard or lamps),sites)
    priority=spread(main,48)
    rest=zip_longest(chain(perimeter,yard),*groups,main if len(main)>48 else ())
    for p in chain(priority,chain.from_iterable(rest)):
        if p is None:continue
        cell=math.floor(p.x/20),math.floor(p.z/20)
        if cell in taken:continue
        # The generator used the parent carriageway only. A parallel exit
        # can run through that verge. Skip an inferred mast and its light
        # together rather than pushing the post across another lane.
        if p.freeway and verge_fixture(p,segments) is not p:continue
        taken.add(cell)
        additions.append(p)
        if len(additions)>=80:break
    return tuple(mapped),tuple(additions)
