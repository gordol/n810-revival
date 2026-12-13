"""Store sparse canopy samples inside OpenStreetMap woodland polygons and outside holes."""
from collections import defaultdict
import json
import math
import random
import sqlite3
import subprocess
import zlib

from geojson_sequence import geojson_features
from pnw.terrain import location


def canopy_points(polygon):
    """Scatter uneven stands, retaining only points inside the mapped canopy."""
    band=64
    edges=defaultdict(list)
    for ring in polygon:
        points=[location('sound',lat,lon) for lon,lat in ring]
        for (x,z),(u,v) in zip(points,points[1:]):
            if z>v:x,z,u,v=u,v,x,z
            if z==v:continue
            for j in range(math.floor(z/band),math.ceil(v/band)):
                edges[j].append((x,z,u,v))
    for j,segments in edges.items():
        low,high=j*band,(j+1)*band
        xs=[x+(u-x)*(max(z,min(v,h))-z)/(v-z) for x,z,u,v in segments for h in (low,high)]
        for i in range(math.floor(min(xs)/band),math.ceil(max(xs)/band)):
            rng=random.Random(i*73856093 ^ j*19349663)
            cx,cz=rng.uniform(0,band),rng.uniform(0,band)
            for n in range(rng.randint(3,12)):
                # A loose stand around a seed tree, plus scattered individuals.
                px=i*band+((cx+rng.gauss(0,12))%band if n%3 else rng.uniform(0,band))
                pz=j*band+((cz+rng.gauss(0,12))%band if n%3 else rng.uniform(0,band))
                px,pz=round(px),round(pz)
                if sum(z<=pz<v and px<x+(u-x)*(pz-z)/(v-z) for x,z,u,v in segments)%2:
                    yield px,pz


