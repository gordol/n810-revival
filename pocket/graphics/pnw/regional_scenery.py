"""Page nearby buildings, trees and places from the offline regional inventory."""
from array import array
from collections import OrderedDict,deque
from functools import lru_cache,partial
from itertools import count
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
from struct import Struct
from threading import Event
from weakref import WeakValueDictionary
from typing import NamedTuple
import time
import zlib
from pnw.terrain import location
from pnw.native_geometry import FLIGHT_PAINT
from pnw import front_street,building_styles
from pnw.roof_form import mapped_roof,roof_cap,PITCHED
from pnw.building_profile import floors
from pnw.homes import ROOF_MATERIAL
from pnw.home_interior import Entry

ASSETS=Path(__file__).resolve().parents[1]/'assets/seattle'

def next_street(x,z,vx,vz,pilot=None):
    """Aim just inside the first cell entered, including a short diagonal clip."""
    horizon=20.
    if pilot is not None:
        reach=min(1024.,horizon*math.hypot(vx,vz))
        if reach<=0 or reach<min(x%512,512-x%512,z%512,512-z%512):return x,z
        # The next block may be around a corner, even when the current
        # heading points straight into a different district.
        for u,v,dx,dz,span,distance in pilot.lane_ahead(x,z,reach):
            run=min(span,reach-distance)
            if run<=0:break
            a,b=street_boundary(u,v,dx,dz,run)
            if (a//512,b//512)!=(x//512,z//512):return a,b
        return x,z
    return street_boundary(x,z,vx,vz,horizon)


def street_boundary(x,z,vx,vz,horizon):
    first=math.inf
    for position,velocity in ((x,vx),(z,vz)):
        if abs(velocity)<.01:continue
        boundary=(math.floor(position/512)+(velocity>0))*512
        first=min(first,(boundary-position)/velocity)
    if first>horizon:return x,z
    t=first+.001
    return x+vx*t,z+vz*t


class FlightCacheLimits(NamedTuple):
    cell_mib: int
    cells: int
    spare_gpu_mib: int
    gpu_slots: int


def flight_cache_limits():
    if os.environ.get('POCKET_TERMUX')=='1':
        return FlightCacheLimits(8,192,4,98)
    profile=os.environ.get('POCKET_FLIGHT_CACHE','large' if sys.platform=='darwin' else 'standard')
    if profile=='large':
        return FlightCacheLimits(128,1024,64,768)
    return FlightCacheLimits(24,192,8,98)


class FlightTile(array):
    serials=count(1)

    def __new__(cls,vertices):
        tile=super().__new__(cls,'f')
        tile.frombytes(vertices.cast('B'))
        tile.serial=next(cls.serials)
        tile.obstacles=None
        return tile


class FlightProgress(list):
    """Upload queue plus the survey covered by each completed district."""
    def __init__(self):
        super().__init__()
        self.surveys={}


class FlightCell(NamedTuple):
    mesh: FlightTile
    radius: float
    surface: tuple
    features: dict
    parking: dict


POSITION_HEIGHT=Struct('=3d')
SKYLINE_HEADER=Struct('=II')
LIGHT_SITE=Struct('=4d')


class FlightTileCache(OrderedDict):
    def __init__(self):
        super().__init__()
        self.identical=WeakValueDictionary()
        self.skylines=WeakValueDictionary()
        self.resident={}
        self.bytes=0
        limits=flight_cache_limits()
        self.limit=limits.cell_mib*1024**2
        self.cell_limit=limits.cells
        self.shells=OrderedDict()
        self.shell_bytes=0
        self.shell_limit=min(self.limit//8,4*1024**2)

    def append_shell(self,key,mesh,ground,build):
        """Reuse an opaque shell only if every terrain sample still agrees."""
        cached=self.shells.pop(key,None)
        if cached:
            samples,vertices=cached
            if all(ground(x,z)==h for x,z,h in POSITION_HEIGHT.iter_unpack(samples)):
                self.shells[key]=cached
                mesh.frombytes(vertices)
                return
            self.shell_bytes-=len(samples)+len(vertices)
        # Keep packed values, never a reference to a past elevation snapshot.
        heights={}
        def sample(x,z):
            h=ground(x,z)
            heights[x,z]=h
            return h
        start=len(mesh)
        build(sample)
        if len(mesh)==start:return
        samples=array('d',(v for (x,z),h in heights.items() for v in (x,z,h))).tobytes()
        vertices=memoryview(mesh)[start:].tobytes()
        self.shells[key]=samples,vertices
        self.shell_bytes+=len(samples)+len(vertices)
        while self.shell_bytes>self.shell_limit or len(self.shells)>2048:
            _,(samples,vertices)=self.shells.popitem(last=False)
            self.shell_bytes-=len(samples)+len(vertices)

    def intern(self,vertices):
        # A survey revision may cover a tile without changing its geometry.
        # Reuse resident buffers and collision indices after checking every byte.
        data=vertices.cast('B')
        fingerprint=(len(data),zlib.crc32(data))
        mesh=self.identical.get(fingerprint)
        if mesh is None or memoryview(mesh).cast('B')!=data:
            mesh=FlightTile(vertices)
            self.identical[fingerprint]=mesh
        return mesh

    def remember(self,key,cell):
        old=self.pop(key,None)
        if old:self.bytes-=len(old.mesh)*old.mesh.itemsize
        self[key]=cell
        self.bytes+=len(cell.mesh)*cell.mesh.itemsize
        while len(self)>self.cell_limit or self.bytes>self.limit:
            _,removed=self.popitem(last=False)
            self.bytes-=len(removed.mesh)*removed.mesh.itemsize


@lru_cache(maxsize=1)
def authored_footprints():
    from pnw.seattle_places import arcade_origin,places
    footprints=set()
    corners=set()
    arcade=arcade_origin()
    for _,_,outline,_ in json.loads((ASSETS/'buildings.json').read_text()).values():
        points=[location('sound',lat/1e7,lon/1e7) for lon,lat in outline]
        center=tuple(sum(axis)/len(points) for axis in zip(*points))
        if math.dist(center,arcade)<65:continue  # Same exclusion as the static skyline.
        footprint=frozenset((round(x*10),round(z*10)) for x,z in points)
        footprints.add(footprint)
        corners.update(footprint)
    return corners,footprints,places()['Space Needle']


def authored_building(height,ring,cx,cz):
    # Existing packs store decimetre vertices relative to a rounded centroid.
    # Recover their world coordinates so ring order and centroid bins don't matter.
    corners,footprints,needle=authored_footprints()
    if height>150 and math.hypot(cx/10-needle[0],cz/10-needle[1])<3:return True
    if not ring or (cx+ring[0][0],cz+ring[0][1]) not in corners:return False
    return frozenset((cx+x,cz+z) for x,z in ring) in footprints


def roof_faces(points):
    return iter(_roof_faces(tuple(points)))


@lru_cache(maxsize=2048)
def _roof_faces(points):
    # Ear clipping keeps L-shaped roofs out of streets and adjacent courtyards.
    def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    ring=list(dict.fromkeys(points))
    if sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1]))<0:ring.reverse()
    triangles=[]
    while len(ring)>=3:
        for i,b in enumerate(ring):
            a,c=ring[i-1],ring[(i+1)%len(ring)]
            if cross(a,b,c)<=1.e-7:continue
            # An ear diagonal through a survey vertex leaves a T-junction
            # and may strand the final triangles of a concave roof.
            if any(p not in (a,b,c) and min(cross(a,b,p),cross(b,c,p),cross(c,a,p))>=-1.e-7 for p in ring):continue
            triangles.append((a,b,c))
            ring.pop(i);break
        else:break
    return tuple(triangles)

@lru_cache(maxsize=2048)
def sidewalk_outline(path,revision,corners):
    # Road clipping uses map coordinates only. Survey changes affect heights
    # and pavement triangles, but leave this outline reusable.
    from pnw import carriageways
    return carriageways.sidewalk([(u/10,v/10) for u,v in corners],path)


# Reserve up to this many extra vertices for ordinary roofs in nearby cells.
NEAR_BUILDING_VERTICES=3840
SKYLINE_VERTICES=12000
INFILL_VERTICES=12000


def dense_skyline():
    return (os.environ.get('POCKET_TERMUX')!='1' and
            os.environ.get('POCKET_RIVER_QUALITY','auto').lower()!='low' and
            (flight_cache_limits().gpu_slots>98 or os.environ.get('POCKET_RIVER_QUALITY','').lower()=='high'))


@lru_cache(maxsize=64)
def surface_parking(path,revision,tx,tz):
    from contextlib import closing
    from pnw.carriageways import rectangle,footprints,overlaps
    slots=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        for blob, in db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='parking_slot'",(tx,tz)):
            px,pz,heading,source=json.loads(zlib.decompress(blob))
            x,z=px/10,pz/10
            dx,dz=2.65*math.sin(heading),2.65*math.cos(heading)
            car=rectangle(x-dx,z-dz,2*dx,2*dz,1.05)
            if any(overlaps(car,road) for road in footprints(car,path)):continue
            slots.append((('surface',px,pz),(x,z,heading,source)))
    return tuple(slots)


def structure(row):
    # Older packs also indexed polygons explicitly tagged building=no.
    if len(row)>5:
        return row[5].get('structure') or row[5].get('use')


def shell_cost(kind,row):
    n=len(row[1])
    tags=row[5] if len(row)>5 else {}
    if tags.get('infill'):return 9*n
    if tags.get('moorage'):return 42*n+240
    if structure(row)=='ship':return 18*n-12
    if tags.get('use')=='roof':return 120+12*n
    if (len(row)<5 or row[4]) and (kind=='house' or tags.get('home')):
        return n*(51 if tags.get('roof') in ('hipped','pyramidal','half-hipped','round','gambrel') else 27)
    if len(row)>4 and row[4] and not tags.get('parts') and tags.get('roof') in PITCHED:
        return n*(51 if tags['roof'] in ('hipped','pyramidal','half-hipped','round','gambrel') else 27)
    if tags.get('clearance'):return 12*n-12
    if tags.get('parts'):
        return 9*n-6+sum(cost for _,cost in upper_volumes(tags['parts'],row[0]))
    return 9*n-6


