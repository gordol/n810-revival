"""Cache ESA WorldCover samples along a road trip during preparation."""
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

from pnw.street_map import coordinates
from pnw.terrain import offline
from pnw.worldcover import BLOCKS_PER_DEGREE, PIXELS, directory, filename


def route_blocks(points):
    blocks = set()
    # Include the scenery around each leg, including long routing segments.
    for start, end in zip(points, points[1:]):
        steps = max(1, math.ceil(math.dist(start, end) / 1024))
        for k in range(steps + 1):
            x, z = (a + (b - a) * k / steps for a, b in zip(start, end))
            south, west = coordinates(x - 1536, z - 1536)
            north, east = coordinates(x + 1536, z + 1536)
            columns = range(math.floor(west * BLOCKS_PER_DEGREE), math.ceil(east * BLOCKS_PER_DEGREE))
            rows = range(math.floor(south * BLOCKS_PER_DEGREE), math.ceil(north * BLOCKS_PER_DEGREE))
            blocks.update((i, j) for i in columns for j in rows)
    return blocks


def prepare_canopy(points):
    if offline():
        return
    folder = directory()
    missing = []
    for i, j in sorted(route_blocks(points)):
        path = folder / filename(i, j)
        if not path.is_file() or path.stat().st_size != PIXELS**2:
            missing.append((i, j))
    if not missing:
        return
    if not shutil.which('gdal_translate'):
        print('Satellite tree cover requires GDAL. Using mapped OSM trees.', flush=True)
        return
    folder.mkdir(parents=True, exist_ok=True)
    print(f'Preparing satellite tree cover in {len(missing)} map blocks.', flush=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        output = Path(temp) / 'cover.pgm'
        staged = Path(temp) / 'classes.u8'
        for i, j in missing:
            west, south = i / BLOCKS_PER_DEGREE, j / BLOCKS_PER_DEGREE
            lon, lat = 3 * math.floor(west / 3), 3 * math.floor(south / 3)
            tile = f'{"N" if lat >= 0 else "S"}{abs(lat):02}{"E" if lon >= 0 else "W"}{abs(lon):03}'
            url = ('https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/'
                   f'ESA_WorldCover_10m_2021_v200_{tile}_Map.tif')
            try:
                subprocess.run([
                    'gdal_translate', '-q', '--config', 'GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR',
                    '--config', 'GDAL_HTTP_MULTIRANGE', 'SERIAL', '--config', 'CPL_VSIL_CURL_ALLOWED_EXTENSIONS', '.tif',
                    '--config', 'GDAL_HTTP_TIMEOUT', '15', '-of', 'PNM', '-ot', 'Byte', '-b', '1',
                    '-projwin', str(west), str(south + 1 / BLOCKS_PER_DEGREE), str(west + 1 / BLOCKS_PER_DEGREE), str(south),
                    '-outsize', str(PIXELS), str(PIXELS), '/vsicurl/' + url, str(output),
                ], check=True, capture_output=True, timeout=45)
                magic, size, maximum, data = output.read_bytes().split(b'\n', 3)
                if (magic, size, maximum) != (b'P5', f'{PIXELS} {PIXELS}'.encode(), b'255') or len(data) != PIXELS**2:
                    raise ValueError('incomplete canopy raster')
                staged.write_bytes(data)
                staged.replace(folder / filename(i, j))
            except (OSError, subprocess.SubprocessError, ValueError) as error:
                print(f'Satellite tree cover unavailable for {tile} ({type(error).__name__}). '
                      'Using cached and OSM trees.', flush=True)
                return
