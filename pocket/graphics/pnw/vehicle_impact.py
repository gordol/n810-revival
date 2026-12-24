"""Planar vehicle contacts. Distances are metres and velocities are m/s."""
from collections.abc import MutableMapping
from dataclasses import dataclass
from array import array
from functools import lru_cache
import math
from struct import Struct


@dataclass
class Body:
    x: float
    z: float
    heading: float
    vx: float
    vz: float
    spin: float
    mass: float
    length: float
    radius: float
    damage: float = 0.
    elevation: float = 0.

    def coast(self, dt):
        self.x += self.vx * dt
        self.z += self.vz * dt
        self.heading += self.spin * dt
        drag = math.exp(-.78 * dt)
        self.vx *= drag
        self.vz *= drag
        self.spin *= math.exp(-1.55 * dt)

    def discs(self):
        reach = self.length - self.radius
        intervals = max(1, math.ceil(2 * reach / self.radius))
        for i in range(intervals + 1):
            offset = reach * (2 * i / intervals - 1)
            yield self.x + offset * math.sin(self.heading), self.z + offset * math.cos(self.heading)


def _python_contact(a,b):
    dx,dz=b.x-a.x,b.z-a.z
    if math.hypot(dx,dz)>a.length+b.length+a.radius+b.radius:return None
    axes=[(math.sin(v.heading),math.cos(v.heading)) for v in (a,b)]
    depth=math.inf
    for ux,uz in (*axes,*((z,-x) for x,z in axes)):
        span=sum(abs(ux*x+uz*z)*v.length+abs(ux*z-uz*x)*v.radius
                 for (x,z),v in zip(axes,(a,b)))
        offset=dx*ux+dz*uz
        overlap=span-abs(offset)
        if overlap<=0:return None
        if overlap<depth:
            depth=overlap
            nx,nz=(ux,uz) if offset>=0 else (-ux,-uz)
    return depth,nx,nz


def _load_traffic():
    import importlib.util
    import os
    from pathlib import Path
    if os.environ.get('POCKET_NATIVE_TRAFFIC')=='0':return None
    path=Path(__file__).resolve().parents[2]/'build/graphics/_traffic_space.so'
    if not path.is_file():return None
    spec=importlib.util.spec_from_file_location('_traffic_space',path)
    if not spec:return None
    try:
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except ImportError:return None
    return module


native_space=_load_traffic()
contact=native_space.contact if native_space else _python_contact


def blocks_pull(current, proposed, other):
    if abs(other.elevation-proposed.elevation)>=2.7:return False
    hit=contact(proposed,other)
    if not hit:return False
    # A disabled car may already be touching the vehicle behind it.
    old=contact(current,other) if current is not None and abs(other.elevation-current.elevation)<2.7 else None
    return old is None or hit[0]>=old[0] or hit[1]*old[1]+hit[2]*old[2]<0.


def collide(a, b):
    hit=contact(a,b)
    if hit is None:return 0.
    depth,nx,nz=hit
    # Use the midpoint of the overlapping faces along the contact tangent.
    tx,tz=nz,-nx
    def interval(body):
        sn,cs=math.sin(body.heading),math.cos(body.heading)
        center=tx*body.x+tz*body.z
        extent=abs(tx*sn+tz*cs)*body.length+abs(tx*cs-tz*sn)*body.radius
        return center-extent,center+extent
    l,r=interval(a);u,v=interval(b)
    tangent=(max(l,u)+min(r,v))*.5
    normal=((a.x+b.x)*nx+(a.z+b.z)*nz)*.5
    cx,cz=tangent*tx+normal*nx,tangent*tz+normal*nz
    # Positive yaw rotates forward (+z) towards +x.
    ra = (cz-a.z)*nx - (cx-a.x)*nz
    rb = (cz-b.z)*nx - (cx-b.x)*nz
    closing = (a.vx-b.vx)*nx + (a.vz-b.vz)*nz + ra*a.spin - rb*b.spin
    ia = 3/(a.mass*(a.length**2+a.radius**2))
    ib = 3/(b.mass*(b.length**2+b.radius**2))
    share = b.mass/(a.mass+b.mass)
    a.x -= nx*depth*share
    a.z -= nz*depth*share
    b.x += nx*depth*(1-share)
    b.z += nz*depth*(1-share)
    if closing <= 0:
        return 0.
    impulse = 1.02*closing/(1/a.mass+1/b.mass+ra*ra*ia+rb*rb*ib)
    for body, sign, lever, inertia in ((a,-1,ra,ia),(b,1,rb,ib)):
        delta = sign*impulse/body.mass
        body.vx += nx*delta
        body.vz += nz*delta
        body.spin = max(-3.,min(3.,body.spin + sign*impulse*lever*inertia))
        body.damage = min(1., body.damage + (max(0., abs(delta)-2.)/22.)**2)
    return closing


