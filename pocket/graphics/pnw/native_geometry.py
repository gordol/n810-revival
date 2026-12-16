# SPDX-License-Identifier: GPL-2.0-or-later
"""Pack regular terrain and pavement on the scenery worker without GL calls."""
from array import array
import ctypes as C
import math
import os

from pnw.elevation import Elevation


class Grid(C.Structure):
    _fields_ = [('nx', C.c_int), ('nz', C.c_int), ('x', C.c_double), ('z', C.c_double),
                ('dx', C.c_double), ('dz', C.c_double), ('y', C.c_void_p), ('count', C.c_size_t)]

    def __init__(self, field):
        # Own the snapshot through every GIL-free call. No borrowed pointers
        # to live, resizable buffers or cache of old survey revisions.
        self.samples = array('d', field.values)
        super().__init__(field.nx, field.nz, field.origin.x, field.origin.z,
                         field.dx, field.dz, *self.samples.buffer_info())


_library = None


def configure(lib):
    """Use the active frontend's CDLL. Older builds and offline tools use Python."""
    global _library
    if (os.environ.get('POCKET_NATIVE_GEOMETRY') == '0' or not isinstance(lib, C.CDLL)
            or not hasattr(lib, 'pocket_road_mesh') or not hasattr(lib, 'pocket_terrain_mesh')):
        _library = None
        return
    p, n, i = C.c_void_p, C.c_size_t, C.c_int
    lib.pocket_terrain_mesh.argtypes = [C.POINTER(Grid), p, p, i, p, n]
    lib.pocket_road_mesh.argtypes = [C.POINTER(Grid), i, p, n, p, p, i]
    lib.pocket_terrain_mesh.restype = lib.pocket_road_mesh.restype = i
    _library = lib


def terrain(field, raw, palette, indexed, buffer_type):
    lib = _library
    if lib is None or min(field.nx, field.nz) < 2 or len(raw) != field.nx * field.nz:
        return None
    grid = Grid(field)
    levels = grid.samples if raw is field.values else array('d', raw)
    if len(levels) != grid.count:
        return None
    colors = (C.c_double * 12)(*palette)
    size = field.nx * field.nz * 7 if indexed else (field.nx-1) * (field.nz-1) * 42
    mesh = buffer_type('f', [0.])
    mesh *= size
    if lib.pocket_terrain_mesh(grid, levels.buffer_info()[0], colors, indexed, *mesh.buffer_info()):
        return mesh
    return None


# RGB, shader material and vertical separation above the ground, in metres.
_STYLES = ((.27, .28, .28, .249, .031), (.85, .85, .8, 0., .064), (.85, .70, .36, 0., .064))
# Flight paint carries signed metres from the stripe centre in red, biased
# by .5. Compute it after clipping, before conversion to world-space floats.
FLIGHT_PAINT = .013
_FLIGHT_STYLES = (_STYLES[0], *((r,g,b,FLIGHT_PAINT,y) for r,g,b,_,y in _STYLES[1:]))
_COLORS = tuple((C.c_double * 15)(*(v for row in styles for v in row))
                for styles in (_STYLES, _FLIGHT_STYLES))


def _cover(regions, base, left, right, bottom, top):
    for _, x, z, half, grid in regions:
        if right < x-half or left > x+half or top < z-half or bottom > z+half:
            continue
        if x-half < left and right < x+half and z-half < bottom and top < z+half:
            return grid
        return None  # Exact edge or spanning two grids. Keep the seam clipper.
    return base


