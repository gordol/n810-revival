"""Windowed 3DEP elevation for the near-ground imagery worker."""
from array import array
from dataclasses import dataclass
from io import BytesIO
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time
from urllib.parse import parse_qs,urlsplit
from urllib.request import urlopen
import zlib

from geometry import HeightField,Vec
from pnw.terrain import PATCH_STEP,flight_patch,offline,patch_corner,relief_url,survey_backdrop

GRID=129
MEDIUM_WIDTH=1280
# Keep the same 10 m vertex spacing, with a longer view on installed desktop
# terrain. Mobile and network downloads retain the smaller survey budget.
DRIVE_WIDTH=1920
FINE_WIDTH=128
STREET_WIDTH=240  # Keep 1 m samples, with room for a full intersection on either side.
PORTAL_WIDTH=248  # 1 m spacing within the native 249-column indexed mesh limit.
# A circling plane keeps the local 10 m surface and its fitted streets in view.
# This grid still fits in a 16-bit mesh index.
FLIGHT_WIDTH=2480
FLIGHT_STRIDE=80


def street_width():
    if os.getenv('TERRAIN_MEDIUM_DEM') and os.getenv('POCKET_TERMUX')!='1':return DRIVE_WIDTH
    return MEDIUM_WIDTH


def window_stride(width):
    if width==STREET_WIDTH:return 100
    if width==FLIGHT_WIDTH:return FLIGHT_STRIDE
    # Leave two thirds of the installed driving survey in common. A 640 m
    # advance stays on the same 10 m lattice, including on negative axes.
    return width/3 if width==DRIVE_WIDTH else width/2


def window_reach(width):
    if width==DRIVE_WIDTH:return window_stride(width)*5/8
    if width==STREET_WIDTH:return 60
    if width==PORTAL_WIDTH:return width/2-12
    return width/2-120 if width==FLIGHT_WIDTH else width*5/16


def window_key(x,z,width,resident=None):
    # Adjacent surveys overlap. Use some of the
    # overlap to avoid alternating DEMs when circling a shared boundary.
    if resident and resident[1]==width:
        cx,cz=(v*PATCH_STEP for v in resident[0])
        if max(abs(x-cx),abs(z-cz))<window_reach(width):return resident[0]
    stride=window_stride(width)
    return tuple(round(v/stride)*stride/PATCH_STEP for v in (x,z))


def driving_focus(x,z,velocity,width,resident):
    """Move the survey handoff ahead by the time needed to rebuild the streets."""
    if not resident or resident[1]!=width or width not in (STREET_WIDTH,DRIVE_WIDTH):
        return x,z
    # The incoming square still has to cover the car, including at a
    # diagonal crossing. Leave at least 30 m behind in a street survey
    # and 400 m in a driving survey. Never push across two anchors.
    seconds,limit=(4.,40.) if width==STREET_WIDTH else (10.,240.)
    scale=min(seconds,limit/max(1.,math.hypot(*velocity)))
    reach=window_reach(width)
    def focus(p,v,k):
        center=k*PATCH_STEP
        d=p-center
        # After an early handoff the car may stop on the trailing half.
        # Releasing the throttle must not immediately ask for the old grid.
        if reach<abs(d)<=reach+limit and d*v<=0 and abs(d+v*scale)>=reach:
            return center+math.copysign(window_stride(width)/2-1.,d)
        return p+v*scale
    aim=tuple(focus(p,v,k) for p,v,k in zip((x,z),velocity,resident[0]))
    if width==STREET_WIDTH:
        # A diagonal approach can otherwise enqueue two complete street
        # rebuilds only a few metres apart. If both boundaries lie within
        # one more build interval, go directly to the diagonal neighbour
        # once it also has room behind us. Never wait past the normal edge.
        offsets=tuple(p-k*PATCH_STEP for p,k in zip((x,z),resident[0]))
        if (max(map(abs,offsets))<reach and
                any(abs(d+v*scale)>=reach for d,v in zip(offsets,velocity)) and
                all(d*v>0 and abs(d+2*v*scale)>=reach for d,v in zip(offsets,velocity))):
            if min(map(abs,offsets))<10.:return x,z
            return tuple((k*PATCH_STEP+math.copysign(reach+1.,d)) for k,d in zip(resident[0],offsets))
    return aim


