"""Build the optional US 101 and Cascades driving pack from Geofabrik and Mapzen."""
import argparse
from array import array
import json
import math
from io import BytesIO
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from urllib.request import urlopen
import zlib
from washington_source import cached_state
import bake_region  # Set up the graphics import path for standalone invocation.
from pnw import scenic_highways as scenic
from pnw.terrain import location,layout

def build(db,lines,tile_image):
    db.execute('CREATE TABLE roads(i,j,x,z,u,v,ref)')
    count=0
    for line in lines:
        row=json.loads(line.lstrip(b'\x1e'))
        shape=row['geometry']
        if shape['type']!='LineString':continue
        ref=row['properties'].get('ref','')
        if ref not in ('US 101','US 12','WA 8','SR 8','WA 410','SR 410','WA 123','SR 123','WA 706','SR 706'):continue
        coords=shape['coordinates']
        for (lon,lat),(lon2,lat2) in zip(coords,coords[1:]):
            if not (-124.67<lon<-121.25 and 46.72<lat<48.26):continue
            if ref=='US 12' and not (-123.85<lon<-123.38 and lat>46.93):continue
            a,b=location('sound',lat,lon)
            u,v=location('sound',lat2,lon2)
            length=math.hypot(u-a,v-b)
            if length<.01:continue
            steps=math.ceil(length/30)
            for n in range(steps):
                x,z=a+(u-a)*n/steps,b+(v-b)*n/steps
                xx,zz=a+(u-a)*(n+1)/steps,b+(v-b)*(n+1)/steps
                db.execute('INSERT INTO roads VALUES(?,?,?,?,?,?,?)',(math.floor((x+xx)/1024),math.floor((z+zz)/1024),x,z,xx,zz,ref))
                count+=1
    if not count:raise ValueError('No highway segments in source')
    db.execute('CREATE INDEX road_cell ON roads(i,j)')
    db.execute('CREATE TABLE elevations(i,j,samples,PRIMARY KEY(i,j)) WITHOUT ROWID')
    cx,cy,d=layout('sound')
    west,east,south,north=scenic.LIMITS
    for i in range(west//4096,east//4096+1):
        for j in range(south//4096,north//4096+1):
            grid=array('h')
            for b in range(17):
                for a in range(17):
                    px=round(cx/2+(i*4096+a*256)/d)
                    py=round(cy/2-(j*4096+b*256)/d)
                    r,g,_=tile_image(px//256,py//256).getpixel((px%256,py%256))
                    grid.append(r*256+g-32768)
            if sys.byteorder!='little':grid.byteswap()
            db.execute('INSERT INTO elevations VALUES(?,?,?)',(i,j,zlib.compress(grid.tobytes())))
    return count

def prepare_highways(state=None):
    import fcntl
    from functools import lru_cache
    from PIL import Image
    target=scenic.path()
    target.parent.mkdir(parents=True,exist_ok=True)
    with (target.parent/'scenic-highways.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if target.is_file():
            print(f'Using installed scenic highways from {target}')
            return
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            work=Path(tmp)
            state=state or cached_state()
            ways=work/'ways.osm.pbf'
            subprocess.run(['osmium','tags-filter',state,'w/ref=US 101,US 12,WA 8,SR 8,WA 410,SR 410,WA 123,SR 123,WA 706,SR 706','-o',ways],check=True)
            @lru_cache(maxsize=24)
            def tile_image(x,y):
                with urlopen(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/8/{x}/{y}.png',timeout=30) as resp:
                    return Image.open(BytesIO(resp.read())).convert('RGB')
            database=work/'scenic.sqlite'
            with sqlite3.connect(database) as db,subprocess.Popen(['osmium','export',ways,'-f','geojsonseq'],stdout=subprocess.PIPE) as export:
                count=build(db,export.stdout,tile_image)
                if export.wait():raise ValueError('Highway export failed')
            database.replace(target)
            print(f'Installed {count:,} road segments at {target}')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state',type=Path)
    a=p.parse_args()
    prepare_highways(a.state)
