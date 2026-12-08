"""Walk the elevation coverage of an explicitly selected offline field pack."""
from array import array
import json
import math

from geometry import HeightField, Vec
from local_elevation import sources, display_sources, read_index, sample_entry
from pnw.outings import terrain_grid_mesh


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
    field = HeightField(nx, nz, Vec(-(nx-1)*dx/2, 0, -(nz-1)*dz/2),
                        dx, dz, tuple(values), 'meters')
    mesh = terrain_grid_mesh(field, values, None, 'terrain-pack')
    count = len(mesh)//7
    return field, Vec(0, 0, 0), mesh, count, array('I', [0]), (), count, None
