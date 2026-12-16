"""Share satellite tree cover between prepared trips and free flight."""
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from pnw.street_map import coordinates
from pnw.terrain import offline
from pnw.worldcover import BLOCKS_PER_DEGREE, PIXELS, directory, filename


def download_block(folder, i, j):
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        output = Path(temp) / 'cover.pgm'
        staged = Path(temp) / 'classes.u8'
        west, south = i / BLOCKS_PER_DEGREE, j / BLOCKS_PER_DEGREE
        lon, lat = 3 * math.floor(west / 3), 3 * math.floor(south / 3)
        tile = f'{"N" if lat >= 0 else "S"}{abs(lat):02}{"E" if lon >= 0 else "W"}{abs(lon):03}'
        url = ('https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/'
               f'ESA_WorldCover_10m_2021_v200_{tile}_Map.tif')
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


def prepare_blocks(keys):
    folder = directory()
    missing = []
    for i, j in sorted(keys):
        path = folder / filename(i, j)
        if not path.is_file() or path.stat().st_size != PIXELS**2:
            missing.append((i, j))
    if not missing:
        return
    if not shutil.which('gdal_translate'):
        print('Satellite tree cover requires GDAL. Using mapped OSM trees.', flush=True)
        return
    print(f'Preparing satellite tree cover in {len(missing)} map blocks.', flush=True)
    for i, j in missing:
        try:
            download_block(folder, i, j)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            print(f'Satellite tree cover unavailable for block {i},{j} ({type(error).__name__}). '
                  'Using cached and OSM trees.', flush=True)
            return


def block(x, z):
    lat, lon = coordinates(x, z)
    return math.floor(lon * BLOCKS_PER_DEGREE), math.floor(lat * BLOCKS_PER_DEGREE)


def overlaps(cell, key, radius):
    x, z = cell[:2]
    west, south = block(x*512-radius, z*512-radius)
    east, north = block((x+1)*512+radius, (z+1)*512+radius)
    return west <= key[0] <= east and south <= key[1] <= north


def ensure_block(key):
    folder = directory()
    path = folder / filename(*key)
    if path.is_file() and path.stat().st_size == PIXELS**2:
        return False
    if not offline() and shutil.which('gdal_translate'):
        download_block(folder, *key)
        return True
    return False


class FlightCanopy:
    """Check the occupied block first, then the edges of the visible district."""
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='flight-canopy')
        self.pending = None
        self.checked = set()
        self.retry = {}
        self.cell = None
        self.wanted = ()

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def update(self, x, z):
        changed = None
        if self.pending:
            if not self.pending.done():
                return
            try:
                if self.pending.result():
                    changed = self.key
                self.checked.add(self.key)
            except (OSError, subprocess.SubprocessError, ValueError):
                self.retry[self.key] = time.monotonic() + 60.
            self.pending = None
        cell = math.floor(x/512), math.floor(z/512)
        if cell != self.cell:
            self.cell = cell
            # Seven 512 m cells across, plus one cell of lead.
            self.wanted = dict.fromkeys(block(x+dx, z+dz) for dx in (0, -2560, 2560)
                                        for dz in (0, -2560, 2560))
            self.checked.intersection_update(self.wanted)
            self.retry = {k:t for k,t in self.retry.items() if k in self.wanted}
        for key in self.wanted:
            if key not in self.checked and self.retry.get(key, 0.) <= time.monotonic():
                self.key = key
                self.pending = self.pool.submit(ensure_block, key)
                break
        return changed
