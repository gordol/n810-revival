"""Registered Seattle landmarks in the Sound heightfield's coordinate system."""
import csv
from functools import lru_cache
import math
from pathlib import Path

DECK_HEIGHT=520*.3048
TIP_HEIGHT=605*.3048

@lru_cache(maxsize=1)
def places():
    from pnw.terrain import location
    with (Path(__file__).resolve().parents[1]/'assets/seattle/places.csv').open() as source:
        return {row['name']:location('sound',float(row['latitude']),float(row['longitude']))
                for row in csv.DictReader(source)}

@lru_cache(maxsize=1)
def arcade_origin():
    from pnw.pike_market import offset
    return offset(places()['Pike Place Fish Market'],-2.7,-5.)

def space_needle(height,quad):
    x,z=places()['Space Needle']
    y=height(x,z)
    def ring(cx,cz,h,r,n):
        return [(cx+r*math.cos(i*math.tau/n),y+h,cz+r*math.sin(i*math.tau/n)) for i in range(n)]
    def loft(rings,colors):
        for a,b,color in zip(rings,rings[1:],colors):
            for i in range(len(a)):
                j=(i+1)%len(a)
                light=.79+.19*math.cos(i*math.tau/len(a)-.6)
                quad((a[i],a[j],b[j],b[i]),tuple(light*c for c in color))
    ivory=(.89,.88,.82)
    steel=(.48,.52,.51)
    glass=(.25,.37,.41)
    loft([ring(x,z,h,r,20) for h,r in ((0,5.4),(145,4.0))],[steel])
    for i in range(3):
        angle=i*math.tau/3
        for offset in (-.08,.08):
            rings=[ring(x+r*math.cos(angle+offset),z+r*math.sin(angle+offset),h,width,8)
                   for h,r,width in ((0,17,1.8),(25,13,1.5),(78,6.2,1.35),(110,7.2,1.35),(148,15,1.7))]
            loft(rings,[ivory]*4)
    # Published visitor deck and tip heights are 520 and 605 feet.
    profile=((0,16),(4,17),(7,8))
    loft([ring(x,z,h,r,48) for h,r in profile],[glass,ivory])
    profile=((141,4),(148,16),(151.7,21),(154,19.7),(DECK_HEIGHT,18),(160,18.1),
             (162.7,13),(164.2,6),(166.7,3),(TIP_HEIGHT,.12))
    loft([ring(x,z,h,r,64) for h,r in profile],[steel,ivory,ivory,glass,ivory,ivory,ivory,steel,ivory])

    loft([ring(x,z,DECK_HEIGHT-.3,21.3,64),ring(x,z,DECK_HEIGHT,21.3,64),
          ring(x,z,DECK_HEIGHT,17.9,64)],[steel,ivory])
    loft([ring(x,z,DECK_HEIGHT+1.00,21.3,64),ring(x,z,DECK_HEIGHT+1.04,21.3,64)],[steel])
    for i in range(64):
        a=i*math.tau/64
        px,pz=x+21.3*math.cos(a),z+21.3*math.sin(a)
        loft([ring(px,pz,DECK_HEIGHT,.045,4),ring(px,pz,DECK_HEIGHT+1,.045,4)],[steel])


@lru_cache(maxsize=1)
def delivery_route():
    from pnw.terrain import location
    points=[]
    with (Path(__file__).resolve().parents[1]/'assets/seattle/delivery.csv').open() as source:
        for row in csv.DictReader(source):
            pos=location('sound',float(row['latitude']),float(row['longitude']))
            if not points or points[-1]!=pos:points.append(pos)
    return tuple(points)


@lru_cache(maxsize=1)
def street_lane_data():
    import json
    return json.loads((Path(__file__).resolve().parents[1]/'assets/seattle/street-lanes.json').read_text())


@lru_cache(maxsize=3)
def _city_streets(city):
    from pnw.terrain import location
    import json
    if city=='airports':
        import sqlite3
        from pnw.regional_scenery import database_path
        db=sqlite3.connect(f'{database_path().resolve().as_uri()}?mode=ro',uri=True)
        try:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='airport_roads'").fetchone():return (),{}
            rows=[(name,kind,json.loads(points)) for name,kind,points in db.execute('SELECT name,kind,points FROM airport_roads')]
        finally:db.close()
    else:
        source=Path(__file__).resolve().parents[1]/'assets/seattle'/('tacoma-streets.json' if city=='tacoma' else 'streets.json')
        rows=[(*row,*street_lane_data().get(way,(0,0))) for way,row in json.loads(source.read_text()).items()]
    lines=[]
    markings={}
    for name,kind,coords,*style in rows:
        points=tuple(location('sound',lat/1e7,lon/1e7) for lon,lat,*_ in coords)
        half={'primary':8.,'secondary':7.,'tertiary':5.5,'pedestrian':3.}.get(kind,4.4)
        if style and any(style):
            lanes,oneway=style
            lanes=max(1,lanes)
            half=lanes*1.65+.65
            markings[points]=(lanes,oneway)
        lines.append((name,kind,points,half,tuple(len(c)==3 for c in coords)))
    return tuple(lines),markings


def street_lines(city):
    return _city_streets(city)[0]


@lru_cache(maxsize=1)
def tacoma_corridor():
    import json
    from pnw.terrain import location
    source=Path(__file__).resolve().parents[1]/'assets/seattle/seattle-tacoma.json'
    lines=[]
    for name,coords in json.loads(source.read_text()):
        points=tuple(location('sound',lat,lon) for lon,lat in coords)
        freeway=name=='I 5'
        lines.append((name,'freeway' if freeway else 'connector',points,6.2 if freeway else 3.6,(False,)*len(points)))
    return tuple(lines)

@lru_cache(maxsize=1)
def freeway_data():
    import json
    source=Path(__file__).resolve().parents[1]/'assets/seattle/freeway.json'
    data=json.loads(source.read_text())
    data['roads']=[road for road in data['roads'] if int(road[2].get('layer',0))>=0]
    data['roads'].extend(json.loads(source.with_name("eastside-highways.json").read_text()))
    # Keep the source survey as immutable numeric rows. Each mutable pair
    # would otherwise be visited on every major collection for the whole trip.
    data['roads']=tuple((way,kind,tags,tuple(map(tuple,coords)))
                        for way,kind,tags,coords in data['roads'])
    data['north']=tuple(map(tuple,data['north']))
    return data

@lru_cache(maxsize=1)
def freeway_lines():
    from pnw.terrain import location
    result=[]
    for _,kind,tags,coords in freeway_data()['roads']:
        points=tuple(location('sound',lat/1e7,lon/1e7) for lon,lat in coords)
        lanes=int(tags.get('lanes',3 if kind=='motorway' else 1))
        result.append((tags.get('name') or tags.get('ref') or 'Ramp',kind,points,
                       lanes*1.8+.6,(False,)*len(points)))
    return tuple(result)

def road_lines():
    return (*freeway_lines(),*(row for row in tacoma_corridor() if row[1]!='freeway' and row[0]!='Ramp'),
            *street_lines('seattle'),*street_lines('tacoma'))

def driving_lanes(corridor_only=False):
    # Default and explicit city requests must share one index with the minimap.
    return _driving_lanes(corridor_only)


@lru_cache(maxsize=2)
def _driving_lanes(corridor_only):
    cells={}
    lines=tacoma_corridor() if corridor_only else (*road_lines(),*street_lines('airports'),('Delivery','access',delivery_route(),3.,()))
    if not corridor_only:
        lines=(*lines,*((name,kind,list(reversed(before))+points+after,width,())
                        for name,kind,width,points,before,after in overpasses() if kind not in ('footway','tunnel','cut')))
    for _,kind,points,width,_ in lines:
        if kind=='pedestrian':continue
        for (x,z),(ex,ez) in zip(points,points[1:]):
            dx,dz=ex-x,ez-z
            length2=dx*dx+dz*dz
            if not length2:continue
            segment=(x,z,dx,dz,length2,width)
            for i in range(math.floor((min(x,ex)-width)/32),math.floor((max(x,ex)+width)/32)+1):
                for j in range(math.floor((min(z,ez)-width)/32),math.floor((max(z,ez)+width)/32)+1):
                    cells.setdefault((i,j),[]).append(segment)
    # The static lane index lives across outings. Drop list capacity and
    # avoid rescanning every bin during cyclic garbage collection.
    for cell,rows in cells.items():cells[cell]=tuple(rows)
    return cells

@lru_cache(maxsize=8)
def nearby_driving_segments(cx,cz,reach,corridor_only,path=None):
    cells=driving_lanes(corridor_only)
    from pnw.regional_roads import nearby
    region=() if corridor_only else nearby((cx+.5)*32,(cz+.5)*32,reach*32+32,path)
    return tuple(set(region)|{segment for i in range(cx-reach,cx+reach+1) for j in range(cz-reach,cz+reach+1)
                  for segment in cells.get((i,j),())})

def on_road(x,z,margin=0.):
    lanes=driving_lanes()
    rows=lanes.get((math.floor(x/32),math.floor(z/32)),())
    if margin:
        # The segment index only covers the asphalt. The shoulder can
        # lie in an adjacent cell, including diagonally at a corner.
        rows=(r for i in range(math.floor((x-margin)/32),math.floor((x+margin)/32)+1)
              for j in range(math.floor((z-margin)/32),math.floor((z+margin)/32)+1)
              for r in lanes.get((i,j),()))
    for ox,oz,dx,dz,length2,width in rows:
        t=max(0.,min(1.,((x-ox)*dx+(z-oz)*dz)/length2))
        if math.hypot(x-ox-t*dx,z-oz-t*dz)<=width+margin:return True
    return False

def lamp_verge(x,z,dx,dz,width,*,freeway=False):
    # A guidance line can predate a widened road. Look outward for the
    # actual verge, leaving a gap when a junction occupies the shoulder.
    from pnw.district_lighting import FREEWAY_SETBACK
    margin=FREEWAY_SETBACK if freeway else .45
    for i in range(12):
        offset=width+margin+.2+i*.5
        px,pz=x+dz*offset,z-dx*offset
        if not on_road(px,pz,margin):return px,pz
    return None


@lru_cache(maxsize=1)
def corridor_path():
    """Centreline chainage in metres, indexed for nearby traffic and guidance."""
    spans=[];ends=[];cells={};distance=0.
    for name,kind,points,width,_ in tacoma_corridor():
        for (x,z),(ex,ez) in zip(points,points[1:]):
            length=math.hypot(ex-x,ez-z)
            if not length:continue
            span=(distance,x,z,(ex-x)/length,(ez-z)/length,length,name,kind,width)
            for i in range(math.floor((min(x,ex)-24)/64),math.floor((max(x,ex)+24)/64)+1):
                for j in range(math.floor((min(z,ez)-24)/64),math.floor((max(z,ez)+24)/64)+1):
                    cells.setdefault((i,j),[]).append(span)
            spans.append(span);distance+=length;ends.append(distance)
    return spans,ends,cells

@lru_cache(maxsize=1)
def corridor_milestones():
    distance=0.;marks=[]
    for name,kind,points,_,_ in tacoma_corridor():
        if name=='Ramp' and not marks:marks.append((distance,points[0],'I-5 ramp'))
        distance+=sum(math.dist(a,b) for a,b in zip(points,points[1:]))
        if name=='Ramp':marks.append((distance,points[-1],'Merge onto I-5' if len(marks)==1 else 'Ramp end'))
        if kind=='freeway':marks.append((distance,points[-1],'I-5 S · Exit'))
    marks.append((distance,points[-1],'Dock Street'))
    return tuple(marks)

def corridor_position(x,z):
    _,_,cells=corridor_path()
    best=None;gap=math.inf
    for start,ox,oz,dx,dz,length,name,kind,width in cells.get((math.floor(x/64),math.floor(z/64)),()):
        t=max(0.,min(length,(x-ox)*dx+(z-oz)*dz))
        error=math.hypot(x-ox-t*dx,z-oz-t*dz)
        if error<gap and error<=width+2:
            best=(start+t,name,kind);gap=error
    return best

def corridor_sample(distance,lane):
    from bisect import bisect_left
    spans,ends,_=corridor_path()
    start,x,z,dx,dz,*_=spans[min(bisect_left(ends,distance),len(ends)-1)]
    along=distance-start
    return x+dx*along+dz*lane,z+dz*along-dx*lane,math.atan2(dx,dz)

def ground_highways(lines,elevated):
    """Index the same mitered footprints used to draw ground pavement."""
    from pnw.carriageways import cells,side
    index={}
    for owner,(_,kind,points,width,_) in enumerate(lines):
        if kind not in ('motorway','motorway_link','connector') or len(points)<2:continue
        edges=street_edges(points)
        for i,(a,b) in enumerate(zip(points,points[1:])):
            if math.dist(a,b)<.2 or frozenset((a,b)) in elevated:continue
            poly=tuple((x+sign*width*nx,z+sign*width*nz)
                       for (x,z),(nx,nz),sign in ((a,edges[i],-1),(a,edges[i],1),
                                                  (b,edges[i+1],1),(b,edges[i+1],-1)))
            # A sharp corner on a very short segment can fold the inside edge.
            # Never subtract a nonconvex mask from the adjoining road.
            if all(side(poly[k-2],poly[k-1],poly[k])>0 for k in range(4)):
                for cell in cells(poly):index.setdefault(cell,[]).append((owner,poly))
    return index


def median_sections(a,b,neighbors,margin=1.):
    """Clip the barrier or painted edge against nearby pavement at grade."""
    from pnw.carriageways import side
    openings=[]
    for poly in neighbors:
        enter,leave=0.,1.
        for p,q in zip(poly,poly[1:]+poly[:1]):
            pad=margin*math.dist(p,q)
            u,v=side(p,q,a)+pad,side(p,q,b)+pad
            if u<0 and v<0:break
            if u<0:enter=max(enter,u/(u-v))
            elif v<0:leave=min(leave,u/(u-v))
            if enter>=leave:break
        else:
            openings.append((enter,leave))
    runs=[]
    end=0.
    for left,right in sorted(openings):
        if left>end:runs.append((end,left,False))
        if right>end:
            runs.append((max(left,end),right,True))
            end=right
    if end<1.:runs.append((end,1.,False))
    return runs


def split_pavement(points,a,b,offset):
    low,high=[],[]
    for (x,z),(u,v) in zip(points,points[1:]+points[:1]):
        d=a*x+b*z-offset
        e=a*u+b*v-offset
        if d<=0:low.append((x,z))
        if d>=0:high.append((x,z))
        if d*e<0:
            f=d/(d-e)
            point=(x+f*(u-x),z+f*(v-z))
            low.append(point)
            high.append(point)
    return low,high


def pavement_faces(points,field,patches=()):
    # Clip to each visible survey footprint before following the DEM triangles.
    if hasattr(field,'pavement') and not patches:return field.pavement(points)
    remaining=[points]
    faces=[]
    regions=[(cx-half,cx+half,cz-half,cz+half,grid) for _,cx,cz,half,grid in patches]
    road=getattr(field,'road_surface',None)
    if road is not None:
        west,south=road.origin.x,road.origin.z
        regions.insert(0,(west,west+(road.nx-1)*road.dx,south,south+(road.nz-1)*road.dz,road))
    child=getattr(field,'survey',None) or getattr(field,'inset',None)
    if child:
        west,south=child.origin.x,child.origin.z
        regions.append((west,west+(child.nx-1)*child.dx,south,south+(child.nz-1)*child.dz,child))
    if regions:
        xs,zs=zip(*points)
        xmin,xmax,zmin,zmax=min(xs),max(xs),min(zs),max(zs)
    for west,east,south,north,grid in regions:
        if west<xmin and xmax<east and south<zmin and zmax<north:
            for piece in remaining:faces.extend(pavement_faces(piece,grid))
            return faces
        outside=[]
        for piece in remaining:
            for a,b,offset in ((1,0,west),(-1,0,-east),(0,1,south),(0,-1,-north)):
                distances=[a*x+b*z-offset for x,z in piece]
                if max(distances)<=0:
                    outside.append(piece)
                    piece=[]
                    break
                if min(distances)<0:
                    cut,piece=split_pavement(piece,a,b,offset)
                    outside.append(cut)
            if piece:faces.extend(pavement_faces(piece,grid))
        remaining=outside
        if not remaining:break
    if not field:return faces+remaining
    if remaining and hasattr(field,'pavement_faces'):
        outside=[]
        for piece in remaining:
            fitted=field.pavement_faces(piece)
            if fitted is None:outside.append(piece)
            else:faces.extend(fitted)
        remaining=outside
    return faces+grid_pavement(remaining,field.origin.x,field.origin.z,field.dx,field.dz)


def grid_pavement(remaining,x,z,dx,dz):
    for a,b,offset in ((1/dx,0,x/dx),(0,1/dz,z/dz),(1/dx,1/dz,x/dx+z/dz)):
        strips=[]
        for piece in remaining:
            values=[a*x+b*z-offset for x,z in piece]
            for k in range(math.floor(min(values))+1,math.ceil(max(values))):
                cut,piece=split_pavement(piece,a,b,offset+k)
                if len(cut)>=3:strips.append(cut)
                if len(piece)<3:break
            if len(piece)>=3:strips.append(piece)
        remaining=strips
    return remaining

@lru_cache(maxsize=1)
def elevated_street_segments(source_path=None):
    decks=overpasses(source_path=source_path) if source_path else overpasses()
    return {frozenset((a,b)) for _,_,_,points,before,after in decks
              for path in (tuple(reversed(before))+tuple(points)+tuple(after),)
              for a,b in zip(path,path[1:])}


def street_edges(points):
    # Adjacent road strips share a cross-section, through each bend.
    def normal(a,b):
        dx,dz=b[0]-a[0],b[1]-a[1]
        length=math.hypot(dx,dz)
        return (dz/length,-dx/length) if length else (0.,0.)
    normals=[normal(a,b) for a,b in zip(points,points[1:])]
    def join(a,b):
        divisor=1+a[0]*b[0]+a[1]*b[1]
        if divisor<.25:return b
        return ((a[0]+b[0])/divisor,(a[1]+b[1])/divisor)
    return [normals[0],*(join(a,b) for a,b in zip(normals,normals[1:])),normals[-1]]


@lru_cache(maxsize=1)
def survey_road_cells():
    """Index the ground-level footprints of streets in the static regional mesh."""
    from collections import defaultdict
    cells=defaultdict(list)
    elevated=elevated_street_segments()
    for _,_,points,half,_ in road_lines():
        edges=street_edges(points)
        for a,b,na,nb in zip(points,points[1:],edges,edges[1:]):
            if a==b or frozenset((a,b)) in elevated:continue
            corners=tuple((x+side*half*u,z+side*half*v)
                          for (x,z),(u,v),side in ((a,na,-1),(b,nb,-1),(b,nb,1),(a,na,1)))
            xs,zs=zip(*corners)
            for i in range(math.floor(min(xs)/512),math.floor(max(xs)/512)+1):
                for j in range(math.floor(min(zs)/512),math.floor(max(zs)/512)+1):
                    cells[i,j].append((a,b,half,corners))
    return cells


def survey_pavement(rgb,pixels,left,bottom,width):
    # A survey can cut through long baked road triangles between their vertices.
    # Put the asphalt footprint on the terrain itself; bridges retain their deck.
    from PIL import Image,ImageDraw
    cells=survey_road_cells()
    scale=pixels/width
    image=None
    for i in range(math.floor(left/512),math.floor((left+width)/512)+1):
        for j in range(math.floor(bottom/512),math.floor((bottom+width)/512)+1):
            for _,_,_,ring in cells.get((i,j),()):
                if image is None:
                    image=Image.frombytes('RGB',(pixels,pixels),rgb)
                    draw=ImageDraw.Draw(image)
                draw.polygon([((x-left)*scale,(z-bottom)*scale) for x,z in ring],fill=(62,65,67))
    return image.tobytes() if image is not None else rgb


# Short lane dashes and crosswalks form an optional draw range in the regional mesh.
ROAD_PAINT=.012
# Remains within the .249 pavement tolerance for collision and light queries.
HIGHWAY_PAINT=.2493