@lru_cache(maxsize=128)
def silhouette_sets(path,revision,tx,tz,dense=False):
    """Select a repeatable set of low-detail features for each 512 m cell."""
    from contextlib import closing
    buildings=[]
    trees=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute("SELECT rowid,model,data FROM features WHERE tx=? AND tz=? AND model IN ('building','garage','house','tree') ORDER BY rowid",(tx,tz))
        for rowid,kind,blob in rows:
            if kind=='tree':
                trees.append((rowid,blob))
                continue
            row=json.loads(zlib.decompress(blob))
            h,ring,cx,cz=row[:4]
            if structure(row)=='no':continue
            if not 3<=len(ring)<=64 or authored_building(h,ring,cx,cz):continue
            tags=overhead_tags(row,path,revision)
            if tags or len(row)>5:row=[h,ring,cx,cz,row[4] if len(row)>4 else True,tags]
            # Walk the closed outline without slicing two copies per house.
            a,b=ring[-1]
            area=0
            for c,d in ring:
                area+=a*d-b*c
                a,b=c,d
            buildings.append((-abs(area)*h,rowid,kind,row))
    # Packs often label a whole residential street simply "building". Keep
    # its mapped footprints visible even when individual uses are unknown.
    def shell_priority(item):
        negative_volume,rowid,_,row=item
        # The shoelace sum is twice the footprint area in square decimetres.
        small=-negative_volume<8000*row[0]
        return small,len(row[1]),negative_volume,rowid
    blocks={}
    for item in buildings:
        _,_,kind,row=item
        square=row[2]//640,row[3]//640
        # Prefer known homes and substantial footprints to outbuildings.
        # Among those, simpler shells leave room for the neighboring blocks.
        rank=(kind!='house',*shell_priority(item))
        if square not in blocks or rank<blocks[square][0]:blocks[square]=(rank,item)
    # A complex landmark can exceed the entire secondary landmark
    # allowance. Reserve it before distributing the rest of the district.
    distributed=[]
    remaining=1920
    reserved=None
    if buildings:
        _,rowid,kind,row=min(buildings)
        cost=shell_cost(kind,row)
        if 1320<cost<=remaining:
            reserved=rowid
            distributed.append((rowid,kind,row))
            remaining-=cost
    for _,item in sorted(blocks.values(),key=lambda pair:(pair[1][1]*2654435761)%2**32):
        _,rowid,kind,row=item
        cost=shell_cost(kind,row)
        if cost<=remaining and rowid!=reserved:
            distributed.append((rowid,kind,row))
            remaining-=cost
    included={rowid for rowid,_,_ in distributed}
    landmarks=[]
    remaining=1320
    for _,rowid,kind,row in sorted(buildings):
        cost=shell_cost(kind,row)
        if rowid not in included and cost<=remaining:
            landmarks.append((rowid,kind,row))
            remaining-=cost
            if remaining<21:break
    # Always keep the same base selection through horizon, road and flight
    # transitions. Local detail fills gaps after these shells have a slot.
    selected=landmarks[:1]+distributed+landmarks[1:]
    # Share the read and decompression across rings. Cache the selected
    # rows only, never the full district's detailed outlines.
    base=tuple(selected)
    included.update(rowid for rowid,_,_ in landmarks)
    remaining=NEAR_BUILDING_VERTICES
    # Fill the streets nearest the viewer with inexpensive real shells.
    # Favor usable buildings over tiny structures such as garden sheds.
    for _,rowid,kind,row in sorted(buildings,key=shell_priority):
        if rowid in included:continue
        cost=shell_cost(kind,row)
        if cost<=remaining:
            selected.append((rowid,kind,row))
            remaining-=cost
            if remaining<21:break
    # On capable desktops use the close selection even in the distance.
    # Fill in missing blocks before adding sheds. A stable order keeps the
    # same addresses visible in the skyline, outer ring and inner cells.
    if dense:
        seen={rid for rid,_,_ in selected}
        remaining=SKYLINE_VERTICES
        ranked=sorted(buildings,key=lambda item:(item[2]=='garage',item[0]))
        for _,rowid,kind,row in ranked:
            if rowid in seen:continue
            cost=shell_cost(kind,row)
            if cost<=remaining:
                selected.append((rowid,kind,row))
                remaining-=cost
                if remaining<21:break
        # Dense residential districts can exceed the detailed shell budget
        # several times over. Spend at most 336 kB more per district on
        # compact, closed homes, preserving the actual perimeter and peak.
        remaining=INFILL_VERTICES
        seen.update(rid for rid,_,_ in selected)
        for _,rowid,kind,row in ranked:
            if rowid in seen:continue
            h,ring,x,z=row[:4]
            tags=row[5] if len(row)>5 else {}
            cost=9*len(ring)
            if (cost>remaining or h>12 or (len(row)>4 and not row[4])
                    or tags.get('parts') or tags.get('clearance') or tags.get('moorage')
                    or (not tags.get('home') and kind!='house' and tags.get('use'))):continue
            selected.append((rowid,kind,[h,ring,x,z,True,dict(tags,infill=True)]))
            remaining-=cost
            if remaining<27:break
    count=min(16,len(trees))
    for i in range(count):
        rowid,blob=trees[i*len(trees)//count]
        selected.append((rowid,'tree',json.loads(zlib.decompress(blob))))
    # Retain a sample of occupied facades even when individual window bays
    # become subpixel. Use the same addresses in every level of detail.
    sites={}
    for _,_,kind,row in buildings:
        h,ring,x,z=row[:4]
        seed=(round(x)*73856093 ^ round(z)*19349663)&0xffffffff
        if kind=='garage' or h<3 or seed%5<2 or structure(row)=='ship':continue
        if len(row)>5 and row[5].get('moorage'):continue
        cell=x//480,z//480
        if cell in sites and sites[cell][0]<=seed:continue
        i=seed%len(ring)
        a,b=ring[i-1],ring[i]
        u,v=(x+(a[0]+b[0])*.5)/10,(z+(a[1]+b[1])*.5)/10
        sites[cell]=(seed,(u,v,h*.78,.12+.45*((seed>>8)&255)/255))
    # At most 480 extra vertices per tile. Tones below .7 are windows,
    # .78 and .9 are LED and sodium streetlights, 1 is independent solar.
    from pnw.district_lighting import district,lamp_sample
    mapped,extra=district(path,revision,tx,tz)
    lights=tuple(p.light() for p in lamp_sample(mapped+extra,80))
    lights+=tuple(site for _,site in sorted(sites.values())[:80])
    trees=tuple(row for row in selected if row[1]=='tree')
    return base+trees,tuple(selected),lights


def flight_lights(mesh,path,revision,tx,tz,ground,*,pavement=False):
    # One camera-facing triangle per light at the end of the cached tile.
    # The shader expands these in screen space only after sunset.
    light_points(mesh,silhouette_sets(path,revision,tx,tz,dense_skyline())[2],ground,street=pavement)


def light_points(mesh,lights,ground,street=False):
    for x,z,h,tone in lights:
        y=ground(x,z)+h
        # One sprite per source. A negative first U carries the footprint
        # radius to the native tile cache and decodes to zero in the shader.
        pool=street and tone>.7
        radius=min(29.,h*2.25 if h>=10 else h*1.85) if pool else 0.
        for u,v in ((-radius,0.),(1.,0.),(0.,1.)):
            mesh.extend((x,y,z,u,v,tone,.352 if pool else .351))


def flight_silhouettes(path,revision,tx,tz,near=False):
    return silhouette_sets(path,revision,tx,tz)[int(near)]


@lru_cache(maxsize=2)
def building_passages(path,revision):
    """Index short, paired portals from older packs missing building clearance."""
    from contextlib import closing
    cells={}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='passages'").fetchone():
            for blob, in db.execute("SELECT points FROM passages WHERE kind='tunnel'"):
                points=json.loads(blob)
                if len(points)<2 or sum(map(math.dist,points,points[1:]))>=120:continue
                a,b=points[0],points[-1]
                mid=(math.floor((a[0]+b[0])/128),math.floor((a[1]+b[1])/128))
                cells.setdefault(mid,[]).append((a,b))
    return cells


def through_walls(points,start,end):
    # The pack quantizes footprints to decimetres and simplifies straight
    # walls. A portal can land between vertices, even across a tile seam.
    if math.dist(start,end)<1:return False
    x,z=(start[0]+end[0])/2,(start[1]+end[1])/2
    inside=False
    first=last=False
    for (a,b),(c,d) in zip(points,points[1:]+points[:1]):
        if (b>z)!=(d>z) and x<a+(c-a)*(z-b)/(d-b):inside=not inside
        u,v=c-a,d-b
        length=u*u+v*v
        if not length:continue
        def touches(p):
            i,j=p[0]-a,p[1]-b
            t=max(0.,min(1.,(u*i+v*j)/length))
            return math.hypot(i-u*t,j-v*t)<=.3
        lo,hi=touches(start),touches(end)
        if lo and hi:return False  # Running along one wall.
        first|=lo
        last|=hi
    return inside and first and last


def overhead_tags(row,path,revision):
    tags=row[5] if len(row)>5 else {}
    _,ring,cx,cz=row[:4]
    # Positive OSM layers order structures. At a marina they often mean
    # above the water, with no road below. Older packs stored this as 5 m.
    if (tags.get('clearance')==5. and not tags.get('measured_clearance')
            and not tags.get('standalone_part') and ring):
        from pnw.inland_water import wet
        water=wet(cx/10,cz/10) or any(wet((cx+a)/10,(cz+b)/10) for a,b in ring)
        if water or any(wet(cx/10+u,cz/10+v) for u,v in ((24,0),(-24,0),(0,24),(0,-24))):
            from pnw.carriageways import footprints,overlaps
            outline=[((cx+a)/10,(cz+b)/10) for a,b in ring]
            # Use the conservative bounding box even for concave structures.
            xs,zs=zip(*outline)
            box=((min(xs),min(zs)),(max(xs),min(zs)),(max(xs),max(zs)),(min(xs),max(zs)))
            if not any(overlaps(box,road) for road in footprints(box,path)):
                tags=tags.copy()
                del tags['clearance']
                # An unclassified roof over water is usually covered moorage.
                # Keep surveyed, occupied and addressed buildings intact.
                if water and not any(tags.get(k) for k in ('number','use','levels','survey_height','parts','workplace')):
                    tags['moorage']=True
    if tags.get('clearance') or tags.get('use')=='roof':return tags
    cells=building_passages(path,revision)
    if not cells or not ring:return tags
    # Avoid a temporary iterator per vertex while streaming dense blocks.
    west,south=east,north=ring[0]
    for x,z in ring:
        if x<west:west=x
        elif x>east:east=x
        if z<south:south=z
        elif z>north:north=z
    points=None
    for i in range(math.floor((cx+west)/640),math.floor((cx+east)/640)+1):
        for j in range(math.floor((cz+south)/640),math.floor((cz+north)/640)+1):
            for a,b in cells.get((i,j),()):
                if points is None:points=[((cx+x)/10,(cz+z)/10) for x,z in ring]
                if through_walls(points,a,b):return dict(tags,clearance=5.)
    return tags


def overhead_shell(points,ground,face,height,clearance,roof):
    # A common soffit clears the highest side of a sloping drive. Keep the
    # actual upper storeys and close both horizontal surfaces.
    # Simplified walls can span a road crest without a vertex on the
    # drive. Sample the approaches and the interior roof diagonals too.
    # Use the same footprint at both detail levels, even with the roof off.
    high=max(ground(*p) for p in points)
    for tri in roof_faces(points):
        for a,b in zip(tri,tri[1:]+tri[:1]):
            steps=min(16,math.ceil(math.dist(a,b)/5.))
            for i in range(1,steps):
                f=i/steps
                high=max(high,ground(a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f))
    floor=high+clearance
    top=floor+max(.55,height-clearance)
    for a,b in zip(points,points[1:]+points[:1]):
        lo,hi=(a[0],floor,a[1]),(b[0],floor,b[1])
        left,right=(a[0],top,a[1]),(b[0],top,b[1])
        face((lo,hi,right,lo,right,left),(.54,.57,.59),.228 if top-floor>2 else 0.)
    if roof:
        for tri in roof_faces(points):
            face([(u,top,v) for u,v in tri],(.42,.43,.42),0.)
            face([(u,floor,v) for u,v in reversed(tri)],(.31,.33,.34),0.)


def upper_volumes(parts,height):
    # Charge the same bounded set against both skyline and street budgets.
    remaining=960
    for part in sorted(parts,key=lambda p:-(p[0] or height)):
        peak,start,ring,tags,_=part
        cost=(51 if tags.get('roof') in PITCHED else 9)*len(ring)
        if cost<=remaining and (peak or height)>start:
            yield part,cost
            remaining-=cost


def stepped_shell(tags,h,cx,cz,ground,face,kind):
    """A continuous street frontage with surveyed wings above a common podium."""
    parts=tags.get('parts')
    if not parts:return h,tags
    x,z=cx/10,cz/10
    datum=ground(x,z)
    seed=building_styles.feature_seed(tags,cx*73+cz*19)
    volumes=[p for p,_ in upper_volumes(parts,h)]
    if not volumes:return h,tags
    # Preserve the doorway and room ceiling even for a low attached canopy.
    podium=min(h,max(3.6,min((p[1] or p[0] or h) for p in volumes)))
    if podium==h and len(volumes)>1:podium=min(h,3.6)
    base=dict(tags)
    for peak,start,ring,details,_ in volumes:
        if not start and (peak or h)<=podium:
            base.update(details)
            break
    if podium>=h:return h,base
    base.update(roof='flat',levels=max(1,round(podium/3.4)))
    for peak,start,ring,details,source in volumes:
        peak=peak or h
        start=max(start,podium)
        if peak<=start:continue
        points=[((cx+a)/10,(cz+b)/10) for a,b in ring]
        triangles=roof_faces(points)
        surface={**tags,**details}
        if source:surface["osm"]=source
        style=building_styles.facade(surface,x,z,peak,kind)
        tone=building_styles.finish(surface,style,x,z,peak,seed)
        color=building_styles.commercial_roof(surface,seed)
        top=datum+peak
        floor=datum+start
        form=mapped_roof(points,surface,top,peak-start,True)
        if form:
            top=form.eave
            roof_cap(form,points,triangles,face,tone,color,ROOF_MATERIAL)
        else:
            for tri in triangles:face([(u,top,v) for u,v in tri],color,ROOF_MATERIAL)
        for a,b in zip(points,points[1:]+points[:1]):
            mat=building_styles.wall_material(surface,style,peak,a,b,seed)
            building_styles.wall_face((a[0],floor,a[1]),(b[0],floor,b[1]),
                (a[0],top,a[1]),(b[0],top,b[1]),tone,mat,(),face,floor,floors(details))
    return podium,base


def moored_ship(ring,ground,face,height,tags):
    """Use the mapped hull outline and a stepped deckhouse for museum ships."""
    x=sum(u for u,v in ring)/len(ring)
    z=sum(v for u,v in ring)/len(ring)
    water=ground(x,z)
    deck=water+min(2.4,height*.32)
    hull=building_styles.wall_color(tags,(.15,.19,.22))
    triangles=tuple(roof_faces(ring))
    def tier(scale,low,high,tone,cap,material):
        def point(p,y):
            return x+(p[0]-x)*scale,y,z+(p[1]-z)*scale
        for a,b in zip(ring,ring[1:]+ring[:1]):
            l,r,s,t=point(a,low),point(b,low),point(b,high),point(a,high)
            face((l,r,s,l,s,t),tone,material)
        for tri in triangles:face([point(p,high) for p in tri],cap,0.)
    tier(1.,water-1.,deck,hull,(.45,.37,.29),0.)
    tier(.52,deck,deck+min(3.,height*.5),(.84,.80,.71),(.37,.41,.42),.228)


def building_shell(kind,h,cx,cz,ring,ground,face,tags=None,solid_roof=True,approaches=None,*,distant=False):
    from pnw.building_exteriors import warehouse
    tags=tags or {}
    if tags.get('infill'):
        from pnw.homes import compact_house
        compact_house(ring,roof_faces(ring),ground,face,h,building_styles.feature_seed(tags,cx*73+cz*19),tags)
        return
    if tags.get('moorage') and not tags.get('clearance'):
        from pnw.roadside_places import canopy
        canopy(ring,roof_faces(ring),ground,face,h,moorage=tags.get('moorage',False))
        return
    if (tags.get('structure') or tags.get('use'))=='ship':
        moored_ship(ring,ground,face,h,tags)
        return
    if tags.get('use')=='roof':
        from pnw.roadside_places import canopy
        canopy(ring,roof_faces(ring),ground,face,h)
        return
    if tags.get('clearance'):
        overhead_shell(ring,ground,face,h,tags['clearance'],solid_roof)
        return
    style_seed=building_styles.feature_seed(tags,cx*73+cz*19)
    form_seed=style_seed if tags.get('osm') else cx+cz
    if solid_roof and building_styles.cottage(kind,tags,ring,h):
        from pnw.homes import house
        house(ring,roof_faces(ring),ground,face,h,style_seed,tags,False,approaches,distant=distant)
        return
    triangles=roof_faces(ring) if solid_roof else ()
    if tags.get('use') in ('industrial','warehouse'):
        warehouse(ring,triangles,ground,face,h,form_seed,tags,False)
        return
    if solid_roof:h,tags=stepped_shell(tags,h,cx,cz,ground,face,kind)
    top=ground(cx/10,cz/10)+h
    form=mapped_roof(ring,tags,top,h,solid_roof)
    if form:top=form.eave
    style=building_styles.facade(tags,cx/10,cz/10,h,kind)
    tone=building_styles.finish(tags,style,cx/10,cz/10,h,style_seed)
    building_styles.sunshades(ring,cx/10,cz/10,top,h,face,tags)
    if solid_roof and not form and not tags.get("parts"):building_styles.skyline(ring,top,h,form_seed,face)
    grade=building_styles.facade_grade(ring,ground)
    levels=floors(tags)
    roof_color=building_styles.commercial_roof(tags,style_seed)
    for a,b in zip(ring,ring[1:]+ring[:1]):
        lo=(a[0],ground(*a)-1,a[1]);hi=(b[0],ground(*b)-1,b[1])
        roof_a=(a[0],top,a[1]);roof_b=(b[0],top,b[1])
        material=building_styles.wall_material(tags,style,h,a,b,style_seed)
        building_styles.wall_face(lo,hi,roof_a,roof_b,tone,0. if kind=='house' else material,(),face,grade,levels)
    if form:
        roof_cap(form,ring,triangles,face,tone,roof_color,ROOF_MATERIAL)
    else:
        for tri in triangles:face([(u,top,v) for u,v in tri],roof_color,0.)


@lru_cache(maxsize=64)
def sightline_cells(cx,cz,bearing,zoom,aspect,radius=2,limit=48,lead=0):
    """512 m tiles beyond the current resident square. Favor the travel corridor."""
    yaw=bearing*math.tau/64
    sn,cs=math.sin(yaw),math.cos(yaw)
    spread=aspect/(zoom*1.2)+.05
    cells=[]
    for i in range(-9,10):
        for j in range(-9,10):
            if max(abs(i),abs(j))<=radius:continue
            along=i*sn+j*cs
            if 0<along<=9 and abs(i*cs-j*sn)<=along*spread+1.4:
                cells.append((i*i+j*j+lead*abs(i*cs-j*sn),cx+i,cz+j))
    return tuple((u,v) for _,u,v in sorted(cells)[:limit])


def skyline_data(path,revision,tx,tz,ground,dense):
    """Reuse opaque shells and unlit sites after checking their foundations."""
    from pnw import scenery_cache
    from pnw.pike_market import occupies_arcade
    from pnw.seattle_places import arcade_origin
    key=scenery_cache.cache_key('skyline5',path,revision,tx,tz,dense)
    saved=scenery_cache.read(key)
    if saved and len(saved)>=SKYLINE_HEADER.size:
        count,sites=SKYLINE_HEADER.unpack_from(saved)
        end=SKYLINE_HEADER.size+count*POSITION_HEIGHT.size
        cut=end+sites*LIGHT_SITE.size
        if cut<=len(saved) and (len(saved)-cut)%(3*7*4)==0:
            view=memoryview(saved)
            samples=POSITION_HEIGHT.iter_unpack(view[SKYLINE_HEADER.size:end])
            if all(ground(x,z)==h for x,z,h in samples):
                return view[cut:],LIGHT_SITE.iter_unpack(view[end:cut])
    heights={}
    def sample(x,z):
        if (x,z) not in heights:heights[x,z]=ground(x,z)
        return heights[x,z]
    mesh=array('f')
    face=mesh_writer(mesh)
    far,expanded,lights=silhouette_sets(path,revision,tx,tz,dense)
    for _,kind,row in (expanded if dense else far):
        if kind=='tree':continue
        h,outline,cx,cz=row[:4]
        ring=[((cx+i)/10,(cz+j)/10) for i,j in outline]
        if not occupies_arcade(ring,arcade_origin()):
            building_shell(kind,h,cx,cz,ring,sample,face,row[5] if len(row)>5 else None,len(row)<5 or row[4],distant=True)
    vertices=mesh.tobytes()
    if vertices or lights:
        samples=array('d',(v for (x,z),h in heights.items() for v in (x,z,h)))
        sites=array('d',(v for site in lights for v in site))
        header=SKYLINE_HEADER.pack(len(heights),len(lights))
        scenery_cache.write(key,header+samples.tobytes()+sites.tobytes()+vertices)
    return vertices,lights


def sightline_tile(path,revision,tx,tz,ground,cache=None):
    dense=dense_skyline()
    # A new street survey often misses every building in the outer ring.
    # Reuse the resident tile (including its collision bins) without even
    # opening the disk cache. Never pin a retired district or its survey.
    detail=getattr(ground,'cell_detail',None)
    if cache is not None and detail:
        key=path,revision,tx,tz,dense,detail(tx,tz,768)[1]
        tile=cache.skylines.get(key)
        if tile is not None:return tile
    vertices,lights=skyline_data(path,revision,tx,tz,ground,dense)
    mesh=array('f')
    mesh.frombytes(vertices)
    light_points(mesh,lights,ground)
    tile=cache.intern(memoryview(mesh)) if cache is not None else FlightTile(memoryview(mesh))
    tile.district=tx,tz
    if cache is not None and detail:cache.skylines[key]=tile
    return tile


def mapped_tree_shape(row, site=0):
    from pnw import habitats
    seed=(row[0]*73+row[1]*19)&255
    leaf=row[3] if len(row)>3 else ''
    cycle=row[4] if len(row)>4 else ''
    broad=leaf=='broadleaved' or (not leaf and (habitats.hardwood(site,seed) if site else seed%4!=0))
    deciduous=cycle=='deciduous' or (broad and cycle!='evergreen')
    if not broad and site in (habitats.CASCADE,habitats.RIPARIAN_NW):
        return seed,broad,deciduous,2.1+seed/115.,10+seed/10.
    return seed,broad,deciduous,(1.7+seed/110.)*(1.25 if broad else 1.),5.8+seed/28.


def flight_tree(row,ground,face,shape=None):
    """Keep the same crown and trunk when a street tree crosses a flight tile ring."""
    x,z=row[0]/10,row[1]/10
    _,broad,deciduous,radius,height=shape or mapped_tree_shape(row)
    material=.515 if deciduous else .512
    y=ground(x,z)
    skirt=y+(.43 if broad else .2)*height
    ring=((x-radius,skirt,z),(x,skirt,z+radius),(x+radius,skirt,z),(x,skirt,z-radius))
    for a,b in zip(ring,ring[1:]+ring[:1]):
        face((a,b,(x,y+height,z)),(.20,.35,.17) if broad else (.16,.28,.16),material)
    for dx,dz in ((.23,0.),(0.,.23)):
        face(((x-dx,y-.18,z-dz),(x+dx,y-.18,z+dz),(x,skirt+.4,z)),(.32,.24,.18),0.)


class StreetMesh(array):
    """Near trees and collidable trunks stay in the street mesh."""
    def __new__(cls):
        mesh=super().__new__(cls,'f')
        mesh.crowns=array('f'),array('f')
        mesh.crown_vertices=0
        mesh.facades=[]
        mesh.lights={}
        return mesh

    def building_rows(self,rows):
        # Record even the early-return paths (homes, shops, canopies).
        for row in rows:
            start=len(self)
            yield row
            if len(self)>start and row[3] in ('building','garage','house'):
                self.facades.append((start,len(self),row[:2]))

    def split_buildings(self,cache,lights_only=False):
        """After collision indexing, move facades into swappable GPU cells."""
        if lights_only or not self.facades:
            # A synchronous spawn keeps the full collision mesh in place.
            # Only the transparent light tails need separate GPU buffers.
            groups=self.lights
            self.lights={}
        else:
            groups=self.facade_groups()
        tiles=[]
        for key,vertices in groups.items():
            if not vertices:continue
            mesh=memoryview(vertices)
            tile=cache.intern(mesh) if cache is not None else FlightTile(mesh)
            tile.district=key
            tiles.append(tile)
        return tiles

    def facade_groups(self):
        groups={}
        rest=array('f')
        src=memoryview(self)
        last=0
        for a,b,cell in self.facades:
            if a>last:rest.frombytes(src[last:a].cast('B'))
            if cell not in groups:groups[cell]=array('f')
            groups[cell].frombytes(src[a:b].cast('B'))
            last=b
        rest.frombytes(src[last:].cast('B'))
        src.release()
        self[:]=rest
        self.facades.clear()
        for key,points in self.lights.items():
            if points:groups.setdefault(key,array('f')).extend(points)
        self.lights.clear()
        return groups

    def add_crown(self,site,seed,x,y,z,shape,face):
        from pnw import habitats
        broad,h,r=shape
        skirt=.40 if broad else .49 if site in (habitats.SOUTHERN,habitats.RIPARIAN_SOUTH) else .13
        self.crown_vertices+=21 if broad else 12
        self.crowns[int(broad)].extend((x,y,z,h,r*math.cos(seed),r*math.sin(seed),skirt,
                                       .36+seed/2800. if broad else .23+seed/3200.))
        if broad:
            face(((x-.32,y,z),(x+.32,y,z),(x,y+h*.53,z)),(.30,.23,.17),0.)
        return 24 if broad else 12

    def expand_crowns(self):
        # GL 2.1 without instanced arrays. Reuse the same templates and transforms.
        face=mesh_writer(self)
        for group,vertices in zip(self.crowns,crown_templates()):
            for x,y,z,h,c,s,skirt,green in Struct('=8f').iter_unpack(group):
                for i in range(0,len(vertices),21):
                    points=[]
                    for j in (i,i+7,i+14):
                        u,v,w=vertices[j:j+3]
                        points.append((x+c*u-s*w,y+h*(skirt if v==0 else v),z+s*u+c*w))
                    face(points,(vertices[i+3],green,vertices[i+5]),vertices[i+6])
            del group[:]
        self.crown_vertices=0


@lru_cache(maxsize=1)
def crown_templates():
    from pnw import habitats
    shapes=array('f'),array('f')
    for broad,shape in enumerate(shapes):
        emit=mesh_writer(shape)
        def leaves(points,color,material):
            if material:
                emit([(x,0. if y<.5 else y,z) for x,y,z in points],color,material)
        habitats.draw_crown(habitats.CASCADE,0,0,0,0,(broad,1.,1.),False,leaves)
    return shapes


def woodland_samples(points,count):
    # Refinement adds trees between existing samples. Changing the surrounding
    # tiles' budgets must not move the trees already visible in this stand.
    intervals=deque([(0,len(points))])
    for _ in range(min(count,len(points))):
        first,end=intervals.popleft()
        mid=(first+end)//2
        yield points[mid]
        if first<mid:intervals.append((first,mid))
        if mid+1<end:intervals.append((mid+1,end))


def database_path():
    configured=os.environ.get('POCKET_REGION_SCENERY')
    folder=Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')
    full=Path(configured) if configured else folder/'pocket/rainier-walk/puget-sound-scenery.sqlite'
    return full if full.is_file() else ASSETS/'neighborhoods.sqlite'


@lru_cache(maxsize=1)
def airport_road_index():
    from pnw.seattle_places import street_lines
    cells={}
    for _,_,points,width,_ in street_lines('airports'):
        if len(points)<2:continue
        xs,zs=zip(*points)
        road=(points,width)
        for tx in range(math.floor(min(xs)/512),math.floor(max(xs)/512)+1):
            for tz in range(math.floor(min(zs)/512),math.floor(max(zs)/512)+1):
                cells.setdefault((tx,tz),[]).append(road)
    return cells


@lru_cache(maxsize=16)
def airport_road_quads(tx,tz):
    # Keep the original 16 m subdivision and midpoint ownership at seams.
    quads=[]
    for points,width in airport_road_index().get((tx,tz),()):
        for (x,z),(ex,ez) in zip(points,points[1:]):
            if (max(x,ex)<tx*512 or min(x,ex)>=(tx+1)*512 or
                max(z,ez)<tz*512 or min(z,ez)>=(tz+1)*512):continue
            length=math.hypot(ex-x,ez-z)
            if length<.1:continue
            side_x=(ez-z)*width/length
            side_z=(x-ex)*width/length
            count=math.ceil(length/16)
            for i in range(count):
                a,b=i/count,(i+1)/count
                ax,az=x+a*(ex-x),z+a*(ez-z)
                bx,bz=x+b*(ex-x),z+b*(ez-z)
                if math.floor((ax+bx)/1024)==tx and math.floor((az+bz)/1024)==tz:
                    quads.append(((ax-side_x,az-side_z),(bx-side_x,bz-side_z),
                                  (bx+side_x,bz+side_z),(ax+side_x,az+side_z)))
    return tuple(quads)


class Footprint(list):
    """Keep the optional map identity with an already cached perimeter."""
    __slots__=('source',)


@lru_cache(maxsize=16)
def district_features(path,revision,tx,tz):
    # A three-by-three street view shares six cells with the next one.
    # Cache source rows only. Elevations and occupancy still belong to the
    # current snapshot. Do not retain a worker's SQLite connection.
    from contextlib import closing
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute("""SELECT rowid,model,data FROM features WHERE tx=? AND tz=?
            AND model IN ('tree','building','garage','house','signal','garden','farm_site')
            ORDER BY rowid""",(tx,tz))
        def decode(kind,blob):
            row=json.loads(zlib.decompress(blob))
            if kind in ('building','garage','house'):
                # Immutable point tuples are untracked after a young collection.
                row[1]=tuple(map(tuple,row[1]))
            return row
        return tuple((rowid,kind,row) for rowid,kind,blob in rows
                     for row in (decode(kind,blob),)
                     if kind not in ('building','garage','house') or structure(row)!='no')


@lru_cache(maxsize=64)
def building_outlines(path,revision,tx,tz):
    from contextlib import closing
    rings=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        for blob, in db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model IN ('house','building','garage')",(tx,tz)):
            row=json.loads(zlib.decompress(blob))
            if structure(row) in ('no','ship'):continue
            _,ring,cx,cz,*_=row
            points=Footprint(((cx+u)/10,(cz+v)/10) for u,v in ring)
            points.source=row[-1].get('osm') if isinstance(row[-1],dict) else None
            if not points:continue
            xs,zs=zip(*points)
            rings.append((min(xs),max(xs),min(zs),max(zs),points))
    return rings


@lru_cache(maxsize=512)
def nearby_outlines(path,revision,i,j):
    # Footprints are filed by centroid. Include neighbours across scene seams.
    left,bottom=i*64,j*64
    tx,tz=i//8,j//8
    return tuple((l,r,b,t,ring) for u in range(tx-1,tx+2) for v in range(tz-1,tz+2)
                 for l,r,b,t,ring in building_outlines(path,revision,u,v)
                 if l<=left+64 and r>=left and b<=bottom+64 and t>=bottom)


@lru_cache(maxsize=512)
def under_building(path,revision,start,end):
    i,j=math.floor((start[0]+end[0])/128),math.floor((start[1]+end[1])/128)
    for a,b in building_passages(path,revision).get((i,j),()):
        if ((math.dist(a,start)<=.3 and math.dist(b,end)<=.3) or
                (math.dist(a,end)<=.3 and math.dist(b,start)<=.3)):
            return any(through_walls(points,a,b) for *_,points in nearby_outlines(path,revision,i,j))
    return False


def inside_building(path,revision,x,z):
    for l,r,b,t,ring in nearby_outlines(path,revision,math.floor(x/64),math.floor(z/64)):
        if l<=x<=r and b<=z<=t and sum((v>z)!=(d>z) and x<a+(c-a)*(z-v)/(d-v)
                for (a,v),(c,d) in zip(ring,ring[1:]+ring[:1]))%2:return True
    return False


@lru_cache(maxsize=64)
def outdoor_position(path,x,z):
    """Find the nearest clear frontage when a visit coordinate lies indoors."""
    revision=path.stat().st_mtime_ns
    def occupied(px,pz):return inside_building(path,revision,px,pz)
    rings=[ring for u in range(math.floor(x/512)-1,math.floor(x/512)+2)
           for v in range(math.floor(z/512)-1,math.floor(z/512)+2)
           for l,r,b,t,ring in building_outlines(path,revision,u,v) if l-80<x<r+80 and b-80<z<t+80]
    if not occupied(x,z):return x,z
    candidates=[]
    for ring in rings:
        for (a,b),(c,d) in zip(ring,ring[1:]+ring[:1]):
            dx,dz=c-a,d-b
            length=math.hypot(dx,dz)
            if length<.01:continue
            t=max(0.,min(1.,((x-a)*dx+(z-b)*dz)/length**2))
            for side in (-1.5,1.5):
                u,v=a+t*dx+side*dz/length,b+t*dz-side*dx/length
                candidates.append((math.hypot(u-x,v-z),u,v))
    return next(((u,v) for _,u,v in sorted(candidates) if not occupied(u,v)),(x,z))


def mesh_writer(mesh):
    pack_triangle=Struct('=21f').pack
    pack_quad=Struct('=42f').pack
    pack_vertex=Struct('=7f').pack
    def face(vertices,color,material):
        if isinstance(material,tuple):
            a,b,c,d,e,f=vertices
            i,j,k,l,m,n=material
            mesh.frombytes(pack_quad(*a,*color,i,*b,*color,j,*c,*color,k,
                                     *d,*color,l,*e,*color,m,*f,*color,n))
            return
        tint=(*color,material)
        if isinstance(vertices,(tuple,list)) and len(vertices)==3:
            a,b,c=vertices
            mesh.frombytes(pack_triangle(*a,*tint,*b,*tint,*c,*tint))
        elif isinstance(vertices,(tuple,list)) and len(vertices)==6:
            a,b,c,d,e,f=vertices
            if material==FLIGHT_PAINT:
                # Deck quads run down the left edge and back on the right.
                # The central third is painted, even as the deck tapers.
                left,right=(.5-3*.075,*tint[1:]),(.5+3*.075,*tint[1:])
                mesh.frombytes(pack_quad(*a,*left,*b,*left,*c,*right,*d,*left,*e,*right,*f,*right))
            else:
                mesh.frombytes(pack_quad(*a,*tint,*b,*tint,*c,*tint,*d,*tint,*e,*tint,*f,*tint))
        else:
            mesh.frombytes(b''.join(pack_vertex(*point,*tint) for point in vertices))
    return face


def draw_ground_strip(corners,crop,ground,face,field,patches,budget):
    # Mapped grass can span an entire road cut. A quad joining its four
    # corners would bridge the cut and bury the road below the grass.
    from pnw.seattle_places import pavement_faces
    color=(.26,.32,.15) if crop else (.27,.40,.17)
    for polygon in pavement_faces(corners,field,patches):
        verts=[(u,ground(u,v)+.018,v) for u,v in polygon]
        for i in range(1,len(verts)-1):
            if budget<3:return
            face((verts[0],verts[i],verts[i+1]),color,.505)
            budget-=3


def regional_landmarks(x,z,cell,field,ground,face,mesh,bridges):
    if field is not None:
        from pnw import scenic_highways
        scenic_highways.mesh(x,z,field,ground,face,bridges)
    if abs(cell[0]-math.floor(-9702/512))<=1 and abs(cell[1]-math.floor(47670/512))<=1:
        from pnw.quad import lawn_mesh
        lawn_mesh(ground,face)
    from pnw import fremont_troll,sound_landmarks
    sound_landmarks.draw(x,z,ground,face)
    fremont_troll.append(mesh,x,z,ground,bridges)
    return service_signs(x,z,ground,face)


def bridge_faces(bridges,spans,ground,face,detail_cells=None):
    from pnw.seattle_places import bridge_mesh
    def deck_quad(points,color,material=0.):
        if material==FLIGHT_PAINT:
            # Expand across each end independently so banked, tapering
            # stripes keep their centre and grade. Three times the original
            # width gives the filter room on either side of the paint.
            points=[tuple(2*u-v for u,v in zip(p,q)) for p,q in zip(points,reversed(points))]
        a,b,c,d=points
        face((a,b,c,a,c,d),color,material)
    def pier(x,z,y,w,d,h,color,rotation):
        c,s=rotation
        ring=[(x+c*u-s*v,z+s*u+c*v) for u,v in ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))]
        for (a,b),(e,f) in zip(ring,ring[1:]+ring[:1]):
            deck_quad(((a,y,b),(e,y,f),(e,y+h,f),(a,y+h,b)),color)
    bridge_mesh(ground,deck_quad,pier,[bridges.fitted_span(span,ground) for span in spans],
                detail_cells=detail_cells,roads=bridges)


