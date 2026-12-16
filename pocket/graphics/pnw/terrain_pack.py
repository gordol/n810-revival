"""Install USGS Sound region terrain and aerial imagery for offline play."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import shutil
import subprocess
import os
from functools import lru_cache
import fcntl
import xml.etree.ElementTree as ET
import tempfile
import time
from http.client import IncompleteRead
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

from data_paths import rainier_cache
from pnw.terrain import GRIDS, PATCH_WIDTH, aerial_url, layout, location, patch_corner

CATALOG = 'https://tnmaccess.nationalmap.gov/api/v1/products'
S3 = 'https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current'


def download(url, path):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=90) as response, path.open('wb') as output:
                shutil.copyfileobj(response, output, 1024**2)
                length = response.headers.get('Content-Length')
                if length and output.tell() != int(length):
                    raise OSError('Incomplete download')
            return
        except (OSError, IncompleteRead):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def region_bounds(area):
    if area == 'uw':
        x, z = location('sound', 47.655, -122.308)
        return x-1000, z-1000, x+1000, z+1000
    nx, nz = GRIDS['sound'][-2:]
    dx = layout('sound')[2] * (nx-1)/2
    dz = layout('sound')[2] * (nz-1)/2
    return -dx, -dz, dx, dz


def inventory(area, tmp):
    left, bottom, right, top = region_bounds(area)
    west, south = patch_corner(left, bottom)
    east, north = patch_corner(right, top)
    entries = []
    for lat in range(math.ceil(south), math.ceil(north)+1):
        for lon in range(math.floor(west), math.floor(east)+1):
            name = f'n{lat}w{-lon:03d}'
            entries.append(dict(layer='medium', name=name, url=f'{S3}/{name}/USGS_13_{name}.tif'))
    for i in range(math.floor(left/PATCH_WIDTH), math.ceil(right/PATCH_WIDTH)):
        for j in range(math.floor(bottom/PATCH_WIDTH), math.ceil(top/PATCH_WIDTH)):
            url = aerial_url((2*i+1, 2*j+1), pixels=2048)
            bounds = parse_qs(urlsplit(url).query)['bbox'][0].split(',')
            entries.append(dict(layer='aerial', name=f'{i}_{j}', url=url, bounds=bounds))
    items = []
    while True:
        query = urlencode(dict(datasets='Digital Elevation Model (DEM) 1 meter',
                               bbox=','.join(map(str,(west,south,east,north))),
                               max=100, offset=len(items)))
        download(CATALOG+'?'+query, tmp/'page')
        page = json.loads((tmp/'page').read_bytes())
        items.extend(page['items'])
        if len(items) >= page['total']:
            break
        if not page['items']:
            raise ValueError('Incomplete USGS catalog')
    # GDAL overlays the newest survey last, retaining older coverage in gaps.
    for item in sorted(items, key=lambda i: (i['publicationDate'] or '', i['sourceId'])):
        entries.append(dict(layer='fine', name=item['sourceId'], url=item['downloadURL'],
                            bounds=[item['boundingBox'][k] for k in ('minX','minY','maxX','maxY')]))
    return entries


def install(root, entry):
    folder = root/entry['layer']
    folder.mkdir(exist_ok=True)
    dest = folder/(entry['name']+'.tif')
    if dest.is_file():
        return
    # Serialize the same tile across concurrent games and bulk installers.
    with (folder/(dest.stem+'.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not dest.is_file():
            write_tile(root,entry,dest)


@lru_cache(maxsize=1)
def local_surveys(directory):
    return {p.name:p for p in Path(directory).rglob('*.tif')}


@lru_cache(maxsize=1)
def elevation_options():
    report = subprocess.check_output(['gdal_translate','--format','GTiff'],text=True)
    start = report.index('<CreationOptionList>')
    end = report.index('</CreationOptionList>',start) + len('</CreationOptionList>')
    options = ET.fromstring(report[start:end])
    codecs = {v.text for v in options.findall("./Option[@name='COMPRESS']/Value")}
    if 'LERC_DEFLATE' in codecs and options.find("./Option[@name='MAX_Z_ERROR']") is not None:
        codec = 'LERC_DEFLATE'
        extra = ['-co','MAX_Z_ERROR=0.1']
    else:
        codec = next((c for c in ('DEFLATE','LZW') if c in codecs),'NONE')
        extra = []
    print(f'Elevation TIFF compression: {codec}',flush=True)
    return ['-co','COMPRESS='+codec,*extra]


def write_tile(root, entry, dest):
    folder = dest.parent
    if shutil.disk_usage(root).free < 2*1024**3:
        raise OSError('Less than 2 GiB free. Move the pack to a larger disk and resume.')
    options = ['-co','TILED=YES']
    if entry['layer'] != 'aerial':
        options += elevation_options()
    with tempfile.TemporaryDirectory(dir=folder) as work:
        tmp = Path(work)
        src = tmp/'source'
        prior = None
        if entry['layer'] == 'aerial':
            i,j = map(int,entry['name'].split('_'))
            candidate = rainier_cache()/'flight-imagery-v1'/f'{2*i+1}_{2*j+1}-2048.jpg'
            if candidate.is_file():
                prior = candidate
        elif os.environ.get('TERRAIN_SOURCE_DIR'):
            prior = local_surveys(os.environ['TERRAIN_SOURCE_DIR']).get(Path(urlsplit(entry['url']).path).name)
        if prior is None:
            download(entry['url'], src)
        else:
            src = prior
        if entry['layer'] == 'aerial':
            from PIL import Image
            with Image.open(src) as im:
                if im.size != (2048,2048) or im.format != 'JPEG':
                    raise ValueError('Unexpected USGS aerial tile')
                im.load()
            west,south,east,north = entry['bounds']
            options += ['-a_srs','EPSG:3857','-a_ullr',west,north,east,south,
                        '-co','COMPRESS=JPEG','-co','PHOTOMETRIC=YCBCR']
        subprocess.run(['gdal_translate','-q',*options,str(src),str(tmp/'tile.tif')],check=True)
        (tmp/'tile.tif').replace(dest)
        print(f'Installed {dest.relative_to(root)}', flush=True)


def build(root, area, *, base_only=False, aerial_jobs=8, elevation_jobs=2):
    print(f'Installing {area} terrain and imagery in {root}', flush=True)
    root.mkdir(parents=True, exist_ok=True)
    manifest = root/f'{area}-inventory-v2.json'
    with tempfile.TemporaryDirectory(dir=root) as work:
        tmp = Path(work)
        if not manifest.exists():
            (tmp/'inventory').write_text(json.dumps(inventory(area,tmp), indent=2))
            (tmp/'inventory').replace(manifest)
        entries = json.loads(manifest.read_text())
        for layer in (('aerial','medium') if base_only else ('aerial','medium','fine')):
            group = [e for e in entries if e['layer']==layer]
            if not group:
                continue
            pending = [e for e in group if not (root/layer/(e['name']+'.tif')).is_file()]
            count = len(group)
            present = count-len(pending)
            jobs = aerial_jobs if layer=='aerial' else elevation_jobs
            print(f'{layer}: {present}/{count} installed, up to {jobs} parallel jobs', flush=True)
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                try:
                    list(pool.map(lambda e: install(root,e),pending))
                except BaseException:
                    pool.shutdown(wait=True,cancel_futures=True)
                    raise
            sources = tmp/'sources'
            sources.write_text(''.join(str(root/layer/(e['name']+'.tif'))+'\n' for e in group))
            # Keep VRT alongside its final path for relocatable relative references.
            with tempfile.NamedTemporaryFile(dir=root, suffix='.vrt', delete=False) as staged:
                vrt = Path(staged.name)
            try:
                subprocess.run(['gdalbuildvrt','-overwrite','-strict','-q','-input_file_list',str(sources),str(vrt)],check=True)
                vrt.replace(root/f'{area}-{layer}.vrt')
            finally:
                vrt.unlink(missing_ok=True)
    settings = rainier_cache()
    settings.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=settings, delete=False) as output:
        json.dump(dict(directory=str(root),area=area), output)
    Path(output.name).replace(settings/'terrain-pack.json')


@lru_cache(maxsize=2)
def survey_index(manifest):
    return tuple(e for e in json.loads(Path(manifest).read_text()) if e['layer']=='fine')


def surveys_in(manifest, bounds):
    west,south,east,north=bounds
    for entry in reversed(survey_index(manifest)):
        left,bottom,right,top=entry['bounds']
        if left<=east and west<=right and bottom<=north and south<=top:
            yield entry


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--area',choices=('sound','uw'),default='sound')
    parser.add_argument('--base-only',action='store_true',help='Install imagery, medium terrain and the fine survey catalog')
    parser.add_argument('--aerial-jobs',type=int,default=8)
    parser.add_argument('--elevation-jobs',type=int,default=2)
    args=parser.parse_args()
    if min(args.aerial_jobs,args.elevation_jobs)<1:
        parser.error('Worker counts must be positive')
    build(args.directory.expanduser().resolve(),args.area,base_only=args.base_only,
          aerial_jobs=args.aerial_jobs,elevation_jobs=args.elevation_jobs)
    if not args.base_only:
        from pnw.canopy import block, prepare_blocks
        left, bottom, right, top = region_bounds(args.area)
        west, south = block(left, bottom)
        east, north = block(right, top)
        prepare_blocks((i,j) for i in range(west,east+1) for j in range(south,north+1))
