"""Register the bundled USGS valley survey in the regional metric map."""
import math
from functools import lru_cache

# EPSG:32610 origin (609248, 5176778) from site.json, projected through
# terrain.location('sound', lat, lon). Central differences at +/- 1 km
# account for grid convergence and Mercator scale without a PROJ dependency.
X,Z=46029.327258,-54864.321042
A,B,C,D=.989122082,.017980097,-.018037015,.992253391
DET=A*D-B*C
WIDTH=2048


def project(x,z):
    return X+A*x+B*z,Z+C*x+D*z


def local(x,z):
    x-=X
    z-=Z
    return (D*x-B*z)/DET,(A*z-C*x)/DET


def pose(x,z,yaw,pitch,*,inverse=False):
    s,c=math.sin(yaw),math.cos(yaw)
    if inverse:
        return *local(x,z),math.atan2(D*s-B*c,A*c-C*s),pitch
    return *project(x,z),math.atan2(A*s+B*c,C*s+D*c),pitch


def survey(field):
    """Build on the existing horizon worker. Visuals and contacts use one grid."""
    from geometry import Vec,HeightField
    from pnw.elevation import surface,triangle_height
    from pnw.river_walk import site
    from pnw.terrain import FlightGrid,relief_colors
    from pnw.outings import terrain_grid_mesh
    from PIL import Image
    valley,_=site()
    origin=Vec(X-WIDTH/2,0,Z-WIDTH/2)
    samples=[]
    for j in range(129):
        for i in range(129):
            x,z=origin.x+16*i,origin.z+16*j
            u,v=local(x,z)
            h=triangle_height(valley,valley.values,u,v)
            blend=min(1.,min(i,j,128-i,128-j)/9.)
            if blend<1:h+=(1.-blend)*(surface(field,x,z)-h)
            samples.append(h)
    grid=HeightField(129,129,origin,16,16,tuple(samples),'meters')
    mesh=FlightGrid(129)
    mesh.extend(terrain_grid_mesh(grid,samples,None,'sound',photo=True,indexed=True))
    rgb=relief_colors(grid,origin.x,origin.z,WIDTH)
    image=Image.frombytes('RGB',(129,129),bytes(rgb)).resize((512,512),Image.Resampling.BILINEAR)
    return image.tobytes(),(grid,mesh)


@lru_cache(maxsize=1)
def mapped_lines():
    from pnw.river_walk import hiking_paths,ASSETS
    from pnw.waterways import channels
    import json
    streams=json.loads((ASSETS/'site.json').read_text())['river']
    groups=[]
    for paths,width in ((streams,16.),(hiking_paths(),1.8)):
        lines=[]
        for path in paths:
            coords=[tuple(round(v*10) for v in project(*pt)) for pt in path['xz']]
            lines.extend(channels(coords,width))
        groups.append(tuple(lines))
    return tuple(groups)


def draw(cell,ground,face,wet):
    cx,cz=cell[:2]
    x,z=(cx+.5)*512,(cz+.5)*512
    if max(abs(x-X),abs(z-Z))>2000:return
    from pnw.waterways import draw_channel
    streams,trails=mapped_lines()
    def nearby(a):
        return max(abs(a[0]/10-x),abs(a[1]/10-z))<820
    for a,b in streams:
        if nearby(a):draw_channel(a,b,ground,face,wet)
    for a,b in trails:
        if not nearby(a):continue
        steps=math.ceil(math.dist(a[:2],b[:2])/35)
        for i in range(steps+1):
            u,v,dx,dz=((p+(q-p)*i/steps)/10 for p,q in zip(a,b))
            row=[(e,ground(e,n)+.10,n) for e,n in ((u-dx,v-dz),(u+dx,v+dz))]
            if i:
                l,r=previous
                m,n=row
                face((l,r,m,m,r,n),(.48,.38,.25),.53)
            previous=row


@lru_cache(maxsize=32)
def forest(tx,tz):
    """Only for missing canopy tiles, using the same dry-land rule as the walk."""
    if max(abs((tx+.5)*512-X),abs((tz+.5)*512-Z))>1320:return ()
    from random import Random
    from pnw.river_walk import site,wet,hiking_segments,centerline_distances_sq
    river=site()[1]
    paths=tuple(hiking_segments())
    rng=Random(3918+tx*65537+tz)
    points=[]
    for _ in range(480):
        x,z=tx*512+rng.randrange(512),tz*512+rng.randrange(512)
        u,v=local(x,z)
        if max(abs(u),abs(v))>1024 or math.hypot(u,v)<8 or wet(u,v,river,5):continue
        if min(centerline_distances_sq(u,v,paths),default=100)<16:continue
        points.append((x,z))
    return tuple(points)
