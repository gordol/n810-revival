"""Install an offline Level III ecoregion lookup from the EPA's CONUS polygons."""
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

from pnw import habitats
from pnw.terrain import offline

SOURCE = 'https://dmap-prod-oms-edc.s3.us-east-1.amazonaws.com/ORD/Ecoregions/us/us_eco_l3.zip'
SHA256 = '9a65f63cf10d7386aa0d2b0f39c9d0ac3d51bf742eb59d750abcf65ecc12f633'


def prepare(source=None):
    path = habitats.region_path()
    if path.is_file() and path.stat().st_size == habitats.WIDTH*habitats.HEIGHT:
        return True
    if source is None and offline():
        return False
    if any(shutil.which(tool) is None for tool in ('gdal_create','gdal_rasterize','gdal_translate')):
        print('Preparing EPA ecoregions requires GDAL. Using existing vegetation.',flush=True)
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        work = Path(temp)
        try:
            if source is None:
                source = work/'us_eco_l3.zip'
                with urlopen(SOURCE, timeout=30) as response, source.open('wb') as out:
                    shutil.copyfileobj(response, out)
            if sha256(Path(source).read_bytes()).hexdigest() != SHA256:
                raise ValueError('EPA archive checksum mismatch')
            tif = work/'regions.tif'
            subprocess.run(['gdal_create','-of','GTiff','-outsize',str(habitats.WIDTH),str(habitats.HEIGHT),
                            '-a_srs','EPSG:4326','-a_ullr','-125','50','-66','24','-ot','Byte',tif],check=True)
            subprocess.run(['gdal_rasterize','-q','-a','US_L3CODE','/vsizip/'+str(Path(source).resolve()),tif],check=True)
            raw = work/'regions.u8'
            subprocess.run(['gdal_translate','-q','-of','ENVI',tif,raw],check=True)
            if raw.stat().st_size != habitats.WIDTH*habitats.HEIGHT:
                raise ValueError('incomplete ecoregion grid')
            raw.replace(path)
            habitats.region_grid.cache_clear()
            habitats.sample_tile.cache_clear()
        except (OSError, HTTPException, ValueError, subprocess.SubprocessError) as error:
            print(f'Ecoregion data unavailable ({error}). Using existing vegetation.',flush=True)
            return False
    return True