# Three interleaved xyz/RGBA vertices. Only the first material is needed.
_collision_triangle=Struct('=3f12xf3f16x3f16x')


def collision_triangles(mesh,vertices):
    if isinstance(mesh,array) and mesh.typecode=='f' and mesh.itemsize==4:
        return _collision_triangle.iter_unpack(memoryview(mesh)[:vertices*7])
    return ((*mesh[i:i+3],mesh[i+6],*mesh[i+7:i+10],*mesh[i+14:i+17])
            for i in range(0,vertices*7,21))


@lru_cache(maxsize=256)
def paved_material(material):
    return round(material,3) in (.191,.249,.260,.521)


class _StreamBins(MutableMapping):
    """Decode only visited cells, then use normal mutable bin semantics."""
    record=Struct('=11d')

    def __init__(self,bins,walls=False):
        self.bins=bins
        self.walls=walls

    def __len__(self):return len(self.bins)
    def __iter__(self):return iter(self.bins)
    def __contains__(self,key):return key in self.bins
    def __setitem__(self,key,value):self.bins[key]=value
    def __delitem__(self,key):del self.bins[key]

    def __getitem__(self,key):
        value=self.bins[key]
        if isinstance(value,bytes):
            rows=(row[1:1+int(row[0])] for row in self.record.iter_unpack(value))
            # Preserve the reference set's insertion and collision tie order.
            value=tuple(set(rows) if self.walls else rows)
            self.bins[key]=value
        return value


