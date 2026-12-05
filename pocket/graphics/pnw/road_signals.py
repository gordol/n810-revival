"""Mapped traffic controls. Positions and bearings are in the Sound road frame."""
from functools import lru_cache
import math

from pnw import carriageways
from pnw.portal_terrain import local_mouths
from pnw.seattle_places import service_frontage


# Indications are packed as base-three digits for the native signal heads.
GREEN, AMBER, RED = range(3)


def junction_phase(clock):
    """The first and crossing approaches each own half of a 32-second cycle."""
    slot = clock % 16
    active = GREEN if slot < 12 else AMBER if slot < 15 else RED
    return (active, RED) if clock % 32 < 16 else (RED, active)


def at_portal(path, x, z):
    return any(math.dist(p, (x,z)) < .5 for p, _ in
               local_mouths(path, path.stat().st_mtime_ns, math.floor(x/512), math.floor(z/512)))


@lru_cache(maxsize=512)
def meter_approach(path, x, z):
    from pnw.traffic import traffic_tile
    tx, tz = math.floor(x/512), math.floor(z/512)
    # Prefer a one-way approach ending at the signal over the next lane leaving it.
    choices = []
    for _, route in traffic_tile(path, tx, tz):
        for i in route[2].get((math.floor(x/256), math.floor(z/256)), ()):
            ax, az, dx, dz, start, lanes, deck = route[0][i]
            if lanes <= 0:
                continue
            length = route[1][i] - start
            along = max(0., min(length, (x-ax)*dx + (z-az)*dz))
            gap = math.hypot(x-ax-along*dx, z-az-along*dz)
            if gap < 4:
                choices.append((round(gap, 1), along < .2, deck != -1, dx, dz, lanes))
    if not choices:
        return None
    _, _, _, dx, dz, lanes = min(choices)
    mouth = at_portal(path, x, z)
    return dx, dz, 1.8*lanes + .6, mouth


@lru_cache(maxsize=1024)
def junction_site(path, x, z):
    """Match a signal on an approach to its shared surface-road junction."""
    from pnw.regional_roads import road_joints
    _, mouths = road_joints(path, math.floor(x/512), math.floor(z/512))
    best = None
    for (u,v), arms in mouths.items():
        gap = math.hypot(x-u,z-v)
        if gap > 16 or (best and gap >= best[0]):
            continue
        approaches = []
        on_arm = gap < .5
        for ex,ez,nx,nz,_ in arms:
            length = math.hypot(ex-u,ez-v)
            if length < .01:continue
            dx, dz = (ex-u)/length, (ez-v)/length
            if (x-u)*dx+(z-v)*dz >= 0 and abs((x-u)*dz-(z-v)*dx) < .8:
                on_arm = True
            if dz < 0 or (dz == 0 and dx < 0):dx,dz = -dx,-dz
            approaches.append((math.hypot(nx,nz),dz,dx))
        if on_arm and approaches:
            width,dz,dx = max(approaches)
            best = gap,u,v,dx,dz,width
    return best[1:] if best else None


def mount(path, x, z, meter, ground):
    """Return the pole or lintel origin, approach bearing and signed mast reach."""
    approach = meter_approach(path, x, z) if meter else None
    junction = junction_site(path,x,z) if not meter else None
    if junction:
        _,_,dx,dz,half = junction
        approach = dx,dz,half,False
    if approach:
        dx, dz, half, portal = approach
        bearing = math.atan2(dx, dz)
        if portal:
            return x, ground(x,z), z, bearing, 0., True
        nx, nz = dz, -dx
        u, v = x+nx*half, z+nz*half
    else:
        (u,v), (nx,nz) = service_frontage((x,z))
        dx, dz = -nz, nx
        bearing = math.atan2(dx, dz)
    level = ground(x,z)
    candidates = []
    for side in (1,-1):
        curb_x, curb_z = x+side*(u-x), z+side*(v-z)
        for advance in (0.,2.,-2.,5.,-5.,8.,-8.,12.,-12.,16.,-16.,22.,-22.):
            px, pz = curb_x+side*nx*.9+dx*advance, curb_z+side*nz*.9+dz*advance
            if carriageways.contains(px,pz,path):
                continue
            height = ground(px,pz)
            candidates.append((abs(height-level)*4 + abs(advance)*.12, px,height,pz))
            if abs(height-level)<.15 and advance==0:
                break
    if candidates:
        _, px, height, pz = min(candidates)
    else:
        px, pz = u+nx*.9, v+nz*.9
        height = ground(px,pz)
    reach = max(-12., min(12., (x-px)*dz - (z-pz)*dx))
    return px, height, pz, bearing, reach, False