def streets(height,quad,field=None):
    from pnw import carriageways
    from pnw.portal_terrain import portal_cells
    from pnw.regional_scenery import database_path
    path=database_path().resolve()
    mouths={p for rows in portal_cells(path,path.stat().st_mtime_ns).values() for p,_ in rows} if path.is_file() else set()
    bed=getattr(field,'road_surface',None)
    def uncovered(corners,masks):
        pieces=[corners]
        for poly in masks:
            pieces=[part for piece in pieces for part in carriageways.subtract(piece,poly)]
            if not pieces:break
        return pieces
    def pavement(points,color,material,lift):
        faces=pavement_faces(points,field)
        if highway and not (bed and all(bed.contains(x,z) for x,z in points)):
            # The shader moves only vertices. Match the live survey's
            # triangles so the road and its paint cannot chord through a hill.
            step=2. if at_mouth else 10.
            faces=grid_pavement(faces,0.,0.,step,step)
        for face in faces:
            vertices=[(x,height(x,z)+lift,z) for x,z in face]
            def emit(points):
                colors=tuple(color(px,pz) for px,_,pz in points) if material==HIGHWAY_PAINT else color
                quad(points,colors,material)
            if len(vertices)==4:emit(vertices)
            else:
                for j in range(1,len(vertices)-1):
                    emit((vertices[0],vertices[j],vertices[j+1],vertices[j+1]))
    elevated=elevated_street_segments()
    lines=road_lines()
    markings={**_city_streets('seattle')[1],**_city_streets('tacoma')[1]}
    highways=ground_highways(lines,elevated)
    # Give a shared area to one paint layout even when the ways end at
    # different nodes. Prefer the main road, then the wider carriageway.
    priority=[(kind=='motorway',width,-i) for i,(_,kind,_,width,_) in enumerate(lines)]
    for owner,(name,kind,points,half,crossings) in enumerate(lines):
        phase=0.
        style=markings.get(tuple(points))
        edges=street_edges(points)
        for i,((x,z),(ex,ez)) in enumerate(zip(points,points[1:])):
            length=math.hypot(ex-x,ez-z)
            start_phase=phase
            phase=(phase+length)%16.
            if length<.2 or frozenset(((x,z),(ex,ez))) in elevated:continue
            dx,dz=(ex-x)/length,(ez-z)/length
            at_mouth=kind in ('motorway','motorway_link','connector') and (
                (round(x,1),round(z,1)) in mouths or (round(ex,1),round(ez,1)) in mouths)
            def offset_point(d,w):
                f=d/length
                a,b=edges[i:i+2]
                return (x+d*dx+w*(a[0]+f*(b[0]-a[0])),
                        z+d*dz+w*(a[1]+f*(b[1]-a[1])))
            def band(left,right,t,end,lift,color,material=0.,masks=()):
                corners=[]
                for d,w in ((t,left),(end,left),(end,right),(t,right)):
                    px,pz=offset_point(d,w)
                    corners.append((px,pz))
                pieces=carriageways.sidewalk(corners,path) if material==.260 else uncovered(corners,masks)
                for piece in pieces:pavement(piece,color,.249 if left==-half and right==half else material,lift)
            def highway_surface(t,end):
                # Clip both edges at a merge. Split the asphalt only where
                # an edge changes visibility, never at individual dashes.
                sides=[median_sections(offset_point(t,w),offset_point(end,w),neighbors,.15)
                       for w in (-half+.065,half-.07)]
                cuts=sorted({u for side in sides for _,u,_ in side})
                lo=0.
                for hi in cuts:
                    mask=sum(bit for bit,side in zip((1,2),sides)
                             if any(a<=lo<b and not hidden for a,b,hidden in side))
                    # Store lateral coordinate, dash phase and width/edge
                    # flags in the existing RGB channels on the road surface.
                    def paint(px,pz):
                        across=(px-x)*dz-(pz-z)*dx
                        along=(px-x)*dx+(pz-z)*dz
                        return (.5+across/(2*half),(along-t+start_phase+16.)/128.,(16*mask+half)/64.)
                    first,last=t+lo*(end-t),t+hi*(end-t)
                    corners=[offset_point(d,w) for d,w in ((first,-half),(last,-half),(last,half),(first,half))]
                    for piece in uncovered(corners,dominant):
                        pavement(piece,paint,HIGHWAY_PAINT,.035 if kind=='motorway' else .032)
                    lo=hi
            highway=kind in ('motorway','motorway_link','connector')
            if highway:
                # Look beyond the ends and sides of the full median base.
                corners=[offset_point(d,w) for d in (0.,length) for w in (-half-.75,half)]
                xs,zs=zip(*corners)
                nearby=sorted({entry for cell in crossing_cells((min(xs),min(zs)),(max(xs),max(zs)),1.)
                        for entry in highways.get(cell,()) if entry[0]!=owner})
                neighbors=[poly for _,poly in nearby]
                dominant=[poly for j,poly in nearby if priority[j]>priority[owner]]
            # Paint dashes and median joints have a 16 m period. Continuous surfaces
            # span it and are still cut at bends, intersections and terrain faces.
            for t in range(0,math.ceil(length),64):
                end=min(t+64,length)
                if highway:
                    highway_surface(t,end)
                else:
                    band(-half,half,t,end,.045,(.25,.26,.255))
                    for side in (-1,1):
                        band(side*half,side*(half+1.8),t,end,.14,(.57,.55,.50),.260)
                    if style and not style[1] and style[0]>=2:
                        # The bundled street inventory has total lanes only.
                        # Match the regional fallback at an asymmetric split.
                        center=half*(2*(style[0]//2)/style[0]-1)
                        band(center-.07,center+.07,t,end,.068,(.83,.68,.35))
            for t in range(0,math.ceil(length),16):
                end=min(length,t+16)
                if highway:
                    if kind=='motorway':
                        profile=((-half-.75,0.),(-half-.57,.84),(-half-.36,.84),(-half-.12,0.))
                        for lo,hi,opening in median_sections(offset_point(t,-half-.44),offset_point(end,-half-.44),neighbors):
                            first,last=t+lo*(end-t),t+hi*(end-t)
                            if opening:
                                band(-half-.75,-half,first,last,.032,(.25,.26,.265),masks=neighbors)
                                continue
                            for (u,h),(v,k),shade in zip(profile,profile[1:],(.51,.67,.46)):
                                wall=[]
                                for along,lateral,rise in ((first,u,h),(last,u,h),(last,v,k),(first,v,k)):
                                    px,pz=offset_point(along,lateral)
                                    wall.append((px,height(px,pz)+rise,pz))
                                quad(wall,(shade,shade*.99,shade*.95),0.)
                    continue
                if style:
                    lanes,oneway=style
                    for n in range(1,lanes):
                        if not oneway and n==lanes//2:continue
                        stripe=half*(2*n/lanes-1)
                        band(stripe-.07,stripe+.07,t,min(end,t+4),.068,(.85,.85,.80),ROAD_PAINT)
                elif kind in ('primary','secondary'):
                    band(-.07,.07,t,min(end,t+5),.068,(.83,.68,.35),ROAD_PAINT)
            if crossings[i]:
                for n in range(-int(half),int(half)):
                    band(n+.12,n+.54,0.,min(2.8,length),.092,(.79,.78,.71),ROAD_PAINT)


@lru_cache(maxsize=1)
def highway_boards():
    """Keep sign locations, never heights, between streamed surveys."""
    entrance,merge,exit_mark,*_=corridor_milestones()
    signs=[(entrance[0]-35,'I-5 SOUTH'),(merge[0]+65,'SOUTH  I-5'),
           (exit_mark[0]-300,'TACOMA  EXIT')]
    signs.extend((along,'I-5  TACOMA') for along in range(5500,int(exit_mark[0])-500,12000))
    def guide_board(at,lines):
        from bisect import bisect_left
        spans,ends,_=corridor_path()
        half=spans[min(bisect_left(ends,at),len(spans)-1)][8]
        x,z,angle=corridor_sample(at,0.)
        for ax,az,dx,dz,squared,width in driving_lanes().get((math.floor(x/32),math.floor(z/32)),()):
            length=math.sqrt(squared)
            if abs(dx*math.sin(angle)+dz*math.cos(angle))<.95*length:continue
            fraction=max(0.,min(1.,((x-ax)*dx+(z-az)*dz)/squared))
            gap=math.hypot(x-ax-fraction*dx,z-az-fraction*dz)
            if gap<width:half=max(half,width+gap)
        return x,z,angle,lines,half+1.5
    boards=[guide_board(along,[label]) for along,label in signs]
    from pnw.terrain import location
    roads=freeway_data()['roads']
    ends={}
    for _,kind,tags,coords in roads:
        if kind=='motorway' and tags.get('maxspeed'):
            ends.setdefault(tuple(coords[-1]),set()).add(tags['maxspeed'])
    for (_,kind,tags,coords),(_,_,points,half,_) in zip(roads,freeway_lines()):
        limit=tags.get('maxspeed','')
        previous=ends.get(tuple(coords[0]),set())
        if kind!='motorway' or not previous or not limit.endswith(' mph') or limit in previous:continue
        (ax,az),(bx,bz)=points[:2]
        angle=math.atan2(bx-ax,bz-az)
        boards.append((ax+(half+2.5)*math.cos(angle),az-(half+2.5)*math.sin(angle),
                       angle,['SPEED LIMIT',limit.split()[0]],0.))
    _,_,cells=corridor_path()
    for ref,lon,lat,name in freeway_data()['exits']:
        px,pz=location('sound',lat/1e7,lon/1e7)
        candidates=[]
        for start,ax,az,dx,dz,length,_,kind,_ in cells.get((math.floor(px/64),math.floor(pz/64)),()):
            if kind!='freeway':continue
            t=max(0.,min(length,(px-ax)*dx+(pz-az)*dz))
            candidates.append((math.hypot(px-ax-t*dx,pz-az-t*dz),start+t))
        if candidates and min(candidates)[0]<12:
            at=min(candidates)[1]-402.336
            if at>0:boards.append(guide_board(at,['EXIT '+ref,'1/4 MILE']))
    for along in range(9000,int(exit_mark[0])-1600,16000):
        miles=round((corridor_path()[1][-1]-along)/1609.344)
        boards.append(guide_board(along,['TACOMA',f'{miles} MILES']))
    tiles={}
    for board in boards:
        x,z=board[:2]
        tiles.setdefault((math.floor(x/512),math.floor(z/512)),[]).append(board)
    return tiles


def highway_signs(bridges,cells,height,quad):
    """Mount gantries on the same fitted decks as the rendered traffic lanes."""
    from pnw.market_visit import lettering
    tiles=highway_boards()
    for x,z,angle,lines,reach in (board for key in cells for board in tiles.get(key,())):
        regulatory=not reach
        py=height(x,z)
        if reach:
            for span in bridges.cells.get((math.floor(x/32),math.floor(z/32)),()):
                _,kind,width,(ax,az),(bx,bz),length,_,_=span
                if kind not in ('motorway','motorway_link','trunk','trunk_link'):continue
                dx,dz=(bx-ax)/length,(bz-az)/length
                if abs(dx*math.sin(angle)+dz*math.cos(angle))<.95:continue
                d=max(0.,min(length,(x-ax)*dx+(z-az)*dz))
                gap=math.hypot(x-ax-d*dx,z-az-d*dz)
                if gap>=width:continue
                *_,base,grade=bridges.fitted_span(span,height)
                py=max(py,base+grade*d)
                reach=max(reach,width+gap+1.5)
        dx,dz=math.sin(angle),math.cos(angle)
        def sign_face(points,color):
            quad([(x+u*dz+offset*dx,py+h,z-u*dx+offset*dz) for u,h,offset in points],color)
        lift=0. if regulatory else 3.4
        for lateral in ((-1.3,1.3) if regulatory else (-reach,reach)):
            foot=height(x+lateral*dz,z-lateral*dx)-py
            sign_face([(lateral-.10,foot,.06),(lateral+.10,foot,.06),(lateral+.10,4+lift,.06),
                       (lateral-.10,4+lift,.06)],(.46,.49,.47))
        if reach:
            sign_face([(-reach,6.9,.08),(reach,6.9,.08),(reach,7.35,.08),(-reach,7.35,.08)],(.53,.56,.54))
        for width,bottom,top,offset,color in ((2.,2.4,4.,0.,(.85,.88,.83)),
                (1.94,2.46,3.94,-.01,(.90,.90,.84) if regulatory else (.035,.25,.15))):
            bottom+=lift
            top+=lift
            sign_face([(-width,bottom,offset),(width,bottom,offset),(width,top,offset),
                       (-width,top,offset)],color)
        ink=(.07,.075,.07) if regulatory else (.96,.97,.88)
        for index,label in enumerate(lines):
            bottom=2.94 if len(lines)==1 else 3.33-index*.63
            lettering(label,-1.76,bottom+lift,-.025,.48,sign_face,ink,board_width=3.52)


def clip_traffic_approaches(db,approaches,records):
    """Keep generated bridge approaches upstream of a shared surface junction."""
    import json
    import zlib
    # Only inspect network cells touched by a road extension. Neighbours are
    # distinct geometric edges; duplicate ways at a tile seam count once.
    tiles={}
    for way,kind,points in records:
        before,after=approaches[way]
        for start,extension in ((points[0],before),(points[-1],after)):
            if not extension or kind=='footway':continue
            for p in (start,*extension):
                node=tuple(round(v,1) for v in p)
                tile=tuple(math.floor(v/512) for v in node)
                tiles.setdefault(tile,{}).setdefault(node,set())
    joins=set()
    for tile,nodes in tiles.items():
        for blob, in db.execute('SELECT points FROM traffic_cells JOIN traffic_paths USING(way) WHERE tx=? AND tz=?',tile):
            points=json.loads(zlib.decompress(blob))
            for a,b in zip(points,points[1:]):
                a,b=tuple(a),tuple(b)
                if a==b:continue
                if a in nodes:nodes[a].add(b)
                if b in nodes:nodes[b].add(a)
        joins.update(p for p,edges in nodes.items() if len(edges)>2)
    for way,kind,points in records:
        if kind=='footway':continue
        for start,extension in zip((points[0],points[-1]),approaches[way]):
            for i,p in enumerate((start,*extension)):
                if tuple(round(v,1) for v in p) in joins:
                    # The final surface segment supplies the turning or merging
                    # pavement. Extending a raised parapet to its node fences
                    # off the junction mouth before the two centerlines meet.
                    del extension[max(0,i-1):]
                    break


def ramp_approach(path,tip,extension,half,footway=False,*,parallel_cuts=None):
    """End generated approach rails before they enter parallel surface lanes."""
    from pnw.regional_roads import nearby
    a=tip
    for j,b in enumerate(extension):
        run=math.dist(a,b)
        if run<.1:continue
        dx,dz=(b[0]-a[0])/run,(b[1]-a[1])/run
        samples=max(1,math.ceil(run/5.))
        for k in range(samples):
            x,z=a[0]+(k+.5)*(b[0]-a[0])/samples,a[1]+(k+.5)*(b[1]-a[1])/samples
            candidates=(nearby(x,z,half,path) if parallel_cuts is None else
                        parallel_cuts.get((math.floor(x/32),math.floor(z/32)),()))
            for u,v,sx,sz,l2,width in candidates:
                if parallel_cuts is None and width<half:continue
                if abs(dx*sx+dz*sz)<.85*math.sqrt(l2):continue
                t=((x-u)*sx+(z-v)*sz)/l2
                if not 0<=t<=1:continue
                lateral=math.hypot(x-u-t*sx,z-v-t*sz)
                # Ignore the coincident pavement of the ramp itself.
                if lateral>=width+half or (lateral<=.3 and not (footway and width>half)):continue
                # Adjacent bores can share the median shoulder on the open
                # approaches too. A converging ramp still ends the cut.
                if (parallel_cuts is not None and abs(dx*sx+dz*sz)>.995*math.sqrt(l2)
                        and lateral>=half+width-2*MEDIAN_ALLOWANCE):continue
                return extension[:j]
        a=b
    return extension


class SurfaceExit(list):
    """A cut ending at an exposed merge, even where another cut meets it."""


def underpass_approaches(path,spans):
    """Begin the descent on the connecting street before a short covered crossing."""
    from collections import Counter,defaultdict
    from itertools import chain as combine
    from pnw.regional_roads import nearby,available
    if not available(path):return []
    node=lambda p:tuple(round(v,1) for v in p)
    endpoints=[p for _,_,_,points,_,_ in spans for p in (points[0],points[-1])]
    ends=Counter(map(node,endpoints))
    exact={node(p):p for p in endpoints}
    approach_length=PASSAGE_DEPTH/PASSAGE_GRADE
    # Regional tiles omit the bundled highway network and raised decks.
    # Index the vicinity of each portal, before the full lane index
    # (which itself depends on these approaches) is available.
    def portal_edges(seq):
        # A crossing near one mouth of a long bore need not affect the other.
        remaining=approach_length
        for a,b in zip(seq,seq[1:]):
            length=math.dist(a,b)
            if length>remaining:
                yield a,tuple(u+(v-u)*remaining/length for u,v in zip(a,b))
                break
            yield a,b
            remaining-=length
            if remaining<=0:break
    cells={cell for _,kind,_,points,_,_ in spans if kind=='tunnel'
           for seq in (points,points[::-1]) for a,b in portal_edges(seq) for cell in crossing_cells(a,b)}
    if not cells:return []
    widest_bore=max(half for _,kind,half,_,_,_ in spans if kind=='tunnel')
    # Include the far end of one final long ramp edge and its junction.
    reach=math.ceil(2*approach_length/32.)
    vicinity={(i+u,j+v) for i,j in cells for u in range(-reach,reach+1) for v in range(-reach,reach+1)}
    crossings=defaultdict(list)
    overhead=defaultdict(list)
    approaches=defaultdict(set)
    parallel=defaultdict(list)
    def index(points,surface,width):
        for a,b in zip(points,points[1:]):
            if surface:
                for p,q in ((a,b),(b,a)):
                    if (math.floor(p[0]/32),math.floor(p[1]/32)) in vicinity:
                        # Use decimetres to connect different sources, but
                        # keep the bundled edge identities for ground mesh
                        # exclusion. Otherwise the old road caps the cut.
                        exact.setdefault(node(p),p)
                        exact.setdefault(node(q),q)
                        approaches[node(p)].add(node(q))
            dx,dz=b[0]-a[0],b[1]-a[1]
            if not dx and not dz:continue
            edge=(*a,dx,dz,dx*dx+dz*dz,width)
            for cell in crossing_cells(a,b):
                if cell in cells:crossings[cell].append(edge)
                if not surface and cell in vicinity:overhead[cell].append(edge)
            if surface:
                for cell in crossing_cells(a,b,width+widest_bore):
                    if cell in vicinity:parallel[cell].append(edge)
    for road,line in zip(freeway_data()['roads'],freeway_lines()):
        tags=road[2]
        if all(tags.get(tag,'no')=='no' for tag in ('bridge','tunnel')):index(line[2],True,line[3])
    for _,kind,width,points,_,_ in spans:
        # The street over a freeway can be a local street or a walking
        # bridge. Its deck is absent from the surface road index.
        if kind not in ('tunnel','cut'):index(points,False,width)
    def surface_crosses(a,b,*,deck_only=False):
        dx,dz=b[0]-a[0],b[1]-a[1]
        run=math.hypot(dx,dz)
        region=() if deck_only else nearby((a[0]+b[0])/2,(a[1]+b[1])/2,run/2,path)
        lookup=overhead if deck_only else crossings
        extra=(s for cell in crossing_cells(a,b) for s in lookup.get(cell,()))
        for u,v,sx,sz,l2,_ in combine(region,extra):
            det=dx*sz-dz*sx
            if abs(det)<=.3*run*math.sqrt(l2):continue
            t=((u-a[0])*sz-(v-a[1])*sx)/det
            f=((u-a[0])*dz-(v-a[1])*dx)/det
            if 0.<=t<=1. and 0.<=f<=1.:return True
        return False
    cuts=[]
    claimed=set()
    for name,kind,half,points,_,_ in spans:
        if kind!='tunnel':continue
        # Surface segments in the pack are subdivided at most every 48 m.
        # Follow their actual bends and stop at the first branch or other deck.
        for seq in (points,points[::-1]):
            tip,inside=seq[:2]
            if ends[node(tip)]!=1:continue
            if not any(surface_crosses(a,b) for a,b in portal_edges(seq)):continue
            chain=[tip]
            seen={node(tip),node(inside)}
            length=0.
            while length<approach_length:
                a=node(chain[-1])
                options=set(approaches.get(a,()))-seen
                for x,z,dx,dz,_,_ in nearby(*a,.1,path):
                    u,v=node((x,z)),node((x+dx,z+dz))
                    if a==u and v not in seen:options.add(v)
                    if a==v and u not in seen:options.add(u)
                if len(options)!=1:break
                b=options.pop()
                edge=frozenset((a,b))
                if edge in claimed:break
                claimed.add(edge)
                length+=math.dist(a,b)
                chain.append(exact.get(b,b))
                if b in ends:break
                seen.add(b)
            if length>1.:
                cuts.append((name,'cut',half,chain,[],[]))
    # A long final edge can run under another bridge before converging.
    # When both ramps actually meet, keep them down to their common exit.
    # Connected decks already share the pavement and omit the inner walls.
    exits=defaultdict(list)
    for i,(_,_,_,points,_,_) in enumerate(cuts):
        end=node(points[-1])
        if end in ends:continue
        exits[end].append((i,points))
        following=approaches[end]-{node(points[-2])}
        if len(following)==1:
            join=next(iter(following))
            if join not in ends and len(approaches[join])==3:
                exits[join].append((i,[*points,exact[join]]))
    for join,pair in exits.items():
        if len(pair)!=2 or len(approaches[join])!=3:continue
        (i,left),(j,right)=pair
        a,b=left[-2],right[-2]
        if max(math.dist(a,join),math.dist(b,join))>approach_length*1.5:continue
        if sum((u-t)*(v-t) for u,v,t in zip(a,b,join))<.95*math.dist(a,join)*math.dist(b,join):continue
        if not any(surface_crosses(p,join,deck_only=True) for p in (a,b)):continue
        for k,points in pair:
            cuts[k]=(*cuts[k][:3],SurfaceExit(points),[],[])
    # Adjacent portals can feed a common freeway. Stop both retaining
    # walls before the approaches share pavement, regardless of lane count.
    widest=max((cut[2] for cut in cuts),default=0.)
    for _,_,half,points,_,_ in cuts:
        for a,b in zip(points,points[1:]):
            dx,dz=b[0]-a[0],b[1]-a[1]
            edge=(*a,dx,dz,dx*dx+dz*dz,half)
            for cell in crossing_cells(a,b,half+widest):parallel[cell].append(edge)
    separated=[]
    for name,kind,half,points,_,_ in cuts:
        if isinstance(points,SurfaceExit):
            separated.append((name,kind,half,points,[],[]))
            continue
        extension=ramp_approach(path,points[0],points[1:],half,parallel_cuts=parallel)
        if extension:separated.append((name,kind,half,[points[0],*extension],[],[]))
    return separated


def divide_approaches(spans):
    """Opposing extensions along the same surface road need one shared landing."""
    edges={}
    pairs={}
    for owner,(_,kind,_,_,before,after) in enumerate(spans):
        for end,points in enumerate((before,after)):
            for i,(a,b) in enumerate(zip(points,points[1:])):
                if a==b:continue
                key=(a,b,kind=='footway')
                edges.setdefault(key,[]).append((owner,end,i))
    for (a,b,walk),arms in edges.items():
        reverse=edges.get((b,a,walk),())
        if a>b or len(arms)!=1 or len(reverse)!=1:continue
        u,v=arms[0],reverse[0]
        if u[0]==v[0]:continue
        pair=tuple(sorted((u[:2],v[:2])))
        pairs.setdefault(pair,set()).update((a,b))
    for ((i,e),(j,f)),common in pairs.items():
        left,right=spans[i][4+e],spans[j][4+f]
        if not common.issubset(left) or not common.issubset(right):continue
        # Keep existing vertices so road, traffic and obstacle indices
        # continue to use the exact same edge keys, even on curves.
        node=min(common,key=lambda p:(abs(left.index(p)-right.index(p)),p))
        del left[left.index(node)+1:]
        del right[right.index(node)+1:]


class BundledPassage(list):
    def __init__(self,points,depth):
        super().__init__(points)
        self.depth=depth


def bundled_passages(known,spans):
    """Recover bores retained in the highway mesh but missing from the regional pack."""
    from pnw.road_access import passage_kind
    def edge(a,b):
        return frozenset(tuple(round(v,1) for v in p) for p in (a,b))
    taken={edge(a,b) for _,kind,_,points,_,_ in spans if kind in ('tunnel','cut')
           for a,b in zip(points,points[1:])}
    for (way,kind,tags,_),(_,_,points,width,_) in zip(freeway_data()['roads'],freeway_lines()):
        if way in known or len(points)<2:continue
        passage=passage_kind(dict(tags,highway=kind))
        if not passage:continue
        edges={edge(a,b) for a,b in zip(points,points[1:])}
        if not taken.isdisjoint(edges):continue
        taken.update(edges)
        lanes=max(1,round((width-.6)/1.8))
        path=BundledPassage(points,max(1,-int(tags.get('layer',0))))
        yield ('',passage,lanes*PASSAGE_HALF_LANE+PASSAGE_SHOULDER,path,[],[])


def overpasses(include_region=True,source_path=None):
    from pnw.regional_scenery import database_path
    # Traffic, surface fitting and minimap callers use different argument
    # forms for the same pack. Share one set of decks by canonical path.
    return _overpasses(include_region,(source_path or database_path()).resolve())


@lru_cache(maxsize=2)
def _overpasses(include_region,source_path):
    import json
    from pnw.terrain import location
    source=Path(__file__).resolve().parents[1]/'assets/seattle/overpasses.json'
    spans=[]
    project=lambda coords:[location('sound',*p) for p in coords]
    for name,kind,lanes,coords,before,after in json.loads(source.read_text()).values():
        points=[location('sound',*p) for p in coords]
        width=1.5 if kind=='footway' else (int(lanes)*3.45+2.)*.5
        spans.append((name,kind,width,points,project(before),project(after)))
    # Include the divided freeway and its signed on/off ramps. Their shared
    # OSM endpoints join in bridge_spans just like the city overpasses.
    existing={frozenset((points[0],points[-1])) for _,_,_,points,_,_ in spans}
    for road, (name,kind,points,width,_) in zip(freeway_data()['roads'],freeway_lines()):
        if road[2].get('bridge','no')!='no' and frozenset((points[0],points[-1])) not in existing:
            spans.append((name,kind,width,list(points),[],[]))
    import sqlite3
    with sqlite3.connect(source_path.as_uri()+'?mode=ro',uri=True) as db:
        if include_region and db.execute("SELECT 1 FROM sqlite_master WHERE name='regional_bridges'").fetchone():
            approaches={}
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='bridge_approaches'").fetchone():
                approaches={way:(list(map(tuple,json.loads(a))),list(map(tuple,json.loads(b))))
                            for way,a,b in db.execute('SELECT * FROM bridge_approaches')}
            # Earlier scenery packs assigned every link the single-lane width.
            styles = dict(db.execute('SELECT way,lanes FROM bridge_styles')) if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='bridge_styles'").fetchone() else {}
            if approaches and db.execute("SELECT 1 FROM sqlite_master WHERE name='traffic_cells'").fetchone():
                legacy=[(way,kind,json.loads(points)) for way,kind,points in
                        db.execute('SELECT way,kind,points FROM regional_bridges JOIN bridge_approaches USING(way)')]
                clip_traffic_approaches(db,approaches,legacy)
            for way,name,kind,width,data in db.execute('SELECT way,name,kind,width,points FROM regional_bridges ORDER BY way'):
                if kind.endswith('_link'):
                    width=max(width,1.8*styles.get(way,0)+.55)
                points=[tuple(p) for p in json.loads(data)]
                lead,tail=approaches.get(way,([],[]))
                if kind.endswith('_link') or kind=='footway':
                    lead=ramp_approach(source_path,points[0],lead,width,footway=kind=='footway')
                    tail=ramp_approach(source_path,points[-1],tail,width,footway=kind=='footway')
                spans.append((name,kind,width,points,lead,tail))
            known=set()
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='passages'").fetchone():
                for way,kind,lanes,blob in db.execute('SELECT way,kind,lanes,points FROM passages ORDER BY way'):
                    known.add(way)
                    spans.append(('',kind,lanes*PASSAGE_HALF_LANE+PASSAGE_SHOULDER,list(map(tuple,json.loads(blob))),[],[]))
            # SQL row positions also identify ceiling and lane metadata.
            spans.extend(bundled_passages(known,spans))
    # Use the same approaches for mesh generation, ground pavement and traffic.
    # An approach dropped only by the deck builder leaves a hole in both meshes.
    ground=ground_freeway_nodes()
    counts={}
    for _,kind,_,points,_,_ in spans:
        for p in (points[0],points[-1]):
            key=(p,kind=='footway')
            counts[key]=counts.get(key,0)+1
    result=[(name,kind,width,points,
             before if points[0] not in ground and counts[points[0],kind=='footway']==1 else [],
             after if points[-1] not in ground and counts[points[-1],kind=='footway']==1 else [])
            for name,kind,width,points,before,after in spans]
    divide_approaches(result)
    if include_region:
        result.extend(underpass_approaches(source_path,result))
        from pnw.shared_decks import crossings,lower_roads
        from pnw.regional_roads import nearby,available
        if available(source_path):
            layers=bridge_layers(source_path)
            levels={i:way_layer(points,layers) for i,(_,_,_,points,_,_) in enumerate(result)}
            used={p for _,kind,_,points,_,_ in result if kind in ('cut','tunnel') for p in points}
            for deck in list(crossings(result,levels)):
                x,z=((a+b)/2 for a,b in zip(deck.start,deck.end))
                cuts=lower_roads(deck,nearby(x,z,220.,source_path))
                nodes={p for _,_,_,points,_,_ in cuts for p in points}
                if nodes.isdisjoint(used):
                    result.extend(cuts)
                    used.update(nodes)
    return result


@lru_cache(maxsize=2)
def cut_edges(path):
    return {frozenset(tuple(round(v,1) for v in p) for p in (a,b))
            for _,kind,_,points,_,_ in overpasses(source_path=path) if kind=='cut'
            for a,b in zip(points,points[1:])}


@lru_cache(maxsize=1)
def ground_freeway_nodes():
    return {point for road,line in zip(freeway_data()['roads'],freeway_lines())
            if road[2].get('bridge','no')=='no' for point in line[2]}


def regional_ground_joins(points,path):
    """Find bridge forks where the regional ground pavement continues at the shared node."""
    from collections import defaultdict
    from pnw.regional_roads import tile
    by_tile=defaultdict(dict)
    for x,z in points:
        node=(round(x*10),round(z*10))
        # Packed ground segments are indexed by midpoint, up to 24 m from the end.
        for i in range(math.floor((x-25)/512),math.floor((x+25)/512)+1):
            for j in range(math.floor((z-25)/512),math.floor((z+25)/512)+1):
                by_tile[i,j][node]=(x,z)
    joins=set()
    for (i,j),nodes in by_tile.items():
        for x,z,dx,dz,_,_ in tile(path,i,j):
            for u,v in ((x,z),(x+dx,z+dz)):
                point=nodes.get((round(u*10),round(v*10)))
                if point is not None:joins.add(point)
    return joins


def passage_profile(stations,heights):
    """Fit an underground road to its endpoints, limiting intermediate grades."""
    length=stations[-1]
    start,end=heights[0],heights[-1]
    grade=max(.085,abs(end-start)/length)
    # Remove peaks from the overlying ground. The endpoint cones keep both
    # connections exact where a short approach must climb to street level.
    profile=list(heights)
    for i in range(1,len(profile)):
        profile[i]=min(profile[i],profile[i-1]+grade*(stations[i]-stations[i-1]))
    for i in range(len(profile)-2,-1,-1):
        profile[i]=min(profile[i],profile[i+1]+grade*(stations[i+1]-stations[i]))
    return [max(y,start-grade*d,end-grade*(length-d)) for y,d in zip(profile,stations)]


def highway_abutment_profile(spans,height,streets):
    """Carry the approach grade across a hollow, allowing for the deck and traffic below."""
    stations=[0.]
    for span in spans:stations.append(stations[-1]+span[5])
    length=stations[-1]
    first=spans[0][6]
    last=spans[-1][6]+spans[-1][5]*spans[-1][7]
    # The lower roadway can already be in a cut. Measure clearance above
    # the surveyed bed instead of adding a storey to the higher abutment.
    # Ease the clearance requirement to zero where the slab meets pavement.
    crossing_floor=[-math.inf]*len(stations)
    for i,(_,_,_,a,b,run,_,_) in enumerate(spans):
        dx,dz=b[0]-a[0],b[1]-a[1]
        mx,mz=(a[0]+b[0])*.5,(a[1]+b[1])*.5
        for p,q,width in streets.get((math.floor(mx/32),math.floor(mz/32)),()):
            ux,uz=q[0]-p[0],q[1]-p[1]
            size=math.hypot(ux,uz)
            if abs(dx*uz-dz*ux)<=.3*run*size:continue
            t=max(0.,min(1.,((mx-p[0])*ux+(mz-p[1])*uz)/(size*size)))
            x,z=p[0]+t*ux,p[1]+t*uz
            if math.hypot(mx-x,mz-z)<=width+run*.5:
                floor=height(x,z)+5.8
                crossing_floor[i]=max(crossing_floor[i],floor)
                crossing_floor[i+1]=max(crossing_floor[i+1],floor)
    constraints=[(0.,first)]
    for d,span,floor in zip(stations[1:-1],spans[1:],crossing_floor[1:]):
        t=min(d,length-d)/min(75.,length*.5)
        t=min(t,1.)
        chord=first+(last-first)*d/length
        clearance=5.8*t*t*(3.-2.*t)
        required=min(span[6],max(floor,height(*span[3])+.055+clearance))
        constraints.append((d,max(chord,required)))
    constraints.append((length,last))
    # The upper hull spans dips between constraints with a constant grade.
    bearings=[]
    for d,y in constraints:
        while len(bearings)>=2:
            (a,u),(b,v)=bearings[-2:]
            if (v-u)*(d-b)>(y-v)*(b-a):break
            bearings.pop()
        bearings.append((d,y))
    j=1
    previous=first
    for span,d in zip(spans,stations[1:]):
        while bearings[j][0]<d:j+=1
        (a,u),(b,v)=bearings[j-1:j+1]
        top=u+(v-u)*(d-a)/(b-a)
        # Preserve the existing eased transition and grade limit at each end.
        top=min(top,span[6]+span[5]*span[7])
        yield (*span[:6],previous,(top-previous)/span[5])
        previous=top


def clear_crossing_lanes(spans,streets,ground,deck_start,deck_end,supports=None):
    """Keep a mapped deck above transverse surface lanes between its fixed abutments."""
    stations=[0.]
    levels=[spans[0][6]]
    crossings=set()
    # Regional street endpoints are stored at decimetre precision. An
    # access lane ending at a deck node joins it at grade.
    node=lambda p:tuple(round(v,1) for v in p)
    joints={node(row[3]) for row in spans}
    joints.add(node(spans[-1][4]))
    for _,_,half,a,b,length,y,grade in spans:
        dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
        for cell in crossing_cells(a,b):
            for p,q,width in streets.get(cell,()):
                ux,uz=q[0]-p[0],q[1]-p[1]
                det=dx*uz-dz*ux
                if abs(det)<=.3*math.hypot(ux,uz):continue
                x,z=p[0]-a[0],p[1]-a[1]
                at=(x*uz-z*ux)/det
                t=(x*dz-z*dx)/det
                if not (0<=at<=length and 0<=t<=1):continue
                size=math.hypot(ux,uz)
                if (t*size<.1 and node(p) in joints) or ((1.-t)*size<.1 and node(q) in joints):continue
                side_run=(width*size+half*abs(dx*ux+dz*uz))/abs(det)
                crossings.add((stations[-1]+at,side_run,(a[0]+at*dx,a[1]+at*dz)))
        stations.append(stations[-1]+length)
        levels.append(y+length*grade)
    # Pin clearance at the actual edges of a crossing when a coarse
    # triangle would consume the approach. Otherwise even a centimetre
    # of overlap can force a full storey of rise one span too soon.
    crossings=[(at,run,p) for at,run,p in crossings if deck_start+.25<at<deck_end-.25]
    cuts=sorted({d for at,run,_ in crossings for d in (at-run,at+run)
                 if stations[1]<d<stations[-2] and min(d,stations[-1]-d)<5.8/MAX_APPROACH_GRADE})
    if cuts:
        refined=[]
        distances=[0.]
        for row,start,end in zip(spans,stations,stations[1:]):
            owner,kind,width,a,b,length,y,g=row
            prev=a
            for d in cuts:
                if d-distances[-1]<.5 or end-d<.5:continue
                f=(d-start)/length
                point=(a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1]))
                refined.append((owner,kind,width,prev,point,d-distances[-1],y+(distances[-1]-start)*g,g))
                distances.append(d)
                prev=point
            refined.append((owner,kind,width,prev,b,end-distances[-1],y+(distances[-1]-start)*g,g))
            distances.append(end)
        stations,spans=distances,refined
        levels=[row[6] for row in spans]+[levels[-1]]
    sites={}
    for at,run,point in crossings:
        for i in range(1,len(levels)-1):
            if stations[i-1]<at+run and stations[i+1]>at-run:
                sites.setdefault(i,set()).add(point)
    if not sites:
        yield from spans
        return
    floors={i:max(ground(*p) for p in points)+5.8 for i,points in sites.items()}
    required={i:y for i,y in floors.items() if levels[i]<y}
    # Tie the clearance envelope back into the existing road at both ends.
    if required:
        pins=[0,*sorted(required),len(spans)]
        for first,last in zip(pins,pins[1:]):
            y0=required.get(first,levels[first])
            y1=required.get(last,levels[last])
            grade=(y1-y0)/(stations[last]-stations[first])
            for i in range(first,last+1):
                levels[i]=max(levels[i],y0+grade*(stations[i]-stations[first]))
    if supports is not None:
        # A streamed survey can raise the lower road independently of either
        # abutment. Retain the crossing sites and ease any extra lift between
        # those interior bearings, keeping both ends of the bridge fixed.
        deck_support=supports.setdefault(spans[0][0],{})
        bearings={i:(levels[i],stations[i]/stations[-1],tuple(sorted(points)))
                  for i,points in sites.items()}
        pins=[0,*sorted(bearings),len(spans)]
        for first,last in zip(pins,pins[1:]):
            for i in range(max(first,1),last+1):
                if i==len(spans):continue
                t=(stations[i]-stations[first])/(stations[last]-stations[first])
                deck_support[spans[i][3]]=tuple(
                    (weight,*bearings[j]) for j,weight in ((first,1.-t),(last,t))
                    if weight and j in bearings)
    if not required:
        yield from spans
        return
    for i,span in enumerate(spans):
        yield (*span[:6],levels[i],(levels[i+1]-levels[i])/span[5])