class StreetObstacles:
    """Index upright faces of the same local meshes used for rendering."""
    def __init__(self, mesh, vertices, *, streamed=False):
        from pnw.homes import ROOF_MATERIAL, SNOW_ROOF_MATERIAL
        self.cells = {}
        self.wall_tops = {}
        self.roofs = {}
        self.pavement = {}
        self.height_offset = None
        self.survey_sites = {}
        if (streamed and hasattr(native_space,'stream_bins') and not getattr(mesh,'anchors',None)
                and isinstance(mesh,array) and mesh.typecode=='f' and mesh.itemsize==4
                and vertices%3==0 and len(mesh)==vertices*7):
            packed=native_space.stream_bins(mesh.tobytes(),ROOF_MATERIAL,SNOW_ROOF_MATERIAL)
            if packed is not None:
                cells,roofs,pavement=packed
                self.cells=_StreamBins(cells,walls=True)
                self.roofs=_StreamBins(roofs)
                self.pavement=_StreamBins(pavement)
                return
        ranges=iter(getattr(mesh,'anchors',()))
        anchors=((first,end,(x,z)) for first,end,x,z in zip(ranges,ranges,ranges,ranges))
        interval=next(anchors,None)
        pending=None
        def index_wall(wall,site):
            edge=self.add_wall(*wall)
            if site:self.survey_sites[edge]=site

        for i,face in enumerate(collision_triangles(mesh,vertices)):
            ax,ay,az,material,bx,by,bz,cx,cy,cz=face
            if interval and 3*i>=interval[1]:interval=next(anchors,None)
            site=interval[2] if interval and 3*i>=interval[0] else None
            low, high = min(ay, by, cy), max(ay, by, cy)
            # Flat hard surfaces include roof decks on both authored and paged meshes.
            paved=paved_material(material)
            if (paved or (high-low < .005 and material==0) or
                    abs(material-ROOF_MATERIAL)<1e-7 or abs(material-SNOW_ROOF_MATERIAL)<1e-7):
                dx,dz=bx-ax,bz-az
                ex,ez=cx-ax,cz-az
                det=dx*ez-dz*ex
                if abs(det)>.01 and max(abs(dx),abs(dz),abs(ex),abs(ez))<1000:
                    triangle=(ax,az,dx,dz,ex,ez,det,ay,by-ay,cy-ay)
                    if site:self.survey_sites[triangle]=site
                    z_cells=range(math.floor(min(az,bz,cz)/32),math.floor(max(az,bz,cz)/32)+1)
                    index=self.pavement if paved else self.roofs
                    for u in range(math.floor(min(ax,bx,cx)/32),math.floor(max(ax,bx,cx)/32)+1):
                        for v in z_cells:
                            index.setdefault((u,v),[]).append(triangle)
            if high-low < .65:
                continue
            # Each wall quad has a vertical edge. Also accept tapered trunks.
            if abs(ax-bx)+abs(az-bz) < .35 and abs(ay-by) > .6:
                near_low,near_high=sorted((ay,by))
                bx,bz,far=cx,cz,cy
            elif abs(ax-cx)+abs(az-cz) < .35 and abs(ay-cy) > .6:
                near_low,near_high=sorted((ay,cy))
                far=by
            elif abs(bx-cx)+abs(bz-cz) < .35 and abs(by-cy) > .6:
                near_low,near_high=sorted((by,cy))
                ax,az,bx,bz,far=bx,bz,ax,az,ay
            else:continue
            wall=(ax,az,bx,bz,low,high,near_low,near_high,far)
            if pending:
                other,other_site=pending
                # Store an ordinary rectangular quad as one wall. Its two
                # triangles have opposite vertical edges and share a diagonal.
                if (site==other_site and other[:4]==(bx,bz,ax,az)
                        and other[6:8]==(near_low,near_high)
                        and {other[8],far}=={near_low,near_high}):
                    index_wall(wall[:6],site)
                    pending=None
                    continue
                index_wall(other,other_site)
            pending=wall,site
        if pending:index_wall(*pending)
        # A regional mesh can have hundreds of thousands of bins. Keep
        # finished bins compact and let the collector untrack their numeric
        # tuples. Adding a wall or merging a tile only thaws affected bins.
        for index in (self.cells,self.roofs,self.pavement):
            for cell,rows in index.items():index[cell]=tuple(rows)

    def include(self,other):
        """Combine finished tile indices, sharing their immutable cell contents."""
        self.survey_sites.update(other.survey_sites)
        # Flight snapshots join up to 49 tiles. Share untouched packed bins
        # without decoding all the roofs and walls on every border crossing.
        # Overlapping bins still use the normal merge and collision tie order.
        def overlaps(target,source):
            if isinstance(target,_StreamBins) and isinstance(source,_StreamBins):
                for key,raw in source.bins.items():
                    if key not in target and isinstance(raw,(bytes,tuple)):
                        target.bins[key]=raw
                    else:yield key,source[key]
            else:yield from source.items()
        for key,edges in overlaps(self.cells,other.cells):
            bucket=self.cells.get(key)
            if bucket is None:
                # Tuples containing only numeric wall tuples can also be
                # untracked by CPython after collection. Share finished bins.
                if isinstance(edges,set):edges=other.cells[key]=tuple(edges)
                self.cells[key]=edges
            else:
                if isinstance(bucket,tuple):bucket=self.cells[key]=set(bucket)
                bucket.update(edges)
        for target,source in ((self.roofs,other.roofs),(self.pavement,other.pavement)):
            for key,triangles in overlaps(target,source):
                if isinstance(triangles,list):triangles=source[key]=tuple(triangles)
                if key in target:target[key]=tuple(target[key])+triangles
                else:target[key]=triangles
        self.wall_tops.clear()

    def add_wall(self,ax,az,bx,bz,low,high,*profile):
        self.wall_tops.clear()
        edge=(ax,az,bx-ax,bz-az,low,high,*profile)
        z_cells=range(math.floor((min(az,bz)-1.4)/16),math.floor((max(az,bz)+1.4)/16)+1)
        for u in range(math.floor((min(ax,bx)-1.4)/16),math.floor((max(ax,bx)+1.4)/16)+1):
            for v in z_cells:
                key=(u,v)
                bucket=self.cells.get(key)
                if bucket is None:self.cells[key]={edge}
                else:
                    if isinstance(bucket,tuple):bucket=self.cells[key]=set(bucket)
                    bucket.add(edge)
        return edge

    @staticmethod
    def wall_limits(edge,t):
        if len(edge)==6:return edge[4],edge[5]
        # A mesh triangle has a vertical edge at one end and a single
        # vertex at the other. The global height range fills the empty
        # space underneath a sloping bridge edge unless sampled locally.
        low,high,far=edge[6:]
        return low+t*(far-low),high+t*(far-high)

    def roof_height(self,x,z,ceiling=math.inf):
        return self.top_surface(self.roofs,x,z,ceiling=ceiling)

    def top_surface(self,index,x,z,bed=-math.inf,ceiling=math.inf):
        key=math.floor(x/32),math.floor(z/32)
        # Avoid unpacking entire cells into Python objects as the car crosses
        # a tile. Edited, merged or survey-adjusted faces use the live rows.
        if self.height_offset is None and isinstance(index,_StreamBins) and hasattr(native_space,'packed_surface'):
            packed=index.bins.get(key)
            if packed is None:return bed
            if isinstance(packed,bytes):return native_space.packed_surface(packed,x,z,bed,ceiling)
        top=bed
        for triangle in index.get(key,()):
            ax,az,dx,dz,ex,ez,det,h,du,dv=triangle
            u=((x-ax)*ez-(z-az)*ex)/det
            v=(dx*(z-az)-dz*(x-ax))/det
            if min(u,v)>=-1e-7 and u+v<=1.0000001:
                height=h+du*u+dv*v+(self.height_offset(*self.survey_sites.get(triangle,(x,z))) if self.height_offset else 0.)
                if height<=ceiling:top=max(top,height)
        return top

    def contact(self, x, z, y, radius):
        cell=math.floor(x/16),math.floor(z/16)
        walls=self.cells.get(cell)
        if not walls:return None
        local_y=y-self.height_offset(x,z) if self.height_offset else y
        top=self.wall_tops.get(cell)
        if top is None:
            top=self.wall_tops[cell]=max(edge[5] for edge in walls)
        rigid=self.height_offset and self.survey_sites
        if not rigid and local_y>top+.1:return None
        if native_space and not rigid and isinstance(walls,tuple):
            return native_space.wall_contact(walls,x,z,local_y,radius)
        for edge in walls:
            ax,az,dx,dz,low,high=edge[:6]
            site=self.survey_sites.get(edge) if rigid else None
            wall_y=y-self.height_offset(*site) if site else local_y
            if not low-.1 <= wall_y <= high+.1:
                continue
            t=max(0.,min(1.,((x-ax)*dx+(z-az)*dz)/max(.0001,dx*dx+dz*dz)))
            nx,nz=x-ax-t*dx,z-az-t*dz
            distance=math.hypot(nx,nz)
            if distance>=radius:continue
            if len(edge)>6:
                low,high=self.wall_limits(edge,t)
                if wall_y<low-.1 or wall_y>high+.1:
                    # Limit the horizontal segment to the part that exists
                    # at this height, including contact with its sloping end.
                    below=wall_y<low-.1
                    start=edge[6] if below else edge[7]
                    end=edge[8]
                    if start==end:continue
                    t=((wall_y+.1 if below else wall_y-.1)-start)/(end-start)
                    if not 0.<=t<=1.:continue
                    nx,nz=x-ax-t*dx,z-az-t*dz
                    distance=math.hypot(nx,nz)
            if .00001<distance<radius:return nx/distance,nz/distance
        return None