def street_velocity(x,z,velocity,pilot):
    """Aim the four-second survey lead along the mapped turn, even at a light."""
    if pilot is None:return velocity
    # Use the lane ahead as a displacement, without changing the physical
    # speed used to decide when to retire the fine grid.
    lane=pilot.lane_ahead(x,z,40.)
    if not lane:return velocity
    u,v,dx,dz,span,start=lane[-1]
    run=min(span,40.-start)
    return (u+dx*run-x)/4.,(v+dz*run-z)/4.


def route_window(x,z,pilot,resident,speed,lead):
    """Predict the next driving window using the same turn lead as street_velocity."""
    # Look ahead even at a traffic light. Only the live street window
    # decides when this candidate becomes visible.
    speed=max(speed,6.)
    distance=speed*lead
    lane=pilot.lane_ahead(x,z,distance+40.)
    if not lane:return None
    def point(at):
        for u,v,dx,dz,span,start in lane:
            if start+span>=at:break
        run=min(span,at-start)
        return u+dx*run,v+dz*run
    # A short stride also catches a diagonal handoff just after a turn.
    for i in range(1,math.ceil(distance/10.)+1):
        d=min(distance,i*10.)
        a,b=point(d)
        u,v=point(d+40.)
        velocity=((u-a)/4.,(v-b)/4.)
        focus=driving_focus(a,b,velocity,STREET_WIDTH,resident)
        if window_key(*focus,STREET_WIDTH,resident)==resident[0]:continue
        candidate=street_window(a,b,resident,driving=True,velocity=velocity)
        if candidate!=resident:return d/speed,candidate
    return None


def next_window(x,z,velocity,width,current):
    """Return travel time and tile across the first boundary on the velocity ray."""
    stride=width/2
    times=[]
    for position,key,speed in zip((x,z),current,velocity):
        if speed:
            edge=key*PATCH_STEP+math.copysign(window_reach(width),speed)
            times.append(max(0.,(edge-position)/speed))
        else:
            times.append(math.inf)
    arrival=min(times)
    if not math.isfinite(arrival):return None
    # At a diagonal crossing the other axis can be inside the hysteresis
    # band but already nearer the next anchor. Match the actual handoff.
    if width in (MEDIUM_WIDTH,DRIVE_WIDTH,FLIGHT_WIDTH,STREET_WIDTH):
        return arrival,window_key(x+velocity[0]*arrival,z+velocity[1]*arrival,width)
    key=tuple(k+math.copysign(stride/PATCH_STEP,speed) if math.isclose(t,arrival,abs_tol=1e-9) else k
              for k,speed,t in zip(current,velocity,times))
    return arrival,key


def raster_samples(raw,size=GRID):
    from PIL import Image
    with Image.open(BytesIO(raw)) as image:
        if image.size!=(size,size) or image.mode!='F':
            raise ValueError(f'Expected a {size} by {size} float elevation raster')
        values=array('f')
        values.frombytes(image.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes())
        return values


@lru_cache(maxsize=1)
def online_fine_survey():
    path=Path(__file__).resolve().parents[1]/'assets/seattle/uw-ground.json'
    return json.loads(path.read_text())['source'] if shutil.which('gdalwarp') else None


def fine_available(key,width):
    if os.environ.get('TERRAIN_FINE_DEM'):return True
    index=os.environ.get('TERRAIN_SURVEY_INDEX')
    if index:return bool(window_surveys(index,key,width))
    if offline():return False
    lon,lat=patch_corner(*(v*PATCH_STEP for v in key))
    # Geographic envelope of USGS King County x55y528; nodata is checked per sample.
    return -122.3352<=lon<=-122.2006 and 47.5805<=lat<=47.6716 and bool(online_fine_survey())