def regional_bridges(bridges,cells,nearby,ground,face,airborne):
    if bridges:
        ids=set().union(*(bridges.regional_tiles.get(key,()) for key in cells))
        footprint=set(cells)
        spans=(span for i in sorted(ids) for span in bridges.regional_spans[i]
               if (math.floor((span[3][0]+span[4][0])/1024),
                   math.floor((span[3][1]+span[4][1])/1024)) in footprint)
        bridge_faces(bridges,spans,ground,face,set(nearby) if airborne else None)
        from pnw.seattle_places import highway_signs
        def sign(points,color):
            a,b,c,d=points
            face((a,b,c,a,c,d),color,0.)
        highway_signs(bridges,cells,ground,sign)


# Leave both approaches resident while the daylight view can reach a way end.
BORE_PORTAL_RANGE=300.


class Neighborhood:
    def __init__(self,first_drive=None,*,source=None):
        self.first_drive=first_drive
        self.bore_key=self.bore_job=None
        self.bore_active=None
        self.scenery_path=(source or database_path()).resolve()
        self.db=sqlite3.connect(f'{self.scenery_path.as_uri()}?mode=ro',uri=True)
        self.planting=self.db.execute("SELECT 1 FROM sqlite_master WHERE name='planting'").fetchone()
        self.road_styles=self.db.execute("SELECT 1 FROM sqlite_master WHERE name='road_styles'").fetchone()
        self.loader=self.pending=self.pending_cell=self.pending_walk=None
        self.building_tiles=[]
        self.walking_detail=False
        self.walk_focus=None
        self.flight_radius=3
        self.flight_detail=frozenset()
        self.downstairs=False
        self.air_lead=3.
        self.air_snapshots=OrderedDict()
        self.canopy=None
        self.canopy_dirty=False
        self.flight_tile_meshes=FlightTileCache()
        self.shell_cache=None
        self.flight_tile_base=None
        self.air_cache_limit=2 if os.environ.get("POCKET_TERMUX")=="1" else 4
        self.loaded_key=None
        self.render_tiles=[]
        self.optic_tiles=OrderedDict()
        self.schedule=None
        self.drive_planner=None
        self.optic_previous={}
        self.optic_detail=None
        self.optic_job=None
        self.optic_view=None
        self.horizon_motion=None
        self.optic_revision=self.scenery_path.stat().st_mtime_ns
        self.cell=None
        self.escapes=[]
        self.utility_sites=[]
        self.wires=[]
        self.service_links=[]
        self.premises=[]
        self.solar_lamps=set()
        self.entries=[]
        self.home=None
        self.doors=[]
        self.counters=[]
        from pnw.park_wildlife import Encounters
        self.encounters=Encounters()
        self.wildlife=[]
        self.room=None
        self.places=[]
        self.lamps=[]
        self.signals=[]
        self.parking={}
        self.foot_routes=()

    def close(self):
        if self.schedule:self.schedule.close()
        if self.drive_planner:self.drive_planner.shutdown(wait=False,cancel_futures=True)
        if self.pending:self.obsolete.set()
        if self.bore_job:self.bore_job.cancel()
        if self.canopy:self.canopy.close()
        if self.optic_job:self.optic_job.cancel()
        if self.loader:
            self.loader.shutdown(wait=False,cancel_futures=True)
        self.db.close()

    def horizon(self,yaw,aspect,ground,altitude,speed,high):
        # Only lightweight roof and window shells extend past the simulation.
        # Keep two slots free for edits. Ground and aircraft meshes cover
        # different squares, including the small first frame of a flight.
        if not self.cell:return []
        radius=self.flight_radius if self.cell[2] else 2
        if self.cell[2] and radius==1:
            # During the initial 3x3 -> 7x7 expansion the worker already
            # stages complete GPU districts. Reveal the outer districts on
            # this same survey without replacing the local collision mesh.
            if not high or not self.pending or self.obsolete.is_set():return []
            cx,cz=self.cell[:2]
            ready=self.building_tiles
            detail=getattr(ground,'cell_detail',None)
            visible=[]
            for tile in tuple(ready):
                tx,tz=tile.district
                if not 1<max(abs(tx-cx),abs(tz-cz))<=3:continue
                # A changed relief tile near the plane need not affect
                # every outlying district. Check each against the live DEM.
                if detail and isinstance(ready,FlightProgress):
                    radius,surface=ready.surveys[tile.serial]
                    if detail(tx,tz,radius)[1]!=surface:continue
                elif self.pending_key!=self.loaded_key:continue
                visible.append(tile)
            return visible
        # Braking and shifting around a speed threshold used to evict
        # visible blocks only to request them again a few frames later.
        # Retain this cell's lookahead until we enter the next square.
        if self.horizon_motion and self.horizon_motion[0]==self.cell:
            speed=max(speed,self.horizon_motion[1])
        self.horizon_motion=self.cell,speed
        slots=min(96,flight_cache_limits().gpu_slots-12)-len(self.render_tiles)
        budget=min(slots, (16 if high else 6)+min(18,int(altitude/3))+min(12,int(speed/3)))
        if os.environ.get('POCKET_TERMUX')=='1':budget=min(budget,12)
        if budget<=0:return []
        return self.sightline(yaw,1.,aspect,ground,radius,budget,min(6,int(speed/8)))

    def sightline(self,yaw,zoom,aspect,ground,radius=2,limit=48,lead=0):
        from concurrent.futures import ThreadPoolExecutor
        cx,cz=self.cell[:2]
        cells=sightline_cells(cx,cz,round(yaw/math.tau*64)%64,zoom,round(aspect,1),radius,limit,lead)
        path,revision=self.scenery_path,self.optic_revision
        if self.optic_view!=(cells,ground):
            detail=getattr(ground,'cell_detail',None)
            self.optic_keys=[(tx,tz,detail(tx,tz,768)[1] if detail else ground) for tx,tz in cells]
            self.optic_view=cells,ground
            # A turn can demote a detailed district before its skyline
            # has been built. Keep that exact mesh until its replacement
            # arrives, including across small changes in bearing.
            requested=set(cells)
            previous={k[:2]:tile for k,tile in self.optic_tiles.items() if k[:2] in requested}
            previous.update((k,t) for k,t in self.optic_previous.items() if k in requested)
            if self.optic_detail is not self.render_tiles:
                previous.update((t.district,t) for t in self.optic_detail or () if t.district in requested)
            self.optic_previous=previous
        self.optic_detail=self.render_tiles
        if self.optic_job and self.optic_job.done():
            self.optic_tiles[self.optic_key]=self.optic_job.result()
            self.optic_job=None
            if len(self.optic_tiles)>72:self.optic_tiles.popitem(last=False)
        tiles=[]
        for key in self.optic_keys:
            tx,tz,_=key
            if key in self.optic_tiles:
                tile=self.optic_tiles[key]
                self.optic_previous.pop((tx,tz),None)
                self.optic_tiles.move_to_end(key)
                if tile:tiles.append(tile)
            else:
                # Keep the last silhouette for the same district until a
                # changed elevation survey can replace it in one handoff.
                old=self.optic_previous.get((tx,tz))
                if old:tiles.append(old)
                if self.optic_job is not None:continue
                # One short task can queue behind the active street build.
                # A continuous run of prefetches must not starve the skyline.
                if self.loader is None:self.loader=ThreadPoolExecutor(max_workers=1)
                self.optic_key=key
                self.optic_job=self.loader.submit(sightline_tile,path,revision,tx,tz,ground)
        return tiles

    @staticmethod
    def prepare_drive(x,z,ground,field,bridges,airborne=False,obsolete=None,tile_meshes=None,flight_radius=3,retained_detail=(),*,walk=None,ready=None):
        from pnw.street_furniture import fence_colliders
        from pnw.vehicle_impact import StreetObstacles
        staging=Neighborhood(source=walk[0] if walk else getattr(field,'scenery_path',None))
        try:
            if airborne and tile_meshes is not None:
                mesh=staging.flight_cells(x,z,ground,field,bridges,obsolete,tile_meshes,flight_radius,retained_detail,ready=ready)
            else:
                staging.shell_cache=tile_meshes if tile_meshes is not None else staging.flight_tile_meshes
                mesh=staging.update(x,z,ground,airborne=airborne,field=field,bridges=bridges,
                                    obsolete=obsolete,on_foot=bool(walk),target=walk[1:] if walk else None)
            if mesh is None or (obsolete and obsolete.is_set()):return None
            if airborne and tile_meshes is not None:
                from pnw import foot_traffic
                staging.foot_routes=foot_traffic.neighborhood_routes(staging.scenery_path,*staging.cell[:2])
            walls=StreetObstacles(mesh,len(mesh)//7,streamed=True)
            fence_colliders(x,z,ground,walls)
            for tile in staging.render_tiles:
                if tile.obstacles is None:tile.obstacles=StreetObstacles(tile,len(tile)//7,streamed=True)
                walls.include(tile.obstacles)
            if not airborne:staging.render_tiles.extend(mesh.split_buildings(tile_meshes))
            state={k:getattr(staging,k) for k in ('loaded_key','cell','walk_focus','escapes','doors','entries','home','counters','room','places','signals','lamps','utility_sites','wires','service_links','premises','solar_lamps','parking','wildlife','foot_routes','render_tiles')}
            state.update(flight_radius=flight_radius,flight_detail=staging.flight_detail,walking_detail=staging.walking_detail)
            return mesh,walls,state
        finally:staging.close()

    def cancel_pending(self):
        if self.pending:
            self.obsolete.set()
            self.pending.cancel()
        self.pending=self.pending_walk=None
        self.building_tiles=[]

    def walk(self,x,z,ground,field,bridges,*,destination=None):
        """Keep geometry, collision and shop state live until a matching swap."""
        from concurrent.futures import ThreadPoolExecutor
        cell,room=self.walk_target(x,z,destination)
        detail=getattr(ground,'cell_detail',None)
        key=cell,detail(*cell[:2])[1] if detail else ()
        first,self.first_drive=self.first_drive,None
        if first and first[2].get('walking_detail') and first[2]['loaded_key']==key:
            mesh,walls,state=first
            self.__dict__.update(state)
            return mesh,walls
        if not self.cell:
            mesh=self.update(x,z,ground,field=field,on_foot=True,bridges=bridges)
            self.render_tiles=mesh.split_buildings(None,lights_only=True)
            return mesh,None
        if self.pending and self.pending_walk!=(key,room):
            self.cancel_pending()
        if self.walking_detail and self.current_walk(x,z,key,room):
            return None,None
        if self.pending:
            if not self.pending.done():return None,None
            snapshot=self.pending.result()
            self.pending=self.pending_walk=None
            if snapshot:
                mesh,walls,state=snapshot
                self.__dict__.update(state)
                return mesh,walls
        if not self.loader:self.loader=ThreadPoolExecutor(max_workers=1,thread_name_prefix='city-scenery')
        self.pending_walk=key,room
        self.obsolete=Event()
        self.pending=self.loader.submit(self.prepare_drive,x,z,ground,field,bridges,
                                        obsolete=self.obsolete,walk=(self.scenery_path,cell,room))
        return None,None

    def upcoming_tiles(self):
        # A worker appends complete meshes to its own list. Never wait for
        # the remaining districts or expose partial collision data.
        if self.pending and self.building_tiles and not self.obsolete.is_set():
            return tuple(self.building_tiles)
        if self.pending and self.pending.done() and not self.pending.cancelled():
            result=self.pending.result()
            if result:return result[2].get('render_tiles',())
        if self.air_snapshots:
            key=next(reversed(self.air_snapshots))
            if key!=self.loaded_key:return self.air_snapshots[key][2]['render_tiles']
        return ()

    def refresh_canopy(self,key):
        from pnw import habitats,worldcover
        from pnw.canopy import overlaps
        # Missing samples are cached too. Invalidate only meshes that can
        # see the new block, leaving the current GPU tiles up until replaced.
        worldcover.raster.cache_clear()
        worldcover.trees.cache_clear()
        habitats.sample_tile.cache_clear()
        cache=self.flight_tile_meshes
        for item in cache.keys() | cache.resident.keys():
            if overlaps(item[2:4],key,0):
                cache.resident.pop(item,None)
                old=cache.pop(item,None)
                if old:cache.bytes-=len(old.mesh)*old.mesh.itemsize
        for snapshot in list(self.air_snapshots):
            if overlaps(snapshot[0],key,3*512):del self.air_snapshots[snapshot]
        if self.cell and overlaps(self.cell,key,3*512):self.canopy_dirty=True

    def street_rate(self,x,z,rate,speed=0.):
        # The resident 3x3 detail square ends 768 m from its centre.
        # Shed fast-forward before exhausting the last half cell, giving
        # the worker time to finish instead of cancelling every snapshot.
        if rate<=1. or not self.cell or self.cell[2] or self.bore_active:return rate
        ramp=headroom=160.
        if self.pending:
            gap=max(abs(x-(self.cell[0]+.5)*512),abs(z-(self.cell[1]+.5)*512))
            # Reserve six seconds of ordinary travel at highway speed.
            reserve=min(256.,max(96.,abs(speed)*6.))
            headroom=min(ramp,768.-reserve-gap)
        # The DEM and street mesh have independent centres and workers.
        # Even a current street cell can be approaching the 80 m blend
        # into coarse terrain. Ease out of fast-forward if the displayed
        # driving survey is still resident past its handoff boundary.
        key=getattr(self,'loaded_key',None)
        for rank,cx,cz,half,revision in key[1] if key else ():
            # Elevation.cell_detail orders fine and medium before imagery.
            if rank>-109:break
            if rank!=-109 or revision is None:continue
            from pnw.stream_ground import DRIVE_WIDTH,MEDIUM_WIDTH,window_reach
            width=2*half
            if width in (DRIVE_WIDTH,MEDIUM_WIDTH):
                overrun=max(abs(x-cx),abs(z-cz))-window_reach(width)
                headroom=min(headroom,ramp-overrun)
            break
        if headroom>=ramp:return rate
        return 1.+(rate-1.)*max(0.,headroom/ramp)

    def drive(self,x,z,heading,speed,ground,field,bridges,airborne=False,*,stream_canopy=False,pilot=None):
        from concurrent.futures import ThreadPoolExecutor
        if self.pending_walk:self.cancel_pending()
        # Publish a complete visual and collision snapshot together. Keep the
        # occupied neighborhood resident while the adjacent one is preparing.
        sn,cs=math.sin(heading),math.cos(heading)
        def ahead(seconds):
            lead=max(-460.,min(460.,speed*seconds))
            return x+sn*lead,z+cs*lead
        def tile_at(p):
            if airborne and self.cell and self.cell[2]:
                # Airborne meshes cover seven cells across, with detailed roads
                # in the middle three. Keep the mesh across small border turns.
                cx,cz=self.cell[:2]
                if max(abs(p[0]-(cx+.5)*512),abs(p[1]-(cz+.5)*512))<=384:
                    return self.cell
            return math.floor(p[0]/512),math.floor(p[1]/512),airborne
        detail=getattr(ground,'cell_detail',None)
        def mesh_key(cell):
            return cell,detail(*cell[:2])[1] if detail else ()
        here=tile_at((x,z))
        if not airborne:upcoming=next_street(x,z,sn*speed,cs*speed,pilot)
        result=None,None
        first,self.first_drive=self.first_drive,None
        if first and not first[2].get('walking_detail') and first[2]['loaded_key']==mesh_key(here):
            mesh,walls,state=first
            self.__dict__.update(state)
            result=mesh,walls
        elif not airborne and not self.cell:
            # Only the initial spawn can lack a complete snapshot. After a jump
            # cancel the obsolete prefetch and build the new cell off-thread.
            mesh=self.update(x,z,ground,field=field,bridges=bridges)
            self.render_tiles=mesh.split_buildings(None,lights_only=True)
            result=mesh,None
        # The inner three by three cells contain the detailed roads and
        # collision mesh. A fast driver can cross the requested cell before
        # its worker finishes. Keep that work if it still covers the car
        # and improves on the resident mesh. Otherwise a succession of
        # cancellations can also pin the previous elevation survey.
        def street_overlap():
            if airborne or self.pending_cell[2] or self.cell==here:return False
            def distance(cell):
                return max(abs(x-(cell[0]+.5)*512),abs(z-(cell[1]+.5)*512))
            gap=distance(self.pending_cell)
            # A survey rebuild of the resident cell is also progress. If
            # we cross the boundary before it finishes, cancelling that
            # work pins both terrain and collisions to the old survey.
            refresh=self.pending_cell==self.cell and self.pending_key!=self.loaded_key
            return gap<768. and (refresh or not self.cell or gap<distance(self.cell))
        overlap=self.pending and self.pending_cell!=here and street_overlap()
        if self.pending and not airborne and self.pending_cell!=here and self.cell!=here and not overlap:
            self.obsolete.set()
            if self.pending.cancel():self.pending=None
        if self.pending and self.pending_key!=mesh_key(self.pending_cell):
            self.obsolete.set()
            if self.pending.cancel():self.pending=None
        future=self.pending
        if future and future.done():
            snapshot=future.result()
            if snapshot is not None and snapshot[2].get('flight_radius')==1:
                # The first nine cells already cover the aircraft. Publish them
                # while the same worker fills in the outer ring from its cache.
                cell=self.pending_cell
                if airborne and self.pending_key==mesh_key(cell) and max(abs(x-(cell[0]+.5)*512),abs(z-(cell[1]+.5)*512))<768:
                    mesh,walls,state=snapshot
                    self.__dict__.update(state)
                    self.loaded_key=self.pending_key
                    result=mesh,walls
            elif snapshot is not None and self.pending_cell[2] and self.keeps_flight_detail(snapshot[2]):
                seconds=time.monotonic()-self.submitted_at
                self.air_lead=max(1.,min(8.,max(self.air_lead*.8,seconds*1.5)))
                self.air_snapshots[self.pending_key]=snapshot
                if len(self.air_snapshots)>self.air_cache_limit:
                    self.air_snapshots.popitem(last=False)
            elif snapshot is not None and not self.pending_cell[2] and self.pending_key==mesh_key(self.pending_cell):
                if self.pending_cell==here or overlap:
                    mesh,walls,state=snapshot
                    self.__dict__.update(state)
                    self.loaded_key=self.pending_key
                    result=mesh,walls
                elif self.cell==here and self.loaded_key==mesh_key(here) and tile_at(upcoming) in (here,self.pending_cell):
                    # Braking at a light shortens the prediction to zero.
                    # Retain the one ready snapshot until we turn or use it.
                    return result
            self.pending=None
            self.building_tiles=[]
        if airborne and stream_canopy and not self.pending:
            from pnw.canopy import FlightCanopy
            if self.canopy is None:self.canopy=FlightCanopy()
            changed=self.canopy.update(x,z)
            if changed:self.refresh_canopy(changed)
        current_key=mesh_key(here)
        if airborne and current_key not in self.air_snapshots:
            # The plane can pass the requested cell before its mesh is ready.
            # Use a closer, current-survey neighbor while the exact cell builds.
            def distance(cell):
                cx,cz=cell[:2]
                return max(abs(x-(cx+.5)*512),abs(z-(cz+.5)*512))
            reach=768.
            if self.cell and self.loaded_key==mesh_key(self.cell):
                reach=min(reach,distance(self.cell)-128.)
            for cached_cell,signature in reversed(self.air_snapshots):
                delta=distance(cached_cell)
                if delta<reach and (cached_cell,signature)==mesh_key(cached_cell):
                    current_key=(cached_cell,signature)
                    reach=delta
        if airborne and current_key in self.air_snapshots and (self.loaded_key!=current_key or self.flight_radius==1 or self.canopy_dirty):
            mesh,walls,state=self.air_snapshots[current_key]
            self.air_snapshots.move_to_end(current_key)
            self.__dict__.update(state)
            self.loaded_key=current_key
            self.canopy_dirty=False
            # A cached view from the first lap can predate a nearby street's
            # promotion. Keep the current detail on the return leg as well.
            for saved,(_,_,other) in list(self.air_snapshots.items()):
                if not self.keeps_flight_detail(other):del self.air_snapshots[saved]
            result=mesh,walls
        if self.pending:return result
        if airborne:aim=ahead(self.air_lead)
        else:aim=upcoming
        key=tile_at(aim)
        expand=airborne and (self.flight_radius==1 or self.canopy_dirty)
        # Preserve the resident survey key until the paired geometry and
        # collision data arrive, even when boarding in the same cell.
        replace=expand or self.walking_detail
        if replace or self.loaded_key!=mesh_key(here):
            # When already a cell behind, building the tail of a nearly
            # traversed cell wastes another whole worker cycle. The next
            # square covers this one too. Only skip ahead when it improves
            # the distance to the closest edge and still includes the
            # current street. A completed prefetch must not trigger an
            # immediate return to the previous cell.
            def gap(cell):
                return max(abs(x-(cell[0]+.5)*512),abs(z-(cell[1]+.5)*512))
            catch_up=(not airborne and not replace and self.cell and not self.cell[2]
                      and self.cell!=here and key!=here and gap(key)<384.
                      and (key==self.cell or gap(key)<gap(self.cell)))
            if not catch_up:aim,key=(x,z),here
        if replace or mesh_key(key)!=self.loaded_key:
            self.pending_key=mesh_key(key)
            if airborne and self.pending_key in self.air_snapshots:return result
            if not self.loader:self.loader=ThreadPoolExecutor(max_workers=1,thread_name_prefix='city-scenery')
            if airborne:aim=((key[0]+.5)*512,(key[1]+.5)*512)
            self.pending_cell=key
            self.submitted_at=time.monotonic()
            self.obsolete=Event()
            if field is not self.flight_tile_base:
                self.flight_tile_base=field
                self.flight_tile_meshes=FlightTileCache()
            radius=1 if airborne and (not self.cell or not self.cell[2]) else 3
            self.building_tiles=FlightProgress() if airborne else []
            self.pending=self.loader.submit(partial(self.prepare_drive,ready=self.building_tiles),
                    *aim,ground,field,bridges,airborne,self.obsolete,self.flight_tile_meshes,radius,self.flight_detail)
        return result

    @staticmethod
    def prepare_bore(deck,ground,bridges):
        from pnw.vehicle_impact import StreetObstacles
        mesh=array('f')
        bridge_faces(bridges,bridges.regional_spans[deck],lru_cache(maxsize=2048)(ground),mesh_writer(mesh))
        return mesh,StreetObstacles(mesh,len(mesh)//7)

    def tunnel_interior(self,x,z,deck,ground,bridges,enclosed):
        """Prepare the occupied bore once, keeping the current scene until it is ready."""
        from concurrent.futures import ThreadPoolExecutor
        key=(deck,ground)
        if self.bore_key!=key:
            if self.bore_job:self.bore_job.cancel()
            if not self.loader:self.loader=ThreadPoolExecutor(max_workers=1,thread_name_prefix='city-scenery')
            self.bore_key=key
            self.bore_job=self.loader.submit(self.prepare_bore,deck,ground,bridges)
        if not enclosed or not self.bore_job.done():return None
        # Keep the approach streaming path asynchronous at the far end. The
        # invalid exterior key forces a fresh mesh even after a U-turn.
        self.cell=(math.floor(x/512),math.floor(z/512),False)
        if self.bore_active==key:return (None,None)
        self.bore_active=key
        self.room=None
        self.utility_sites=[]
        self.wires=[]
        self.service_links=[]
        self.premises=[]
        self.solar_lamps=set()
        self.entries=[]
        self.home=None
        self.doors=[]
        self.counters=[]
        self.escapes=[]
        self.places=[]
        self.foot_routes=()
        self.wildlife=[]
        self.parking={}
        self.lamps=[]
        self.signals=[]
        self.loaded_key=None
        if self.pending:self.obsolete.set()
        self.render_tiles=[]
        return self.bore_job.result()

    def keeps_flight_detail(self,state):
        cx,cz,_=state['cell']
        detail=state.get('flight_detail',())
        return all(tile in detail or abs(tile[0]-cx)>2 or abs(tile[1]-cz)>2 for tile in self.flight_detail)

    def flight_cells(self,x,z,ground,field,bridges,obsolete,cache,rings=3,retained_detail=(),*,ready=None):
        cx,cz=math.floor(x/512),math.floor(z/512)
        path=self.scenery_path
        revision=path.stat().st_mtime_ns
        def signature(tx,tz,radius):
            return ground.cell_detail(tx,tz,radius)[1] if hasattr(ground,'cell_detail') else ()
        tiles=[]
        names=('places','signals','lamps','doors','wildlife','solar_lamps')
        combined={name:[] for name in names}
        parking={}
        cells=[(cx+i,cz+j) for i in range(-rings,rings+1) for j in range(-rings,rings+1)]
        # Fill the next ring before the distant corners at takeoff.
        cells.sort(key=lambda p:max(abs(p[0]-cx),abs(p[1]-cz)))
        resident={}
        self.flight_detail=frozenset((tx,tz) for tx,tz in cells
            if max(abs(cx-tx),abs(cz-tz))<=1 or
            ((tx,tz) in retained_detail and max(abs(cx-tx),abs(cz-tz))<=2))
        for tx,tz in cells:
            if obsolete and obsolete.is_set():return None
            local=(tx,tz) in self.flight_detail
            key=(path,revision,tx,tz,local)
            entry=cache.resident.get(key) or cache.get(key)
            if entry is None or signature(tx,tz,entry.radius)!=entry.surface:
                # Include long outlines and wires reaching outside the cell in
                # its invalidation bounds. Pavement also depends on cut lines.
                radius=512
                u,v=(tx+.5)*512,(tz+.5)*512
                def sample(a,b):
                    nonlocal radius
                    radius=max(radius,abs(a-u),abs(b-v))
                    return ground(a,b)
                if hasattr(ground,'cell_detail'):sample.cell_detail=ground.cell_detail
                # Keep the real DEM available to the native pavement batcher.
                # The tracking closure is still used for scalar seam clipping.
                sample.pavement_surface=ground
                self.loaded_key=None
                mesh=self.update(u,v,sample,True,field,bridges=bridges,obsolete=obsolete,flight_local=local)
                if mesh is None:return None
                flight_lights(mesh,path,revision,tx,tz,sample,pavement=True)
                entry=FlightCell(cache.intern(memoryview(mesh)),radius,signature(tx,tz,radius),
                                 {name:getattr(self,name) for name in names},self.parking)
                cache.remember(key,entry)
            elif key in cache:
                cache.move_to_end(key)
            resident[key]=entry
            if entry.mesh:
                entry.mesh.district=tx,tz
                tiles.append(entry.mesh)
                if isinstance(ready,FlightProgress):
                    ready.surveys[entry.mesh.serial]=entry.radius,entry.surface
                if ready is not None:ready.append(entry.mesh)
            for name in names:combined[name].extend(entry.features[name])
            parking.update(entry.parking)
        cache.resident=resident
        mesh=array('f')
        face=mesh_writer(mesh)
        regional_landmarks(x,z,(cx,cz),field,ground,face,mesh,bridges)
        from pnw.terrain_seams import join
        join(ground,x,z,face)
        nearby=self.flight_detail
        regional_bridges(bridges,cells,nearby,ground,face,True)
        self.render_tiles=tiles
        combined["solar_lamps"]=set(combined["solar_lamps"])
        self.__dict__.update(combined)
        self.parking=parking
        self.cell=(cx,cz,True)
        return mesh

    def current_walk(self,x,z,key,room):
        # If only the nearest houses fit the mesh, refresh the set while
        # crossing a block instead of waiting for the next 512 m tile.
        return (self.loaded_key==key and (self.home or self.room)==room and
                (not self.walk_focus or math.dist(self.walk_focus,(x,z))<32))

    def walk_target(self,x,z,destination=None):
        cell=(math.floor(x/512),math.floor(z/512),False)
        if self.walking_detail and self.cell and not self.cell[2]:
            cx,cz=self.cell[:2]
            if max(abs(x-(cx+.5)*512),abs(z-(cz+.5)*512))<288:
                cell=self.cell
        # Keep the room resident until the walker has left its storefront.
        if self.room and self.room.contains(x,z):return cell,self.room
        if self.home and self.home.contains(x,z):return cell,self.home
        def distance(door):
            if isinstance(door,Entry):return door.distance(x,z)
            return math.hypot(door.x-x,door.z-z)
        room=min((*self.doors,*self.entries),key=distance,default=None)
        # Start fitting a mission interior before reaching the door. Don't
        # evict a room in use or replace the entrance directly underfoot.
        if destination and (not room or distance(room)>2.5) and distance(destination)<22:
            if destination in self.doors or destination in self.entries:return cell,destination
        # Keep the current frontage across small changes in the nearest door.
        resident=self.home or self.room
        if resident and distance(resident)<9 and (not room or distance(room)+1.5>distance(resident)):
            return cell,resident
        return cell,room if room and distance(room)<7 else None

    def update(self,x,z,ground,airborne=False,field=None,on_foot=False,bridges=None,obsolete=None,flight_local=None,target=None):
        if on_foot:cell,room=target or self.walk_target(x,z)
        else:cell,room=(math.floor(x/512),math.floor(z/512),airborne),None
        detail=getattr(ground,'cell_detail',None)
        patches,signature=detail(*cell[:2]) if detail else (getattr(ground,'patches',()),())
        key=(cell,signature)
        if on_foot==self.walking_detail and self.current_walk(x,z,key,room):return None
        self.walk_focus=None
        visit=room if isinstance(room,Entry) else None
        if visit:room=None
        self.walking_detail=on_foot
        self.loaded_key=key
        # Road and building faces share corners. Scope the height cache to this
        # mesh so the next survey revision always starts from fresh samples.
        elevation=ground
        ground=lru_cache(maxsize=1024)(ground)
        self.room=None
        self.escapes=[]
        self.utility_sites=[]
        self.wires=[]
        self.service_links=[]
        self.premises=[]
        self.solar_lamps=set()
        self.entries=[]
        self.home=None
        self.doors=[]
        self.counters=[]
        self.cell=cell
        self.render_tiles=[]
        mesh=StreetMesh();self.places=[];self.signals=[];self.lamps=[];self.parking={}
        face=mesh_writer(mesh)
        if flight_local is None:
            services=regional_landmarks(x,z,cell,field,ground,face,mesh,bridges)
        else:
            services=service_signs(x,z,ground,None) if flight_local else ()
        if not airborne:
            from pnw.street_furniture import mesh as furniture_mesh
            furniture_mesh(x,z,ground,face,field)
        # Low perennial crops occupy the mapped planting beds. Their small
        # crowns share a draw buffer with the rest of the neighborhood.
        if flight_local is None:
            radius=3 if airborne else 2
            cells=sorted(((cell[0]+dx,cell[1]+dz) for dx in range(-radius,radius+1)
                          for dz in range(-radius,radius+1)),
                         key=lambda ij:math.hypot(x-(ij[0]+.5)*512,z-(ij[1]+.5)*512))
            nearby=[ij for ij in cells if max(abs(ij[0]-cell[0]),abs(ij[1]-cell[1]))<=1]
        else:
            cells=[cell[:2]]
            nearby=cells if flight_local else []
        from pnw.waterways import draw_channel
        wet=set()
        from pnw import valley_link
        if flight_local is None:
            valley_link.draw(cell,ground,face,wet)
        for tx,tz in sorted(nearby,key=lambda ij:math.dist(ij,cell[:2])):
            for blob, in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='waterway'",(tx,tz)):
                if len(mesh)//7>=18000:break
                for a,b in json.loads(zlib.decompress(blob)):
                    if len(mesh)//7>=18000:break
                    draw_channel(a,b,ground,face,wet)
        for tx,tz in nearby:
            for blob, in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='ground_cover'",(tx,tz)):
                for crop,lo,hi,a,b,c,d in json.loads(zlib.decompress(blob)):
                    if len(mesh)//7>=18000:break
                    if crop==2:
                        pts=[(u,ground(u,v)+.08,v) for u,v in ((a,lo),(b,lo),(d,hi),(c,hi))]
                        face((pts[0],pts[1],pts[2],pts[0],pts[2],pts[3]),(.12,.32,.39),.192)
                        continue
                    draw_ground_strip([(a,lo),(b,lo),(d,hi),(c,hi)],crop,ground,face,field,patches,
                                      18000-len(mesh)//7)
            for blob, in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='berry_field'",(tx,tz)):
                points=json.loads(zlib.decompress(blob))
                stride=max(1,math.ceil(len(points)/320))
                for u,v in points[::stride]:
                    y=ground(u,v)
                    seed=(u*73^v*19)&255
                    r=1.2+seed/650
                    tip=(u+.18,y+1.15+seed/540,v)
                    ring=((u-r,y+.32,v),(u,y+.26,v+r),(u+r,y+.38,v),(u,y+.30,v-r))
                    for a,b in zip(ring,ring[1:]+ring[:1]):face((a,b,tip),(.20,.34+seed/2200,.17),.515)
        from pnw.regional_roads import tile
        from pnw import carriageways
        from pnw.seattle_places import pavement_faces
        from pnw.utilities import draw as draw_utilities
        utility_limit=len(mesh)//7+(1200 if flight_local is not None else 10000)
        for tx,tz in cells:
            if obsolete and obsolete.is_set():return None
            if not airborne and (tx,tz) in nearby:
                for blob, in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='service_links'",(tx,tz)):
                    for (a,b),(u,v) in json.loads(zlib.decompress(blob)):
                        if abs(a+u-x*20)<7600 and abs(b+v-z*20)<7600:
                            self.service_links.append(((a/10,b/10),(u/10,v/10)))
            for blob, in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='utilities'",(tx,tz)):
                for row in json.loads(zlib.decompress(blob)):
                    if not airborne and row[0]=='wire' and math.hypot((row[1]+row[4])/2-x,(row[2]+row[5])/2-z)<520:
                        self.wires.append(((row[1],row[2]),(row[4],row[5])))
                    if len(mesh)//7>=utility_limit:continue
                    if row[0]=='pole' and (flight_local is False or math.hypot(row[1]-x,row[2]-z)>450):continue
                    if not airborne and row[0]=='pole' and math.hypot(row[1]-x,row[2]-z)<260:
                        self.utility_sites.append((row[1],row[2]))
                    draw_utilities((row,),ground,face)
        if flight_local is None:regional_bridges(bridges,cells,nearby,ground,face,airborne)
        # Keep a share of the vertex budget for individual tile silhouettes.
        # Fill omissions after drawing detail, so each building has one mesh.
        drawn=set()
        detail_limit=12000 if flight_local is not None else (180000 if airborne else 219000)
        path=self.scenery_path
        from pnw.native_geometry import Pavement
        surface=getattr(elevation,'pavement_surface',elevation)
        pavement=Pavement(mesh,face,field,surface,ground,airborne=airborne)
        # Give the flight shader room to filter a 15 cm stripe at subpixel
        # widths. Keep the ribbon inside the 24 cm motorway edge inset.
        half_paint=.23 if airborne else .075
        # Give every nearby street priority over buildings and distant pavement.
        revision=path.stat().st_mtime_ns
        # Stripes crossing a 1 m survey split into many more triangles. Never
        # let that exhaust the tile allowance for the intersection in view.
        survey=None if airborne else next(((u,v,h) for rank,u,v,h,grid in patches
                                           if rank==-110 and getattr(grid,'offsets',None)),None)
        drawn_junctions=set()
        for tx,tz in nearby+[ij for ij in cells if ij not in nearby]:
            if obsolete and obsolete.is_set():return None
            local=(tx,tz) in nearby
            start_road=len(mesh)
            road_patches=detail(tx,tz,512)[0] if flight_local is not None and detail else patches
            road_quads=list(airport_road_quads(tx,tz))
            segments=tile(path,tx,tz)
            # In flight the same outer tile should show the same streets
            # regardless of how much geometry its neighbors contributed.
            distant_roads=not local and (len(segments)>64 if airborne else len(mesh)//7>=90000)
            if not segments and not road_quads and flight_local is None:continue
            style_row=self.db.execute('SELECT data FROM road_styles WHERE tx=? AND tz=?',(tx,tz)).fetchone() if self.road_styles and (local or flight_local is False) else None
            styles=zlib.decompress(style_row[0]) if style_row else ()
            from pnw.regional_roads import stripe_layout,dash_intervals,motorway_edges,road_joints
            edge_directions=motorway_edges(path,tx,tz) if styles else {}
            joints,mouths=road_joints(path,tx,tz)
            from pnw.seattle_places import cut_edges
            recessed=cut_edges(path)
            junctions={}
            for index,(ax,az,dx,dz,l2,w) in enumerate(segments):
                if distant_roads and w<4.5:continue
                length=math.sqrt(l2)
                bx,bz=ax+dx,az+dz
                a,b=(round(ax,1),round(az,1)),(round(bx,1),round(bz,1))
                if frozenset((a,b)) in recessed:continue
                sx,sz,snx,snz,trim_a=joints[a,b]
                ex,ez,enx,enz,trim_b=joints[b,a]
                enx,enz=-enx,-enz
                if trim_a:junctions[a]=True
                if trim_b:junctions[b]=True
                paint=(len(mesh)-start_road)//7<9800
                if not paint and local and survey:
                    u,v,h=survey
                    paint=(min(ax,bx)-w<=u+h and max(ax,bx)+w>=u-h and
                           min(az,bz)-w<=v+h and max(az,bz)+w>=v-h)
                if index<len(styles) and (local or w>=4.5) and paint:
                    code=styles[index]
                    direction=edge_directions.get(index) if code&16 else None
                    run=length-trim_a-trim_b
                    for offset,edge,yellow in stripe_layout(code,direction,w):
                        solid=edge or yellow
                        if not local and not solid:continue
                        for start,end in (((0.,run),) if solid else dash_intervals(run,0.,run)):
                            corners=[]
                            for d,margin in ((start,-half_paint),(end,-half_paint),(end,half_paint),(start,half_paint)):
                                f=d/run
                                cross=(offset+margin)/w
                                corners.append((sx+(ex-sx)*f+(snx+(enx-snx)*f)*cross,
                                                sz+(ez-sz)*f+(snz+(enz-snz)*f)*cross))
                            pavement.add(corners,2 if yellow else 1,road_patches)
                    # The next segment checks its paint budget against the mesh.
                    pavement.flush()
                road_quads.append(((sx-snx,sz-snz),(ex-enx,ez-enz),(ex+enx,ez+enz),(sx+snx,sz+snz)))
            if flight_local is not None:
                # Junction centers belong to the tile containing the node, even
                # when its connecting segments are stored across the boundary.
                junctions=(p for p in mouths if (math.floor(p[0]/512),math.floor(p[1]/512))==(tx,tz))
            for p in junctions:
                if p in drawn_junctions:continue
                drawn_junctions.add(p)
                rim=[]
                for u,v,ox,oz,inset in mouths[p]:
                    rim.extend(((u-ox,v-oz),(u+ox,v+oz)))
                rim.sort(key=lambda q:math.atan2(q[1]-p[1],q[0]-p[0]))
                road_quads.extend((p,q,r) for q,r in zip(rim,rim[1:]+rim[:1]))
            for corners in road_quads:pavement.add(corners,0,road_patches)
            pavement.flush()
        def vertex_count():
            return len(mesh)//7+mesh.crown_vertices
        sidewalk_limit=min(10000,vertex_count()+6000) if flight_local is not None else min(148000,vertex_count()+54000)
        for tx,tz in nearby:
            if obsolete and obsolete.is_set():return None
            for (blob,) in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='sidewalk'",(tx,tz)):
                for corners in json.loads(zlib.decompress(blob)):
                    if vertex_count()>=sidewalk_limit:break
                    if math.hypot(corners[0][0]/10-x,corners[0][1]/10-z)>530:continue
                    pieces=sidewalk_outline(path,revision,tuple(map(tuple,corners)))
                    for piece in pieces:
                        for (a,b),(c,d) in zip(piece,piece[1:]+piece[:1]):
                            ya,yb=ground(a,b),ground(c,d)
                            face(((a,ya+.02,b),(c,yb+.02,d),(c,yb+.13,d),(a,ya+.02,b),(c,yb+.13,d),(a,ya+.13,b)),(.48,.47,.44),0.)
                    for polygon in (poly for piece in pieces for poly in pavement_faces(piece,field,patches)):
                        verts=[(u,ground(u,v)+.13,v) for u,v in polygon]
                        for i in range(1,len(verts)-1):
                            face((verts[0],verts[i],verts[i+1]),(.68,.66,.61),.260)
        if not airborne:
            from pnw.foot_traffic import draw_paths
            draw_paths(path,nearby,x,z,ground,face,min(12000,246000-vertex_count()))
            street_name_signs(nearby,x,z,ground,face,min(16000,240000-vertex_count()))
        # Reserve crowns in each occupied tile before close-up detail can
        # exhaust the mesh. A dense stand should thin across its whole area.
        from pnw import habitats, worldcover
        canopy_folder=worldcover.directory()
        woodland={}
        planting={}
        region_file=habitats.region_path()
        for tx,tz in cells:
            if obsolete and obsolete.is_set():return None
            packed=self.db.execute("SELECT tile FROM planting WHERE tx=? AND tz=?",(tx,tz)).fetchone() if self.planting else None
            tile=packed[0] if packed else habitats.sample_tile(canopy_folder,region_file,tx,tz)
            planting[tx,tz]=tile
            rows=self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='woodland'",(tx,tz))
            points=[point for (blob,) in rows for point in json.loads(zlib.decompress(blob))]
            if not points:
                if packed and any(tile[1::2]):
                    points=[(tx*512+(i%8)*64+32,tz*512+(i//8)*64+32) for i in range(64) if tile[2*i+1]==10]
                else:
                    points=worldcover.trees(canopy_folder,tx,tz)
            if not points and not packed and not any(tile[1::2]):
                points=valley_link.forest(tx,tz)
            if points:woodland[tx,tz]=points
        weights={cell_key:4 if cell_key in nearby else 1 for cell_key in woodland}
        total=sum(weights.values())
        forest_budget=min(70000 if airborne else 106000,max(0,detail_limit-18000-vertex_count()))
        if flight_local is not None:forest_budget=1700 if flight_local else 600
        for key,points in woodland.items():
            budget=forest_budget*weights[key]//total
            # Refine evenly across the stand while its crowns fit the tile budget.
            count=min(len(points),budget//(24 if key in nearby else 12))
            for n,(px,pz) in enumerate(woodland_samples(points,count)):
                distance=math.hypot(px-x,pz-z)
                seed=((px*73856093 ^ pz*19349663)>>9)&255
                site,cover=habitats.at(planting[key],px,pz)
                if cover==80:continue
                shape=habitats.crown(site,seed)
                _,h,r=shape
                if carriageways.canopy_over_road(px,pz,r,h,path,ground,bridges):continue
                if budget < (24 if shape[0] else 12):break
                y=ground(px,pz)
                detailed_tree=distance<240 and budget>=12*(count-n)+48
                if not detailed_tree and not airborne and flight_local is None:
                    budget-=mesh.add_crown(site,seed,px,y,pz,shape,face)
                else:
                    budget-=habitats.draw_crown(site,seed,px,y,pz,shape,detailed_tree,face)
        def tree_shape(row):
            px,pz=row[0]/10,row[1]/10
            tile=planting.get((math.floor(px/512),math.floor(pz/512)))
            return mapped_tree_shape(row,habitats.at(tile,px,pz)[0] if tile else 0)
        from pnw.storefronts import Frontages
        frontages=Frontages(lambda u,v:inside_building(path,revision,u,v),path)
        lots=[]
        if not airborne:
            # Draw whole mapped lots under the individual stall markings. Keep
            # the work bounded in city centres and prefer the closest surfaces.
            for tx,tz in nearby:
                for model,blob in self.db.execute("SELECT model,data FROM features WHERE tx=? AND tz=? AND model IN ('entrance','parking_lot','unlit_parking_lot')",(tx,tz)):
                    data=json.loads(zlib.decompress(blob))
                    if model=='entrance':
                        frontages.entrances.append((data[0]/10,data[1]/10))
                        continue
                    xs,zs=zip(*data[0])
                    distance=math.hypot(max(0,min(xs)/10-x,x-max(xs)/10),max(0,min(zs)/10-z,z-max(zs)/10))
                    if distance<260:lots.append((distance,data))
            cap=min(detail_limit,vertex_count()+7200)
            for _,rings in sorted(lots,key=lambda item:item[0]):
                if vertex_count()>=cap:break
                for strip in carriageways.lot_strips(rings):
                    if vertex_count()>=cap:break
                    for polygon in pavement_faces(strip,field,patches):
                        verts=[(u,ground(u,v)+.021,v) for u,v in polygon]
                        for j in range(1,len(verts)-1):
                            face((verts[0],verts[j],verts[j+1]),(.24,.25,.25),.249)
        storefront_vertices=0
        frontage_cells=set()
        roadside_sites=set()
        farm_sites=[]
        def load_places(tx,tz,local):
            if (tx,tz) in frontage_cells:return
            frontage_cells.add((tx,tz))
            for (blob,) in self.db.execute("SELECT data FROM features WHERE tx=? AND tz=? AND model='place'",(tx,tz)):
                px,pz,name,*tags=json.loads(zlib.decompress(blob))
                category=tags[0] if tags else ''
                if local:
                    label=category.partition('=')[2].replace('_',' ')
                    display=f'{name} · {label}' if label and label.casefold()!=name.casefold() else name
                    self.places.append((px/10,pz/10,display))
                brand=tags[2] if len(tags)>2 else ''
                if len(tags)>3:brand=town.recipes().get(tags[3],{}).get('brand',brand)
                frontages.add(px/10,pz/10,name,category,tags[1] if len(tags)>1 else '',brand,tags[4] if len(tags)>4 else '')
                if local and category in ('amenity=fuel','highway=services','shop=farm'):
                    roadside_sites.add((px/10,pz/10,name,category,brand))
        from pnw import town
        if not airborne:
            for role,name,u,v in town.nearby(x,z,690):
                frontages.add(u,v,name,'motor='+role)
                if math.hypot(x-u,z-v)>360:continue
                from pnw.shop_rooms import Room
                a,b=town.curb((name,u,v))
                self.counters.append(Room(name,role,a,b,0.,1.,2.,(),0))
        for tx,tz in nearby:
            if obsolete and obsolete.is_set():return None
            load_places(tx,tz,True)
            if flight_local is not False:
                slots=surface_parking(path,revision,tx,tz)
                self.parking.update(slots)
                for _,(px,pz,heading,source) in slots:
                    lot=source in ('lot','stall')
                    if not lot and source!='curb':continue
                    if lot and math.hypot(px-x,pz-z)>180:continue
                    if vertex_count()+(18 if lot else 6)>detail_limit:continue
                    half=2.6 if lot else 3.2
                    dx,dz=half*math.sin(heading),half*math.cos(heading)
                    bay=carriageways.rectangle(px-dx,pz-dz,2*dx,2*dz,1.75 if source=='lot' else 1.32)
                    a,b,c,d=[(u,ground(u,v)+.032,v) for u,v in bay]
                    face((a,b,c,a,c,d),(.27,.28,.28),.249)
                    if lot:
                        # Inset paint follows the two edges of the sloping bay.
                        for first,last,inner in ((a,d,b),(a,b,d)):
                            def line(t):
                                return tuple(first[j]+t*(last[j]-first[j])+(.018 if j==1 else 0.)
                                             for j in range(3))
                            u,v=line(.025),line(.975)
                            delta=tuple((inner[j]-first[j])*.1/math.dist(first,inner) for j in range(3))
                            m,n=[tuple(a+b for a,b in zip(pt,delta)) for pt in (u,v)]
                            face((u,v,n,u,n,m),(.71,.69,.59),0.)
        woods=[point for key in nearby for point in woodland.get(key,())]
        trees=[];buildings={};yards=[]
        # A small, independent allowance per cached local tile. Never add
        # these transient shells to the directory of playable interiors.
        approaches=[]
        def previews(tx,tz):
            if (tx,tz) not in nearby or on_foot:return None
            if len(approaches)<(32 if flight_local else 48):return approaches
        village = math.dist((x,z), front_street.GAZEBO) < 650.
        def features():
            for tx,tz in nearby:
                for rowid,kind,row in district_features(path,revision,tx,tz):
                    yield tx,tz,rowid,kind,row
        rows=features()
        if on_foot:
            def distance(feature):
                kind,row=feature[3:]
                if kind in ('building','house','garage'):px,pz=row[2:4]
                elif kind=='garden':
                    if not row:return math.inf
                    px,pz=row[0]
                else:px,pz=row[:2]
                return (px/10-x)**2+(pz/10-z)**2
            rows=sorted(rows,key=distance)
            # Keep entrances available even where dense road geometry has
            # already exhausted the usual facade budget.
            detail_limit=max(detail_limit,vertex_count()+18000)
        # Apply the same walking reserve to doors as to their buildings.
        # Dense road decks can already exceed the default frontage budget.
        frontage_limit=max(246000,detail_limit+27000) if on_foot else 246000
        if not airborne:rows=mesh.building_rows(rows)
        signal_nodes=set()
        for tx,tz,rowid,kind,row in rows:
            if obsolete and obsolete.is_set():return None
            if kind=='tree':trees.append((row[0]/10,row[1]/10))
            elif kind in ('building','garage','house'):
                _,ring,cx,cz,*_=row
                if ring:
                    if not airborne and math.hypot(cx/10-x,cz/10-z)<400:self.premises.append((cx,cz,ring))
                    xs,zs=zip(*ring)
                    l,r=(cx+min(xs))/10,(cx+max(xs))/10
                    b,t=(cz+min(zs))/10,(cz+max(zs))/10
                    for i in range(math.floor((l-6)/128),math.floor((r+6)/128)+1):
                        for j in range(math.floor((b-6)/128),math.floor((t+6)/128)+1):
                            buildings.setdefault((i,j),[]).append((l,r,b,t))
            if kind=='signal':
                from pnw.road_signals import at_portal,junction_site,meter_approach
                sx,sz=row[0]/10,row[1]/10
                # Older packs kept the node without its control type. Only infer
                # a directional control at a mapped one-way portal.
                meter=(row[3]=='ramp_meter' if len(row)>3 else
                       at_portal(path,sx,sz) and meter_approach(path,sx,sz) is not None)
                site=None if meter else junction_site(path,sx,sz)
                signal=(site[0],site[1],False) if site else (sx,sz,meter)
                if signal not in signal_nodes:
                    signal_nodes.add(signal)
                    self.signals.append(signal)
                continue
            if vertex_count()>detail_limit:
                if on_foot and kind in ('house','building'):self.walk_focus=(x,z)
                continue
            drawn.add(rowid)
            if kind=='farm_site':
                farm_sites.append((row[0]/10,row[1]/10,row[2]))
                continue
            if kind=='garden':
                points=[(u/10,v/10) for u,v in row]
                for tri in roof_faces(points):
                    face([(u,ground(u,v)+.055,v) for u,v in tri],(.23,.38,.18),.512)
                continue
            if kind=='tree':
                from pnw.quad import TREE_KEYS
                if (row[0],row[1]) in TREE_KEYS:continue
                px,pz=row[0]/10,row[1]/10
                shape=tree_shape(row)
                seed,broad,deciduous,r,h=shape
                if carriageways.canopy_over_road(px,pz,r,h,path,ground,bridges):continue
                if airborne:
                    flight_tree(row,ground,face,shape)
                    continue
                y=ground(px,pz)
                if village and front_street.in_park(px,pz):
                    front_street.tree_lights(face,px,y,pz,shape)
                if not broad and not deciduous and h>=17:
                    habitats.draw_crown(habitats.CASCADE,seed,px,y,pz,(False,h,r),True,face)
                    continue
                green=(.21,.36+seed/1800,.17) if broad else (.14,.25+seed/1800,.16)
                bark=(.32,.24,.18)
                for i in range(6):
                    a=i*math.tau/6;b=(i+1)*math.tau/6
                    e=(px+r*math.cos(a),y+h*.42,pz+r*math.sin(a))
                    f=(px+r*math.cos(b),y+h*.42,pz+r*math.sin(b))
                    low=(px,y+h*.18,pz)
                    if broad:
                        upper=(px+.72*r*math.cos(a),y+h*.79,pz+.72*r*math.sin(a))
                        other=(px+.72*r*math.cos(b),y+h*.79,pz+.72*r*math.sin(b))
                        face((low,e,f,e,f,other,e,other,upper,upper,other,(px,y+h,pz)),
                             green,.515 if deciduous else .512)
                    else:face((low,e,f,e,f,(px,y+h,pz)),green,.515 if deciduous else .512)
                    if deciduous:
                        branch=(px+r*.85*math.cos(a),y+h*(.68+.035*(i%3)),pz+r*.85*math.sin(a))
                        face(((px-.12,y+h*.31,pz),(px+.12,y+h*.31,pz),branch,
                              (px,y+h*.31,pz-.12),(px,y+h*.31,pz+.12),branch),bark,0.)
                    base=y-.18
                    e=(px+.27*math.cos(a),base,pz+.27*math.sin(a))
                    f=(px+.27*math.cos(b),base,pz+.27*math.sin(b))
                    top=(px+.12*math.cos(a),y+h*.48,pz+.12*math.sin(a))
                    end=(px+.12*math.cos(b),y+h*.48,pz+.12*math.sin(b))
                    face((e,f,end,e,end,top),bark,0.)
                continue
            height,ring,cx,cz,roof,*metadata=row if len(row)>=5 else [*row,True]
            px,pz=cx/10,cz/10
            if len(ring)>250:continue
            points=[(px+a/10,pz+b/10) for a,b in ring]
            if structure(row)=='ship':
                moored_ship(points,ground,face,height,metadata[0])
                continue
            if village and len(points)==8 and math.dist((px,pz),front_street.GAZEBO)<1.:
                self.lamps.append(front_street.gazebo(points,px,pz,ground,face))
                continue
            from pnw.pike_market import occupies_arcade
            from pnw.seattle_places import arcade_origin
            if occupies_arcade(points,arcade_origin()):continue
            authored=authored_building(height,ring,cx,cz)
            doors=None
            retail=False
            if metadata and metadata[0].get('use')=='roof' and roof:
                from pnw.roadside_places import canopy
                station=min((site for site in roadside_sites if site[3]=='amenity=fuel'
                             and math.hypot(site[0]-px,site[1]-pz)<18),
                            key=lambda site:math.hypot(site[0]-px,site[1]-pz),default=None)
                pumps,delivery=canopy(points,roof_faces(points),ground,face,height,station,self.lamps)
                if station:
                    from pnw.shop_rooms import Room
                    self.counters.append(Room(station[2],'fuel',px,pz,0,1,2,(),0,brand=station[4],pumps=pumps,delivery=delivery))
                    roadside_sites.discard(station)
                continue
            tags=overhead_tags(row,path,revision)
            if tags.get('clearance'):
                if not authored:overhead_shell(points,ground,face,height,tags['clearance'],roof)
                continue
            if tags.get('moorage'):
                from pnw.roadside_places import canopy
                canopy(points,roof_faces(points),ground,face,height,moorage=True)
                continue
            if authored and kind=='garage':continue
            if kind!='garage':
                # Preserve room for the ordinary building after adding signs.
                start=len(mesh)
                # A shop and the centroid of its building can be owned by
                # adjacent cells. Read those tenants without publishing their POIs twice.
                if flight_local:
                    for i in range(math.floor(l/512),math.floor(r/512)+1):
                        for j in range(math.floor(b/512),math.floor(t/512)+1):
                            load_places(i,j,False)
                # A courtyard suppresses the solid roof cap. Street rooms
                # have their own ceiling and fit against the outer wall.
                doors=[] if not airborne and not authored and height>3.4 else None
                retail=frontages.draw(points,ground,face,storefront_vertices<18000 and math.hypot(px-x,pz-z)<250,
                               doors,room,airborne,metadata[0].get("workplace",metadata[0].get("use")) if metadata else None,height,metadata[0].get("indoor",()) if metadata else (),(px,pz))
                self.lamps.extend(frontages.lamps)
                frontages.lamps.clear()
                # Only the occupied building pays for shelf stock and staff fixtures.
                allowance=110000 if room and room in (doors or ()) and (room.sales_floor or room.kind in ('bank','library','post_office')) else 0
                if doors and vertex_count()<=frontage_limit+allowance:
                    self.doors.extend(doors)
                    from pnw.classifieds import newsbox
                    for door in doors:
                        newsbox(door,ground,face)
                        if door.kind=='bank':
                            from pnw.block_power import cabinet
                            from pnw.street_jobs import mayhem_mode
                            if mayhem_mode():cabinet(door,ground,face)
                    if room in doors:
                        self.room=next(d for d in doors if d==room)
                        self.lamps.append(room.lamp(ground))
                        if room.level is not None:
                            for side in (-.55,.55):
                                for d in (2.5,room.depth-2.):
                                    u,v=room.point(side*room.width,d)
                                    self.lamps.append((u,room.floor(ground,u,v)+3.12,v,-3.12))
                if vertex_count()>frontage_limit+allowance:del mesh[start:]
                storefront_vertices+=(len(mesh)-start)//7
                if authored:continue
            tags=metadata[0] if metadata else {}
            style_seed=building_styles.feature_seed(tags,cx*73+cz*19)
            form_seed=style_seed if tags.get('osm') else cx+cz
            if roof and not doors and building_styles.cottage(kind,tags,points,height):
                from pnw.homes import house
                if not airborne and math.hypot(px-x,pz-z)<200:
                    tile=planting.get((tx,tz))
                    site=habitats.at(tile,px,pz)[0] if tile else habitats.GENERIC
                    yards.append((math.hypot(px-x,pz-z),points,style_seed,site))
                detailed=not airborne and ((tx,tz)==cell[:2] or math.hypot(px-x,pz-z)<400) and (on_foot or vertex_count()<240000)
                plan=house(points,roof_faces(points),ground,face,height,style_seed,tags,detailed,
                           self.entries if detailed and (on_foot or math.hypot(px-x,pz-z)<120) else previews(tx,tz),visit)
                if plan:
                    self.home=plan
                continue
            from pnw.building_exteriors import warehouse
            depot=doors[0] if doors and doors[0].kind in ('warehouse','factory') else None
            if tags.get('use') in ('industrial','warehouse') and (not doors or depot):
                warehouse(points,roof_faces(points) if roof else (),ground,face,height,form_seed,tags,
                          not airborne and math.hypot(px-x,pz-z)<400,depot=depot,opened=bool(depot and self.room==depot))
                continue
            if roof:height,tags=stepped_shell(tags,height,cx,cz,ground,face,kind)
            # Older packs use a two-storey default for every unknown roof.
            if retail and tags.get('use')=='retail' and height==7.5 and not tags.get('survey_height') and max(r-l,t-b)<35:
                height=4.45
            top=ground(px,pz)+height
            if kind=='garage':
                # Open ground floor with support columns around the perimeter.
                floor=ground(px,pz)
                top=floor+max(4.,height)
                for a,b in zip(points,points[1:]+points[:1]):
                    length=math.dist(a,b)
                    for j in range(max(1,math.ceil(length/9))):
                        f=j/max(1,math.ceil(length/9))
                        u,v=a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])
                        corners=[(u+i,v+k) for i,k in ((0,0),(.5,0),(.5,.5),(0,.5))]
                        for l,r in zip(corners,corners[1:]+corners[:1]):
                            lo=(l[0],ground(*l)-.25,l[1]);ro=(r[0],ground(*r)-.25,r[1])
                            lt=(l[0],top,l[1]);rt=(r[0],top,r[1])
                            face((lo,ro,rt,lo,rt,lt),(.48,.49,.47),0.)
                for tri in roof_faces(points):
                    face([(u,top,v) for u,v in tri],(.49,.49,.48),0.)
                # Require all four corners of a stall to lie inside the outline.
                def inside(u,v):
                    return sum((a[1]>v)!=(b[1]>v) and u<a[0]+(b[0]-a[0])*(v-a[1])/(b[1]-a[1])
                               for a,b in zip(points,points[1:]+points[:1]))%2
                for j,(du,dv) in enumerate(((-4,0),(0,0),(4,0),(0,7))):
                    u,v=px+du,pz+dv
                    if all(inside(u+i,v+k) for i in (-1.3,1.3) for k in (-2.8,2.8)):
                        self.parking[cx,cz,j]=(u,v)
                continue
            form=mapped_roof(points,tags,top,height,roof)
            if form:top=form.eave
            style=building_styles.facade(tags,px,pz,height,kind)
            alpine=style=='alpine' and roof and not tags.get('roof')
            if alpine:
                front_street.shopfront(points,top,height,form_seed,face,tags)
            tone=building_styles.finish(tags,style,cx/10,cz/10,height,style_seed)
            if vertex_count()<220000:building_styles.sunshades(points,px,pz,top,height,face,tags)
            if roof and not form and not tags.get("parts") and vertex_count()<220000:
                building_styles.skyline(points,top,height,form_seed,face)
            grade=building_styles.facade_grade(points,ground)
            levels=floors(tags)
            courses=building_styles.COURSES.get(style,())
            # Low retail sheds have display glass at street level. Keep upper
            # floor windows on mixed-use, historic and taller buildings.
            shed=retail and style in ('plain','retail') and tags.get('use')=='retail' and height<=8 and levels<=1 and not form
            if shed: courses=((.08,.28,(.23,.25,.24)),(.46,.59,(.51,.49,.44)))
            if height>28 and not courses:
                courses=((.18,.82,(.18,.24,.26)),(1.05,1.45,(.59,.62,.60)))
            if airborne or math.hypot(px-x,pz-z)>220 or vertex_count()+24*len(points)>detail_limit:
                courses=()
            for a,b in zip(points,points[1:]+points[:1]):
                av=(a[0],ground(*a)-1,a[1]);bv=(b[0],ground(*b)-1,b[1])
                at=(a[0],top,a[1]);bt=(b[0],top,b[1])
                if not airborne and height>=5 and math.hypot(x-px,z-pz)<360 and vertex_count()<224000:
                    for piece in carriageways.frontage_pavement(a,b,path):
                        for polygon in pavement_faces(piece,field,patches):
                            vs=[(u,ground(u,v)+.122,v) for u,v in polygon]
                            for i in range(1,len(vs)-1):face((vs[0],vs[i],vs[i+1]),(.67,.65,.60),.260)
                material=building_styles.wall_material(tags,style,height,a,b,style_seed)
                if shed and tags.get('wall_material') not in ('glass','metal','wood','timber'):
                    material=building_styles.CLADDING.get(tags.get('wall_material'),building_styles.PANELS)
                if self.room and doors and self.room in doors and self.room.edge==(a,b):
                    length=math.dist(a,b)
                    t=self.room.along
                    l=t-self.room.width;r=t+self.room.width
                    cuts=[a,*(tuple(a[k]+(b[k]-a[k])*d/length for k in (0,1)) for d in (l,r)),b]
                    for i,(u,v) in enumerate(zip(cuts,cuts[1:])):
                        sill=3.28 if i==1 else -1.
                        low=(u[0],ground(*u)+sill,u[1]);end=(v[0],ground(*v)+sill,v[1])
                        upper=top
                        if i==1 and top-max(low[1],end[1])>=(7.2 if self.room.vertical_access else 12) and not form and not alpine:
                            # Use the same verified room outline. Cut a real aperture
                            # in the active frontage so the window sees the live city.
                            from dataclasses import replace
                            self.room=replace(self.room,lounge=top-3.6)
                            self.room.render_lounge(face)
                            upper=self.room.lounge-(3.6 if self.room.gallery() else 0.)
                        hi=(u[0],upper,u[1]);far=(v[0],upper,v[1])
                        if i==1 and upper<=max(low[1],end[1]):continue
                        building_styles.wall_face(low,end,hi,far,tone,material,courses,face,
                                                  max(grade,low[1],end[1]) if i==1 else grade,
                                                  0 if i==1 else levels)
                else:building_styles.wall_face(av,bv,at,bt,tone,material,courses,face,grade,levels)
            # Attach the bay to the footprint that actually contains the POI.
            for shop,curb in services:
                sx,sz=shop
                if not (min(a for a,_ in points)<=sx<=max(a for a,_ in points)
                        and min(b for _,b in points)<=sz<=max(b for _,b in points)):continue
                inside=sum((a[1]>sz)!=(b[1]>sz) and sx<a[0]+(b[0]-a[0])*(sz-a[1])/(b[1]-a[1])
                           for a,b in zip(points,points[1:]+points[:1]))%2
                if inside and not any(d.kind=='garage' for d in doors or ()):service_bay(points,curb,ground,face)
            if roof:
                if not airborne and kind=='building' and not doors and (cx^cz)%7==0:
                    from pnw.city_climbs import escape
                    ladder=escape(points,ground,top,face)
                    if ladder:self.escapes.append(ladder)
                triangles=roof_faces(points)
                color=building_styles.commercial_roof(tags,style_seed)
                if form:
                    roof_cap(form,points,triangles,face,tone,color,ROOF_MATERIAL,
                             trim=not airborne and math.hypot(px-x,pz-z)<200 and vertex_count()<detail_limit)
                else:
                    for tri in triangles:face([(u,top,v) for u,v in tri],color,front_street.SNOW_ROOF_MATERIAL if alpine else 0.)
        from pnw.seattle_places import nearby_driving_segments
        reserved={}
        def reserve(item):
            a,b,r=item
            reserved.setdefault((math.floor(a/8),math.floor(b/8)),[]).append(item)
        @lru_cache(maxsize=128)
        def roads_at(i,j):
            return nearby_driving_segments(i,j,1,False,path)
        def blocked(px,pz,radius,*,setback=0.):
            if wet and (math.floor(px/4),math.floor(pz/4)) in wet:return True
            if any(l-radius<=px<=r+radius and b-radius<=pz<=t+radius for l,r,b,t in
                   buildings.get((math.floor(px/128),math.floor(pz/128)),())):return True
            if reserved:
                ix,iz=math.floor(px/8),math.floor(pz/8)
                for i in range(ix-1,ix+2):
                    for j in range(iz-1,iz+2):
                        for a,b,r in reserved.get((i,j),()):
                            if abs(px-a)<r+radius and abs(pz-b)<r+radius:return True
            segments=roads_at(math.floor(px/32),math.floor(pz/32))
            radius=max(radius,setback)
            for ax,az,dx,dz,l2,w in segments:
                f=max(0.,min(1.,((px-ax)*dx+(pz-az)*dz)/l2))
                if math.hypot(px-ax-f*dx,pz-az-f*dz)<radius+w:return True
            return False
        from pnw.roadside_places import venue
        occupied_sites=[]
        # Keep a small reserve for the nearest interactive forecourts even
        # when a dense block has exhausted the ordinary facade budget.
        venue_limit=detail_limit if airborne else min(246000,max(detail_limit,vertex_count())+5400)
        for px,pz,name,category,brand in sorted(roadside_sites,key=lambda site:(math.hypot(site[0]-x,site[1]-z),site)):
            if any(math.hypot(px-u,pz-v)<10.4 for u,v in occupied_sites):continue
            if vertex_count()+3200>venue_limit:break
            radius=5.2
            if blocked(px,pz,radius):continue
            square=carriageways.rectangle(px-radius,pz,2*radius,0.,radius)
            if any(carriageways.overlaps(square,poly) for poly in carriageways.footprints(square,path)):continue
            pumps,delivery=venue(px,pz,name,category,brand,ground,face,self.lamps) or ((),None)
            from pnw.shop_rooms import Room
            from pnw.storefronts import style
            self.counters.append(Room(name,style(category),px,pz,0,1,2,(),0,brand=brand,pumps=pumps,delivery=delivery))
            occupied_sites.append((px,pz))
        if not airborne:
            from pnw.retail import apron
            def mapped_lot(p):
                u,v=p[0]*10,p[1]*10
                for _,rings in lots:
                    if sum((b>v)!=(d>v) and u<a+(c-a)*(v-b)/(d-b)
                           for ring in rings for (a,b),(c,d) in zip(ring,ring[1:]))%2:return True
                return False
            plans=[(*row,None) for row in frontages.aprons]
            for station in self.counters:
                if not station.delivery:continue
                nx,nz=station.delivery[0]-station.x,station.delivery[1]-station.z
                span=math.hypot(nx,nz)
                if span<.1:continue
                for side in (1,-1):
                    plans.append(((station.x,station.z),(side*nx/span,side*nz/span),15,15,station))
            cap=vertex_count()+7200
            signs={}
            for center,normal,width,reach,fuel in sorted(plans,key=lambda row:math.dist(row[0],(x,z))):
                if vertex_count()+1000>cap or math.dist(center,(x,z))>200:break
                if not fuel and mapped_lot((center[0]+normal[0]*6,center[1]+normal[1]*6)):continue
                # A canopy roof is in the footprint index but has no walls.
                def occupied(u,v):
                    if fuel and any(l<=u<=r and b<=v<=t and l<=center[0]<=r and b<=center[1]<=t
                                    for l,r,b,t,_ in nearby_outlines(path,revision,math.floor(u/64),math.floor(v/64))):
                        return False
                    return frontages.occupied(u,v)
                corner=apron(center,normal,width,reach,ground,face,path,occupied,wet,self.parking,fuel=fuel)
                if fuel and corner and (fuel not in signs or corner<signs[fuel]):signs[fuel]=corner
            from pnw.roadside_places import price_board
            for site,(_,position,normal) in signs.items():
                price_board(position,normal,site.brand or site.name,ground,face)
        if self.entries:
            from pnw import postal,frontage
            distance=lambda e:math.hypot(x-e.x,z-e.z)
            self.entries.sort(key=distance)
            # Resolve shared space between adjacent yards in stable lot order.
            for i,e in sorted(enumerate(self.entries[:16]),key=lambda pair:(pair[1].x,pair[1].z)):
                if distance(e)>105:continue
                lanes=roads_at(math.floor(e.x/32),math.floor(e.z/32))
                self.entries[i]=postal.furnish(e,ground,face,blocked,lanes)
                claims=[]
                approach=frontage.furnish(self.entries[i],ground,face,blocked,lanes,self.parking,claims)
                if approach:
                    from dataclasses import replace
                    self.entries[i]=replace(self.entries[i],approach=approach)
                if self.home is e:self.home=self.entries[i]
                for point in (self.entries[i].bins,self.entries[i].post,self.entries[i].bed):
                    if point:reserve((*point,.85))
                for claim in claims:reserve(claim)
            if on_foot and (len(self.entries)>16 or distance(self.entries[-1])>105):self.walk_focus=(x,z)
        if not airborne:
            plant_limit=min(detail_limit+7200,vertex_count()+7200)
            from pnw.homes import front_yard
            for _,points,seed,site in sorted(yards)[:12]:
                if vertex_count()+216>plant_limit:break
                front_yard(points,seed,ground,face,blocked,site)
            local_clumps=(clump for tx,tz in nearby for clump in habitats.ground_plants(planting[tx,tz],tx,tz)
                          if math.hypot(clump[0]-x,clump[1]-z)<220)
            for px,pz,site,cover,seed in sorted(local_clumps,key=lambda c:math.hypot(c[0]-x,c[1]-z)):
                if vertex_count()+54>plant_limit:break
                if not blocked(px,pz,1.2):
                    habitats.draw_ground_plant(px,ground(px,pz),pz,site,cover,seed,face)
        # The same addresses must survive promotion from the horizon through
        # the outer ring to the collidable neighborhood, including in a car.
        dense=dense_skyline()
        for tx,tz in cells:
            if obsolete and obsolete.is_set():return None
            local=(tx,tz) in nearby
            rows=silhouette_sets(path,revision,tx,tz,dense)[int(dense or local)]
            budget=1320+1920+16*18
            if local or dense:budget+=NEAR_BUILDING_VERTICES
            if dense:budget+=SKYLINE_VERTICES+INFILL_VERTICES
            if flight_local is False:
                mesh.frombytes(skyline_data(path,revision,tx,tz,ground,dense)[0])
                rows=(row for row in rows if row[1]=='tree')
            elif not airborne and dense and not local and self.shell_cache is not None:
                # Keep whole districts out of the per-survey mesh copy and
                # collision rebuild. The street snapshot includes their bins.
                tile=sightline_tile(path,revision,tx,tz,elevation,self.shell_cache)
                if tile:self.render_tiles.append(tile)
                rows=(row for row in rows if row[1]=='tree')
            for rowid,kind,row in rows:
                if rowid in drawn:continue
                if budget<12:break
                if kind=='tree':
                    from pnw.quad import TREE_KEYS
                    if budget<18 or (row[0],row[1]) in TREE_KEYS:continue
                    shape=tree_shape(row)
                    _,_,_,radius,height=shape
                    if carriageways.canopy_over_road(row[0]/10,row[1]/10,radius,height,path,ground,bridges):continue
                    flight_tree(row,ground,face,shape)
                    budget-=18
                    continue
                h,outline,cx,cz,*_=row
                if not 3<=len(outline)<=64:continue
                cost=shell_cost(kind,row)
                if cost>budget:continue
                ring=[((cx+i)/10,(cz+j)/10) for i,j in outline]
                from pnw.pike_market import occupies_arcade
                from pnw.seattle_places import arcade_origin
                if occupies_arcade(ring,arcade_origin()):continue
                start=len(mesh)
                entries=previews(tx,tz)
                def build(sample):
                    building_shell(kind,h,cx,cz,ring,sample,face,row[5] if len(row)>5 else None,
                                   len(row)<5 or row[4],entries,distant=not local)
                # Interactive frontage also emits entries into the new snapshot.
                if self.shell_cache is not None and entries is None:
                    self.shell_cache.append_shell((path,revision,rowid,local),mesh,ground,build)
                else:build(ground)
                if not airborne and len(mesh)>start:mesh.facades.append((start,len(mesh),(tx,tz)))
                budget-=cost
        if approaches:
            from pnw import frontage
            for e in sorted(approaches,key=lambda item:(item.x,item.z)):
                if obsolete and obsolete.is_set():return None
                lanes=roads_at(math.floor(e.x/32),math.floor(e.z/32))
                claims=[]
                frontage.furnish(e,ground,face,blocked,lanes,self.parking,claims,coarse=True)
                for claim in claims:reserve(claim)
        if airborne:
            from pnw.street_furniture import flight_yard
            for tx,tz in cells:flight_yard(tx,tz,ground,face)
        # Poles have their own small budget. Dense facades previously
        # exhausted the detail budget before some streets got any light.
        from pnw.district_lighting import district,lamp_sample,FREEWAY_SETBACK
        from pnw.roadside_places import lamp
        close=[]
        for tx,tz in nearby:
            mapped,extra=district(path,revision,tx,tz)
            for sources,surveyed in ((mapped,True),(extra,False)):
                for p in sources:
                    d=math.hypot(p.x-x,p.z-z)
                    if airborne or d<470:close.append((d,p,surveyed))
            if not airborne:
                points=array('f')
                sources=lamp_sample(mapped+extra,160)
                light_points(points,(p.light() for p in sources),ground,street=True)
                mesh.lights[tx,tz]=points
        remaining=10 if airborne else 68
        for _,p,surveyed in sorted(close):
            # Also check adjacent tiles and crossing roads after fitting
            # surveyed lamps to the verge in their home district.
            if blocked(p.x,p.z,.35,setback=FREEWAY_SETBACK-.01 if p.freeway else 0.):continue
            # Even mapped surface lights can project into a tunnel mouth
            # or open cut where the terrain survey lacks vertical clearance.
            if bridges and bridges.on_passage_roadway(p.x,ground(p.x,p.z),p.z,ground):continue
            solar=p.tone==1.
            light=lamp(p.x,p.z,'post_top' if not (p.dx or p.dz) else '',
                       'sodium' if p.tone==.90 else '',p.height,ground,face,solar,p.dx,p.dz)
            self.lamps.append(light)
            if solar:self.solar_lamps.add((light[0],light[2]))
            elif surveyed and not airborne and p.height>5.5:self.utility_sites.append((p.x,p.z))
            remaining-=1
            if remaining==0:break
        from pnw.park_wildlife import habitat_sites
        from pnw.roadside_places import farm_detail
        for px,pz,kind in farm_sites:
            if vertex_count()+1700>detail_limit:break
            if math.hypot(px-x,pz-z)>160. or blocked(px,pz,1.8):continue
            square=carriageways.rectangle(px-1.8,pz,3.6,0.,1.8)
            if any(carriageways.overlaps(square,poly) for poly in carriageways.footprints(square,path)):continue
            farm_detail(px,pz,kind,ground,face)
        self.wildlife=habitat_sites(woods,trees,blocked)
        if flight_local is None:
            from pnw import foot_traffic
            self.foot_routes=foot_traffic.neighborhood_routes(path,*cell[:2])
        return mesh

    def nearby(self,x,z):
        distance,name=min(((math.hypot(x-u,z-v),label) for u,v,label in self.places),default=(math.inf,''))
        return name if distance<32 else ''


@lru_cache(maxsize=1)
def named_intersections():
    from pnw.seattle_places import street_lines
    nodes={}
    for city in ('seattle','tacoma'):
        for name,kind,points,width,_ in street_lines(city):
            if not name or kind in ('pedestrian','motorway','motorway_link'):continue
            for a,b in zip(points,points[1:]):
                length=math.dist(a,b)
                if length<.1:continue
                axis=((b[0]-a[0])/length,(b[1]-a[1])/length,width)
                for point,neighbor in ((a,b),(b,a)):
                    nodes.setdefault(point,{})[neighbor]=(name,axis)
    tiles={}
    for (x,z),arms in nodes.items():
        if len(arms)<3:continue
        roads=dict(arms.values())
        if len(roads)<2:continue
        first,*others=sorted(roads)
        dx,dz,w=roads[first]
        second=max(others,key=lambda name:abs(dx*roads[name][1]-dz*roads[name][0]))
        ex,ez,v=roads[second]
        det=dx*ez-dz*ex
        if abs(det)<.65:continue
        # Intersect the two curb offsets to place the pole outside both lanes.
        corners=[]
        for r,s in ((1,1),(-1,-1),(1,-1),(-1,1)):
            ux=((v+.7)*dx*r-(w+.7)*ex*s)/det
            uz=((v+.7)*dz*r-(w+.7)*ez*s)/det
            if any((qx-x)*ux+(qz-z)*uz>0 and abs(ux*hz-uz*hx)<half+.35
                   for (qx,qz),(_,(hx,hz,half)) in arms.items()):continue
            corners.append((math.hypot(ux,uz),x+ux,z+uz))
        if not corners:continue
        _,px,pz=min(corners)
        cell=math.floor(px/512),math.floor(pz/512)
        tiles.setdefault(cell,[]).append((px,pz,((first,dx,dz),(second,ex,ez))))
    return tiles


@lru_cache(maxsize=128)
def street_blade(name):
    """Local faces shared by every intersection carrying this street name."""
    from pnw.market_visit import lettering
    faces=[(((-1.05,0.,0.),(1.05,0.,0.),(1.05,.35,0.),(-1.05,.35,0.)),(.04,.24,.16))]
    for side in (1,-1):
        def front(vertices,color):
            faces.append((tuple((side*t,y,side*n) for t,y,n in vertices),color))
        lettering(name.upper(),-.99,.07,.012,.22,front,(.96,.96,.90),board_width=1.98)
    return tuple(faces)


def street_name_signs(cells,viewer_x,viewer_z,ground,face,budget):
    candidates=(site for cell in cells for site in named_intersections().get(cell,()))
    for x,z,blades in sorted(candidates,key=lambda site:math.hypot(site[0]-viewer_x,site[1]-viewer_z)):
        if budget<36:break
        panels=[street_blade(name) for name,_,_ in blades]
        cost=6*(len(blades)+sum(map(len,panels)))
        if cost>budget:break
        base=ground(x,z)
        for level,((_,dx,dz),blade) in enumerate(zip(blades,panels)):
            def panel(vertices,color,lift):
                a,b,c,d=[(x+dx*t+dz*n,base+lift+y,z+dz*t-dx*n) for t,y,n in vertices]
                face((a,b,c,a,c,d),color,0.)
            panel(((-.035,0,0),(.035,0,0),(.035,3.3,0),(-.035,3.3,0)),(.46,.48,.47),0.)
            for vertices,color in blade:panel(vertices,color,2.55+.38*level)
        budget-=cost


def service_signs(x,z,ground,face):
    from pnw.market_visit import lettering
    from pnw.seattle_places import service_frontage
    from pnw import town
    signs={'garage':'AUTO SERVICE','dealer':'CAR SALES','dmv':'VEHICLE LICENSING','driver':'DRIVER SERVICES'}
    services=[]
    for role,name,a,b in town.nearby(x,z,630):
        point=a,b
        if math.dist((x,z),point)>630:continue
        (u,v),(nx,nz)=service_frontage(point)
        if role=='garage':services.append((point,(u,v)))
        if face is None:continue
        y=ground(u,v)
        # Place the sign behind the curb; leave the service stop clear.
        def panel(vertices,color):
            pts=[(u+nx*(3+d)+nz*t,y+h,v+nz*(3+d)-nx*t) for t,h,d in vertices]
            face((pts[0],pts[1],pts[2],pts[0],pts[2],pts[3]),color,0.)
        def rect(l,b,r,t,d,color):panel(((l,b,d),(r,b,d),(r,t,d),(l,t,d)),color)
        rect(-.12,-.35,.12,3.9,0,(.38,.40,.42))
        rect(-2.4,2.0,2.4,4.1,-.02,(.05,.16,.25))
        rect(-2.4,2.0,2.4,2.18,-.04,(.89,.48,.08))
        lettering(signs[role],-2.3,3.05,-.05,.65,panel,(.96,.96,.86),board_width=4.6)
        lettering(name.upper()[:32],-2.2,2.38,-.05,.39,panel,(.95,.83,.46),board_width=4.4)
    return services


def service_bay(points,curb,ground,face):
    walls=[(a,b) for a,b in zip(points,points[1:]+points[:1]) if math.dist(a,b)>4.5]
    if not walls:return
    def midpoint(wall):
        a,b=wall
        return (a[0]+b[0])/2,(a[1]+b[1])/2
    a,b=min(walls,key=lambda wall:math.dist(midpoint(wall),curb))
    u,v=midpoint((a,b))
    length=math.dist(a,b)
    dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
    side=math.copysign(1.,(curb[0]-u)*dz-(curb[1]-v)*dx)
    width=min(3.4,length/2-.25)
    def panel(left,bottom,right,top,offset,color):
        pts=[]
        for t,h in ((left,bottom),(right,bottom),(right,top),(left,top)):
            x,z=u+t*dx+side*dz*offset,v+t*dz-side*dx*offset
            pts.append((x,ground(x,z)+h,z))
        face((pts[0],pts[1],pts[2],pts[0],pts[2],pts[3]),color,0.)
    panel(-width-.12,.03,width+.12,3.9,.12,(.13,.19,.22))
    panel(-width,.06,width,3.65,.16,(.58,.62,.62))
    for i in range(1,12):panel(-width,i*.30,width,i*.30+.035,.18,(.33,.37,.38))
    for i in (-.62,0,.62):panel((i-.22)*width,2.63,(i+.22)*width,3.06,.20,(.18,.29,.36))