def add_woodland(region,folder,database):
    woods=folder/'woodland.pbf'
    subprocess.run(['osmium','tags-filter',region,'wr/natural=wood','wr/landuse=forest','-o',woods],check=True)
    tiles=defaultdict(set)
    with subprocess.Popen(['osmium','export',woods,'-f','geojsonseq'],stdout=subprocess.PIPE) as source:
        for feature in geojson_features(source.stdout):
            shape=feature['geometry']
            if shape['type'] not in ('Polygon','MultiPolygon'):continue
            polygons=[shape['coordinates']] if shape['type']=='Polygon' else shape['coordinates']
            for polygon in polygons:
                for u,v in canopy_points(polygon):
                    tiles[u//512,v//512].add((u,v))
        if source.wait():raise SystemExit('Woodland export failed.')
    with sqlite3.connect(database) as db:
        db.execute("DELETE FROM features WHERE model='woodland'")
        db.executemany('INSERT INTO features VALUES (?,?,?,?)',(
            (tx,tz,'woodland',zlib.compress(json.dumps(sorted(points),separators=(',',':')).encode(),2))
            for (tx,tz),points in tiles.items()))
    print(f'Prepared mapped woodland canopy in {len(tiles):,} tiles',flush=True)

def add_berry_fields(region,folder,database):
    """Place cultivated shrubs inside crop boundaries, preserving field paths."""
    extract=folder/'berries.pbf'
    subprocess.run(['osmium','tags-filter',region,'wr/produce=blueberry,blueberries',
                    'wr/crop=blueberry,blueberries','-o',extract],check=True)
    tiles=defaultdict(set)
    with subprocess.Popen(['osmium','export',extract,'-f','geojsonseq'],stdout=subprocess.PIPE) as source:
        for feature in geojson_features(source.stdout):
            shape=feature['geometry']
            polygons=[shape['coordinates']] if shape['type']=='Polygon' else shape['coordinates'] if shape['type']=='MultiPolygon' else []
            for polygon in polygons:
                rows=defaultdict(list)
                for ring in polygon:
                    points=[location('sound',lat,lon) for lon,lat in ring]
                    for (x,z),(u,v) in zip(points,points[1:]):
                        for j in range(math.ceil(min(z,v)/5),math.ceil(max(z,v)/5)):
                            rows[j].append(x+(u-x)*(j*5-z)/(v-z))
                for j,cuts in rows.items():
                    cuts.sort()
                    for left,right in zip(cuts[::2],cuts[1::2]):
                        for i in range(math.ceil((left+1)/4),math.floor((right-1)/4)+1):
                            x,z=4*i,5*j
                            tiles[x//512,z//512].add((x,z))
        if source.wait():raise RuntimeError('Crop export failed')
    with sqlite3.connect(database) as db:
        db.execute("DELETE FROM features WHERE model='berry_field'")
        db.executemany('INSERT INTO features VALUES (?,?,?,?)',
                       ((i,j,'berry_field',zlib.compress(json.dumps(sorted(points)).encode()))
                        for (i,j),points in tiles.items()))


def add_ground_cover(region,folder,database):
    """Clip grass and crop polygons into terrain strips, preserving inner rings."""
    extract=folder/'ground-cover.pbf'
    subprocess.run(['osmium','tags-filter',region,'wr/landuse=grass,meadow',
                    'wr/natural=water','wr/landuse=reservoir','wr/natural=grassland','wr/produce=blueberry,blueberries',
                    'wr/crop=blueberry,blueberries','-o',extract],check=True)
    tiles=defaultdict(list)
    with subprocess.Popen(['osmium','export',extract,'-f','geojsonseq'],stdout=subprocess.PIPE) as source:
        for feature in geojson_features(source.stdout):
            shape=feature['geometry']
            tags=feature['properties']
            water=tags.get('natural')=='water' or tags.get('landuse')=='reservoir'
            if water and (tags.get('intermittent')=='yes' or tags.get('covered')=='yes'):continue
            crop=int(bool(feature['properties'].get('produce') or feature['properties'].get('crop')))
            polygons=[shape['coordinates']] if shape['type']=='Polygon' else shape['coordinates'] if shape['type']=='MultiPolygon' else []
            for polygon in polygons:
                edges=defaultdict(list)
                for ring in polygon:
                    coords=[location('sound',lat,lon) for lon,lat in ring]
                    for (x,z),(u,v) in zip(coords,coords[1:]):
                        if z>v:x,z,u,v=u,v,x,z
                        if z==v:continue
                        for j in range(math.floor(z/16),math.ceil(v/16)):
                            edges[j].append((x,z,u,v))
                for j,band in edges.items():
                    levels=sorted({16*j,16*j+16}|{v for e in band for v in (e[1],e[3]) if 16*j<v<16*j+16})
                    for low,high in zip(levels,levels[1:]):
                        mid=(low+high)/2
                        cuts=[]
                        for x,z,u,v in band:
                            if z<=mid<v:
                                slope=(u-x)/(v-z)
                                cuts.append((x+(mid-z)*slope,x+(low-z)*slope,x+(high-z)*slope))
                        cuts.sort()
                        for a,b in zip(cuts[::2],cuts[1::2]):
                            steps=max(1,math.ceil(max(b[1]-a[1],b[2]-a[2])/32))
                            for i in range(steps):
                                x,u=(a[1]+(b[1]-a[1])*t/steps for t in (i,i+1))
                                p,q=(a[2]+(b[2]-a[2])*t/steps for t in (i,i+1))
                                if water:
                                    from pnw.inland_water import wet
                                    if wet((x+u+p+q)/4,mid):continue
                                tiles[math.floor((x+u+p+q)/2048),j//32].append(
                                    [2 if water else crop,*(round(v,1) for v in (low,high,x,u,p,q))])
        if source.wait():raise RuntimeError('Ground cover export failed')
    with sqlite3.connect(database) as db:
        db.execute("DELETE FROM features WHERE model='ground_cover'")
        db.executemany('INSERT INTO features VALUES (?,?,?,?)',
                       ((i,j,'ground_cover',zlib.compress(json.dumps(rows,separators=(',',':')).encode()))
                        for (i,j),rows in tiles.items()))