@lru_cache(maxsize=32)
def window_surveys(index,key,width=FINE_WIDTH):
    from pnw.terrain_pack import surveys_in
    x,z=(v*PATCH_STEP for v in key)
    pad=(width+1)/2
    bounds=(*patch_corner(x-pad,z-pad),*patch_corner(x+pad,z+pad))
    return tuple(surveys_in(index,bounds))


@lru_cache(maxsize=128)
def portal_window(path,revision,street_key):
    """Keep adjoining carriageways on one survey as the observer passes the mouth."""
    from pnw.portal_terrain import local_mouths
    x,z=(v*PATCH_STEP for v in street_key)
    cx,cz=math.floor(x/512),math.floor(z/512)
    mouths=[p for p,_ in local_mouths(path,revision,cx,cz)]
    if not mouths:return None
    near=min(mouths,key=lambda p:(math.dist(p,(x,z)),p))
    # Opposing lanes often have separate mapped endpoints a few metres apart.
    group=[p for p in mouths if math.dist(p,near)<=48.]
    center=tuple(round(sum(v)/len(group)) for v in zip(*group))
    return tuple(v/PATCH_STEP for v in center),PORTAL_WIDTH


def street_window(x,z,resident=None,*,driving=False,velocity=(0.,0.)):
    from pnw.regional_scenery import database_path
    if resident and resident[1]==PORTAL_WIDTH:
        cx,cz=(v*PATCH_STEP for v in resident[0])
        if max(abs(x-cx),abs(z-cz))<window_reach(PORTAL_WIDTH):return resident
    key=window_key(x,z,FINE_WIDTH)
    if os.environ.get('TERRAIN_FINE_DEM') or os.environ.get('TERRAIN_SURVEY_INDEX'):
        path=database_path().resolve()
        if path.is_file():
            anchor=portal_window(path,path.stat().st_mtime_ns,key)
            if anchor:
                cx,cz=(v*PATCH_STEP for v in anchor[0])
                if max(abs(x-cx),abs(z-cz))<=PORTAL_WIDTH/2-24:return anchor
    # Keep the same grid when stepping out of the car. Limit wider reads to
    # installed desktop rasters. Online, pinned and mobile windows stay small.
    if os.environ.get('TERRAIN_FINE_DEM') and os.environ.get('POCKET_TERMUX')!='1':
        if driving or (resident and resident[1]==STREET_WIDTH and
                       window_key(x,z,STREET_WIDTH,resident)==resident[0]):
            if driving:x,z=driving_focus(x,z,velocity,STREET_WIDTH,resident)
            return window_key(x,z,STREET_WIDTH,resident),STREET_WIDTH
    return window_key(x,z,FINE_WIDTH,resident),FINE_WIDTH


