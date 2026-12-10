"""Bake a bundled walking area from a local OSM extract and elevation raster."""
import argparse
import math
from pathlib import Path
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