class Pavement:
    """Batch consecutive faces on the same DEM, preserving draw order and budgets."""
    def __init__(self, mesh, face, field, elevation, ground, *, airborne=False):
        self.airborne = bool(airborne)
        self.mesh, self.face, self.field, self.ground = mesh, face, field, ground
        self.lib = _library if field is not None and type(elevation) is Elevation and elevation.base is field else None
        self.regions = elevation.regions if self.lib else ()
        self.grids = {}
        self.pending = []
        self.current = None
        self.scratch = None

    def select(self, points, patches):
        base = self.field
        if self.regions or patches or getattr(base, 'road_surface', None) is not None or (
                base.nx == 241 and base.nz == 289):
            xs, zs = zip(*points)
            bounds = min(xs), max(xs), min(zs), max(zs)
            road = getattr(base, 'road_surface', None)
            if road is not None:
                if not (bounds[1] < road.origin.x or bounds[0] > road.origin.x+(road.nx-1)*road.dx
                        or bounds[3] < road.origin.z or bounds[2] > road.origin.z+(road.nz-1)*road.dz):
                    return None
            grid = _cover(patches, base, *bounds)
            # Local clipping may omit an unchanged relief patch, while height
            # queries still use it. Only combine the operations if they agree.
            if grid is None or grid is not _cover(self.regions, base, *bounds):
                return None
            if grid.nx == 241 and grid.nz == 289 and (
                    max(map(abs, xs)) > 120*grid.dx or max(map(abs, zs)) > 144*grid.dz):
                return None  # Remote highway DEM, sampled from a separate database.
        else:
            grid = base
        key = id(grid)
        if key not in self.grids:
            from pnw.stream_ground import SurveyWindow
            custom = (hasattr(grid, 'sample') or hasattr(grid, 'pavement') or
                      (hasattr(grid, 'pavement_faces') and type(grid) is not SurveyWindow) or
                      getattr(grid, 'survey', None) or getattr(grid, 'inset', None) or
                      getattr(grid, 'road_surface', None) is not None)
            self.grids[key] = None if custom else (Grid(grid), type(grid) is SurveyWindow)
        return self.grids[key]

    def scalar(self, corners, style, patches):
        from pnw.seattle_places import pavement_faces
        r, g, b, material, lift = (_FLIGHT_STYLES if self.airborne else _STYLES)[style]
        if material == FLIGHT_PAINT:
            p0, p1, p2, p3 = corners
            x, z = (p0[0]+p3[0])*.5, (p0[1]+p3[1])*.5
            dx, dz = (p1[0]+p2[0])*.5-x, (p1[1]+p2[1])*.5-z
            length = max(1.e-8, math.sqrt(dx*dx+dz*dz))
            nx, nz = -dz/length, dx/length
        for polygon in pavement_faces(corners, self.field, patches):
            vertices = [(u, self.ground(u, v)+lift, v) for u, v in polygon]
            for i in range(1, len(vertices)-1):
                triangle = vertices[0], vertices[i], vertices[i+1]
                if material == FLIGHT_PAINT:
                    for u, y, v in triangle:
                        self.mesh.extend((u, y, v, .5+(u-x)*nx+(v-z)*nz, g, b, material))
                else:
                    self.face(triangle, (r, g, b), material)

    def add(self, corners, style, patches):
        target = self.select(corners, patches) if self.lib and len(corners) in (3, 4) else None
        if target is not self.current or len(self.pending) == 64:
            self.flush()
            self.current = target
        if target is None:
            self.scalar(corners, style, patches)
        else:
            self.pending.append((corners, style, patches))

    def flush(self):
        if not self.pending:
            return
        data = array('d')
        for corners, style, _ in self.pending:
            data.append(len(corners))
            data.append(style)
            for x, z in corners:
                data.append(x)
                data.append(z)
        if self.scratch is None:
            self.scratch = array('f', [0.]) * (21 * 4096)
        count = self.lib.pocket_road_mesh(*self.current, *data.buffer_info(), _COLORS[self.airborne],
                                          *self.scratch.buffer_info())
        if count < 0:
            for args in self.pending:
                self.scalar(*args)
        else:
            self.mesh.frombytes(memoryview(self.scratch)[:count].cast('B'))
        self.pending.clear()