def pinned_samples(index,key,width=FINE_WIDTH):
    from data_paths import rainier_cache
    from pnw.terrain_pack import install
    # Exact 1 m windows from the earlier online mode already contain usable samples.
    old=rainier_cache()/'streamed-elevation-v1.sqlite'
    if width==FINE_WIDTH and old.is_file():
        db=sqlite3.connect(old.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            tile=(*(round(v*PATCH_STEP) for v in key),FINE_WIDTH)
            row=db.execute('SELECT data FROM tiles WHERE x=? AND z=? AND w=?',tile).fetchone()
            if row:return raster_samples(zlib.decompress(row[0]))
        except (OSError,ValueError,zlib.error,sqlite3.DatabaseError):
            pass
        finally:
            db.close()
    folder=Path(index).parent
    values=None
    for entry in window_surveys(index,key,width):
        source=folder/'fine'/(entry['name']+'.tif')
        if not source.is_file():
            if os.environ.get('POCKET_TERRAIN_ON_DEMAND')!='1':continue
            install(folder,entry)
        tile=raster_samples(window_raster([str(source)],key,width,width+1),width+1)
        if values is None:values=tile
        else:
            for i,v in enumerate(values):
                if not -500<v<6000:values[i]=tile[i]
        if all(-500<v<6000 for v in values):break
    if values is None:raise FileNotFoundError('No installed fine survey in this window')
    return values


def fetch_raster(key,width):
    if width==FINE_WIDTH:
        return window_raster(['/vsicurl/'+online_fine_survey()],key,width)
    if not shutil.which('gdalwarp'):
        url=relief_url(key,width)+'&renderingRule=%7B%22rasterFunction%22%3A%22None%22%7D'
        with urlopen(url,timeout=35) as response:return response.read(1024**2+1)
    # Read just the intersecting blocks of the standard 1/3 arc-second product.
    x,z=(v*PATCH_STEP for v in key)
    pad=width/2+5
    west,south=patch_corner(x-pad,z-pad)
    east,north=patch_corner(x+pad,z+pad)
    sources=[]
    for lat in range(math.ceil(south),math.ceil(north)+1):
        for lon in range(math.floor(west),math.floor(east)+1):
            name=f'n{lat}w{-lon:03d}'
            sources.append('/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/'
                           f'Elevation/13/TIFF/current/{name}/USGS_13_{name}.tif')
    return window_raster(sources,key,width)


def cached_samples(key,width):
    from data_paths import rainier_cache
    folder=rainier_cache()
    folder.mkdir(parents=True,exist_ok=True)
    tile=(*(round(v*PATCH_STEP) for v in key),width)
    limit=int(os.environ.get('TERRAIN_CACHE_MIB','512'))*1024**2
    if limit<0:raise ValueError('TERRAIN_CACHE_MIB must be nonnegative')
    db=sqlite3.connect(folder/'streamed-elevation-v1.sqlite',timeout=10)
    try:
        db.execute('PRAGMA auto_vacuum=FULL')
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS tiles(x INTEGER,z INTEGER,w INTEGER,t INTEGER,data BLOB,PRIMARY KEY(x,z,w))')
            db.execute('CREATE INDEX IF NOT EXISTS oldest_tile ON tiles(t)')
            db.execute('CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY, bytes INTEGER)')
            if not db.execute('SELECT 1 FROM usage WHERE id=1').fetchone():
                db.execute('INSERT INTO usage SELECT 1,coalesce(sum(length(data)),0) FROM tiles')
            db.execute('CREATE TRIGGER IF NOT EXISTS add_tile AFTER INSERT ON tiles BEGIN UPDATE usage SET bytes=bytes+length(NEW.data); END')
            db.execute('CREATE TRIGGER IF NOT EXISTS remove_tile AFTER DELETE ON tiles BEGIN UPDATE usage SET bytes=bytes-length(OLD.data); END')
            prune(db,limit)
            row=db.execute('SELECT data FROM tiles WHERE x=? AND z=? AND w=?',tile).fetchone()
            if row:
                try:cached=raster_samples(zlib.decompress(row[0]))
                except (zlib.error,ValueError,OSError):
                    db.execute('DELETE FROM tiles WHERE x=? AND z=? AND w=?',tile)
                else:
                    db.execute('UPDATE tiles SET t=? WHERE x=? AND z=? AND w=?',(time.time_ns(),*tile))
                    return cached
        if offline():raise FileNotFoundError("Window outside installed terrain")
        raw=fetch_raster(key,width)
        if len(raw)>1024**2:raise ValueError('Oversized 3DEP response')
        values=raster_samples(raw)
        if not any(math.isfinite(h) and -500<h<6000 for h in values):raise ValueError('No elevation coverage')
        with db:
            db.execute('INSERT OR IGNORE INTO tiles VALUES(?,?,?,?,?)',(*tile,time.time_ns(),zlib.compress(raw,3)))
            prune(db,limit)
        return values
    finally:db.close()


def prune(db,limit):
    size=db.execute('SELECT bytes FROM usage WHERE id=1').fetchone()[0]
    while size>limit:
        oldest=db.execute('SELECT rowid,length(data) FROM tiles ORDER BY t LIMIT 64').fetchall()
        if not oldest:break
        for rowid,n in oldest:
            db.execute('DELETE FROM tiles WHERE rowid=?',(rowid,))
            size-=n
            if size<=limit:break


@lru_cache(maxsize=2)
def passage_anchor_samples(source,nodes):
    """Read covered road endpoints and tunnel cover in one offline DEM query on the outing loader."""
    if not source or not nodes or not shutil.which('gdallocationinfo'):return {}
    coordinates=''.join('%s %s\n'%patch_corner(*node) for node in nodes)
    try:
        result=subprocess.run(['gdallocationinfo','-wgs84','-valonly','-b','1',source],
                              input=coordinates,text=True,capture_output=True,timeout=10)
    except (OSError,subprocess.TimeoutExpired):return {}
    # GDAL prints an empty line for a point outside the mosaic and exits with
    # status 1 even when all the points inside its extent were read correctly.
    values=result.stdout.splitlines()
    if len(values)!=len(nodes):return {}
    levels={}
    for node,value in zip(nodes,values):
        try:level=float(value)
        except ValueError:continue
        if -500<level<6000:levels[node]=level
    return levels


def route_relief(source,route,field):
    """A sparse DEM corridor for trips extending beyond the regional base."""
    if not source or not route or (field.nx,field.nz)!=(241,289):return None
    # Sample between instructions too. A straight freeway leg may span
    # kilometres. Cap the query even for continent-scale itineraries.
    width=256
    while True:
        cells=set()
        for a,b in zip(route,route[1:]):
            n=max(1,math.ceil(math.dist(a,b)/width))
            for k in range(n+1):
                x,z=(u+(v-u)*k/n for u,v in zip(a,b))
                if abs(x)<120*field.dx-1024 and abs(z)<144*field.dz-1024:continue
                cells.add((math.floor(x/width),math.floor(z/width)))
        if not cells:return None
        vertices={(i+x,j+z) for i,j in cells for x in range(-4,6) for z in range(-4,6)}
        if len(vertices)<=65536:break
        width*=2
    levels=passage_anchor_samples(source,tuple(sorted((i*width,j*width) for i,j in vertices)))
    if not levels:return None
    def sample(x,z,*,backdrop=None):
        a,b=math.floor(x/width)*width,math.floor(z/width)*width
        try:
            l,r=levels[a,b],levels[a+width,b]
            t,s=levels[a,b+width],levels[a+width,b+width]
        except KeyError:return None
        u,v=(x-a)/width,(z-b)/width
        y=l+(r-l)*u+(t-l)*v if u+v<=1 else s+(t-s)*(1-u)+(r-s)*(1-v)
        if backdrop is None:return y
        # Keep photo grids on the same triangles as the street window's
        # parent. Blend back to independent photo relief at the outer cells.
        weight=1.
        for edge,i,j in ((u,-1,0),(1-u,1,0),(v,0,-1),(1-v,0,1)):
            x0,z0=a+i*width,b+j*width
            if ((x0,z0) not in levels or (x0+width,z0) not in levels or
                (x0,z0+width) not in levels or (x0+width,z0+width) not in levels):
                weight=min(weight,edge)
        return backdrop+weight*(y-backdrop)
    return sample


def window_raster(sources,key,width,size=GRID):
    # GDAL reads only intersecting blocks from a tiled GeoTIFF or VRT mosaic.
    url=relief_url(key,width,size)
    bounds=parse_qs(urlsplit(url).query)['bbox'][0].split(',')
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)/'height.tif'
        subprocess.run(['gdalwarp','--config','GDAL_DISABLE_READDIR_ON_OPEN','EMPTY_DIR','--config','GDAL_CACHEMAX','32','-q','-wm','32','-t_srs','EPSG:3857','-te',*bounds,
                        '-ts',str(size),str(size),'-ot','Float32','-dstnodata','-999999',
                        '-r','bilinear' if width>=MEDIUM_WIDTH else 'average',*sources,str(target)],check=True,capture_output=True,timeout=45)
        return target.read_bytes()


