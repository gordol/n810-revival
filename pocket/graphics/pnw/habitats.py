"""Offline vegetation recipes sampled on a 64 m scene grid."""
from functools import lru_cache
import math
import mmap

from data_paths import rainier_cache
from pnw import worldcover
from pnw.street_map import coordinates

WIDTH, HEIGHT = 5900, 2600  # 0.01 degrees from 125 W, 50 N, north first
STEP = 64
GENERIC, CASCADE, SOUTHERN, RIPARIAN_NW, RIPARIAN_SOUTH = range(5)
# EPA Level III IDs. Unmodelled ecoregions retain the existing scenery.
NORTHWEST = {1, 2, 4, 77}
SOUTHEAST = {45, 65, 67, 68, 71, 73, 75}


def region_path():
    return rainier_cache()/'epa-level-iii-2015.u8'


@lru_cache(maxsize=2)
def region_grid(path):
    try:
        with path.open('rb') as f:
            if path.stat().st_size == WIDTH*HEIGHT:
                return mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    except FileNotFoundError:
        pass


def region_at(grid, lat, lon):
    i, j = math.floor((lon+125)*100), math.floor((50-lat)*100)
    return grid[j*WIDTH+i] if grid is not None and 0 <= i < WIDTH and 0 <= j < HEIGHT else 0


def profile(code, bank):
    if code in NORTHWEST:
        return RIPARIAN_NW if bank else CASCADE
    if code in SOUTHEAST:
        return RIPARIAN_SOUTH if bank else SOUTHERN
    return GENERIC


@lru_cache(maxsize=512)
def sample_tile(folder, region_file, tx, tz):
    grid = region_grid(region_file)
    if grid is None:
        return bytes(128)
    samples = bytearray()
    for j in range(8):
        for i in range(8):
            lat, lon = coordinates(tx*512+(i+.5)*STEP, tz*512+(j+.5)*STEP)
            cover, bank = worldcover.cover_and_bank(folder, lat, lon)
            samples.extend((profile(region_at(grid,lat,lon),bank), cover))
    return bytes(samples)


def at(tile, x, z):
    index = 2*(8*(math.floor(z/STEP)%8) + math.floor(x/STEP)%8)
    return tile[index], tile[index+1]


def hardwood(site, seed):
    # Relative frequencies for illustrative stands, not a species inventory.
    return (seed*73 & 255) < (0, 22, 174, 219, 232)[site]


def crown(site, seed):
    broad = hardwood(site, seed)
    if not broad and site in (CASCADE,RIPARIAN_NW):
        # Variable age stands, with a small upper canopy of mature Douglas firs.
        height=15.+seed/9.+(11. if seed%11==0 else 0.)
        return False,height,1.7+height*.102
    height = 12. + seed / 12.
    radius = (2. + height * .14) * (1.30 if broad else 1.)
    return broad, height, radius