def way_layer(points,layers):
    a,b=sorted(tuple(round(v) for v in pt) for pt in (points[0],points[-1]))
    return layers.get((*a,*b),1)


@lru_cache(maxsize=2)
def bridge_layers(path):
    import sqlite3
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bridge_layers'").fetchone():return {}
        return {(ax,az,bx,bz):level for ax,az,bx,bz,level in db.execute('SELECT * FROM bridge_layers')}


def bridge_spans(height,include_region=True,*,crossing_supports=None):
    # OSM divides one physical deck into ways. Shared endpoints must meet at
    # exactly one height even when their sampled terrain and grades differ.
    from pnw.regional_scenery import database_path
    import sqlite3
    with sqlite3.connect(database_path().resolve().as_uri()+'?mode=ro',uri=True) as db:
        layers=bridge_layers(database_path().resolve())
        covered=db.execute("SELECT 1 FROM sqlite_master WHERE name='passages'").fetchone()
        depths=[r[0] for r in db.execute('SELECT depth FROM passages ORDER BY way')] if covered and include_region else []
    from pnw.shared_decks import Underpass
    endpoints={}
    records=[]
    passages=[]
    for bridge,(_,kind,half,points,before,after) in enumerate(overpasses(include_region)):
        distances=[0.]
        for a,b in zip(points,points[1:]):
            distances.append(distances[-1]+math.dist(a,b))
        total=distances[-1]
        if not total:continue
        if kind in ('tunnel','cut'):
            depth=depths[len(passages)] if len(passages)<len(depths) else getattr(points,'depth',1)
            passages.append((bridge,kind,half,points,total,depth))
            continue
        grade=max(-.045,min(.045,(height(*points[-1])-height(*points[0]))/total))
        layer=way_layer(points,layers)
        base=max(height(*point)-grade*d for point,d in zip(points,distances))+5.8*layer
        for point,y in ((points[0],base),(points[-1],base+grade*total)):
            endpoints.setdefault((point,kind=='footway'),[]).append(y)
        records.append((bridge,kind,half,points,before,after,layer,total))
    ground_joins=ground_freeway_nodes()
    if include_region:
        shared=[p for (p,foot),heights in endpoints.items() if not foot and len(heights)>1]
        ground_joins=ground_joins | regional_ground_joins(shared,database_path().resolve())
    # Bound the rise from every abutment along the connected viaduct.
    # Short OSM ways at a fork share a grade budget with their approaches.
    from collections import defaultdict
    from heapq import heapify,heappop,heappush
    adjacency=defaultdict(list)
    levels={}
    for _,kind,_,points,before,after,_,total in records:
        for p,q,extension in ((points[0],points[-1],before),(points[-1],points[0],after)):
            node,other=(p,kind=='footway'),(q,kind=='footway')
            adjacency[node].append((other,total))
            if len(endpoints[node])==1 and not extension or p in ground_joins:
                levels[node]=height(*p)+.055
            else:levels[node]=max(endpoints[node])
    queue=[(h,node) for node,h in levels.items()]
    heapify(queue)
    while queue:
        h,node=heappop(queue)
        if h!=levels[node]:continue
        for other,d in adjacency[node]:
            limit=h+.085*d
            if levels[other]>limit:
                levels[other]=limit
                heappush(queue,(limit,other))
    footbridges=[]
    covered_spans=[]
    bundled=len(overpasses(False))
    for bridge,kind,half,points,before,after,layer,total in records:
        start,end=points[0],points[-1]
        joins=[endpoints[p,kind=='footway'] for p in (start,end)]
        lead,tail=before,after
        path=list(reversed(lead))+points+tail
        lead_len=sum(math.dist(a,b) for a,b in zip([start]+lead,lead))
        tail_len=sum(math.dist(a,b) for a,b in zip([end]+tail,tail))
        joins_ground=[len(j)==1 or node in ground_joins for j,node in zip(joins,(start,end))]
        # Short ramp ways often connect pavement directly to a shared deck.
        # Both end heights are known; lifting the middle toward an invented
        # clearance first creates a crest just before the elevated junction.
        regional=bridge>=bundled
        ramp_profile=(regional or kind=='motorway_link') and not (lead or tail)
        y0=height(*start)+.055 if joins_ground[0] else levels[start,kind=='footway']
        y1=height(*end)+.055 if joins_ground[1] else levels[end,kind=='footway']
        if regional and (lead or tail):
            approach_start=height(*path[0])+.055 if lead else y0
            approach_end=height(*path[-1])+.055 if tail else y1
            approach_grade=max(.085,abs(approach_end-approach_start)/(lead_len+total+tail_len))
        def elevation(point,d):
            if ramp_profile and not all(joins_ground):
                return y0+(y1-y0)*max(0.,min(1.,d/total))
            bed=height(*point)+.055
            fraction=max(0.,min(1.,d/total))
            deck=(max(joins[0]) if joins_ground[0] else y0)*(1-fraction)+(max(joins[1]) if joins_ground[1] else y1)*fraction
            weight=1.
            if len(joins[0])==1 or start in ground_joins:
                weight=min(weight,(d+lead_len)/lead_len if lead_len else d/min(75.,total*.5))
            if len(joins[1])==1 or end in ground_joins:
                weight=min(weight,(total+tail_len-d)/tail_len if tail_len else (total-d)/min(75.,total*.5))
            weight=max(0.,min(1.,weight))
            weight=weight*weight*(3.-2.*weight)
            if ramp_profile and all(joins_ground):
                # A short isolated span has insufficient run for a high crest.
                # Ease both vertical curves into the road with horizontal tangents.
                chord=y0+(y1-y0)*fraction
                rise=min(max(0.,deck-chord),total*.08/3.)
                return chord+rise*weight
            # A low DEM sample under the span belongs to the channel or
            # underpass. Keep the deck at least as high as the bank chord.
            if 0<d<total and all(joins_ground):
                bed=max(bed,y0+(y1-y0)*fraction)
            result=bed+(deck-bed)*weight
            if regional and (lead or tail):
                result=min(result,approach_start+approach_grade*(d+lead_len),
                           approach_end+approach_grade*(total+tail_len-d))
            if ramp_profile:
                grade_limit=max(.08,abs(y1-y0)/total)
                result=min(result,y0+grade_limit*d,y1+grade_limit*(total-d))
            return result
        fit_abutments=(kind=='motorway' and not (lead or tail) and all(joins_ground)
                       and layer==1)
        abutment_spans=[]
        chain=-lead_len
        for a,b in zip(path,path[1:]):
            length=math.dist(a,b)
            if length<.01:continue
            # Keep an interior cross-section between the two ground abutments.
            steps=max(2 if len(path)==2 else 1, math.ceil(length/12.))
            prev=a;y=elevation(a,chain)
            for i in range(1,steps+1):
                f=i/steps
                point=b if i==steps else (a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1]))
                top=elevation(point,chain+length*f)
                span=(bridge,kind,half,prev,point,length/steps,y,(top-y)/(length/steps))
                if fit_abutments or kind in ('motorway','motorway_link') or (regional and kind!='footway'):abutment_spans.append(span)
                elif include_region and kind=='footway':footbridges.append(span)
                else:yield span
                prev,y=point,top
            chain+=length

        if abutment_spans:
            streets=crossing_streets(abutment_spans,database_path().resolve())
            if fit_abutments:
                abutment_spans=list(highway_abutment_profile(abutment_spans,height,streets))
            if regional or kind in ('motorway','motorway_link'):
                yield from clear_crossing_lanes(abutment_spans,streets,height,lead_len,lead_len+total,crossing_supports)
            else:yield from abutment_spans

    # Chain all covered and open-cut ways before fitting portal approaches.
    # A split in map tagging never sends a vehicle up to the street above.
    links=defaultdict(list)
    for _,_,_,points,total,_ in passages:
        a,b=points[0],points[-1]
        links[a].append((b,total));links[b].append((a,total))
    portal={node:0. for node,j in links.items() if len(j)==1 or (node,False) in endpoints}
    portal.update({p[-1]:0. for _,_,_,p,_,_ in passages if isinstance(p,SurfaceExit)})
    queue=[(0.,node) for node in portal]
    heapify(queue)
    while queue:
        d,node=heappop(queue)
        if d!=portal[node]:continue
        for end,length in links[node]:
            if d+length<portal.get(end,math.inf):
                portal[end]=d+length
                heappush(queue,(d+length,end))
    depth_at={}
    for _,_,_,points,_,depth in passages:
        for p in (points[0],points[-1]):depth_at[p]=max(depth,depth_at.get(p,0))
    for bridge,kind,half,points,total,depth in passages:
        start,end=points[0],points[-1]
        def floor(p,d):
            if isinstance(points,Underpass):return points.floor(p,height)
            depth_m=PASSAGE_DEPTH*((1-d/total)*depth_at[start]+d/total*depth_at[end])
            return height(*p)+.055-min(depth_m,PASSAGE_GRADE*(portal.get(start,math.inf)+d),
                                       PASSAGE_GRADE*(portal.get(end,math.inf)+total-d))
        stations=[0.]
        samples=[start]
        for a,b in zip(points,points[1:]):
            length=math.dist(a,b)
            if length<.01:continue
            at=stations[-1]
            steps=math.ceil(length/8.)
            for i in range(1,steps+1):
                f=i/steps
                samples.append(b if i==steps else (a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])))
                stations.append(at+f*length)
        if len(stations)==1:continue
        floors=passage_profile(stations,[floor(p,d) for p,d in zip(samples,stations)])
        for i,(a,b) in enumerate(zip(samples,samples[1:])):
            length=stations[i+1]-stations[i]
            span=(bridge,kind,half,a,b,length,floors[i],(floors[i+1]-floors[i])/length)
            if kind=='tunnel':covered_spans.append(span)
            yield span
    if footbridges:
        yield from clear_footbridges(footbridges,covered_spans,height,database_path().resolve())


def crossing_cells(a,b,margin=0.):
    for i in range(math.floor((min(a[0],b[0])-margin)/32),math.floor((max(a[0],b[0])+margin)/32)+1):
        for j in range(math.floor((min(a[1],b[1])-margin)/32),math.floor((max(a[1],b[1])+margin)/32)+1):
            yield i,j