@dataclass(frozen=True)
class SurveyWindow(HeightField):
    # Vertical correction for geometry baked on the regional DEM, in metres.
    offsets: bytes=b''

    def planar_pavement(self,i0,i1,j0,j1):
        # Bound both the ground triangles and a coarser road face against the
        # same plane. Two 4 mm residuals still fit under the 12 mm paint lift.
        base=self.values[j0*self.nx+i0]
        rise_x=(self.values[j0*self.nx+i1]-base)/(i1-i0)
        rise_z=(self.values[j1*self.nx+i0]-base)/(j1-j0)
        for j in range(j0,j1+1):
            start=base+rise_z*(j-j0)
            for i in range(i0,i1+1):
                if abs(self.values[j*self.nx+i]-(start+rise_x*(i-i0)))>.004:return False
        return True

    def cell_pavement(self,piece,i,j):
        from pnw.seattle_places import split_pavement
        diagonal=i+j+1+self.origin.x/self.dx+self.origin.z/self.dz
        return [face for face in split_pavement(piece,1/self.dx,1/self.dz,diagonal) if len(face)>=3]

    def pavement_faces(self,points,cell_faces=None):
        from pnw.seattle_places import split_pavement
        if cell_faces is None:cell_faces=self.cell_pavement
        xs,zs=zip(*points)
        i0=math.floor((min(xs)-self.origin.x)/self.dx)
        i1=math.ceil((max(xs)-self.origin.x)/self.dx)
        j0=math.floor((min(zs)-self.origin.z)/self.dz)
        j1=math.ceil((max(zs)-self.origin.z)/self.dz)
        if not (0<=i0<i1<self.nx and 0<=j0<j1<self.nz):return None
        # Split only where the survey departs from a plane. Integer grid
        # boundaries keep the exact DEM diagonal available in the last cell.
        faces=[]
        # A self-referencing closure here would keep every finished polygon and
        # its survey alive until a cyclic collection during the drive.
        pending=[(points,i0,i1,j0,j1)]
        while pending:
            piece,i0,i1,j0,j1=pending.pop()
            if self.planar_pavement(i0,i1,j0,j1):
                faces.append(piece)
            elif i1-i0>=j1-j0 and i1-i0>1:
                mid=(i0+i1)//2
                lo,hi=split_pavement(piece,1,0,self.origin.x+mid*self.dx)
                if len(hi)>=3:pending.append((hi,mid,i1,j0,j1))
                if len(lo)>=3:pending.append((lo,i0,mid,j0,j1))
            elif j1-j0>1:
                mid=(j0+j1)//2
                lo,hi=split_pavement(piece,0,1,self.origin.z+mid*self.dz)
                if len(hi)>=3:pending.append((hi,i0,i1,mid,j1))
                if len(lo)>=3:pending.append((lo,i0,i1,j0,mid))
            else:
                faces.extend(cell_faces(piece,i0,j0))
        return faces


