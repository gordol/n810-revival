"""Bake the break in slope where a graded road meets its embankment."""
from collections import defaultdict
from math import ceil, floor, hypot

from pnw.elevation import triangle_height


MAX_CROSSFALL = 0.04
RETAINING_GRADE = 4.0
STATION_SPACING = 6.0
EDGE_TOLERANCE = 0.15


def partition(face, distances):
    """Split a convex face by signed distance, sharing intersection vertices."""
    if min(distances) >= -1e-8:
        return face, []
    if max(distances) <= 1e-8:
        return [], face
    inside, outside = [], []
    for i, (a, distance) in enumerate(zip(face, distances)):
        j = (i + 1) % len(face)
        b, other = face[j], distances[j]
        if distance >= 0:
            inside.append(a)
        if distance <= 0:
            outside.append(a)
        if distance * other < 0:
            ratio = distance / (distance - other)
            point = tuple(u + ratio * (v - u) for u, v in zip(a, b))
            inside.append(point)
            outside.append(point)
    return inside, outside


def fit_face(face, planes, sign):
    # A cut has a road floor and four banks rising from its sides and ends.
    # The highest of the five planes gives the cut height. A fill reflects
    # the construction. Split in 3D so that cut and fill meet the survey.
    active = face
    result = []
    for a, b, c in planes:
        distances = [sign * (y - (a*x + b*z + c)) for x, y, z in active]
        active, keep = partition(active, distances)
        if not active:
            return [face]
        if keep:
            result.append(keep)

    for a, b, c in planes:
        part = active
        for u, v, w in planes:
            if (a, b, c) == (u, v, w):
                continue
            distances = [sign * ((a-u)*x + (b-v)*z + c-w) for x, _, z in part]
            part, _ = partition(part, distances)
            if not part:
                break
        if part:
            result.append([(x, a*x + b*z + c, z) for x, _, z in part])
    return result


def survey_faces(grid, i, j):
    def vertex(col, row):
        return (col * grid.dx, grid.values[row * grid.nx + col], row * grid.dz)

    a, b = vertex(i, j), vertex(i + 1, j)
    c, d = vertex(i, j + 1), vertex(i + 1, j + 1)
    return [[a, c, b], [b, c, d]]


def bank_cells(grid, streets):
    """Return replacement triangles only where the grid distorts a road edge."""
    cells = {}
    ox, oz = grid.origin.x, grid.origin.z
    step = grid.dx
    size = (grid.nx - 1) * step

    def height(x, z):
        return triangle_height(grid, grid.values, x + ox, z + oz)

    for a, b, width in streets:
        ax, az = a[0] - ox, a[1] - oz
        dx, dz = b[0] - a[0], b[1] - a[1]
        length = hypot(dx, dz)
        if length < 0.1:
            continue
        dx, dz = dx / length, dz / length
        nx, nz = dz, -dx

        def section(t):
            x, z = ax + dx*t, az + dz*t
            span = width * 0.4
            center = height(x, z)
            left = (center - height(x - nx*span, z - nz*span)) / span
            right = (height(x + nx*span, z + nz*span) - center) / span
            # One half of a narrow lane can already interpolate the bank.
            # Keep the crossfall both halves support.
            if left * right <= 0:
                return center, 0.0
            crossfall = min(abs(left), abs(right), MAX_CROSSFALL)
            return center, crossfall if left > 0 else -crossfall

        count = ceil(length / STATION_SPACING)
        for k in range(count):
            start, end = k * length / count, (k + 1) * length / count
            x, z = ax + dx*start, az + dz*start
            ex, ez = ax + dx*end, az + dz*end
            # Preserve the perimeter blend with the regional mesh.
            if min(x, z, size-x, size-z, ex, ez, size-ex, size-ez) < width + 8:
                continue
            y, bank = section(start)
            ey, end_bank = section(end)
            bank = (bank + end_bank) / 2
            grade = (ey - y) / (end - start)
            gx, gz = grade*dx + bank*nx, grade*dz + bank*nz
            level = y - gx*x - gz*z
            road = (gx, gz, level)
            stations = ((x, z), ((x + ex)/2, (z + ez)/2), (ex, ez))
            error = max(abs(height(u + side*nx*width, v + side*nz*width) -
                            (gx*u + gz*v + level + side*width*bank))
                        for u, v in stations for side in (-1, 1))
            if error < EDGE_TOLERANCE:
                continue

            # The two end planes return the terrain to the survey even where
            # a mapped segment stops midway along a bank.
            sides = ((nx, nz, -nx*x - nz*z - width), (-nx, -nz, nx*x + nz*z - width),
                     (-dx, -dz, dx*x + dz*z), (dx, dz, -dx*ex - dz*ez))
            envelopes = []
            for sign in (1, -1):
                slope = sign * RETAINING_GRADE
                planes = [(gx + slope*u, gz + slope*v, level + slope*w) for u, v, w in sides]
                envelopes.append((sign, [road, *planes]))

            reach = width + 6
            i0 = max(0, floor((min(x, ex) - reach) / step))
            i1 = min(grid.nx - 1, ceil((max(x, ex) + reach) / step))
            j0 = max(0, floor((min(z, ez) - reach) / step))
            j1 = min(grid.nz - 1, ceil((max(z, ez) + reach) / step))
            for j in range(j0, j1):
                for i in range(i0, i1):
                    faces = cells.get((i, j))
                    if faces is None:
                        faces = survey_faces(grid, i, j)
                    changed = False
                    for sign, planes in envelopes:
                        pieces = []
                        for face in faces:
                            if max(sign*(h - gx*u - gz*v - level) for u, h, v in face) < 0.001:
                                pieces.append(face)
                                continue
                            fitted = fit_face(face, planes, sign)
                            if len(fitted) != 1 or fitted[0] is not face:
                                changed = True
                            pieces.extend(fitted)
                        faces = pieces
                    if changed:
                        cells[i, j] = faces

    triangles = defaultdict(list)
    for cell, faces in cells.items():
        for face in faces:
            a = face[0]
            for b, c in zip(face[1:], face[2:]):
                area = (b[0]-a[0])*(c[2]-a[2]) - (b[2]-a[2])*(c[0]-a[0])
                if abs(area) > 1e-7:
                    triangles[cell].append(tuple((x + ox, y, z + oz) for x, y, z in (a, b, c)))
    return triangles
