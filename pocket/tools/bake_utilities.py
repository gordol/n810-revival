"""Index mapped utility structures and conductor spans by scenery tile."""
from collections import defaultdict
import json
import math
import sqlite3
import subprocess
import zlib

from geojson_sequence import geojson_features
from pnw.terrain import location


def bake_utilities(region,folder,database):
    source=folder/'utilities.pbf'
    subprocess.run(['osmium','tags-filter',region,'nw/man_made=water_tower,mast,tower,communications_tower',
                    'w/power=line,minor_line','n/power=pole,tower','-o',source],check=True)
    tiles=defaultdict(list)
    heights={}
    def coords(pair):
        lon,lat=pair[:2]
        return tuple(round(v,1) for v in location('sound',lat,lon))
    def store(x,z,row):
        tiles[math.floor(x/512),math.floor(z/512)].append(row)
    for lines in (False,True):
        with subprocess.Popen(['osmium','export',source,'-f','geojsonseq'],stdout=subprocess.PIPE) as proc:
            for r in geojson_features(proc.stdout):
                tags=r['properties'];shape=r['geometry'];kind=shape['type'];points=shape['coordinates']
                power=tags.get('power')
                if power in ('line','minor_line') and kind=='LineString':
                    if not lines:continue
                    for a,b in zip(map(coords,points),map(coords,points[1:])):
                        h=30 if power=='line' else 11
                        store((a[0]+b[0])/2,(a[1]+b[1])/2,['wire',*a,heights.get(a,h),*b,heights.get(b,h)])
                elif not lines:
                    asset=tags.get('man_made')
                    if power in ('tower','pole'):asset=power
                    elif asset=='water_tower':pass
                    elif asset=='communications_tower' or asset in ('mast','tower') and tags.get('tower:type') in ('communication','radio','telecommunication'):
                        asset='mast'
                    else:continue
                    if kind=='Point':x,z=coords(points)
                    elif kind in ('Polygon','MultiPolygon'):
                        ring=points[0] if kind=='Polygon' else points[0][0]
                        xy=[coords(v) for v in ring[:-1]]
                        if not xy:continue
                        x,z=(sum(axis)/len(xy) for axis in zip(*xy))
                    else:continue
                    default={'water_tower':32,'tower':30,'pole':11,'mast':36}[asset]
                    value=tags.get('height','').strip().lower()
                    try:h=float(value.split()[0])*(.3048 if 'ft' in value else 1.)
                    except (ValueError,IndexError):h=default
                    if not math.isfinite(h) or h<=1:h=default
                    h=min(400.,h)
                    heights[x,z]=h
                    store(x,z,[asset,x,z,h])
            if proc.wait():raise RuntimeError('Regional utility export failed')
    with sqlite3.connect(database) as db:
        db.execute("DELETE FROM features WHERE model='utilities'")
        db.executemany('INSERT INTO features VALUES (?,?,?,?)',
                       ((x,z,'utilities',zlib.compress(json.dumps(rows,separators=(',',':')).encode()))
                        for (x,z),rows in tiles.items()))