def baked_flight_window(field,key):
    inset=getattr(field,'inset',None)
    if not hasattr(inset,'photo'):return False
    cx,cz=(v*PATCH_STEP for v in key)
    half=FLIGHT_WIDTH/2
    # A partial overlap still owns its side of the seam. The photo builder
    # fills the remainder from the adjoining parent triangles.
    return (cx+half>inset.origin.x and cx-half<inset.origin.x+(inset.nx-1)*inset.dx and
            cz+half>inset.origin.z and cz-half<inset.origin.z+(inset.nz-1)*inset.dz)


def grade_crossings(roads,grid,values,parent):
    """Extend portal cuts along the approach before creating mesh and height offsets."""
    from pnw.elevation import surface,triangle_height
    step=grid.dx
    left,bottom=grid.origin.x,grid.origin.z
    size=grid.nx
    span=(size-1)*step
    def inside(x,z):
        return min(x-left,z-bottom,left+span-x,bottom+span-z)>8*step
    # A coarse grid interpolates the mouth between vertices. Re-evaluate
    # residual clearance once, retaining the larger cut at overlaps.
    applied={}
    for _ in range(2):
        def ground(x,z):
            if left<=x<=left+span and bottom<=z<=bottom+span:return triangle_height(grid,values,x,z)
            return surface(parent,x,z)
        cuts=roads.portal_grades(ground,inside)
        if not cuts:break
        changes={}
        for (x,z),(drop,(bx,bz),width) in cuts.items():
            drop=min(3.,drop)
            length=math.hypot(bx-x,bz-z)
            dx,dz=(bx-x)/length,(bz-z)/length
            reach=max(18.,12.*drop)
            u,v=(x-left)/step,(z-bottom)/step
            cells=(reach+width+step)/step
            for j in range(max(1,int(v-cells)),min(size-1,math.ceil(v+cells))):
                for i in range(max(1,int(u-cells)),min(size-1,math.ceil(u+cells))):
                    a,b=(i-u)*step,(j-v)*step
                    along=a*dx+b*dz
                    side=abs(a*dz-b*dx)
                    t=min(1.,1.+along/reach,1.-along/max(step,10.),1.-(side-width*.6)/max(step,8.))
                    if t<=0.:continue
                    k=j*size+i
                    changes[k]=max(changes.get(k,0.),t*t*(3.-2.*t)*drop)
        for k,delta in changes.items():
            delta=min(delta,4.5-applied.get(k,0.))
            applied[k]=applied.get(k,0.)+delta
            values[k]-=delta


