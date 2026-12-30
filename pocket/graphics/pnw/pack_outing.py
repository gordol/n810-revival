"""Walk the elevation coverage of an explicitly selected offline field pack."""
from array import array
from dataclasses import dataclass
import json
import math

from geometry import HeightField, Vec
from local_elevation import sources, display_sources, read_index, sample_entry
from pnw.outings import terrain_grid_mesh


@dataclass(frozen=True)
class TrailField(HeightField):
    track: tuple=()
    map_key: str=''


def pack_world(directory):
    manifest = json.loads((directory / 'elevation.json').read_text())
    west, south, east, north = manifest['bbox']
    if not (-180 <= west < east <= 180 and -90 < south < north < 90):
        raise ValueError('Invalid terrain pack bounds')
    metres = 6371000 * math.pi / 180
    width = (east-west) * metres * math.cos(math.radians((south+north)/2))
    depth = (north-south) * metres
    # Keep the walk mesh within the regional renderer's vertex budget.
    resolution = float(manifest['spacing_m'])
    if not math.isfinite(resolution) or resolution <= 0:
        raise ValueError('Terrain pack needs a positive sample spacing')
    spacing = max(width/256, depth/256, resolution)
    nx = max(2, round(width/spacing)+1)
    nz = max(2, round(depth/spacing)+1)
    layers = []
    for path in display_sources(spacing, sources(directory)):
        stat = path.stat()
        layers.append((path, read_index(path, stat.st_mtime_ns, stat.st_size)))
    values = []
    for j in range(nz):
        lat = south + (north-south)*(j+.5)/nz
        for i in range(nx):
            lon = west + (east-west)*(i+.5)/nx
            for path, metadata in layers:
                value = sample_entry(path, metadata, lat, lon, clamp_edges=True)
                if value is not None:
                    values.append(value)
                    break
            else:
                raise ValueError(f'Terrain pack lacks elevation at {lat:.5f}, {lon:.5f}')
    dx, dz = width/nx, depth/nz
    from pnw.backcountry import track
    route=directory/'trail.tsv'
    points=track(route,(west,south,east,north,width,depth,nx,nz)) if route.is_file() else ()
    field = TrailField(nx, nz, Vec(-(nx-1)*dx/2, 0, -(nz-1)*dz/2),
                        dx, dz, tuple(values), 'meters', points, 'pack:'+','.join(f'{v:.7f}' for v in manifest['bbox']))
    mesh = terrain_grid_mesh(field, values, None, 'terrain-pack')
    add_canopy(mesh,field,manifest['bbox'])
    count = len(mesh)//7
    return field, Vec(0, 0, 0), mesh, count, array('I', [0]), (), count, None


def add_canopy(mesh,field,bbox):
    """Sample cached tree cover only. No image or network I/O in the draw loop."""
    import random
    from pnw import habitats,worldcover
    from pnw.elevation import surface
    folder=worldcover.directory()
    if not folder.is_dir():return
    grid=habitats.region_grid(habitats.region_path())
    west,south,east,north=bbox
    width,depth=field.dx*field.nx,field.dz*field.nz
    # Keep the tree mesh under 200k vertices, even for dense forest.
    across=min(64,max(1,int(width/18)))
    along=min(64,max(1,int(depth/18)))
    rng=random.Random(str(tuple(bbox)))
    def face(points,color,material):
        for p in points:mesh.extend((*p,*color,material))
    corridor=set()
    for (x,z),(u,w) in zip(field.track,field.track[1:]):
        steps=max(1,math.ceil(math.hypot(x-u,z-w)/4))
        for k in range(steps+1):
            corridor.add((math.floor((x+(u-x)*k/steps)/8),math.floor((z+(w-z)*k/steps)/8)))
    for j in range(along):
        for i in range(across):
            s,t=(i+rng.random())/across,(j+rng.random())/along
            seed=rng.randrange(256)
            lat,lon=south+t*(north-south),west+s*(east-west)
            cover,bank=worldcover.cover_and_bank(folder,lat,lon)
            if cover!=10:continue
            x,z=(s-.5)*width,(t-.5)*depth
            if abs(x)<4 and abs(z)<4:continue
            if (math.floor(x/8),math.floor(z/8)) in corridor:continue
            y=surface(field,x,z)
            if y<=0:continue
            site=habitats.profile(habitats.region_at(grid,lat,lon),bank)
            habitats.draw_crown(site,seed,x,y,z,habitats.crown(site,seed),True,face)