def passage_camera(start,end,layers):
    """Stop the camera boom before its near plane crosses a lining."""
    dx,dy,dz=(b-a for a,b in zip(start,end))
    steps=max(1,math.ceil(math.hypot(dx,dz)/.30))
    for i in range(1,steps+1):
        t=i/steps
        x,y,z=start[0]+t*dx,start[1]+t*dy,start[2]+t*dz
        if any(layer and layer.contact(x,z,y,.45) for layer in layers):
            t=(i-1)/steps
            return start[0]+t*dx,start[1]+t*dy,start[2]+t*dz
    return end


def walk_past_obstacles(previous,goal,height,layers):
    x,z=previous
    dx,dz=goal[0]-x,goal[1]-z
    steps=max(1,math.ceil(math.hypot(dx,dz)/.18))
    for _ in range(steps):
        ux,uz=dx/steps,dz/steps
        for layer in layers:
            normal=layer.contact(x+ux,z+uz,height(x,z)+.45,.32)
            if normal:
                inward=min(0.,ux*normal[0]+uz*normal[1])
                ux-=inward*normal[0]
                uz-=inward*normal[1]
        x+=ux
        z+=uz
    return x,z


def vehicle_wall_contacts(kind,x,z,y,sn,cs,layers,*,points=False):
    length={11:5.8,12:7.8}.get(kind,2.2)
    radius=1.2 if kind in (11,12) else .95
    probes=math.ceil(length*2)
    for j in range(probes+1):
        u=(length-radius)*(2*j/probes-1)
        for layer in layers:
            normal=layer.contact(x+sn*u,z+cs*u,y,radius)
            if normal:
                if points:yield normal,(x+sn*u-normal[0]*radius,z+cs*u-normal[1]*radius)
                else:yield normal