def fit_streets(path,values,size,step,left,bottom,width,fine,cx,cz):
    from pnw.waterways import fit_culverts
    fit_culverts(path,values,size,step,left,bottom)
    if width in (MEDIUM_WIDTH, DRIVE_WIDTH):
        # The ten-metre survey remains active at highway speed. Fit the
        # carriageway here too, so slowing into a finer window does not
        # suddenly remove a hillside's cross slope from the road.
        from pnw.portal_terrain import surface_streets,fit_approaches,highway_landings,short_bridges,narrow_freeway_edges
        bridges=short_bridges(path) if path.is_file() else {}
        crossings=tuple(span for i in range(math.floor(left/256),math.floor((left+width)/256)+1)
                   for j in range(math.floor(bottom/256),math.floor((bottom+width)/256)+1)
                   for span in bridges.get((i,j),()))
        streets=surface_streets(path if path.is_file() else None,left,bottom,width)
        # Include narrower streets around short overpasses. A 10 m grid
        # cell on the lower road must not inherit the freeway approach.
        def relevant(road):
            a,b,half=road
            # Include single-lane ramps too. The regional pack stores links
            # at 2.9 m and two marked lanes at 4.15 m rounded to decimetres.
            if half>=4.1 or half==2.9 or road in narrow_freeway_edges():return True
            return any(math.dist(a,s[2])<90. or math.dist(b,s[2])<90. for s in crossings)
        fit_approaches(values,size,step,left,bottom,(),streets=filter(relevant,streets),
                       landings=highway_landings(path) if path.is_file() else None,crossings=crossings)
    if fine:
        from pnw.portal_terrain import approaches,fit_approaches,local_mouths,surface_streets
        segments,mouths=(),()
        if path.is_file():
            cell=(path,path.stat().st_mtime_ns,math.floor(cx/512),math.floor(cz/512))
            segments,mouths=approaches(*cell),local_mouths(*cell)
        else:path=None
        fit_approaches(values,size,step,left,bottom,segments,mouths,surface_streets(path,left,bottom,width))