def draw_crown(site, seed, x, y, z, shape, detailed, face):
    broad, h, r = shape
    southern = site in (SOUTHERN, RIPARIAN_SOUTH)
    skirt = .40 if broad else .49 if southern else .13
    def ring(width, level, sides=4, twist=0.):
        return [(x+r*width*math.cos(seed+twist+k*math.tau/sides), y+h*level,
                 z+r*width*math.sin(seed+twist+k*math.tau/sides)) for k in range(sides)]
    green = (.22,.36+seed/2800.,.13) if broad else (.105,.23+seed/3200.,.145)
    leaf = .515 if broad else .512
    tip = (x,y+h,z)
    if broad and not detailed:
        # Two staggered triangular rings give distant hardwoods a wide, blunt crown.
        lower = ring(1.,skirt,3)
        upper = ring(.78,.85,3,math.pi/3)
        for k in range(3):
            a,b = lower[k],lower[(k+1)%3]
            c,d = upper[k],upper[(k+1)%3]
            face((a,b,c,b,d,c),green,leaf)
        face(upper,green,leaf)
        face(((x-.32,y,z),(x+.32,y,z),(x,y+h*.53,z)),(.30,.23,.17),0.)
        return 24
    if broad:
        lower = ring(1.,skirt)
        upper = ring(.78,.80)
        for k in range(4):
            a,b = lower[k],lower[(k+1)%4]
            c,d = upper[(k+1)%4],upper[k]
            face((a,b,c,a,c,d,d,c,tip),green,leaf)
    else:
        layers = ((.13,1.,.66),(.39,.80,.83),(.62,.54,1.))
        if southern:
            layers = ((skirt,1.,.78),(.57,.77,.92),(.76,.48,1.))
        if not detailed:
            layers = ((skirt,1.,1.),)
        fir=detailed and site in (CASCADE,RIPARIAN_NW)
        if fir:layers=((.19,1.,.57),(.38,.81,.75),(.59,.56,1.))
        for n,(base,width,peak) in enumerate(layers):
            rim=ring(width,base,4,n*.56 if fir else 0.)
            if fir:
                rim=[(u,v+.046*h*((seed+k+n)%3),w) for k,(u,v,w) in enumerate(rim)]
                green=(.09+n*.022,.20+seed/3500.+n*.03,.125+n*.018)
            for k in range(4):
                face((rim[k],rim[(k+1)%4],(x,y+h*peak,z)),green,leaf)
    if detailed:
        trunk=min(.62,h*.014) if not broad and site==CASCADE else .27
        for dx,dz in ((trunk,0.),(0.,trunk)):
            face(((x-dx,y-.25,z-dz),(x+dx,y-.25,z+dz),(x,y+h*(skirt+.18),z)),(.30,.23,.17),0.)
        if broad:
            for direction in (-1,1):
                dx,dz = math.cos(seed)*direction,math.sin(seed)*direction
                face(((x-.14,y+h*.36,z),(x+.14,y+h*.36,z),(x+dx*r*.83,y+h*.69,z+dz*r*.83)),(.30,.23,.17),0.)
            return 48
    return 42 if detailed else 12


def ground_plants(tile, tx, tz):
    """Anchor clumps to world cells so rebuilding a neighboring mesh keeps them still."""
    for i in range(64):
        site, cover = tile[2*i:2*i+2]
        if not site or cover not in (10,20,30,90):
            continue
        col,row = tx*8+i%8,tz*8+i//8
        seed = (col*73856093 ^ row*19349663) & 0xffffffff
        for _ in range(4):
            seed = (1664525*seed+1013904223) & 0xffffffff
            x = (col+.1+.8*(seed&255)/255)*STEP
            z = (row+.1+.8*((seed>>8)&255)/255)*STEP
            yield x,z,site,cover,seed>>16


def draw_ground_plant(x, y, z, site, cover, seed, face):
    bank = site in (RIPARIAN_NW,RIPARIAN_SOUTH)
    southern = site in (SOUTHERN,RIPARIAN_SOUTH)
    shrub = cover == 20 or (cover == 10 and southern)
    grass = cover in (30,90) or bank and not shrub
    # Sedge and grass blades, broad shrubs, and spreading forest fronds.
    spread,height = (.48, .9 if bank else .57) if grass else (1.15,1.32 if shrub else .57)
    color = (.36,.43,.18) if grass else (.22,.35,.13) if shrub else (.16,.38,.20)
    for k in range(6):
        angle = seed + k*math.tau/6
        dx,dz = math.cos(angle),math.sin(angle)
        width = .08 if grass else .32
        left = (x+dx*spread*.45-dz*width,y+.45*height,z+dz*spread*.45+dx*width)
        right = (x+dx*spread*.45+dz*width,y+.45*height,z+dz*spread*.45-dx*width)
        tip = (x+dx*spread,y+height*(1 if grass else .61),z+dz*spread)
        face(((x,y,z),left,right,left,tip,right),color,.815)
        if cover == 30 and seed%4 == 0:
            bloom = (.96,.72,.19) if southern else (.74,.71,.93)
            face(((tip[0]-.09,tip[1],tip[2]),(tip[0]+.09,tip[1],tip[2]),(tip[0],tip[1]+.12,tip[2]+.04)),bloom,.815)