def strike_scenery(ride, previous, height, layers):
    dx,dz=ride.x-previous[0],ride.z-previous[1]
    steps=max(1,math.ceil(math.hypot(dx,dz)/.45))
    sn,cs=math.sin(ride.heading),math.cos(ride.heading)
    x,z=previous
    impact=None
    ux,uz=dx/steps,dz/steps
    for _ in range(steps):
        # Slide the remaining displacement along the struck face. Check the
        # revised sweep as well, since another wall may meet it at a corner.
        for _attempt in range(3):
            u,v=x+ux,z+uz
            normals=vehicle_wall_contacts(ride.actor_kind,u,v,height(u,v)+.75,sn,cs,layers,points=True)
            hit=next(((nx,nz,point) for (nx,nz),point in normals if ux*nx+uz*nz < -1e-8),None)
            if hit is None:
                x,z=u,v
                break
            nx,nz,point=hit
            into=ux*nx+uz*nz
            ux-=nx*into
            uz-=nz*into
            vx,vz=sn*ride.speed+cs*ride.slip,cs*ride.speed-sn*ride.slip
            inward=min(0.,vx*nx+vz*nz)
            if inward < -8:impact=point
            vx-=nx*inward
            vz-=nz*inward
            ride.speed,ride.slip=vx*sn+vz*cs,vx*cs-vz*sn
            ride.damage=min(1.,ride.damage+max(0.,-inward-3.)/60)
        else:
            break
    ride.x,ride.z=x,z
    return impact


def flight_contact(start,end,heading,roll,ground,layers,span):
    """Sweep the fuselage and banked wings through loaded walls and roof decks."""
    if not layers:return None
    count=max(1,math.ceil(math.dist(start,end)/.8))
    cs,sn=math.cos(heading)*math.cos(roll),math.sin(heading)*math.cos(roll)
    rise=math.sin(roll)
    dx,dz,dy=((b-a)/count for a,b in zip(start,end))
    x,z,y=start
    probes=[(d*cs,-d*sn,d*rise) for d in (0,-span*.5,span*.5,-span,span)]
    for _ in range(count):
        for u,v,h in probes:
            a,b,c=x+dx+u,z+dz+v,y+dy+h
            for layer in layers:
                if layer.contact(a,b,c,1.25):return x,z,y
                if dy<0:
                    roof=layer.roof_height(a,b,c-dy+.8)
                    if c-.8<=roof and roof>ground(a,b)+2:return x,z,y
        x,z,y=x+dx,z+dz,y+dy
    return None