def streamed_patch(key,parent,width,base=None,*,roads=None):
    from pnw.outings import terrain_grid_mesh
    from pnw.elevation import surface
    # Cruise imagery over the baked lowlands uses the exact same triangles as
    # streets, foundations and bridge approaches. A new photograph has no
    # elevation revision. Disjoint windows use the streamed DEM.
    if base is None:base=parent
    road=getattr(base,'road_surface',None)
    cx,cz=(v*PATCH_STEP for v in key)
    if road and road.contains(cx-width/2,cz-width/2) and road.contains(cx+width/2,cz+width/2):
        # Only the photograph changes. Its slot uses the resident roadbed VBO.
        return survey_image(key,width),base.inset.photo(key,base,None,width)
    if width==FLIGHT_WIDTH and baked_flight_window(base,key):
        return survey_image(key,width),base.inset.photo(key,base,None,width)
    fine=width in (FINE_WIDTH,PORTAL_WIDTH,STREET_WIDTH)
    source=os.environ.get('TERRAIN_FINE_DEM' if fine else 'TERRAIN_MEDIUM_DEM')
    size=width+1 if fine else width//10+1 if width in (DRIVE_WIDTH,FLIGHT_WIDTH) else GRID
    if source:
        values=raster_samples(window_raster([source],key,width,size),size)
    elif width==FLIGHT_WIDTH:
        raise FileNotFoundError('Flight survey requires an installed medium DEM')
    elif fine and os.environ.get('TERRAIN_SURVEY_INDEX'):
        values=pinned_samples(os.environ['TERRAIN_SURVEY_INDEX'],key,width)
    else:
        values=cached_samples(key,width)
    step=width/(size-1)
    left,bottom=cx-width/2,cz-width/2
    from pnw.regional_scenery import database_path
    path=database_path().resolve()
    # Cache the expensive map/DEM fit, never the taper or passage cuts.
    # Those depend on the particular parent grid and the current bridge graph.
    key_fit=packed=None
    if source and width in (DRIVE_WIDTH,STREET_WIDTH) and path.is_file():
        from pnw import scenery_cache
        from hashlib import blake2s
        key_fit=scenery_cache.cache_key('grade10' if width==DRIVE_WIDTH else 'grade9',path,path.stat().st_mtime_ns,key,width,
                                        blake2s(array('f',values)).digest())
        packed=scenery_cache.read(key_fit)
    if packed and len(packed)==size*size*4:
        values=array('f',packed)
    else:
        fit_streets(path,values,size,step,left,bottom,width,fine,cx,cz)
        if key_fit:scenery_cache.write(key_fit,array('f',values).tobytes())
    if roads and width!=FLIGHT_WIDTH:
        grid=SurveyWindow(size,size,Vec(left,0.,bottom),step,step,values,'meters')
        grade_crossings(roads,grid,values,base if callable(parent) else parent)
    # Match both sides of the fixed footprint. A survey triangle crossing its
    # perimeter can have a vertex up to one grid step away on either axis.
    taper=max(8.,2*step)
    if road and road.distance(cx,cz)>width/2+step+taper:road=None
    valid=False
    for j in range(size):
        for i in range(size):
            k=j*size+i
            measured=math.isfinite(values[k]) and -500<values[k]<6000
            valid|=measured
            edge=min(i,j,size-1-i,size-1-j)
            if edge<8 or not measured:
                x,z=left+i*step,bottom+j*step
                bed=parent(x,z) if callable(parent) else surface(parent,x,z)
                t=min(1.,edge/8)
                values[k]=bed+(values[k]-bed)*t*t*(3-2*t) if measured else bed
            if road:
                x,z=left+i*step,bottom+j*step
                distance=road.distance(x,z)
                if distance<step+taper:
                    level=surface(base,x,z)
                    t=max(0.,(distance-step)/taper)
                    values[k]=level+(values[k]-level)*t*t*(3-2*t)
    if not valid:raise ValueError('No survey coverage in this window')
    offsets=array('f',(v-surface(base,left+(k%size)*step,bottom+(k//size)*step)
                       for k,v in enumerate(values)))
    grid=SurveyWindow(size,size,Vec(left,0.,bottom),step,step,tuple(values),'meters',offsets.tobytes())
    mesh=terrain_grid_mesh(grid,values,None,'sound',photo=True,indexed=True)
    return survey_image(key,width),(grid,mesh)


def survey_image(key,width):
    pixels=1024 if width in (FLIGHT_WIDTH,STREET_WIDTH) else 512
    cx,cz=(v*PATCH_STEP for v in key)
    left,bottom=cx-width/2,cz-width/2
    try:rgb,_=flight_patch(key,None,pixels,width)
    except (OSError,ValueError,subprocess.SubprocessError):
        rgb=survey_backdrop(key,pixels,width)
    from pnw.seattle_places import survey_pavement
    return survey_pavement(rgb,pixels,left,bottom,width)
