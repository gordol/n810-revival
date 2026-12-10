"""Standalone mapped walking areas in the regional world coordinate system."""
from array import array
from dataclasses import dataclass
from pathlib import Path
import struct
import zlib

from geometry import HeightField, Vec
from pnw.terrain import location


@dataclass(frozen=True)
class WalkArea:
    name: str
    latitude: float
    longitude: float
    grid_center: tuple[float, float]
    heading: float
    samples: int
    spacing: float
    winter_snow_cover: bool = False


# Start on the mapped path at Front Street Park, looking across the gazebo toward the shopping street.
TOWNS = {'leavenworth': WalkArea('Leavenworth', 47.5957803, -120.6619778,
                               (47.5954666, -120.6618283), 3.12, 129, 32., winter_snow_cover=True)}
ASSETS = Path(__file__).resolve().parents[1] / 'assets'


@dataclass(frozen=True)
class TownTerrain(HeightField):
    scenery_path: Path | None = None
    area_name: str = ''
    winter_snow_cover: bool = False


def grid(key):
    area = TOWNS[key]
    size, spacing = area.samples, area.spacing
    x, z = location('sound', *area.grid_center)
    half = (size - 1) * spacing / 2
    return size, spacing, x - half, z - half


def world(key):
    from pnw.outings import terrain_grid_mesh
    size, spacing, x, z = grid(key)
    directory = ASSETS / key
    raster = zlib.decompress((directory / 'heights.i16.zlib').read_bytes())
    values = struct.unpack(f'<{size * size}h', raster)
    field = TownTerrain(size, size, Vec(x, 0, z), spacing, spacing, values, 'meters',
                        directory / 'scenery.sqlite', TOWNS[key].name, TOWNS[key].winter_snow_cover)
    mesh = terrain_grid_mesh(field, values, None, key)
    count = len(mesh) // 7
    return field, Vec(0, 0, 0), mesh, count, array('I', [0]), (), count, None