def crossing_streets(spans,path):
    from pnw.regional_roads import tile
    streets={cell:[] for _,_,_,a,b,*_ in spans for cell in crossing_cells(a,b)}
    # Regional roads are indexed by midpoint, at most 24 m from a crossing.
    tiles={(tx,tz) for i,j in streets for tx in {(i-1)//16,(i+1)//16}
           for tz in {(j-1)//16,(j+1)//16}}
    baked=survey_road_cells()
    def index(a,b,width):
        for cell in crossing_cells(a,b,width+6.):
            if cell in streets:streets[cell].append((a,b,width))
    seen=set()
    for tx,tz in tiles:
        for a,b,width,_ in baked.get((tx,tz),()):
            if (a,b) not in seen:
                seen.add((a,b))
                index(a,b,width)
        for x,z,dx,dz,_,width in tile(path,tx,tz):
            index((x,z),(x+dx,z+dz),width)
    return streets


def clear_footbridges(spans, tunnels, ground, path):
    """Keep a crossing walkway above the lining and carry its grade into the approaches."""
    from collections import defaultdict
    from heapq import heapify, heappop, heappush
    cells=defaultdict(list)
    roofs=tunnel_ceilings(path)
    for tunnel,_,width,a,b,length,y,grade in tunnels:
        crown=roofs.get(tunnel,DEFAULT_TUNNEL_ROOF)+.45
        for cell in crossing_cells(a,b,width):
            cells[cell].append((a,b,length,width,y,grade,crown))
    streets=crossing_streets(spans,path)
    links=defaultdict(list)
    lifts={}
    for _,_,width,a,b,length,y,grade in spans:
        links[a].append((b,length))
        links[b].append((a,length))
        ux,uz=b[0]-a[0],b[1]-a[1]
        for cell in crossing_cells(a,b):
            for p,q,_ in streets[cell]:
                vx,vz=q[0]-p[0],q[1]-p[1]
                det=ux*vz-uz*vx
                if abs(det)<=.3*length*math.hypot(vx,vz):continue
                x,z=p[0]-a[0],p[1]-a[1]
                t=(x*vz-z*vx)/det
                u=(x*uz-z*ux)/det
                if not (0<=t<=1 and .001<u<.999):continue
                lift=ground(a[0]+t*ux,a[1]+t*uz)+5.8-(y+t*length*grade)
                for node in (a,b):lifts[node]=max(lifts.get(node,0.),lift)
        # Probe the start, middle and end of each (at most 12 m) span.
        # Keep the 0.8 m deck slab above the tunnel crown.
        for t in (0.,.5,1.):
            x,z=(u+(v-u)*t for u,v in zip(a,b))
            for p,q,run,half,base,slope,crown in cells.get((math.floor(x/32),math.floor(z/32)),()):
                dx,dz=(q[0]-p[0])/run,(q[1]-p[1])/run
                if abs(dx*(b[0]-a[0])+dz*(b[1]-a[1]))>.9*length:continue
                along=min(run,max(0.,(x-p[0])*dx+(z-p[1])*dz))
                if math.hypot(x-p[0]-along*dx,z-p[1]-along*dz)>half+width:continue
                lift=base+slope*along+crown+.8-(y+grade*length*t)
                if lift>0:
                    for node in (a,b):lifts[node]=max(lifts.get(node,0.),lift)
    queue=[(-lift,node) for node,lift in lifts.items()]
    heapify(queue)
    while queue:
        neg,node=heappop(queue)
        if -neg<lifts[node]:continue
        for other,length in links[node]:
            lift=-neg-.085*length
            if lift>lifts.get(other,0.):
                lifts[other]=lift
                heappush(queue,(-lift,other))
    for bridge,kind,width,a,b,length,y,grade in spans:
        start,end=lifts.get(a,0.),lifts.get(b,0.)
        yield bridge,kind,width,a,b,length,y+start,grade+(end-start)/length


PASSAGE_DEPTH=6.
PASSAGE_GRADE=.065
# Maximum exceptional ramp grade when clearance cannot fit a normal curve.
MAX_APPROACH_GRADE=.15
DEFAULT_TUNNEL_ROOF=5.1
PASSAGE_HALF_LANE=1.85
PASSAGE_SHOULDER=1.05
# In a narrow median give up the shoulder and at most 15 cm of nominal
# lane width per carriageway. A closer pair is a merge or stacked decks.
MEDIAN_ALLOWANCE=PASSAGE_SHOULDER+.15
PULLOUT_WIDTH=3.


def passage_pullout(station,length):
    """Extra paved width on long bores, with tapered ends clear of portals."""
    if station<80 or length-station<80:return 0.
    distance=abs((station%600.)-300.)
    return PULLOUT_WIDTH*max(0.,min(1.,(32.-distance)/16.))


def pavement_bank(kind,x,z,nx,nz,half,level,ground,ground_end=False):
    """One transverse slope supports the asphalt, paint and wheels at a station."""
    blend=approach_crossfall(level,ground(x,z))
    if not blend:return 0.
    right=ground(x+nx*half,z+nz*half)
    left=ground(x-nx*half,z-nz*half)
    slope=(right-left)/(2.*half)
    if kind!='footway' and not ground_end:slope=max(-.05,min(.05,slope))
    return blend*slope


def approach_crossfall(deck,center_ground):
    """Match cross-slope at the abutment and fade it above or below ground."""
    return max(0.,1.-abs(deck-center_ground-.055)/2.)


def vertical_curve(stations,levels,floors):
    """Ease highway grades between fixed landings without lowering required clearance."""
    length=stations[-1]
    slope=max(.085,abs(levels[-1]-levels[0])/length)
    if not floors and all(abs(a-b)<=slope*(v-u) for a,b,u,v in
                          zip(levels,levels[1:],stations,stations[1:])):return
    # One constrained approach must not steepen the entire span.
    entry=exit_grade=slope
    for i,floor in floors.items():
        entry=max(entry,(floor-levels[0])/stations[i])
        exit_grade=max(exit_grade,(floor-levels[-1])/(length-stations[i]))
    for i,d in enumerate(stations[1:-1],1):
        levels[i]=max(floors.get(i,-math.inf),min(levels[i],
                      levels[0]+slope*d,levels[-1]+slope*(length-d)))
    # Carry a high bearing into both approaches instead of dropping to the
    # other branch's grade in one triangle when the fork separates.
    for i in range(1,len(levels)-1):
        levels[i]=max(levels[i],levels[i-1]-slope*(stations[i]-stations[i-1]))
    for i in range(len(levels)-2,0,-1):
        levels[i]=max(levels[i],levels[i+1]-slope*(stations[i+1]-stations[i]))
    for i,d in enumerate(stations[1:-1],1):
        levels[i]=min(levels[i],levels[0]+entry*d,levels[-1]+exit_grade*(length-d))
    # A weighted chord preserves a straight grade on unevenly spaced spans.
    for _ in range(3):
        for i in range(1,len(levels)-1):
            f=(stations[i]-stations[i-1])/(stations[i+1]-stations[i-1])
            chord=levels[i-1]+f*(levels[i+1]-levels[i-1])
            levels[i]=max(floors.get(i,-math.inf),.5*(levels[i]+chord))


class BridgeRoads:
    """Track which road surface a car entered at a stacked crossing."""
    def __init__(self,height,live_height=None):
        self.height=height
        self.live_height=live_height or height
        from pnw.regional_scenery import database_path
        self.tunnel_roofs=tunnel_ceilings(database_path().resolve())
        self.cells={}
        self.allow_paths=False
        self.regional_tiles={}
        self.regional_spans={}
        self.lengths={}
        terminals={}
        self.crossing_supports={}
        from pnw.shared_decks import assemble,Underpass
        for span in bridge_spans(height,crossing_supports=self.crossing_supports):
            self.regional_spans.setdefault(span[0],[]).append(span)
        self.underpasses={i:p for i,(_,_,_,p,_,_) in enumerate(overpasses()) if isinstance(p,Underpass)}
        self.recessed_cells={}
        self.shared=assemble(overpasses(),self.regional_spans,self.underpasses)
        for spans in self.regional_spans.values():
            for index,span in enumerate(spans):
                shared=self.shared.get((span[0],span[3]))
                if shared:
                    span=spans[index]=self.shared_span(span,shared,height)
                bridge,kind,w,(x,z),(u,v),length,y,grade=span
                cell=(math.floor((x+u)/1024),math.floor((z+v)/1024))
                self.regional_tiles.setdefault(cell,set()).add(bridge)
                ends=terminals.setdefault(bridge,[(x,z,y),None])
                ends[1]=(u,v,y+length*grade)
                if kind=='tunnel':w+=PULLOUT_WIDTH
                for i in range(math.floor((min(x,u)-w)/32),math.floor((max(x,u)+w)/32)+1):
                    for j in range(math.floor((min(z,v)-w)/32),math.floor((max(z,v)+w)/32)+1):
                        self.cells.setdefault((i,j),[]).append(span)
                        if bridge in self.underpasses:self.recessed_cells.setdefault((i,j),[]).append(span)
        # Refit each whole deck between its surveyed endpoints. Adjacent
        # mapped ways share endpoint corrections even when split across tiles.
        self.anchors={}
        for bridge,spans in self.regional_spans.items():
            start,end=spans[0][3],spans[-1][4]
            total=sum(row[5] for row in spans)
            self.lengths[bridge]=total
            at=0.
            anchors=(start,end,height(*start),height(*end))
            for index,row in enumerate(spans):
                self.anchors[bridge,row[3]]=(*anchors,at/total,row[5]/total,index,at)
                at+=row[5]
        self.joins={}
        self.entries={}
        for bridge,ends in terminals.items():
            self.entries[bridge]=[]
            for x,z,y in ends:
                self.joins.setdefault((x,z),set()).add(bridge)
                if abs(y-height(x,z))<.25:self.entries[bridge].append((x,z))
        self.connected_decks={bridge:self.joins[tuple(start[:2])] | self.joins[tuple(end[:2])]
                              for bridge,(start,end) in terminals.items()}
        self.fork_shoulders={}
        self.fork_levels={}
        self.fork_joints={}
        self.passage_ends={}
        self.lining_limits={}
        self.passage_widths={}
        self.traffic_tapers={}
        self.cut_tapers={}
        self.cut_stations={}
        self.cut_styles={}
        self.lane_survey=None
        self.lane_profiles={}
        for node,owners in self.joins.items():
            if len(owners)<2:continue
            if len(owners) in (2,3):
                self.fit_fork(node,owners)
            ends=[]
            for owner in owners:
                rows=self.regional_spans[owner]
                if rows[0][1] not in ('cut','tunnel'):break
                first=rows[0][3]==node
                span=rows[0] if first else rows[-1]
                sign=1 if first else -1
                nx=sign*(span[4][1]-span[3][1])/span[5]
                nz=sign*(span[3][0]-span[4][0])/span[5]
                ends.append((owner,span[2],nx,nz,sign))
            if len(ends)!=len(owners):continue
            if len(ends)>2:
                # At a shallow freeway fork the two incoming lane groups share
                # a single cross-section with the wider outgoing roadway.
                main=max(ends,key=lambda e:(e[1],e[0]))
                opposing=[e for e in ends if main[2]*e[2]+main[3]*e[3]<-.90]
                if opposing and all(abs(main[2]*e[2]+main[3]*e[3])>.90 for e in ends):
                    through=max(opposing,key=lambda e:(e[1],e[0]))
                    for owner,w,nx,nz,sign in ends:
                        alignment=1 if nx*main[2]+nz*main[3]>0 else -1
                        self.passage_ends[owner,node]=(main[1] if owner==through[0] else w,
                            (sign*alignment*main[2],sign*alignment*main[3]))
                continue
            a,b=ends
            divisor=1.-a[2]*b[2]-a[3]*b[3]
            if divisor<1.5:continue
            for current,other in ((a,b),(b,a)):
                owner,w,nx,nz,sign=current
                self.passage_ends[owner,node]=(max(w,other[1]),
                    (sign*(nx-other[2])/divisor,sign*(nz-other[3])/divisor))
        self.fit_cut_lanes(database_path().resolve())
        # Fork fitting above can extend a cell. Once complete the spatial
        # bins and endpoint lists are read-only across all deck trackers.
        for index in (self.cells,self.regional_spans,self.entries):
            for key,rows in index.items():index[key]=tuple(rows)
        self.covered={i for i,r in enumerate(overpasses()) if r[1] in ('cut','tunnel')}
        # The surface survey may measure the roof at an internal way end and
        # the pavement at the next portal. Carry grade limits across those splits.
        from heapq import heappop,heappush
        passage_nodes={}
        links={}
        for deck,rows in self.regional_spans.items():
            if rows[0][1] not in ('cut','tunnel'):continue
            a,b=rows[0][3],rows[-1][4]
            for node,other,h in ((a,b,rows[0][6]),(b,a,rows[-1][6]+rows[-1][5]*rows[-1][7])):
                passage_nodes[node]=min(passage_nodes.get(node,math.inf),h-self.height(*node))
                links.setdefault(node,[]).append((other,self.lengths[deck]))
        self.grade_anchors={}
        for node in links:
            todo=[(0.,node)]
            seen=set()
            anchors=[]
            while todo:
                distance,p=heappop(todo)
                if p in seen:continue
                seen.add(p)
                anchors.append((p,passage_nodes[p]+.085*distance))
                for q,run in links[p]:
                    if distance+run<=350. and q not in seen:heappush(todo,(distance+run,q))
            self.grade_anchors[node]=anchors
        self.fixed_passages={}
        self.passage_mouths={node for node in links if len(links[node])==1
                             or any(self.regional_spans[k][0][1] not in ('cut','tunnel') for k in self.joins[node])}
        self.passage_mouths.update(p[-1] for _,_,_,p,_,_ in overpasses() if isinstance(p,SurfaceExit))
        from threading import local
        self.profiles=local()
        layers=bridge_layers(database_path().resolve())
        ways=overpasses()
        self.layers={k:way_layer(way[3],layers) for k,way in enumerate(ways)
                     if k in self.regional_spans and way[1] not in ('cut','tunnel','footway')}
        # Even a layer-one bridge has to clear the lining of a transverse
        # tunnel. Restrict the extra crossing search to cells with a bore.
        above_bores={other[0] for rows in self.regional_spans.values() if rows[0][1] in ('tunnel','cut')
                     for span in rows for cell in crossing_cells(span[3],span[4])
                     for other in self.cells.get(cell,()) if other[0] in self.layers or other[1]=='footway'}
        self.over_roads={k:self.lower_spans(k) for k,layer in self.layers.items()
                         if layer>1 or k in above_bores}
        # Sidewalks are sometimes separate ways without the street's layer.
        # Borrow only its crossing order, never its footprint or endpoints.
        for k,way in enumerate(ways):
            if way[1]!='footway' or k not in self.regional_spans:continue
            level=way_layer(way[3],layers)
            if level==1:level=self.sidewalk_layer(k,ways,layers)
            self.layers[k]=level
            if level>1 or k in above_bores:
                self.over_roads[k]=self.lower_spans(k)
        # Keep the joint solution for stacked interchanges. Both levels
        # need the same reference, including a lower deck with no supports
        # of its own. Only independent spans can use local end corrections.
        stacked={k for k,hits in self.over_roads.items() if hits}
        stacked.update(row[0] for hits in self.over_roads.values()
                       for sites in hits.values() for row,_ in sites)
        self.long_decks={k for k,length in self.lengths.items() if length>=512.
                         and k not in stacked and k not in self.crossing_supports}
        self.passage_runs=self.crossing_runs()
        # An internal map split is not an abutment. Propagate the same
        # bearing to all attached raised ways so a short span can use the
        # adjoining approach. Never move a surface landing or a shared deck.
        self.bearings={}
        for node,owners in self.joins.items():
            if not owners<=self.layers.keys() or not any(self.over_roads.get(k) for k in owners):continue
            # A walkway can end on a raised platform above a road. Keep the
            # entire landing clear, including unconnected elevated ends.
            walk=all(self.regional_spans[k][0][1]=='footway' for k in owners)
            if len(owners)<2 and (not walk or node in self.entries[next(iter(owners))]):continue
            if any((k,r[3]) in self.shared for k in owners for r in self.regional_spans[k]):continue
            sites=[]
            for k in owners:
                rows=self.regional_spans[k]
                start=rows[0][3]==node
                for i,hits in self.over_roads.get(k,{}).items():
                    d=self.anchors[k,rows[i][3]][-1]
                    if not start:d=self.lengths[k]-d
                    if i==(1 if start else len(rows)-1):d=0.
                    elif not walk:d=max(0.,d-rows[i-1 if start else i][5])
                    if d<100.:sites.append((d,hits))
            if sites:self.bearings[node]=sites
        self.bearing_decks={k for node in self.bearings for k in self.joins[node]}
        self.deck=None
        self.last_height=None
        self.last_position=None

    def portal_grades(self,ground,inside):
        """Extra excavation needed where an upper road reaches a tunnel mouth."""
        cuts={}
        for owner,hits in self.over_roads.items():
            for i,sites in hits.items():
                rows=self.regional_spans[owner]
                if not inside(*rows[i][3]):continue
                for lower,at in sites:
                    chain=self.passage_runs.get(lower[0])
                    if lower[1]!='tunnel' or not chain:continue
                    # Bound both triangles, including the lip at the exposed end.
                    top=math.inf
                    for row in rows[i-1:i+1]:
                        *_,run,y,g=self.fitted_span(row,ground)
                        top=min(top,y,y+run*g)
                    *_,base,slope=self.fitted_span(lower,ground)
                    cover=self.tunnel_roofs.get(lower[0],DEFAULT_TUNNEL_ROOF)+.6
                    deficit=base+slope*at+cover-top
                    if deficit<=0:continue
                    u,v=lower[3]
                    t=at/lower[5]
                    site=u+(lower[4][0]-u)*t,v+(lower[4][1]-v)*t
                    for end in (0,-1):
                        row,forward,_=chain[end]
                        a,b=row[3:5]
                        if forward!=(end==0):a,b=b,a
                        if math.dist(a,site)>40. or not inside(*a):continue
                        if deficit>cuts.get(a,(0.,))[0]:cuts[a]=deficit,b,row[2]
        return cuts

    def crossing_runs(self):
        """Keep the open approaches and short covered portion on one grade."""
        ceilings={}
        for upper,hits in self.over_roads.items():
            for i,sites in hits.items():
                for lower,_ in sites:
                    if lower[1]!='tunnel':continue
                    for point in lower[3:5]:
                        ceilings.setdefault((lower[0],point),set()).update(self.regional_spans[upper][i-1:i+1])
        # A covered ramp can also dive below the exposed floor of a
        # freeway cut. Constrain the lining from above, without lifting
        # the freeway or creating a circular fit between two passages.
        for k in self.covered:
            rows=self.regional_spans.get(k)
            if not rows or rows[0][1]!='tunnel':continue
            for i,sites in self.lower_spans(k,open_cuts=True).items():
                ceilings.setdefault((k,rows[i][3]),set()).update(row for row,_ in sites)
        runs={}
        for start in sorted(self.passage_mouths):
            # Stop at a junction. Branches need the common fixed fork elevation.
            if len(self.joins[start])!=1:continue
            node=start
            chain=[]
            owners=set()
            while True:
                ahead=self.joins[node]-owners
                if len(ahead)!=1:break
                owner=next(iter(ahead))
                if owner not in self.covered or owner in runs or owner in self.underpasses:break
                owners.add(owner)
                rows=self.regional_spans[owner]
                forward=rows[0][3]==node
                for row in rows if forward else reversed(rows):
                    point=row[3] if forward else row[4]
                    chain.append((row,forward,ceilings.get((owner,point),())))
                node=rows[-1][4] if forward else rows[0][3]
                if node in self.passage_mouths:
                    if len(self.joins[node])==1 and any(sites for _,_,sites in chain):
                        for k in owners:runs[k]=chain
                    break
        return runs

    def fit_crossing_run(self,chain,ground,cache):
        # No circular dependency: measure the upper road before applying
        # any lift for the lower one. Never borrow an adjacent ramp's grade.
        stations=[0.]
        levels=[]
        limits={}
        for row,forward,sites in chain:
            owner,_,_,a,b,run,_,_=row
            h,g=self.surveyed_span(row,ground)[-2:]
            first,last=(h,h+g*run) if forward else (h+g*run,h)
            if sites:
                roof=self.tunnel_roofs.get(owner,DEFAULT_TUNNEL_ROOF)
                # Both ends bound the clearance, especially when a short
                # upper span lands at the edge of the tunnel.
                limits[len(levels)]=min(row[6]+min(0.,row[7]*row[5])
                                        for row in (self.joined_span(u,ground) for u in sites))-roof-1.
            levels.append(first)
            stations.append(stations[-1]+run)
        levels.append(last)
        # Independent shifts at a stream boundary can be larger than the
        # available headroom. Preserve the actual surface at both landings.
        first,forward,_=chain[0]
        levels[0]=ground(*(first[3] if forward else first[4]))
        levels[-1]=ground(*(b if chain[-1][1] else a))
        # Invert the road profile to use the same clearance solver as a
        # bridge. Bound short approaches where the ramp ends inside a fork.
        levels=[-y for y in passage_profile(stations,levels)]
        floors={i:min(-limit,levels[0]+MAX_APPROACH_GRADE*stations[i],
                      levels[-1]+MAX_APPROACH_GRADE*(stations[-1]-stations[i]))
                for i,limit in limits.items() if 0<i<len(chain)}
        vertical_curve(stations,levels,floors)
        levels=[-y for y in levels]
        for (row,forward,_),h,y in zip(chain,levels,levels[1:]):
            if not forward:h,y=y,h
            cache[row[0],row[3]]=(*row[:6],h,(y-h)/row[5])

    def fit_cut_lanes(self,path):
        """An inferred underpass is still the original divided surface road."""
        from pnw.regional_roads import mapped_style
        for owner,points in self.underpasses.items():
            style=mapped_style(path,*points[:2])
            # A traffic path can cover only part of a long mapped way.
            # Recover its orientation only from consistent directed edges.
            if style and style[0]&16 and style[1] is None:
                directions=set()
                for a,b in zip(points[1:],points[2:]):
                    candidate=mapped_style(path,a,b)
                    if candidate and candidate[0]==style[0] and candidate[1]:
                        directions.add(candidate[1])
                if len(directions)==1:style=style[0],directions.pop()
            if style is not None:self.cut_styles[owner]=style
        for owner,(code,direction) in self.cut_styles.items():
            lanes=code&15
            if not direction or lanes<2:continue
            rows=self.regional_spans[owner]
            for end,node in enumerate((rows[0][3],rows[-1][4])):
                adjacent=self.joins[node]-{owner}
                if len(adjacent)!=1 or (owner,node) not in self.passage_ends:continue
                other=next(iter(adjacent))
                narrow,travel=self.cut_styles.get(other,(0,None))
                if not travel or (narrow&15)!=lanes-1:continue
                peer=self.regional_spans[other]
                tip=int(peer[-1][4]==node)
                # Exactly one carriageway must carry traffic into the join.
                if (end==(direction>0))==(tip==(travel>0)):continue
                delta=rows[0][2]-peer[0][2]
                if not 1.4<=delta<=2.1:continue
                # Keep the median fixed while the outside lane closes. Ease
                # the narrower carriageway back to its surveyed centreline
                # beyond the taper, without changing its width.
                self.cut_tapers[owner,end]=(min(75.,self.lengths[owner]),{direction:-2*delta})
                self.set_cut_shift(other,tip,travel,delta)
        for node,owners in self.joins.items():
            if len(owners)==3 and all(k in self.underpasses for k in owners):
                self.fit_cut_fork(node,owners)
        # A shifted edge can cross a bin boundary. Index the same footprint
        # used by the retaining wall, collision queries and terrain opening.
        for owner in {k for k,_ in self.cut_tapers}:
            path=self.underpasses[owner]
            self.cut_stations[owner]=[self.anchors[owner,p][-1] for p in path[:-1]]+[self.lengths[owner]]
            for span in self.regional_spans[owner]:
                width=max(self.driving_width(span,d,s) for d in (0.,span[5]) for s in (-1,1))
                if width<=span[2]:continue
                for cell in crossing_cells(span[3],span[4],width):
                    if span not in self.cells.setdefault(cell,[]):
                        self.cells[cell].append(span)
                        self.recessed_cells.setdefault(cell,[]).append(span)

    def set_cut_shift(self,owner,end,outside,delta):
        # Side zero is the translation applied to the interior lane stripes.
        offsets={outside:-delta,-outside:delta,0:-outside*delta}
        self.cut_tapers[owner,end]=(min(75.,self.lengths[owner]),offsets)

    def fit_cut_fork(self,node,owners):
        """Keep through lanes aligned where one outside lane becomes a ramp."""
        main,through,ramp=sorted(owners,key=lambda k:self.regional_spans[k][0][2],reverse=True)
        wide,narrow,branch=(self.regional_spans[k][0][2] for k in (main,through,ramp))
        if not 1.4<=wide-narrow<=2.1 or branch>=narrow or branch>3.:return
        if self.passage_ends.get((through,node),(None,))[0]!=wide:return
        if not all(self.cut_styles.get(k,(0,))[0]&16 for k in owners):return
        # A split and its reverse are valid. Reject a branch carrying
        # traffic against the other outgoing arm.
        flows=set()
        for owner in owners:
            travel=self.cut_styles[owner][1]
            if travel:
                arrives=(self.underpasses[owner][-1]==node)==(travel>0)
                flows.add(arrives==(owner==main))
        if len(flows)>1:return
        def arm(owner):
            points=self.underpasses[owner]
            end=int(points[-1]==node)
            far=points[-2] if end else points[1]
            length=math.dist(node,far)
            return end,(far[0]-node[0])/length,(far[1]-node[1])/length
        tip,dx,dz=arm(through)
        exit_tip,rx,rz=arm(ramp)
        spread=rx*dz-rz*dx
        if rx*dx+rz*dz<.90 or abs(spread)<.01:return
        side=1 if spread>0 else -1
        self.set_cut_shift(through,tip,-side if tip else side,wide-narrow)
        run=min(self.lengths[ramp],75.,(wide-branch)/abs(spread))
        self.cut_tapers[ramp,exit_tip]=(run,{(-side if exit_tip else side):wide-branch})

    def cut_offset(self,owner,station,side):
        """Width change on either side, or through-lane shift for side zero."""
        from bisect import bisect_right
        stations=self.cut_stations.get(owner)
        if not stations:return 0.
        # The terrain shader interpolates one opening per mapped edge.
        # Use that same line even when the mesh subdivides the edge.
        i=max(1,min(len(stations)-1,bisect_right(stations,station)))
        a,b=stations[i-1],stations[i]
        f=max(0.,min(1.,(station-a)/(b-a)))
        shift=0.
        for end in (0,1):
            taper=self.cut_tapers.get((owner,end))
            if not taper:continue
            run,offsets=taper
            if (owner,1-end) in self.cut_tapers:run=min(run,self.lengths[owner]*.5)
            def weight(at):
                distance=self.lengths[owner]-at if end else at
                t=max(0.,min(1.,1.-distance/run))
                return t*t*(3.-2.*t)
            shift+=offsets.get(side,0.)*((1.-f)*weight(a)+f*weight(b))
        return shift

    def fit_fork(self,node,owners):
        # Treat arms of a shared tunnel separately from elevated forks.
        tunnel=all(self.regional_spans[owner][0][1]=='tunnel' for owner in owners)
        arms=[]
        heights=[]
        for owner in owners:
            rows=self.regional_spans[owner]
            first=rows[0][3]==node
            span=rows[0] if first else rows[-1]
            if not tunnel and span[1] not in ('motorway','motorway_link'):return
            heights.append(span[6] if first else span[6]+span[5]*span[7])
            other=span[4] if first else span[3]
            arms.append((span[2],owner,first,(other[0]-node[0])/span[5],(other[1]-node[1])/span[5]))
        if max(heights)-min(heights)>=.85:return
        # A surface approach is absent from the bridge index. Two arms
        # leaving the same node in the same direction still share pavement.
        if len(arms)==2:
            left,right=arms
            if left[3]*right[3]+left[4]*right[4]>.90:
                self.fit_fork_levels(left,right)
            return
        # Find the common approach by direction. All three ways may have
        # the same lane count, or the branches may start tangent to each other.
        for i,main in enumerate(arms):
            left,right=arms[:i]+arms[i+1:]
            if (left[3]*right[3]+left[4]*right[4]>.90 and
                    all(main[3]*arm[3]+main[4]*arm[4]<-.90 for arm in (left,right))):break
        else:return
        self.fit_fork_levels(left,right)
        if tunnel or main[0]<=max(left[0],right[0]):return
        # At an option lane the two outgoing widths count one lane twice.
        excess=left[0]+right[0]-main[0]
        lanes=[max(1,round((arm[0]-.55)/1.8)) for arm in (main,left,right)]
        shared=lanes[1]+lanes[2]==lanes[0]+1
        if abs(excess-(1.8 if shared else 0.))>1.5:return
        spread=left[3]*right[4]-left[4]*right[3]
        if abs(spread)<.001:return
        for arm,side in ((left,1 if spread>0 else -1),(right,-1 if spread>0 else 1)):
            width,owner,first,_,_=arm
            side=side if first else -side
            run=min(self.lengths[owner],200.,(left[0]+right[0])/abs(spread))
            self.fork_shoulders.setdefault(owner,{})[node,side]=(main[0]-width,run)
            # Add the tapered shoulder to the same spatial bins as its deck.
            rows=self.regional_spans[owner]
            for span in (rows if first else reversed(rows)):
                station=self.anchors[owner,span[3]][-1]
                distance=station if first else self.lengths[owner]-station-span[5]
                if distance>=run:break
                for cell in crossing_cells(span[3],span[4],main[0]):
                    if span not in self.cells.setdefault(cell,[]):self.cells[cell].append(span)

    def fit_fork_levels(self,left,right):
        # Pair stations by distance from the fork, even when one way is
        # reversed or the two arms have different mesh subdivisions.
        for arm,peer in ((left,right),(right,left)):
            levels=self.fork_levels.setdefault(arm[1],{})
            rows=self.regional_spans[arm[1]]
            other=self.regional_spans[peer[1]]
            outward=iter(other if peer[2] else reversed(other))
            span=next(outward)
            station=peer_start=0.
            shared_width=arm[0]+peer[0]
            for row in (rows if arm[2] else reversed(rows)):
                station+=row[5]
                point=row[4] if arm[2] else row[3]
                while peer_start+span[5]<station:
                    peer_start+=span[5]
                    span=next(outward,None)
                    if span is None:break
                if span is None:break
                t=(station-peer_start)/span[5]
                if not peer[2]:t=1.-t
                a,b=span[3:5]
                gap=math.hypot(point[0]-a[0]-t*(b[0]-a[0]),point[1]-a[1]-t*(b[1]-a[1]))
                # A map way may end inside the fork while the physical
                # deck continues. The terrain there is *under* the road.
                # Anchor both sides of that joint to the overlapping arm.
                if (gap<shared_width and span[1]!='tunnel' and len(self.joins.get(point,()))==2
                        and arm[1] in self.joins[point] and point not in self.entries[arm[1]]
                        and all(self.regional_spans[k][0][1] in ('motorway','motorway_link')
                                for k in self.joins[point])):
                    self.fork_joints[point]=span,t
                    # A wheel can still be supported by the other arm
                    # as the route advances to the next through way.
                    # Keep the ordinary footprint and height tests.
                    for k in self.joins[point]:
                        self.connected_decks[k].add(peer[1])
                        self.connected_decks[peer[1]].add(k)
                # Fade once the two pavement footprints separate. Keep the
                # independently connected far endpoints at their surveyed grade.
                blend=min(1.,2.-gap/shared_width,
                          (min(self.lengths[arm[1]],self.lengths[peer[1]])-station)/shared_width)
                if blend<=0.:break
                levels.setdefault(point,[]).append((span,t,blend,peer[2],station))

    def is_tunnel(self,deck):
        spans=self.regional_spans.get(deck)
        return bool(spans and spans[0][1]=='tunnel')

    def outgoing_lane_taper(self,deck,lanes):
        """Side, tip and length of the auxiliary lane that ends on this deck."""
        if lanes<2 or deck is None or deck<0:return None
        key=(deck,lanes)
        if key not in self.traffic_tapers:
            taper=None
            spans=self.regional_spans.get(deck)
            if spans and spans[0][1] in ('cut','tunnel'):
                count,backward,reverse=passage_stripes(deck,lanes)
                if count==lanes and not backward:
                    for end,side in passage_lane_tapers(self,deck,count,backward,reverse):
                        if end!=int(reverse):
                            tip=spans[-1][4] if end else spans[0][3]
                            taper=(-side if reverse else side,tip,min(45.,self.lengths[deck]/2))
            self.traffic_tapers[key]=taper
        return self.traffic_tapers[key]

    def end_distance(self,deck,x,z):
        spans=self.regional_spans[deck]
        return min(math.dist((x,z),node) for node in (spans[0][3],spans[-1][4]))

    def shares_light(self,viewer,source,x,z,px,pz):
        """A beam can cross a way boundary at a common opening."""
        if viewer==source:return True
        inside=self.is_tunnel(viewer)
        if not inside and not self.is_tunnel(source):return True
        tunnel,other=(viewer,source) if inside else (source,viewer)
        spans=self.regional_spans[tunnel]
        for node in (spans[0][3],spans[-1][4]):
            owners=self.joins[node]
            if other not in owners:
                if other not in (None,-1) or node not in self.entries[tunnel]:continue
                if any(self.is_tunnel(deck) for deck in owners if deck!=tunnel):continue
            if math.dist((x,z),node)+math.dist((px,pz),node)<145.:return True
        return False

    def fix_passage_profiles(self,levels):
        """Fix each connected road's profile before terrain tiles start arriving."""
        self.fixed_passages.clear()
        self.profiles.survey=None
        def reference(x,z):
            point=(x,z)
            return levels[point] if point in levels else self.height(x,z)
        self.passage_reference={node:reference(*node) for node in self.grade_anchors}
        profiles={}
        for owner,rows in self.regional_spans.items():
            if rows[0][1] not in ('cut','tunnel'):continue
            fitted=[self.fitted_span(row,reference) for row in rows]
            if rows[0][1]=='tunnel':
                # Endpoint corrections alone can lift the bore through the
                # terrain or a building. Leave cover for the roof and ease
                # back to the independent grade beyond a shared lining.
                # Do this before publishing any arm so fitting is order independent.
                stations=[self.anchors[owner,row[3]][-1] for row in rows]+[self.lengths[owner]]
                last=fitted[-1]
                heights=[row[6] for row in fitted]+[last[6]+last[5]*last[7]]
                # A short bore can cross a hillside steeper than the grade
                # limit. A reachable portal is a hard constraint, not an
                # interior station that can be lowered to meet that limit.
                for index,node in ((0,rows[0][3]),(-1,rows[-1][4])):
                    if node in self.entries[owner] and node in self.passage_mouths:
                        heights[index]=reference(*node)
                cover=self.tunnel_roofs.get(owner,DEFAULT_TUNNEL_ROOF)+1.
                for i in range(1,len(rows)):
                    height=levels.get(rows[i][3])
                    if height is not None:heights[i]=min(heights[i],height-cover)
                y=passage_profile(stations,heights)
                fitted=[(*row[:6],y[i],(y[i+1]-y[i])/row[5]) for i,row in enumerate(fitted)]
            for row in fitted:profiles[owner,row[3]]=row
        self.fixed_passages=profiles

    def sidewalk_layer(self,owner,ways,layers):
        """Require the same elevated street edge along the length of a walk."""
        rows=self.regional_spans[owner]
        if len(rows)<3 or not layers:return 1
        matches=None
        for i in (len(rows)//4,len(rows)//2,3*len(rows)//4):
            _,_,half,a,b,length,_,_=rows[i]
            x,z=(a[0]+b[0])/2,(a[1]+b[1])/2
            close=set()
            for cell in crossing_cells((x,z),(x,z),half+1.):
                for k,kind,w,u,v,run,_,_ in self.cells.get(cell,()):
                    if kind in ('footway','cut','tunnel') or k>=len(ways):continue
                    dx,dz=(v[0]-u[0])/run,(v[1]-u[1])/run
                    if abs((b[0]-a[0])*dx+(b[1]-a[1])*dz)<.98*length:continue
                    if not 0<=(x-u[0])*dx+(z-u[1])*dz<=run:continue
                    side=(x-u[0])*dz-(z-u[1])*dx
                    if w-1.<=abs(side)<=w+half+1.:close.add((k,side>0))
            matches=close if matches is None else matches & close
            if not matches:return 1
        if len(matches)!=1:return 1
        road,_=matches.pop()
        return way_layer(ways[road][3],layers)

    def lower_spans(self,owner,*,open_cuts=False):
        """Find transverse lower lanes, or the open pavement over a bore."""
        hits={}
        rows=self.regional_spans[owner]
        for _,_,width,a,b,run,_,_ in rows:
            dx,dz=(b[0]-a[0])/run,(b[1]-a[1])/run
            for cell in crossing_cells(a,b):
                for lower in self.cells.get(cell,()):
                    k,_,half,p,q,length,_,_=lower
                    if k in self.connected_decks[owner] or lower[1]=='footway':continue
                    if open_cuts:
                        if lower[1]!='cut':continue
                    elif lower[1] not in ('tunnel','cut') and self.layers.get(k,math.inf)>=self.layers[owner]:continue
                    u,v=(q[0]-p[0])/length,(q[1]-p[1])/length
                    det=dx*v-dz*u
                    if abs(det)<.3:continue
                    x,z=p[0]-a[0],p[1]-a[1]
                    at=(x*v-z*u)/det
                    along=(x*dz-z*dx)/det
                    if not (0<=at<=run and 0<=along<=length):continue
                    center=self.anchors[owner,a][-1]+at
                    # A skew crossing can cover several *lower* spans.
                    # Check both ends of each covered interval. The gradient
                    # can change sign before the far edge of the upper deck.
                    cosine=abs(dx*u+dz*v)
                    reach=(half+width*cosine)/abs(det)
                    across=(width+half*cosine)/abs(det)
                    station=self.anchors[k,p][-1]+along
                    sites=set()
                    for segment in self.regional_spans[k]:
                        lo=self.anchors[k,segment[3]][-1]
                        if lo>station+across:break
                        if lo+segment[5]<station-across:continue
                        sites.add((segment,max(0.,station-across-lo)))
                        sites.add((segment,min(segment[5],station+across-lo)))
                    for i,row in enumerate(rows):
                        start=self.anchors[owner,row[3]][-1]
                        if start<=center+reach and start+row[5]>=center-reach:
                            for j in (i,i+1):
                                if 0<j<len(rows):hits.setdefault(j,set()).update(sites)
        return hits

    def crossing_floor(self,sites,ground,initial=False):
        floor=-math.inf
        for lower,at in sites:
            # Joint estimates may span several layers. Use the original
            # grade here, then solve the interior in strict layer order.
            road=self.joined_span if initial and (lower[0] in self.bearing_decks or self.over_roads.get(lower[0])) else self.fitted_span
            h,grade=road(lower,ground)[-2:]
            clearance=self.tunnel_roofs.get(lower[0],DEFAULT_TUNNEL_ROOF)+1. if lower[1]=='tunnel' else 5.8
            floor=max(floor,h+grade*at+clearance)
        return floor

    def bearing_height(self,node,ground):
        limit=math.inf
        for owner in self.joins[node]:
            rows=self.regional_spans[owner]
            start=rows[0][3]==node
            other=self.joined_span(rows[-1] if start else rows[0],ground)
            y=other[6]+(other[5]*other[7] if start else 0.)
            # A surveyed bearing between here and the far landing already
            # forces the road up. Do not dip back down at the map seam.
            reachable=y+MAX_APPROACH_GRADE*self.lengths[owner]
            for point,supports in self.crossing_supports.get(owner,{}).items():
                anchor=self.anchors.get((owner,point))
                if not anchor:continue
                d=anchor[-1] if start else self.lengths[owner]-anchor[-1]
                for weight,_,_,samples in supports:
                    if weight==1.:
                        reachable=max(reachable,max(ground(*p) for p in samples)+5.8+MAX_APPROACH_GRADE*d)
            limit=min(limit,reachable)
        # Roads never use a footway as a lower deck, so a pedestrian
        # landing can use the final grade of the street below it.
        walk=all(self.regional_spans[k][0][1]=='footway' for k in self.joins[node])
        needed=max(self.crossing_floor(hits,ground,not walk)-.085*d for d,hits in self.bearings[node])
        # Attached spans with their own supports can continue the lift
        # through a map split. A bare approach still needs its landing.
        supported=all(self.over_roads.get(k) or self.crossing_supports.get(k) for k in self.joins[node])
        return needed if supported or (walk and not any(node in self.entries[k] for k in self.joins[node])) else min(limit,needed)

    def highway_profile(self,owner,ground):
        rows=self.regional_spans[owner]
        stations=[0.]
        levels=[]
        floors={}
        for i,row in enumerate(rows):
            _,_,_,a,_,length,y,g=self.joined_span(row,ground)
            levels.append(y)
            stations.append(stations[-1]+length)
            for weight,_,_,sites in self.crossing_supports.get(owner,{}).get(a,()):
                # Only directly supported stations have unit bearing weight.
                if weight==1.:floors[i]=max(ground(*site) for site in sites)+5.8
        levels.append(y+length*g)
        for i,node in ((0,rows[0][3]),(-1,rows[-1][4])):
            if node in self.bearings:
                levels[i]=max(levels[i],self.bearing_height(node,ground))
        for i,sites in self.over_roads.get(owner,{}).items():
            needed=self.crossing_floor(sites,ground)
            # Keep the surveyed street bearings. A secondary constraint
            # close to an abutment must not fold an approach vertically.
            needed=min(needed,levels[0]+MAX_APPROACH_GRADE*stations[i],
                       levels[-1]+MAX_APPROACH_GRADE*(stations[-1]-stations[i]))
            floors[i]=max(floors.get(i,-math.inf),needed)
        # The ground can climb immediately past a descending deck. Ease
        # into its tangent over the last few spans before applying clearance.
        if stations[-1]>=80.:
            for end,inside in ((0,1),(-1,-2)):
                a=rows[0][3] if end==0 else rows[-1][4]
                if not self.ground_edge(owner,a):continue
                b=rows[0][4] if end==0 else rows[-1][3]
                unit=20./math.dist(a,b)
                outside=ground(a[0]+unit*(a[0]-b[0]),a[1]+unit*(a[1]-b[1]))
                if levels[inside]<=levels[end] or outside<=ground(*a):continue
                for i in range(1,len(stations)-1):
                    d=abs(stations[i]-stations[end])
                    # Integrate a linear grade change from level to the
                    # highway limit, then continue along the same tangent.
                    ease=min(d,40.)
                    levels[i]=min(levels[i],levels[end]+.085*(d-ease+ease*ease/80.))
        vertical_curve(stations,levels,floors)
        return tuple((*row[:6],levels[i],(levels[i+1]-levels[i])/row[5])
                     for i,row in enumerate(rows))

    def fitted_span(self,span,ground):
        owner=span[0]
        highway=span[1] in ('motorway','motorway_link') and len(self.regional_spans[owner])>=3
        chain=self.passage_runs.get(owner) if self.fixed_passages else None
        if (owner,span[3]) in self.shared or not (chain or highway or owner in self.bearing_decks or self.over_roads.get(owner)):
            return self.joined_span(span,ground)
        # Rendering workers and collision queries may use different survey
        # generations at the same time. Cache only the current one per thread.
        survey=getattr(getattr(ground,'__self__',None),'elevation',ground)
        cache=self.profiles
        if getattr(cache,'survey',None) is not survey:
            cache.survey=survey
            cache.rows={}
        if chain:
            key=owner,span[3]
            if key not in cache.rows:self.fit_crossing_run(chain,ground,cache.rows)
            return cache.rows[key]
        if owner not in cache.rows:
            cache.rows[owner]=self.highway_profile(owner,ground)
        return cache.rows[owner][self.anchors[owner,span[3]][-2]]

    def joined_span(self,span,ground):
        fitted=self.unjoined_span(span,ground)
        peers=self.fork_levels.get(span[0])
        if not peers or (span[0],span[3]) in self.fixed_passages:return fitted
        _,_,_,a,b,run,h,grade=fitted
        levels=[h,h+run*grade]
        for i,point in enumerate((a,b)):
            original=levels[i]
            for peer,t,blend,first,station in peers.get(point,()):
                other=self.unjoined_span(peer,ground)
                top=other[6]+t*other[5]*other[7]
                # Start with the higher bridge deck or the lower tunnel
                # floor. Respect the other arm's grade budget as well as
                # our own, or smoothing pulls the two profiles apart again.
                far=self.regional_spans[peer[0]][-1 if first else 0]
                *_,length,base,slope=self.unjoined_span(far,ground)
                landing=base+length*slope if first else base
                rise=.085*(self.lengths[peer[0]]-station)
                if span[1]=='tunnel':
                    shared=max(min(original,top),landing-rise)
                else:
                    shared=min(max(original,top),landing+rise)
                levels[i]+=blend*(shared-levels[i])
        if levels[0]==h and levels[1]==h+run*grade:return fitted
        return (*fitted[:6],levels[0],(levels[1]-levels[0])/run)

    @staticmethod
    def shared_span(span,shared,ground):
        deck,path,on_deck=shared
        def level(p):
            if on_deck:return deck.level(p,ground)
            # Blend the borrowed footway approach back into its own survey.
            y=ground(*p)+.055
            near=min(math.dist(p,deck.start),math.dist(p,deck.end))
            blend=1.-min(1.,max(0.,near-deck.width-deck.walk)/12.)
            return y+blend*(deck.level(p,ground)-y)
        a,b=level(span[3]),level(span[4])
        return (*span[:2],span[2] if path else deck.width,*span[3:6],a+(.15 if path else 0.),(b-a)/span[5])

    def unjoined_span(self,span,ground):
        row=self.surveyed_span(span,ground)
        if span[1] not in ('motorway','motorway_link'):return row
        start,end,_,_,fraction,step,_,_=self.anchors[span[0],span[3]]
        if start not in self.fork_joints and end not in self.fork_joints:return row
        # Carry the joint into both approaches. Adjusting only the last
        # vertex leaves a dip just before the way boundary.
        rows=self.regional_spans[span[0]]
        first=self.surveyed_span(rows[0],ground)
        last=self.surveyed_span(rows[-1],ground)
        levels=[first[6],last[6]+last[5]*last[7]]
        for i,node in enumerate((start,end)):
            if node in self.fork_joints:
                peer,t=self.fork_joints[node]
                other=self.surveyed_span(peer,ground)
                levels[i]=max(levels[i],other[6]+t*other[5]*other[7])
        delta=levels[1]-levels[0]
        length,y,g=row[5:]
        a=max(y,levels[0]+fraction*delta)
        b=max(y+length*g,levels[0]+(fraction+step)*delta)
        return (*row[:6],a,(b-a)/length)

    def surveyed_span(self,span,ground):
        if ground is self.height and span[1] not in ('tunnel','cut'):return span
        bridge,kind,width,a,b,length,y,grade=span
        shared=self.shared.get((bridge,a))
        if shared:return self.shared_span(span,shared,ground)
        if bridge in self.underpasses:
            floor=self.underpasses[bridge].floor
            y=floor(a,ground)
            return (*span[:6],y,(floor(b,ground)-y)/length)
        start,end,base_start,base_end,f,df,_,_=self.anchors[bridge,a]
        fixed=self.fixed_passages.get((bridge,a))
        if fixed is not None:
            # Only an exposed connection follows the local street up or down.
            # Ease that correction out before the next internal way boundary.
            at=self.anchors[bridge,a][-1]
            total=self.lengths[bridge]
            # On a short crossing both portals can receive the same large
            # change of datum. Blend across the whole bore so the midpoint
            # cannot retain the old height between two corrected endpoints.
            run=min(45.,total)
            start_y,end_y=fixed[6],fixed[6]+length*fixed[7]
            for node,d,e in ((start,at,at+length),(end,total-at,total-at-length)):
                if node not in self.passage_mouths or min(d,e)>=run:continue
                correction=ground(*node)-self.passage_reference[node]
                start_y+=correction*max(0.,1.-d/run)
                end_y+=correction*max(0.,1.-e/run)
            return (*fixed[:6],start_y,(end_y-start_y)/length)
        da=ground(*start)-base_start
        db=ground(*end)-base_end
        top=y+da+(db-da)*f
        rise=length*grade+(db-da)*df
        if kind in ('tunnel','cut'):
            start_y=min(ground(*p)+offset for p,offset in self.grade_anchors[start])
            end_y=min(ground(*p)+offset for p,offset in self.grade_anchors[end])
            total=self.lengths[bridge]
            at=self.anchors[bridge,a][-1]
            finish=min(top+rise,start_y+.085*(at+length),end_y+.085*(total-at-length))
            top=min(top,start_y+.085*at,end_y+.085*(total-at))
            rise=finish-top
        elif bridge in self.long_decks:
            # A distant abutment can leave the survey while we are still
            # driving across the deck. Keep its correction local to the
            # approach, with zero slope at both ends of the transition.
            def correction(fraction):
                t=min(1.,min(fraction,1.-fraction)*self.lengths[bridge]/256.)
                return (da if fraction<.5 else db)*(1.-t*t*(3.-2.*t))
            offset=correction(f)
            top=y+offset
            rise=length*grade+correction(f+df)-offset
        elif bridge in self.crossing_supports:
            bearings=self.crossing_supports[bridge]
            def lift(point):
                extra=0.
                for weight,base,fraction,sites in bearings.get(point,()):
                    fitted=base+da+(db-da)*fraction
                    floor=max(ground(*site) for site in sites)+5.8
                    extra+=weight*max(0.,floor-fitted)
                return extra
            start_lift,end_lift=lift(a),lift(b)
            top+=start_lift
            rise+=end_lift-start_lift
        return bridge,kind,width,a,b,length,top,rise/length

    def spans_at(self,x,z):
        for span in self.cells.get((math.floor(x/32),math.floor(z/32)),()):
            yield self.fitted_span(span,self.live_height)

    def openings(self,cell_x,cell_z,ground):
        """Pavement footprints where the terrain would obscure the roadway."""
        cx,cz=(cell_x+.5)*32,(cell_z+.5)*32
        candidates=set()
        for i in range(cell_x-4,cell_x+5):
            for j in range(cell_z-4,cell_z+5):
                candidates.update(s for s in self.cells.get((i,j),()) if s[1]!='footway')
        openings=[]
        # One opening per mapped edge, not per 8 m tessellation. Keep the
        # approaches open together, including from a low flying camera.
        for owner,path in self.underpasses.items():
            if abs(path.deck.start[0]-cx)>1400 or abs(path.deck.start[1]-cz)>1400:continue
            w=self.regional_spans[owner][0][2]
            for a,b in zip(path,path[1:]):
                length=math.dist(a,b)
                dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
                distance=math.hypot(cx-(a[0]+b[0])*.5,cz-(a[1]+b[1])*.5)
                floor=min(path.floor(a,ground),path.floor(b,ground))
                # The shader overlaps successive openings by 10 cm. Keep
                # intact terrain under the two exposed asphalt joints.
                inset=min(.5,length*.2)
                first=inset if a==path[0] and len(self.joins[a])==1 else 0.
                last=length-(inset if b==path[-1] and len(self.joins[b])==1 else 0.)
                at=self.anchors[owner,a][-1]
                sides=tuple(w+self.cut_offset(owner,d,side) for d in (at+first,at+last) for side in (-1,1))
                frame=(a[0]+dx*first,a[1]+dz*first,dx,dz)
                openings.append((distance,frame,(last-first,math.inf,floor,0.),sides))
        # The shader has 48 slots. Several parallel approaches can exhaust
        # them in a single block if every 8 m subdivision takes a slot.
        # Only straight, constant-width open cuts have no upper height
        # limit and can safely share a conservative lower bound.
        cuts={}
        for span in candidates:
            if span[0] in self.underpasses:continue
            deck,kind,w,a,b,length,y,grade=self.fitted_span(span,ground)
            if kind=='tunnel' and min(ground(*a)-y,ground(*b)-y-length*grade)>10.:continue
            dx,dz=(b[0]-a[0])/length,(b[1]-a[1])/length
            distance=math.hypot((a[0]+b[0])*.5-cx,(a[1]+b[1])*.5-cz)
            if kind not in ('tunnel','cut'):
                # A survey can pick up the top of an embankment or the deck
                # itself. Cut only the shallow intrusion above the paved span.
                if distance>96.:continue
                intrudes=False
                for at in (0.,length*.5,length):
                    u,v=a[0]+dx*at,a[1]+dz*at
                    top=y+grade*at
                    if any(.015<ground(u+dz*side,v-dx*side)-top<2.5 for side in (0.,-w,w)):
                        intrudes=True
                        break
                if not intrudes:continue
            widths=tuple(self.driving_width(span,d,side) for d in (0.,length) for side in (-1,1))
            ceiling=self.tunnel_roofs.get(deck,DEFAULT_TUNNEL_ROOF)+.18 if kind=='tunnel' else math.inf if kind=='cut' else 2.5
            if kind=='cut' and widths[:2]==widths[2:]:
                station=self.anchors[deck,a][-1]
                cuts.setdefault(deck,[]).append((station,a,b,dx,dz,widths,length,min(y,y+grade*length),distance))
            else:openings.append((distance,(*a,dx,dz),(length,ceiling,y,grade),widths))
        for pieces in cuts.values():
            last=None
            for _,a,b,dx,dz,widths,length,y,distance in sorted(pieces):
                if last==a:
                    near,(x,z,u,v),(run,_,floor,_),sides=openings[-1]
                    if sides==widths and abs(dx-u)+abs(dz-v)<1.e-6:
                        openings.pop()
                        a=(x,z)
                        length+=run
                        y=min(y,floor)
                        distance=min(distance,near)
                openings.append((distance,(*a,dx,dz),(length,math.inf,y,0.),widths))
                last=b
        return sorted(openings)[:48]

    def lining_limit(self,bridge,node,side):
        """Divide shoulder space where independently mapped tunnel linings overlap."""
        key=(bridge,node,side)
        if key in self.lining_limits:return self.lining_limits[key]
        rows=self.regional_spans[bridge]
        last=node==rows[-1][4]
        row=rows[-1] if last else rows[self.anchors[bridge,node][-2]]
        _,_,width,a,b,length,base,grade=row
        nx,nz=(b[1]-a[1])/length,(a[0]-b[0])/length
        level=base+grade*length if last else base
        x,z=node
        cx,cz=math.floor(x/32),math.floor(z/32)
        limit=math.inf
        for i in range(cx-1,cx+2):
            for j in range(cz-1,cz+2):
                for owner,kind,w,u,v,run,y,g in self.cells.get((i,j),()):
                    if kind not in ('tunnel','cut') or owner in self.connected_decks[bridge]:continue
                    dx,dz=(v[0]-u[0])/run,(v[1]-u[1])/run
                    if abs(nx*dx+nz*dz)>.35:continue
                    station=(x-u[0])*dx+(z-u[1])*dz
                    # Staggered mouths can be several metres apart along
                    # the road. Keep the divider narrow through both ends
                    # instead of flaring it into the neighboring exit lane.
                    margin=max(width,w)
                    if not -margin<=station<=run+margin:continue
                    station=max(0.,min(run,station))
                    gap=side*((u[0]+station*dx-x)*nx+(u[1]+station*dz-z)*nz)
                    # Stacked alignments share no lateral shoulder. But a
                    # narrowing separator must not suddenly restore both
                    # shoulders when the available room falls below their
                    # combined minimum. Keep each wall outside its lanes.
                    if gap<=max(width,w)-MEDIAN_ALLOWANCE or gap>width+w+2*PULLOUT_WIDTH:continue
                    separation=abs(level-y-station*g)
                    crown=self.tunnel_roofs.get(bridge if level<=y+station*g else owner,DEFAULT_TUNNEL_ROOF)+.45
                    if separation>=crown+.95:continue
                    room=max(width-MEDIAN_ALLOWANCE,(gap+width-w)*.5-.12)
                    # Restore the shoulder gradually once the roof clears the other floor.
                    limit=min(limit,room+max(0.,separation-crown)*(PULLOUT_WIDTH+1.)/.95)
        self.lining_limits[key]=limit
        return limit

    def driving_width(self,span,along,lateral):
        bridge,kind,width,a,_,length,_,_=span
        side=1 if lateral>0. else -1
        if kind not in ('cut','tunnel'):
            shoulders=self.fork_shoulders.get(bridge)
            if not shoulders:return width
            start,end,_,_,_,_,_,station=self.anchors[bridge,a]
            extra=0.
            for node,d in ((start,station+along),(end,self.lengths[bridge]-station-along)):
                taper=shoulders.get((node,side))
                if taper:extra=max(extra,taper[0]*(1.-d/taper[1]))
            return width+extra
        key=bridge,a,side
        widths=self.passage_widths.get(key)
        if widths is None:
            start,end,_,_,_,_,_,station=self.anchors[bridge,a]
            total=self.lengths[bridge]
            def width_at(d,node):
                w=width
                if bridge in self.underpasses:w+=self.cut_offset(bridge,d,side)
                for tip,(terminal,distance) in enumerate(((start,d),(end,total-d))):
                    if (bridge,tip) in self.cut_tapers:continue
                    join=self.passage_ends.get((bridge,terminal))
                    if join and distance<18.:w=max(w,width+(join[0]-width)*(1.-distance/18.))
                if kind=='tunnel' and side>0:w+=passage_pullout(d,total)
                if bridge not in self.underpasses:
                    w=min(w,self.lining_limit(bridge,node,side))
                return w
            widths=width_at(station,a),width_at(station+length,span[4])
            self.passage_widths[key]=widths
        left,right=widths
        return left+(right-left)*along/length

    def on_footprint(self,bridge,x,z):
        for span in self.cells.get((math.floor(x/32),math.floor(z/32)),()):
            owner,_,width,(ax,az),(bx,bz),length,_,_=span
            if owner!=bridge:continue
            dx,dz=(bx-ax)/length,(bz-az)/length
            along=max(0.,min(length,(x-ax)*dx+(z-az)*dz))
            if math.hypot(x-ax-dx*along,z-az-dz*along)<=self.driving_width(span,along,(x-ax)*dz-(z-az)*dx):return True
        return False

    def on_passage_roadway(self,x,y,z,survey):
        """Check the actor's own level, including the open cuts at a tunnel mouth."""
        for owner,kind,_,a,b,_,_,_ in self.cells.get((math.floor(x/32),math.floor(z/32)),()):
            if kind not in ('tunnel','cut'):continue
            heading=math.atan2(b[0]-a[0],b[1]-a[1])
            floor=self.lane_height(x,z,heading,math.inf,owner,survey=survey)
            if -1.<=y-floor<=3.:return True
        return False

    def joint_offset(self,x,z):
        """Small expansion seam at either abutment of the occupied bridge."""
        if self.deck is None:return 0.
        for bridge,_,width,(ax,az),(bx,bz),length,_,_ in self.cells.get((math.floor(x/32),math.floor(z/32)),()):
            if bridge!=self.deck:continue
            dx,dz=(bx-ax)/length,(bz-az)/length
            for u,v in self.entries.get(bridge,()):
                if (u,v) not in ((ax,az),(bx,bz)) or abs((x-u)*dz-(z-v)*dx)>width:continue
                gap=abs((x-u)*dx+(z-v)*dz)
                if gap<.65:return .045*(1.-gap/.65)
        return 0.

    def overhead(self,x,z,height):
        for _,_,width,(ax,az),(bx,bz),length,y,grade in self.spans_at(x,z):
            dx,dz=(bx-ax)/length,(bz-az)/length
            along=(x-ax)*dx+(z-az)*dz
            if 0<=along<=length and abs((x-ax)*dz-(z-az)*dx)<width and y+along*grade>height+1:
                return True
        return False

    def ground_edge(self,bridge,node):
        # Use the full surveyed crossfall at the join, then ease back to the
        # normal deck bank over the first span. Never fit an elevated crossing.
        spans=self.regional_spans[bridge]
        return (len(spans)>1 and spans[0][1] not in ('tunnel','cut','footway')
                and node in self.entries[bridge] and len(self.joins[node])==1)

    def lane_profile(self,span,height):
        bridge,kind,width,a,b,length,_,_=span
        nx,nz=(b[1]-a[1])/length,(a[0]-b[0])/length
        y,grade=self.fitted_span(span,height)[-2:]
        if (bridge,a) in self.shared:return y,grade,0.,0.
        first=pavement_bank(kind,*a,nx,nz,width,y,height,self.ground_edge(bridge,a))
        last=pavement_bank(kind,*b,nx,nz,width,y+length*grade,height,self.ground_edge(bridge,b))
        return y,grade,first,(last-first)/length

    def lane_height(self,x,z,heading,ground,deck=None,*,survey=None):
        # Traffic paths can span several hundred metres between original
        # nodes, while their recessed pavement is split into shorter edges.
        cell=math.floor(x/32),math.floor(z/32)
        if deck==-1:
            nearby=self.recessed_cells.get(cell)
            if not nearby:return ground if ground is not None else survey(x,z)
            deck=None
        else:nearby=self.cells.get(cell,())
        # A vehicle on a crossing street stays below the elevated lanes.
        # Resolve by tangent and lateral distance independently of the camera.
        height=survey if survey is not None else self.live_height
        if survey is not None and survey is not self.lane_survey:
            self.lane_profiles.clear()
            self.lane_survey=survey
        best=None
        sn,cs=math.sin(heading),math.cos(heading)
        for span in nearby:
            bridge,kind,width,(ax,az),(bx,bz),length,_,_=span
            dx,dz=(bx-ax)/length,(bz-az)/length
            if kind=='footway' and not self.allow_paths:continue
            if deck is not None and bridge!=deck:continue
            alignment=abs(dx*sn+dz*cs)
            if deck is None and alignment<.92:continue
            along=max(0.,min(length,(x-ax)*dx+(z-az)*dz))
            gap=math.hypot(x-ax-dx*along,z-az-dz*along)
            # Most nearby spans are outside their nominal width. Only
            # passages and fork shoulders can extend beyond that envelope.
            if gap>width and kind not in ('cut','tunnel') and bridge not in self.fork_shoulders:continue
            if gap<=self.driving_width(span,along,(x-ax)*dz-(z-az)*dx):
                # Survey elevation affects the deck height only after the lane matches in plan.
                profile=self.lane_profiles.get(span) if survey is not None else None
                if profile is None:
                    profile=self.lane_profile(span,height)
                    if survey is not None:self.lane_profiles[span]=profile
                y,grade,first,bank_grade=profile
                top=y+grade*along
                bank=first+bank_grade*along
                lateral=(x-ax)*dz-(z-az)*dx
                candidate=(gap+8*(1-alignment),top+bank*lateral)
                if best is None or candidate<best:best=candidate
        if best:return best[1]
        return ground if ground is not None else survey(x,z)

    def departure_deck(self,a,b):
        """Match a routed departure to a unique mapped road span at a crossing."""
        from pnw.road_autopilot import projection
        length=math.dist(a,b)
        if length<1.:return None
        # Planner legs may cover many short mesh spans. Match a short length of
        # the departing centerline, before adding the vehicle's lane offset.
        fraction=min(1.,5./length)
        ahead=(a[0]+(b[0]-a[0])*fraction,a[1]+(b[1]-a[1])*fraction)
        def decks_at(point):
            cell=tuple(math.floor(axis/32) for axis in point)
            return {deck for deck,kind,_,start,end,*_ in self.cells.get(cell,())
                    if kind!='footway' and math.dist(point,projection(start,end,*point)[:2])<=.25}
        matches=decks_at(a)&decks_at(ahead)
        return next(iter(matches)) if len(matches)==1 else None

    def crosses_ground_entry(self,bridge,outside,inside,tolerance):
        """Compare the two surfaces where the movement crosses an abutment."""
        if outside is None or inside is None:return False
        rows=self.regional_spans[bridge]
        for node in self.entries[bridge]:
            first=node==rows[0][3]
            span=rows[0] if first else rows[-1]
            a,b,run=span[3:6]
            dx,dz=(b[0]-a[0])/run,(b[1]-a[1])/run
            sign=1. if first else -1.
            before=sign*((outside[0]-node[0])*dx+(outside[1]-node[1])*dz)
            after=sign*((inside[0]-node[0])*dx+(inside[1]-node[1])*dz)
            if not before<=0.<=after or after==before:continue
            t=-before/(after-before)
            u=outside[0]+t*(inside[0]-outside[0])
            v=outside[1]+t*(inside[1]-outside[1])
            lateral=(u-node[0])*dz-(v-node[1])*dx
            station=0. if first else run
            if abs(lateral)>self.driving_width(span,station,lateral):continue
            y,grade,bank,bank_grade=self.lane_profile(span,self.live_height)
            top=y+grade*station+(bank+bank_grade*station)*lateral
            if abs(top-self.live_height(u,v))<tolerance:return True
        return False

    def move_supported(self,x,z,ground,step_height,preferred=None):
        """Leave a deck only where it meets a reachable surface."""
        old_deck,old_height,old_pos=self.deck,self.last_height,self.last_position
        height=self.sample(x,z,ground,update=True,preferred=preferred)
        if (old_deck is not None and self.deck is None and abs(height-old_height)>step_height
                and not self.crosses_ground_entry(old_deck,(x,z),old_pos,step_height)):
            self.deck,self.last_height,self.last_position=old_deck,old_height,old_pos
            return False
        return True

    def sample(self,x,z,ground,update=False,preferred=None):
        if self.deck is None and not update:return ground
        support=self.reachable_deck(x,z,ground,preferred)
        if update:
            self.last_position=(x,z)
            self.deck,self.last_height=support if support else (None,None)
        return support[1] if support else ground

    def reachable_deck(self,x,z,ground,preferred=None):
        """Preview deck support at a movement sample without committing the move."""
        best=None
        for span in self.cells.get((math.floor(x/32),math.floor(z/32)),()):
            bridge,kind,width,(ax,az),(bx,bz),length,_,_=span
            if kind=='footway' and not self.allow_paths:continue
            if self.deck is not None and bridge not in self.connected_decks[self.deck]:continue
            dx,dz=(bx-ax)/length,(bz-az)/length
            projected=(x-ax)*dx+(z-az)*dz
            along=max(0.,min(length,projected))
            gap=math.hypot(x-ax-dx*along,z-az-dz*along)
            # At a ground-level abutment or portal, pavement ends at the
            # endpoint plane. Carrying its height into a slope creates a ledge.
            if projected!=along:
                tip=(ax,az) if projected<0 else (bx,bz)
                if tip in self.entries[bridge]:continue
                # A short penultimate span has a round proximity cap that can
                # reach past the final cross-section. Clip it at the road end
                # before its stale height can catch a car leaving the bridge.
                outside=False
                for node in self.entries[bridge]:
                    if math.dist(tip,node)>width or math.dist((x,z),node)>width:continue
                    rows=self.regional_spans[bridge]
                    inside=rows[0][4] if rows[0][3]==node else rows[-1][3]
                    if (x-node[0])*(inside[0]-node[0])+(z-node[1])*(inside[1]-node[1])<0:
                        outside=True
                        break
                if outside:continue
            if gap>self.driving_width(span,along,(x-ax)*dz-(z-az)*dx):continue
            if self.deck is None:
                if not any(math.hypot(x-u,z-v)<width+4 for u,v in self.entries[bridge]):continue
                if self.last_position:
                    mx,mz=x-self.last_position[0],z-self.last_position[1]
                    movement=math.hypot(mx,mz)
                    if movement>=.001 and abs(dx*mx+dz*mz)<=.75*movement:continue
            elif bridge!=self.deck:
                # A fork can share pavement well beyond its mapped node.
                at_join=any(self.deck in self.joins.get(pt,()) and math.dist((x,z),pt)<width+4
                            for pt in ((ax,az),(bx,bz)))
                if not at_join and not (self.last_position and self.on_footprint(bridge,*self.last_position)):continue
            y,grade,first,bank_grade=self.lane_profile(span,self.live_height)
            top=y+grade*along
            bank=first+bank_grade*along
            top+=bank*((x-ax)*dz-(z-az)*dx)
            if self.deck is None and abs(top-ground)>=.8:
                if not self.crosses_ground_entry(bridge,self.last_position,(x,z),.8):continue
            if self.deck is not None and bridge!=self.deck and abs(top-self.last_height)>=.85:continue
            candidate=(abs(projected-along)>.001,bridge!=preferred,bridge!=self.deck,gap,bridge,top)
            if best is None or candidate<best:best=candidate
        return best[-2:] if best else None


def bridge_mesh(height,quad,box,spans=None,detail_cells=None,roads=None):
    from itertools import groupby
    from pnw.regional_scenery import database_path
    road_path=database_path().resolve()
    height=lru_cache(maxsize=16384)(height)
    if spans is None:spans=list(bridge_spans(height,False))
    if roads is not None:
        # Check both sides of a tile boundary before closing a merge barrier.
        @lru_cache(maxsize=256)
        def neighbors(cell):
            return tuple(roads.fitted_span(span,height) for span in roads.cells.get(cell,()))
    else:
        index={}
        for span in spans:
            _,_,w,a,b,_,_,_=span
            for i in range(math.floor((min(a[0],b[0])-w)/32),math.floor((max(a[0],b[0])+w)/32)+1):
                for j in range(math.floor((min(a[1],b[1])-w)/32),math.floor((max(a[1],b[1])+w)/32)+1):
                    index.setdefault((i,j),[]).append(span)
        neighbors=index.get
    for _,parts in groupby(spans,key=lambda row:row[0]):
        connected=[]
        for span in parts:
            if connected and span[3]!=connected[-1][4]:
                bridge_sections(connected,height,quad,box,neighbors,detail_cells,roads,road_path)
                connected=[]
            connected.append(span)
        bridge_sections(connected,height,quad,box,neighbors,detail_cells,roads,road_path)


@lru_cache(maxsize=1)
def bridge_stripes():
    import sqlite3
    from pnw.regional_scenery import database_path
    with sqlite3.connect(database_path().resolve().as_uri()+'?mode=ro',uri=True) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='bridge_styles'").fetchone():return {}
        offset=len(overpasses(False))
        styles={}
        for table in ('regional_bridges','passages'):
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name=?",(table,)).fetchone():continue
            rows=db.execute(f'SELECT bridge_styles.lanes,backward,reversed FROM {table} LEFT JOIN bridge_styles USING(way) ORDER BY way')
            for lanes,backward,reverse in rows:
                if lanes:styles[offset]=(lanes,backward,reverse)
                offset+=1
        return styles


@lru_cache(maxsize=2)
def tunnel_ceilings(path):
    """Translate mapped clearances into roof heights above the driving surface."""
    import sqlite3
    if path is None or not path.is_file():
        return {}
    with sqlite3.connect(path.as_uri()+'?mode=ro', uri=True) as db:
        if 'clearance' not in {r[1] for r in db.execute('PRAGMA table_info(passages)')}:
            return {}
        offset = len(overpasses(False, path)) + db.execute('SELECT count(*) FROM regional_bridges').fetchone()[0]
        # The lowest light fitting hangs 15 cm below the roof.
        return {i: height + .15 for i, (height,) in enumerate(
            db.execute('SELECT clearance FROM passages ORDER BY way'), offset) if height is not None}


@lru_cache(maxsize=512)
def passage_stripes(bridge, lanes):
    style=bridge_stripes().get(bridge)
    if style:return style
    # Older packs retained the directed traffic paths, even though only
    # bridges had explicit striping metadata.
    from pnw.traffic import traffic_tile
    from pnw.regional_scenery import database_path
    decks=overpasses()
    if bridge < len(decks) and decks[bridge][1] in ('cut','tunnel'):
        points=decks[bridge][3]
        for a,b in zip(points,points[1:]):
            if a==b:continue
            x,z=(a[0]+b[0])/2,(a[1]+b[1])/2
            for _,route in traffic_tile(database_path().resolve(),math.floor(x/512),math.floor(z/512)):
                for i in route[2].get((math.floor(x/256),math.floor(z/256)),()):
                    _,_,dx,dz,_,one_way_lanes,deck=route[0][i]
                    if deck==bridge:
                        reverse=(b[0]-a[0])*dx+(b[1]-a[1])*dz<0
                        return lanes,0 if one_way_lanes else lanes//2,reverse
            break
    return lanes,0,False


def passage_lane_tapers(roads, bridge, lanes, backward, reverse):
    """Find one-lane drops into a connected, narrower one-way bore."""
    if roads is None or backward or lanes < 2:
        return ()
    whole = roads.regional_spans[bridge]
    ends = (whole[0][3], whole[-1][4])
    tapers = []
    for end, node in enumerate(ends):
        adjacent = roads.joins[node] - {bridge}
        if len(adjacent) != 1 or (bridge, node) not in roads.passage_ends:
            continue
        other = adjacent.pop()
        rows = roads.regional_spans[other]
        half = rows[0][2]
        count = round((half - PASSAGE_SHOULDER) / PASSAGE_HALF_LANE)
        if count != lanes - 1:
            continue
        count, opposing, reversed_way = passage_stripes(other, count)
        if opposing or count != lanes - 1:
            continue
        # A continuation leaves the node in the same travel direction.
        enters_here = bool(end) == bool(reverse)
        other_enters_here = (rows[-1][4] == node) == bool(reversed_way)
        if enters_here == other_enters_here:
            continue
        side = -1 if reverse else 1
        # If a ramp joins at the other end, its approach gives the side
        # occupied by the auxiliary lane, including left-side merges.
        fork = ends[1-end]
        branches = roads.joins[fork] - {bridge}
        if len(branches) == 2:
            main, ramp = sorted(branches, key=lambda k: roads.regional_spans[k][0][2], reverse=True)
            def tip(owner):
                spans = roads.regional_spans[owner]
                return spans[0][4] if spans[0][3] == fork else spans[-1][3]
            if roads.regional_spans[ramp][0][2] < roads.regional_spans[main][0][2]:
                a, b = tip(main), tip(ramp)
                span = whole[-1] if end == 0 else whole[0]
                dx, dz = span[4][0]-span[3][0], span[4][1]-span[3][1]
                # Compare unit tangents so unequal sample spacing has no effect.
                def lateral(point):
                    return ((point[0]-fork[0])*dz - (point[1]-fork[1])*dx) / math.dist(point, fork)
                side = 1 if lateral(b) > lateral(a) else -1
        tapers.append((end, side))
    return tapers


def retaining_wall_ceiling(start,end,neighbors):
    """Clip a road cut to the underside of any deck crossing the wall."""
    x,y,z=start
    dx,dz=end[0]-x,end[2]-z
    ceiling=math.inf
    for cell in crossing_cells((x,z),(end[0],end[2])):
        for _,kind,width,(a,b),(c,d),length,h,grade in neighbors(cell) or ():
            if kind in ('tunnel','cut'):continue
            # Clip the whole wall against the deck rectangle. A narrow
            # footbridge can pass between two widely spaced wall vertices.
            u,v=(c-a)/length,(d-b)/length
            lo,hi=0.,1.
            for position,delta,left,right in (
                    ((x-a)*u+(z-b)*v,dx*u+dz*v,0.,length),
                    ((x-a)*v-(z-b)*u,dx*v-dz*u,-width,width)):
                if abs(delta)<1.e-8:
                    if not left<=position<=right:break
                else:
                    t,r=(left-position)/delta,(right-position)/delta
                    lo,hi=max(lo,min(t,r)),min(hi,max(t,r))
                    if hi<lo:break
            else:
                for f in (lo,hi):
                    along=(x+f*dx-a)*u+(z+f*dz-b)*v
                    top=h+grade*along
                    if top>y+f*(end[1]-y):
                        ceiling=min(ceiling,top-.8)
    return ceiling


def bridge_sections(spans,height,quad,box,neighbors,detail_cells=None,roads=None,road_path=None):
    def normal(span):
        a,b,length=span[3:6]
        return (b[1]-a[1])/length,(a[0]-b[0])/length

    def joint(a,b):
        divisor=1+a[0]*b[0]+a[1]*b[1]
        return ((a[0]+b[0])/divisor,(a[1]+b[1])/divisor) if divisor>.25 else b

    normals=[normal(span) for span in spans]
    edges=[normals[0],*(joint(a,b) for a,b in zip(normals,normals[1:])),normals[-1]]
    chain=0.
    total=roads.lengths[spans[0][0]] if roads else sum(s[5] for s in spans)
    if roads is not None:
        bridge=spans[0][0]
        whole=roads.regional_spans[bridge]
        index,chain=roads.anchors[bridge,spans[0][3]][-2:]
        for idx,node in ((0,spans[0][3]),(-1,spans[-1][4])):
            join=roads.passage_ends.get((bridge,node))
            if join:edges[idx]=join[1]
        if index:edges[0]=joint(normal(whole[index-1]),normals[0])
        after=index+len(spans)
        if after<len(whole):edges[-1]=joint(normals[-1],normal(whole[after]))
    kind, half = spans[0][1:3]
    from pnw.native_geometry import FLIGHT_PAINT
    paint_material=FLIGHT_PAINT if detail_cells is not None else 0.
    deck_id=spans[0][0]
    passage=kind in ('tunnel','cut')
    @lru_cache(maxsize=128)
    def merge_candidates(cell):
        # Both sides of successive spans query the same neighbors. Expand
        # each envelope once per cell, keeping the precise bank test below.
        candidates=[]
        for other in neighbors(cell) or ():
            if other[0]==deck_id or (kind=='footway')!=(other[1]=='footway'):continue
            if passage and roads and other[0] not in roads.connected_decks[deck_id]:continue
            (u,v),(bu,bv)=other[3:5]
            w=other[2]
            if roads and (other[1] in ('cut','tunnel') or other[0] in roads.fork_shoulders):
                w=widest_driving_width(other)
            w+=(0. if passage else .12)+1e-6
            candidates.append((min(u,bu)-w,max(u,bu)+w,min(v,bv)-w,max(v,bv)+w,w,other))
        return candidates
    @lru_cache(maxsize=128)
    def widest_driving_width(other):
        # Passage widths interpolate between the ends. A fork shoulder takes
        # the wider of two linear tapers, so its maximum is at an end too.
        return max(roads.driving_width(other,at,side) for at in (0.,other[5]) for side in (-1,1))

    roof=roads.tunnel_roofs.get(deck_id,DEFAULT_TUNNEL_ROOF) if roads and kind=='tunnel' else DEFAULT_TUNNEL_ROOF
    # Old map packs classify covered roads through buildings as tunnels.
    # Keep the deck and markings, but don't put a portal or a sidewall
    # between adjacent lanes under a shared roof.
    open_sides=False
    if kind=='tunnel' and roads and total<120 and road_path:
        from pnw.regional_scenery import under_building
        open_sides=under_building(road_path,road_path.stat().st_mtime_ns,whole[0][3],whole[-1][4])
    guides=()
    if kind=='tunnel' and roads and not open_sides:
        from pnw.tunnel_signs import guide_boards,guide_sites
        guides=guide_sites().get((whole[0][3],whole[-1][4]),())
    inferred=roads is not None and deck_id in roads.underpasses
    mapped=roads.cut_styles.get(deck_id) if inferred else None
    if inferred and road_path:
        # Use exactly the miter of the adjoining ground mesh, including
        # bends just across a tile boundary.
        from pnw.regional_roads import road_joints
        path=roads.underpasses[deck_id]
        for idx,node,adjacent in ((0,spans[0][3],path[1]),(-1,spans[-1][4],path[-2])):
            if node not in (path[0],path[-1]) or len(roads.joins[node])!=1:continue
            joints,_=road_joints(road_path,math.floor(node[0]/512),math.floor(node[1]/512))
            joint_end=joints.get((node,adjacent))
            if joint_end and not joint_end[4]:
                sign=1 if idx==0 else -1
                edges[idx]=tuple(sign*v/half for v in joint_end[2:4])
    if mapped:
        from pnw.regional_roads import stripe_layout,dash_intervals
        markings=stripe_layout(*mapped,half)
    elif kind in ('cut','tunnel'):
        lanes,backward,reverse=passage_stripes(deck_id,max(1,round((half-PASSAGE_SHOULDER)/PASSAGE_HALF_LANE)))
        tapers=passage_lane_tapers(roads,deck_id,lanes,backward,reverse)
    next_pier=16.+32.*max(0,math.ceil((chain-16.)/32.))
    for i,(bridge,kind,half,(x,z),(ex,ez),length,base,grade) in enumerate(spans):
        dx,dz=(ex-x)/length,(ez-z)/length
        passage=kind in ('tunnel','cut')
        coarse=detail_cells is not None and (math.floor((x+ex)/1024),math.floor((z+ez)/1024)) not in detail_cells
        extensions={}
        extended=passage or (roads and bridge in roads.fork_shoulders)
        if extended:
            for side in (-1,1):
                if roads:
                    extensions[side]=tuple(roads.driving_width(spans[i],d,side)-half for d in (0.,length))
                else:
                    extensions[side]=tuple(passage_pullout(chain+d,total) if side==1 and kind=='tunnel' else 0. for d in (0.,length))
        if roads:
            first_ground=roads.ground_edge(bridge,(x,z))
            last_ground=roads.ground_edge(bridge,(ex,ez))
        else:
            exposed=not passage and len(spans)>1
            first_ground=exposed and i==0 and abs(base-height(x,z))<.25
            last_ground=exposed and i+1==len(spans) and abs(base+length*grade-height(ex,ez))<.25
        shared=roads.shared.get((bridge,(x,z))) if roads else None
        if shared and shared[1] and shared[2]:
            # The road mesh includes this walk. Keep its pedestrian surface
            # in the spatial index, without a second slab, rail or piers.
            chain+=length
            continue
        banks=(0.,0.) if shared else (pavement_bank(kind,x,z,*edges[i],half,base,height,first_ground),
               pavement_bank(kind,ex,ez,*edges[i+1],half,base+length*grade,height,last_ground))
        edge_band=.4 if inferred else .31 if passage else .56
        def section_point(end,lateral,rise):
            px,pz,py=(ex,ez,base+length*grade) if end else (x,z,base)
            nx,nz=edges[i+end]
            if extended and abs(lateral)>=half-edge_band:
                side=1 if lateral>0 else -1
                lateral+=side*extensions[side][end]
            u,v=px+nx*lateral,pz+nz*lateral
            return u,py+rise+banks[end]*lateral,v
        def edge_point(f,lateral,rise):
            if f==0:return section_point(0,lateral,rise)
            if f==1:return section_point(1,lateral,rise)
            ax,ay,az=section_point(0,lateral,rise)
            bx,by,bz=section_point(1,lateral,rise)
            return ax+(bx-ax)*f,ay+(by-ay)*f,az+(bz-az)*f
        def strip(left,h1,right,h2,color,material=0.):
            quad([section_point(0,left,h1),section_point(1,left,h1),
                  section_point(1,right,h2),section_point(0,right,h2)],color,material)
        if shared and shared[1]:
            strip(-half,0,half,0,(.57,.56,.53))
            chain+=length
            continue
        asphalt=(.27,.28,.28) if inferred else (.30,.31,.31)
        strip(-half,0,half,0,asphalt,.249)
        if inferred:
            # The adjacent road follows individual terrain triangles, while
            # the slab has one crossfall. Close the underside of the joint
            # below both surfaces, including the terrain clipping margin.
            for end,node in enumerate(((x,z),(ex,ez))):
                if node not in (whole[0][3],whole[-1][4]) or len(roads.joins[node])!=1:continue
                sign=1 if end else -1
                a,b=(section_point(end,side,0.) for side in (-half,half))
                def lip(p):
                    u,v=p[0]+sign*dx*1.5,p[2]+sign*dz*1.5
                    return u,min(p[1],height(u,v))-.08,v
                quad([a,lip(a),lip(b),b],asphalt,.249)
        if kind=='tunnel' and roads and not open_sides:
            # Close the visible thickness of the lining at a real portal. Tile
            # boundaries and joins inside the bore keep their through section.
            for end,node in enumerate(((x,z),(ex,ez))):
                if node not in (whole[0][3],whole[-1][4]):continue
                adjacent=roads.joins[node]-{bridge}
                if any(roads.regional_spans[k][0][1]=='tunnel' for k in adjacent):continue
                def rim(lateral,rise):
                    return section_point(end,lateral,rise)
                # Parallel portals can be staggered. The decorative jamb
                # must not project into the adjacent bore's exit lane.
                def jamb(side):
                    u,y,v=rim(side*(half+.42),0.)
                    for k,other,w,p,q,run,h,g in neighbors((math.floor(u/32),math.floor(v/32))) or ():
                        if k==bridge or other!='tunnel':continue
                        tx,tz=(q[0]-p[0])/run,(q[1]-p[1])/run
                        if abs(dx*tx+dz*tz)<.95:continue
                        d=max(0.,min(run,(u-p[0])*tx+(v-p[1])*tz))
                        if abs(y-h-g*d)<.85 and math.hypot(u-p[0]-tx*d,v-p[1]-tz*d)<w:
                            return side*half
                    return side*(half+.42)
                left,right=jamb(-1),jamb(1)
                for lo,hi,low,high in ((left,-half,-.65,roof),(half,right,-.65,roof),
                                       (left,right,roof,roof+.45)):
                    if lo==hi:continue
                    quad([rim(lo,low),rim(hi,low),rim(hi,high),rim(lo,high)],(.53,.54,.52),0.)
                # Give the lintel a top surface where it emerges from a bank.
                back=1. if not end else -1.
                a,b=rim(left,roof+.45),rim(right,roof+.45)
                quad([a,b,(b[0]+back*dx,b[1],b[2]+back*dz),
                          (a[0]+back*dx,a[1],a[2]+back*dz)],(.54,.55,.53),0.)
                # Lap the threshold under the approach. A vertical skirt here
                # would create a collision wall across the lane on a grade.
                a,b=rim(-half,0.),rim(half,0.)
                quad([a,b,(b[0]-back*dx,b[1]-1.2,b[2]-back*dz),
                          (a[0]-back*dx,a[1]-1.2,a[2]-back*dz)],(.30,.31,.31),.249)
        edge_paint=not passage and kind!='footway' and (not coarse or kind in ('motorway','motorway_link'))
        if edge_paint:
            lanes,backward,reverse=bridge_stripes().get(bridge,(max(1,round((half-.55)/1.8)),
                0 if kind.endswith('_link') or kind=='motorway' or half<3. else max(1,round((half-.55)/3.6)),False))
            stripe_color=(.86,.74,.40)
            for lane in range(1,lanes):
                stripe=-half+.55+(2*half-1.1)*lane/lanes
                change=0.
                if shared:
                    start,end=(shared[0].stripe_shift(bridge,lane,bridge_stripes(),roads.regional_spans,
                               station,roads.lengths[bridge]) for station in (chain,chain+length))
                    stripe+=start
                    change=end-start
                if lane==backward:
                    quad([edge_point(f,stripe+w+change*f,.025) for f,w in
                          ((0,-.075),(1,-.075),(1,.075),(0,.075))],stripe_color,paint_material)
                else:
                    at=-(chain%12.)
                    while at<length:
                        first,last=max(0.,at)/length,min(length,at+4.)/length
                        if last>first:
                            quad([edge_point(f,stripe+w+change*f,.025) for f,w in
                                  ((first,-.075),(last,-.075),(last,.075),(first,.075))],(.85,.85,.82),paint_material)
                        at+=12.
        if passage:
            def band_at(first,last,left,right,rise,color,material=0.,end_shift=0.,right_rise=None):
                points=[]
                top=rise if right_rise is None else right_rise
                for distance,lateral,h in ((first,left,rise),(last,left,rise),(last,right,top),(first,right,top)):
                    a=section_point(0,lateral,h)
                    b=section_point(1,lateral+end_shift,h)
                    points.append(tuple(u+(v-u)*distance/length for u,v in zip(a,b)))
                quad(points,color,material)

            if kind=='tunnel' and not open_sides:
                strip(-half,roof,half,roof,(.28,.29,.29),.248)
                if not coarse:
                    for station,panels in guides:
                        at=(total+station if station<0 else station)-chain
                        if 0<=at<length:
                            guide_boards(quad,x+dx*at,base+grade*at+roof-DEFAULT_TUNNEL_ROOF,z+dz*at,dx,dz,half,panels)
                    # Two rows of warm fixtures following the bore, with their
                    # own housings. Clip at span boundaries to keep spacing.
                    at=-(chain%12.)
                    while at<length:
                        start,end=max(0.,at),min(length,at+3.)
                        if start<end:
                            for side in (-1,1):
                                rail=side*(half-.65)
                                band_at(start,end,rail-.19,rail+.19,roof-.12,(.26,.27,.25),.248)
                                lip=rail-side*.19
                                band_at(start,end,lip,lip,roof-.12,(.42,.43,.40),.248,right_rise=roof)
                                band_at(start,end,rail-.115,rail+.115,roof-.15,(1.,.90,.68),.247)
                        at+=12.
            if mapped and not coarse:
                # section_point already moves the outside edge. Through
                # dividers translate together with the narrower road.
                start_shift=roads.cut_offset(bridge,chain,0)
                change=roads.cut_offset(bridge,chain+length,0)-start_shift
                for offset,edge,yellow in markings:
                    color=(.85,.70,.36) if yellow else (.85,.85,.8)
                    if not edge:offset+=start_shift
                    for lo,hi in (((0.,length),) if edge or yellow else dash_intervals(total,chain,length)):
                        band_at(lo,hi,offset-.075,offset+.075,.033,color,paint_material,
                                end_shift=0. if edge else change)
            elif not mapped and not coarse:
                paved=half-PASSAGE_SHOULDER
                white=(.88,.88,.82)
                yellow=(.94,.73,.27)
                for j in range(lanes+1):
                    offset=paved*(2*j/lanes-1)
                    shifts=[0.,0.]
                    for end,side in tapers:
                        # Move the through stripes together, closing only the
                        # auxiliary lane. At the join both edge lines and all
                        # through dividers coincide with the narrower bore.
                        outer = j == (lanes if side > 0 else 0)
                        delta = side * PASSAGE_HALF_LANE * (-1 if outer else 1)
                        run = min(45., total/2)
                        for k,station in enumerate((chain,chain+length)):
                            distance = total-station if end else station
                            shifts[k] += delta*max(0.,1.-distance/run)
                    offset+=shifts[0]
                    change=shifts[1]-shifts[0]
                    if j in (0,lanes):
                        color=yellow if backward==0 and j==(lanes if reverse else 0) else white
                        band_at(0.,length,offset-.065,offset+.065,.018,color,paint_material,end_shift=change)
                        # Flush shoulder drains follow the taper across span boundaries.
                        drain=math.floor(chain/24)*24
                        while drain<chain+length:
                            start=max(0.,drain-chain)
                            end=min(length,drain+.82-chain)
                            center=offset+(.50 if j else -.50)
                            if start<end:
                                band_at(start,end,center-.19,center+.19,.014,(.15,.16,.16),end_shift=change)
                            drain+=24
                    elif j==backward:
                        for side in (-1,1):
                            center=offset+side*.14
                            strip(center-.065,.018,center+.065,.018,yellow,paint_material)
                    else:
                        at=-(chain%12.)
                        while at<length:
                            start,end=max(0.,at),min(length,at+4.)
                            if start<end:band_at(start,end,offset-.065,offset+.065,.018,white,paint_material,end_shift=change)
                            at+=12.
        else:strip(-half,-.8,half,-.8,(.27,.28,.27))
        if open_sides:
            chain+=length
            continue
        for side in (-1,1):
            edge=side*half
            if shared:
                outer=edge+side*shared[0].walk
                strip(edge,0,edge,.15,(.56,.54,.50))
                strip(edge,.15,outer,.15,(.57,.56,.53))
                strip(outer,-.8,outer,1.05,(.46,.46,.44))
                strip(outer,1.05,outer-side*.22,1.05,(.67,.65,.61))
                strip(outer-side*.22,1.05,outer-side*.22,.15,(.53,.52,.49))
                strip(edge,-.8,outer,-.8,(.27,.28,.27))
                continue
            # Follow the mitered edge and open just the portion in a merge.
            # Sample at metre intervals so a narrow ramp can open a gap even
            # when neither the middle nor the ends of a span touch its lane.
            start=section_point(0,edge,0)
            end=section_point(1,edge,0)
            if kind=='cut':
                barrier=((edge,0.,edge,roof,(.36,.37,.36)),)
            elif passage:
                curb=edge-side*.30
                barrier=((edge,.16,edge,roof,(.36,.37,.36)),
                         (curb,.16,edge,.16,(.63,.63,.59)),
                         (curb,0.,curb,.16,(.54,.54,.51)))
            else:
                barrier=((edge,-.8,edge,.75,(.48,.48,.45)),
                         (edge,.75,edge-side*.24,.75,(.63,.63,.59)),
                         (edge-side*.24,.75,edge-side*.24,0,(.54,.54,.51)))
            ox,oz=side*dz*.24,-side*dx*.24
            x0,z0=start[0]+ox,start[2]+oz
            x1,z1=end[0]+ox,end[2]+oz
            left,right=sorted((x0,x1))
            bottom,top=sorted((z0,z1))
            edge_dx,edge_dz=x1-x0,z1-z0
            edge_length=math.hypot(edge_dx,edge_dz)

            # A fresh LRU wrapper on every short edge costs more than this
            # tiny, span-local lookup. The table dies with the current edge.
            edge_cells={}
            def edge_candidates(cell):
                if cell in edge_cells:return edge_cells[cell]
                # A neighbor must reach the sampled edge, even if both share a tile.
                hits=[]
                for l,r,b,t,w,other in merge_candidates(cell):
                    if r<left or l>right or t<bottom or b>top:continue
                    (u,v),(bu,bv)=other[3:5]
                    g0=(u-x0)*edge_dz-(v-z0)*edge_dx
                    g1=(bu-x0)*edge_dz-(bv-z0)*edge_dx
                    limit=w*edge_length
                    if min(g0,g1)>limit or max(g0,g1)<-limit:continue
                    hits.append((other,w))
                edge_cells[cell]=hits
                return hits
            # At grade a slip road can end on ordinary asphalt without a
            # second bridge in the deck index. Test the actual wall footprint
            # against ground lanes, retaining the rail on elevated crossings.
            ground_merge=kind in ('motorway','motorway_link','trunk','trunk_link') and any(
                abs(y-height(x,z))<1.6 for x,y,z in (start,end))
            if ground_merge:
                from pnw.carriageways import footprints,side as road_side
                pavement=footprints([(start[0],start[2]),(end[0],end[2])],road_path) if road_path and road_path.is_file() else ()
                ground_merge=bool(pavement)
            def in_merge(f):
                mx=start[0]+(end[0]-start[0])*f
                my=start[1]+(end[1]-start[1])*f
                mz=start[2]+(end[2]-start[2])*f
                # A side opens only when there is pavement beyond it. Testing
                # the wall itself removed both outer walls of coincident branches.
                mx+=ox
                mz+=oz
                state='edge'
                if ground_merge:
                    px,pz=mx-ox,mz-oz
                    for poly in pavement:
                        if (all(road_side(a,b,(mx,mz))>=0 for a,b in zip(poly,poly[1:]+poly[:1]))
                                and abs(my-height(px,pz))<.9):
                            return 'open'
                for other,widest in edge_candidates((math.floor(mx/32),math.floor(mz/32))):
                    _,other_kind,w,(u,v),(bu,bv),dist,bottom,slope=other
                    t=((mx-u)*(bu-u)+(mz-v)*(bv-v))/dist
                    if not 0<=t<=dist:continue
                    px,pz=u+t*(bu-u)/dist,v+t*(bv-v)/dist
                    gap=math.hypot(mx-px,mz-pz)
                    if gap>widest:continue
                    if roads:
                        lateral=(mx-u)*(bv-v)/dist-(mz-v)*(bu-u)/dist
                        w=roads.driving_width(other,t,lateral)
                    if gap>w+(0. if passage else .12):continue
                    top=bottom+t*slope
                    nx,nz=(bv-v)/dist,(u-bu)/dist
                    bank=pavement_bank(other_kind,px,pz,nx,nz,other[2],top,height)
                    if abs(top+bank*((mx-u)*nx+(mz-v)*nz)-my)>=.85:continue
                    if kind=='motorway' and other_kind=='motorway_link':
                        other_reverse=bridge_stripes().get(other[0],(1,0,False))[2]
                        alignment=(dx*(bu-u)+dz*(bv-v))/dist
                        if alignment*(-1 if other_reverse!=reverse else 1)>.8:return 'guide'
                    state='open'
                return state
            steps=max(1,math.ceil(length))
            # Most edges never meet another deck. Check the containing cells
            # before doing a metre-by-metre search for an opening.
            ix,jx=math.floor(left/32),math.floor(right/32)
            iz,jz=math.floor(bottom/32),math.floor(top/32)
            check=ground_merge or (jx-ix+1)*(jz-iz+1)>steps or any(edge_candidates((u,v))
                    for u in range(ix,jx+1) for v in range(iz,jz+1))
            def draw_edge(left,right,state):
                if state=='edge':
                    faces=barrier if not coarse or passage else ((edge,0.,edge,-.8,(.48,.48,.45)),)
                    for u,h,v,k,color in faces:
                        if kind=='cut' and k==roof:
                            # A low plinth and a darker coping follow the bank
                            # independently. Collapse both into the verge at grade.
                            ceiling=retaining_wall_ceiling(start,end,neighbors)
                            def lining(at):
                                px,py,pz=edge_point(at,v,0.)
                                rise=max(0.,min(height(px,pz),ceiling)-py)
                                return [(px,py+y,pz) for y in (0.,min(.32,.25*rise),
                                        rise-min(.16,.2*rise),rise)]
                            a,b=lining(left),lining(right)
                            if a[0]==a[-1] and b[0]==b[-1]:continue
                            for j,tone in enumerate(((.21,.22,.21),(.34,.34,.31),(.25,.26,.23))):
                                quad([a[j],b[j],b[j+1],a[j+1]],tone,0.)
                            continue
                        quad([edge_point(left,u,h),edge_point(right,u,h),edge_point(right,v,k),edge_point(left,v,k)],color,.248 if kind=='tunnel' else 0.)
                if not edge_paint or state=='open':return
                u,v=(half-.55,half-.42) if side==1 else (-half+.35,-half+.48)
                white=(.86,.86,.83)
                color=stripe_color if state=='edge' and not backward and side==(1 if reverse else -1) else white
                def paint(lo,hi):
                    quad([edge_point(lo,u,.018),edge_point(hi,u,.018),edge_point(hi,v,.018),edge_point(lo,v,.018)],color,paint_material)
                if state=='edge':paint(left,right)
                else:
                    # Dotted white lane extension, phased across mesh subdivisions.
                    at=left*length-(chain+left*length)%3.6
                    while at<right*length:
                        lo,hi=max(left,at/length),min(right,(at+.9)/length)
                        if lo<hi:paint(lo,hi)
                        at+=3.6
            first=0
            state=in_merge(.5/steps) if check else 'edge'
            for j in range(1,steps) if check else ():
                following=in_merge((j+.5)/steps)
                if following!=state:
                    draw_edge(first/steps,j/steps,state)
                    first,state=j,following
            draw_edge(first/steps,1.,state)
        # The distant fascia also needs supports. Reuse the same stations
        # and clearance tests so columns do not pop in over lower roads.
        if passage:
            chain+=length
            while next_pier<chain:next_pier+=32.
            continue
        offsets=[]
        while chain<=next_pier<chain+length:
            offsets.append(next_pier-chain)
            next_pier+=32.
        # Short, raised walkways often have no regular pier before the
        # landing. Support the true ends, never a streaming-cell boundary.
        if kind=='footway' and roads and length>=2.:
            for node,offset in (((x,z),.9),((ex,ez),length-.9)):
                if len(roads.joins.get(node,()))==1 and all(abs(o-offset)>2. for o in offsets):
                    offsets.append(offset)
        for offset in offsets:
            for side in (-1,1):
                lateral=side*(half-.85)
                px=x+dx*offset+dz*lateral
                pz=z+dz*offset-dx*lateral
                y=height(px,pz)-.2
                clearance=base+grade*offset-.8-y
                if clearance<1.6:continue
                # Skip piers in a crossing street below this deck.
                crossing=False
                for ax,az,u,v,l2,w in driving_lanes().get((math.floor(px/32),math.floor(pz/32)),()):
                    if abs(u*dx+v*dz)>.91*math.sqrt(l2):continue
                    t=max(0.,min(1.,((px-ax)*u+(pz-az)*v)/l2))
                    if math.hypot(px-ax-u*t,pz-az-v*t)<w+.6:
                        crossing=True
                        break
                from pnw.regional_roads import nearby
                if not crossing:
                    for ax,az,u,v,l2,w in nearby(px,pz,1.,road_path):
                        t=max(0.,min(1.,((px-ax)*u+(pz-az)*v)/l2))
                        if math.hypot(px-ax-u*t,pz-az-v*t)<w+1.8:
                            crossing=True
                            break
                # Parallel ramps and stacked decks can pass beneath this
                # structure. Reserve space for the whole pier footprint on
                # every intermediate deck, including its approach to grade.
                if not crossing:
                    for owner,other_kind,w,a,b,dist,bottom,slope in neighbors((math.floor(px/32),math.floor(pz/32))) or ():
                        if owner==bridge:continue
                        ux,uz=(b[0]-a[0])/dist,(b[1]-a[1])/dist
                        t=max(0.,min(dist,(px-a[0])*ux+(pz-a[1])*uz))
                        if math.hypot(px-a[0]-t*ux,pz-a[1]-t*uz)>=w+1.8:continue
                        if other_kind=='tunnel' and roads and bottom+t*slope<y+clearance:
                            # A tunnel can be shallower than the terrain
                            # sample. Never plant a column through its lining.
                            top=bottom+t*slope+roads.tunnel_roofs.get(owner,DEFAULT_TUNNEL_ROOF)
                            clearance-=max(0.,top-y)
                            y=max(y,top)
                            continue
                        if y-1.<bottom+t*slope<y+clearance+1.:
                            crossing=True
                            break
                if not crossing and clearance>.1:box(px,pz,y,1.15,1.45,clearance,(.49,.48,.45),rotation=(dz,-dx))
        chain+=length


def roadside_trees(height,quad):
    import json
    import random
    from pnw.terrain import location
    source=Path(__file__).resolve().parents[1]/'assets/seattle/freeway-trees.json'
    trees,woods=json.loads(source.read_text())
    project=lambda point:location('sound',point[1]/1e7,point[0]/1e7)
    positions=[project(point) for point in trees]
    # City and OSM inventories can describe the same tree.
    existing={(round(x/3),round(z/3)) for x,z in positions}
    for point in json.loads(source.with_name('park-trees.json').read_text()):
        x,z=project(point);cell=(round(x/3),round(z/3))
        if cell not in existing:
            positions.append((x,z));existing.add(cell)
    rng=random.Random(3205)
    for ring in woods:
        points=[project(point) for point in ring]
        xs,zs=zip(*points)
        for gx in range(math.floor(min(xs)),math.ceil(max(xs)),11):
            for gz in range(math.floor(min(zs)),math.ceil(max(zs)),11):
                x,z=gx+rng.uniform(0,11),gz+rng.uniform(0,11)
                crossings=sum((az>z)!=(bz>z) and x<ax+(bx-ax)*(z-az)/(bz-az)
                              for (ax,az),(bx,bz) in zip(points,points[1:]))
                if crossings%2:positions.append((x,z))
    from pnw.carriageways import contains
    from pnw.regional_scenery import database_path
    path=database_path().resolve()
    for x,z in positions:
        if on_road(x,z) or contains(x,z,path):continue
        # Ground cover follows mapped tree stands and avoids the carriageways.
        for _ in range(2):
            gx,gz=x+rng.uniform(-3,3),z+rng.uniform(-3,3)
            if on_road(gx,gz) or contains(gx,gz,path):continue
            gy=height(gx,gz)
            for blade in range(3):
                a=blade*2.4+rng.random();dx,dz=.32*math.cos(a),.32*math.sin(a)
                tip=(gx+.22,gy+rng.uniform(.4,.85),gz+.1)
                quad(((gx-dx,gy,gz-dz),(gx+dx,gy,gz+dz),tip,tip),(.30,.40+rng.random()*.12,.19))
        base=height(x,z)
        h=rng.uniform(5.,13.)
        spread=rng.uniform(.20,.35)*h
        green=rng.uniform(.25,.39)
        angle=rng.uniform(0,math.tau)
        previous=None
        for rise,radius in ((0,.18),(.44,.14),(.35,spread*.48),(.58,spread),(.81,spread*.78),(1.,.12)):
            ring=[]
            for j in range(7):
                a=angle+math.tau*j/7
                r=radius*rng.uniform(.83,1.12)
                ring.append((x+r*math.cos(a),base+h*rise+rng.uniform(-.04,.04)*radius,z+r*math.sin(a)))
            if previous:
                for j in range(7):
                    k=(j+1)%7
                    light=.65+.22*math.cos(angle+math.tau*j/7)+rise*.22
                    tone=(.23,.18,.13) if radius==.14 else (.15,green,.14)
                    quad((previous[j],previous[k],ring[k],ring[j]),tuple(c*light for c in tone),0. if radius==.14 else .512)
            previous=ring


def waterfront_piers(height,quad):
    import json
    from pnw.terrain import location
    source=Path(__file__).resolve().parents[1]/'assets/seattle/piers.json'
    for ring,faces in json.loads(source.read_text()):
        points=[location('sound',lat/1e7,lon/1e7) for lon,lat in ring]
        # Keep each deck level across the coarse coastal elevation grid.
        deck=min(height(x,z) for x,z in points)+2.
        top=[(x,deck,z) for x,z in points]
        for i in range(0,len(faces),3):
            a,b,c=(top[index] for index in faces[i:i+3])
            quad((a,b,c,c),(.47,.40,.32))
        for a,b in zip(top,top[1:]+top[:1]):
            quad((a,b,(b[0],deck-1.2,b[2]),(a[0],deck-1.2,a[2])),(.31,.29,.24))


def mapped_skyline_finishes(db,tx,tz):
    """Read tagged exteriors for the static skyline from the same regional pack."""
    import json,zlib
    finishes={}
    for kind,blob in db.execute("SELECT model,data FROM features WHERE tx=? AND tz=? AND model IN ('building','house')",(tx,tz)):
        row=json.loads(zlib.decompress(blob))
        _,ring,cx,cz,solid,*metadata=row if len(row)>=5 else [*row,True]
        if not (metadata or kind=='house'):continue
        key=frozenset((cx+u,cz+v) for u,v in ring)
        finishes[key]=(kind,metadata[0] if metadata else {},solid,row[0])
    return finishes


def tower_scale(x,z,width,depth):
    """Fit an approximate landmark to the available block, including sidewalk clearance."""
    from pnw.carriageways import cells,streets,overlaps,footprints
    from pnw.regional_scenery import database_path
    path=database_path().resolve()
    def ring(scale):
        w,d=width*scale*.5+1.5,depth*scale*.5+1.5
        return ((x-w,z-d),(x+w,z-d),(x+w,z+d),(x-w,z+d))
    roads=(footprints(ring(1.),path) if path.is_file() else
           {r for cell in cells(ring(1.)) for r in streets().get(cell,())})
    for i in range(20,7,-1):
        block=ring(i/20)
        if not any(overlaps(block,r) for r in roads):return i/20
    return 0.


def sound_landmarks(height,quad,box):
    from pnw.terrain import location
    x,z=location('sound',47.2367,-122.4267)
    base=height(x,z)
    def rim(radius,rise):
        return [(x+radius*math.cos(j*math.tau/64),base+rise,z+radius*math.sin(j*math.tau/64)) for j in range(64)]
    ring=rim(80,-2)
    for radius,rise in ((80,9),(79,12),(74,17),(62,25),(44,31),(24,34),(0,35)):
        upper=rim(radius,rise)
        for j in range(64):
            shade=.88+.10*math.cos(j*math.tau/64)
            tone=(.50,.56,.59) if rise<=12 else ((.36,.56,.69) if (j//4+int(radius/18))%7==0 else (.84,.87,.85))
            quad((ring[j-1],ring[j],upper[j],upper[j-1]),tuple(shade*c for c in tone))
        ring=upper
    # Stepped Columbia Center and the terraced crown of Seattle's Smith Tower.
    for lat,lon,tiers in ((47.6048,-122.3305,((64,58,190),(52,52,58),(39,46,44))),
                          (47.6019,-122.3318,((38,39,86),(22,22,34),(13,13,14),(5,5,9)))):
        x,z=location('sound',lat,lon);y=height(x,z)
        scale=tower_scale(x,z,*tiers[0][:2])
        if not scale:continue
        for w,d,h in tiers:
            tone=(.16,.23,.27) if lat>47.603 else (.76,.73,.64)
            box(x,z,y,w*scale,d*scale,h,tone,.229)
            y+=h
    # Quayside gantries, moored container ships and stacks at working terminals.
    from pnw.port_work import BERTHS
    for lat,lon,heading in BERTHS:
        x,z=location('sound',lat,lon);c,s=math.cos(heading),math.sin(heading)
        y=height(x,z)
        def dock(u,v,lift,w,d,h,color):
            box(x+c*u-s*v,z+s*u+c*v,y+lift,w,d,h,color,rotation=(c,s))
        for v in (-75,0,75):
            for u in (-13,13):
                for offset in (-7,7):dock(u,v+offset,0,2,2,41,(.78,.35,.15))
            dock(0,v,32,31,16,4,(.69,.28,.12))
            dock(-18,v,39,72,3,3,(.85,.42,.15))
            if v:dock(-39,v,27,1,1,12,(.32,.33,.33))
        dock(-55,0,-2,28,170,8,(.18,.24,.29))
        dock(-55,-61,6,23,17,14,(.83,.83,.76))
        for u in (-60,-51,37,46,55):
            for v in range(-44,67,14):
                dock(u,v,6 if u<0 else .1,7,12,5,(.43+.08*(v%3),.28+.09*(v%4),.21+.11*(v%2)))


def buildings(height,quad,set_anchor=None):
    from pnw.terrain import location
    import json
    source=Path(__file__).resolve().parents[1]/'assets/seattle/buildings.json'
    arcade=arcade_origin()
    from contextlib import closing
    import sqlite3
    from pnw.regional_scenery import database_path
    def triangles(vertices,color,material):
        for k in range(0,len(vertices),3):
            a,b,c=vertices[k:k+3]
            mat=material
            if isinstance(material,tuple):
                l,m,n=material[k:k+3]
                mat=(l,m,n,n)
            quad((a,b,c,c),color,mat)
    with closing(sqlite3.connect(database_path().resolve().as_uri()+'?mode=ro',uri=True)) as db:
        @lru_cache(maxsize=128)
        def finishes(tx,tz):return mapped_skyline_finishes(db,tx,tz)
        for way,(metric,value,outline,roof) in json.loads(source.read_text()).items():
            if way=='12903132':continue  # Render the observation tower separately.
            points=[location('sound',lat/1e7,lon/1e7) for lon,lat in outline]
            cx=sum(x for x,_ in points)/len(points)
            cz=sum(z for _,z in points)/len(points)
            if math.dist((cx,cz),arcade)<65:continue
            key=frozenset((round(px*10),round(pz*10)) for px,pz in points)
            # Use the same integer centroid as the feature baker at tile boundaries.
            tile=(sum(round(px*10) for px,pz in points)//len(points)//5120,
                  sum(round(pz*10) for px,pz in points)//len(points)//5120)
            if set_anchor:set_anchor((cx,cz))
            style=finishes(*tile).get(key)
            levels=value if metric=='building:levels' else None
            rise=levels*3.15 if levels else value
            if style:
                from pnw.regional_scenery import building_shell
                kind,tags,solid,surveyed=style
                if tags.get("survey_height"):rise=surveyed
                building_shell(kind,rise,round(cx*10),round(cz*10),points,height,triangles,{'osm':'way/'+way,**tags},solid)
                continue
            base=height(cx,cz)
            top=base+rise
            from pnw import building_styles
            tags={'osm':'way/'+way}
            seed=building_styles.feature_seed(tags,int(way))
            style=building_styles.facade(tags,cx,cz,rise,'building')
            building_styles.skyline(points,top,rise,seed,triangles)
            building_styles.sunshades(points,cx,cz,top,rise,triangles,tags)
            grade=building_styles.facade_grade(points,height)
            tone=building_styles.finish(tags,style,cx,cz,rise,seed)
            for (x,z),(ex,ez) in zip(points,points[1:]+points[:1]):
                norm=math.hypot(ex-x,ez-z)
                if norm==0:continue
                light=.82+.13*(ex-x)/norm+.09*(ez-z)/norm
                wall=((x,height(x,z)-1,z),(ex,height(ex,ez)-1,ez),(ex,top,ez),(x,top,z))
                mat=building_styles.wall_material(tags,style,rise,(x,z),(ex,ez),seed)
                quad(wall,tuple(light*c for c in tone),building_styles.window_levels(mat,grade,top,wall,levels or 0))
            roof_tone=building_styles.commercial_roof(tags,seed)
            for a,b,c in zip(roof[::3],roof[1::3],roof[2::3]):
                quad([(points[k][0],top,points[k][1]) for k in (a,b,c,c)],roof_tone)

    if set_anchor:set_anchor()


@lru_cache(maxsize=1)
def market_shops():
    from pnw.pike_market import offset
    shops={k:v for k,v in places().items() if k not in ('Space Needle','Ballard Clay')}
    # Bearings lead to the reconstructed shop fronts inside the playable arcade.
    shops['Flower farm table']=offset(arcade_origin(),-4,4.5)
    shops['Sunny Honey Company']=offset(arcade_origin(),8,4.5)
    for name,u in (('MarketSpice',-12),('Pure Food Fish',12),("Sosio's Produce",20),('Chukar Cherries',24)):
        shops[name]=offset(arcade_origin(),u,4.5)
    return shops

class MarketDirectory:
    def __init__(self,view):
        self.view=view
        self.names=list(market_shops())

    def lines(self,width):
        return ('Market directory','','Choose a shop for a bearing.','',
                *self.names,'','Clear bearing','Back')

    def tap_xy(self,x,y):
        labels=self.lines(80)
        label=labels[int(y)] if 0<=y<len(labels) else ''
        if label in self.names:self.view.shop_target=label
        elif label=='Clear bearing':self.view.shop_target=None
        elif label!='Back':return True
        return False

def bearing_label(name,x,z):
    tx,tz=market_shops()[name]
    degrees=math.degrees(math.atan2(tx-x,tz-z))%360.
    compass=('N','NE','E','SE','S','SW','W','NW')[int((degrees+22.5)//45)%8]
    return f'{name}  {round(math.hypot(tx-x,tz-z))} m {compass}'


@lru_cache(maxsize=1)
def repair_shops():
    import json
    from pnw.terrain import location
    rows=json.loads((Path(__file__).resolve().parents[1]/'assets/seattle/repair-shops.json').read_text())
    return [(name,location('sound',lat/1e7,lon/1e7)) for name,lon,lat in rows]


@lru_cache(maxsize=1024)
def service_frontage(point):
    """Find the curb on the shop side of the closest mapped street."""
    x,z=point
    segments=nearby_driving_segments(math.floor(x/32),math.floor(z/32),7,False)
    best=None
    for ax,az,dx,dz,l2,half in segments:
        t=min(1.,max(0.,((x-ax)*dx+(z-az)*dz)/l2))
        u,v=ax+t*dx,az+t*dz
        gap=math.hypot(x-u,z-v)
        score=gap+max(0.,half-4.5)*3.
        if best is not None and score>=best[0]:continue
        side=math.copysign(1.,(x-u)*dz-(z-v)*dx)
        nx,nz=side*dz/math.sqrt(l2),-side*dx/math.sqrt(l2)
        best=score,(u+half*nx,v+half*nz),(nx,nz)
    return best[1:] if best else (point,(0.,1.))
