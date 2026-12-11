"""Bake a bundled walking area from a local OSM extract and elevation raster."""
import argparse
import math
from pathlib import Path
import sqlite3
import struct
import subprocess
import tempfile
import zlib

from pnw.street_map import coordinates
from pnw.town_walk import ASSETS, TOWNS, grid
from prepare_region import install


def mercator(lat, lon):
    radius = 6378137.
    return radius * math.radians(lon), radius * math.asinh(math.tan(math.radians(lat)))


def bake_planting(key, database):
    from pnw import habitats, worldcover
    from prepare_ecoregions import prepare
    from trip_canopy import prepare_canopy, route_blocks
    size, spacing, x, z = grid(key)
    east, north = x+(size-1)*spacing, z+(size-1)*spacing
    perimeter = [(x,z),(east,z),(east,north),(x,north),(x,z)]
    if not prepare():
        raise RuntimeError('Missing EPA region data for town vegetation')
    prepare_canopy(perimeter)
    folder = worldcover.directory()
    if any(not worldcover.raster(folder,i,j) for i,j in route_blocks(perimeter)):
        raise RuntimeError('Incomplete satellite land cover for town vegetation')
    with sqlite3.connect(database) as db:
        db.execute('CREATE TABLE IF NOT EXISTS planting(tx INTEGER,tz INTEGER,tile BLOB,PRIMARY KEY(tx,tz)) WITHOUT ROWID')
        for tz in range(math.floor(z/512),math.floor(north/512)+1):
            for tx in range(math.floor(x/512),math.floor(east/512)+1):
                tile = habitats.sample_tile(folder,habitats.region_path(),tx,tz)
                db.execute('INSERT OR REPLACE INTO planting VALUES (?,?,?)',(tx,tz,tile))


def bake(key, source, dem, output):
    size, spacing, x, z = grid(key)
    south, west = coordinates(x - spacing / 2, z - spacing / 2)
    north, east = coordinates(x + (size - .5) * spacing, z + (size - .5) * spacing)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        work = Path(temp)
        raster = work / 'height.tif'
        bounds = (*mercator(south, west), *mercator(north, east))
        subprocess.run(['gdalwarp', '-q', '-t_srs', 'EPSG:3857', '-te', *map(str, bounds),
                        '-ts', str(size), str(size), '-r', 'bilinear', '-ot', 'Int16',
                        '-dstnodata', '-32768', dem, raster], check=True)
        xyz = subprocess.check_output(['gdal_translate', '-q', '-of', 'XYZ', raster, '/vsistdout/'])
        heights = [int(line.split()[-1]) for line in xyz.splitlines()]
        if len(heights) != size * size or -32768 in heights:
            raise ValueError('Elevation raster does not cover the walking area')
        rows = [heights[i:i+size] for i in range(0, len(heights), size)]
        data = b''.join(struct.pack(f'<{size}h', *row) for row in reversed(rows))
        region = work / 'town.osm.pbf'
        subprocess.run(['osmium', 'extract', '-b', f'{west},{south},{east},{north}',
                        source, '-o', region], check=True)
        install(work / 'scenery.sqlite', region=region)
        bake_planting(key, work / 'scenery.sqlite')
        (work / 'heights.i16.zlib').write_bytes(zlib.compress(data, 9))
        for name in ('heights.i16.zlib', 'scenery.sqlite'):
            (work / name).replace(output / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', choices=TOWNS)
    parser.add_argument('source', type=Path)
    parser.add_argument('dem', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    bake(args.key, args.source, args.dem, args.output or ASSETS / args.key)
