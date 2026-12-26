"""Join OSM way fragments into continuous traffic routes before streaming."""
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import sqlite3
import subprocess
import zlib

from geojson_sequence import geojson_features
from pnw.terrain import location
from pnw.road_access import motor_direction,passage_kind
from pnw.regional_roads import lane_split


def connector_speed(tags):
    """Posted km/h on motorway links. Preserve unknown and variable limits."""
    if tags.get('highway')!='motorway_link':return 0
    match=re.fullmatch(r'(\d{1,3})\s*(mph|km/h)?',tags.get('maxspeed','').strip().lower())
    if not match:return 0
    speed=round(int(match[1])*(1.609344 if match[2]=='mph' else 1.))
    return speed if 0<speed<=160 else 0


def mapped_clearance(tags):
    """OSM heights default to metres and may use feet and inches."""
    for tag in ('maxheight:physical', 'maxheight'):
        value = tags.get(tag, '').strip()
        feet = re.fullmatch(r'''(\d+)'\s*(?:(\d{1,2})")?''', value)
        metres = re.fullmatch(r'(\d+(?:\.\d+)?)\s*(?:m)?', value)
        if feet and int(feet[2] or 0) < 12:
            height = int(feet[1]) * .3048 + int(feet[2] or 0) * .0254
        elif metres:
            height = float(metres[1])
        else:
            continue
        if math.isfinite(height) and height > 0:
            return height
    return None


def chains(ways,directed):
    starts,ends=defaultdict(list),defaultdict(list)
    for way,line in ways.items():
        starts[line[0]].append(way)
        ends[line[-1]].append(way)
    for key in sorted(ways):
        if key not in ways:continue
        line=ways.pop(key)
        for reverse in (False,True):
            if reverse:line.reverse()
            while True:
                node=line[-1]
                options=[(k,False) for k in starts[node] if k in ways and (not directed or not reverse)]
                options.extend((k,True) for k in ends[node] if k in ways and (not directed or reverse))
                if len(options)!=1:break
                k,back=options[0]
                extension=ways.pop(k)
                if back:extension.reverse()
                line.extend(extension[1:])
            if reverse:line.reverse()
        yield key,line


def bake_traffic(region,folder,database):
    source=folder/'traffic.pbf'
    subprocess.run(['osmium','tags-filter',region,'w/highway=primary,secondary,tertiary,trunk,residential,motorway,primary_link,secondary_link,tertiary_link,trunk_link,motorway_link','-o',source],check=True)
    groups=defaultdict(dict)
    bridge_styles=[]
    passages=[]
    with subprocess.Popen(['osmium','export',source,'-f','geojsonseq','--add-unique-id=type_id'],stdout=subprocess.PIPE) as proc:
        for row in geojson_features(proc.stdout):
            p=row['properties']
            if row['geometry']['type']!='LineString' or p.get('area')=='yes':continue
            if p.get('motor_vehicle',p.get('vehicle',p.get('access'))) in ('private','no','delivery','destination'):continue
            way=int(row['id'][1:])
            points=[tuple(v) for v in row['geometry']['coordinates']]
            travel=motor_direction(p)
            directed=bool(travel)
            try:lanes=max(1,min(12,int(p.get('lanes',1 if directed else 2))))
            except ValueError:lanes=1 if directed else 2
            try:layer=int(p.get('layer',0))
            except ValueError:layer=0
            passage=passage_kind(p)
            if passage:
                geometry=[location('sound',lat,lon) for lon,lat in points]
                passages.append((way,passage,lanes,max(1,-layer),json.dumps(geometry),mapped_clearance(p)))
            if travel is None:continue
            if travel<0:points.reverse()
            split=0 if directed else lane_split(p,lanes)
            if passage or p.get('bridge','no')!='no':
                bridge_styles.append((way,lanes,0 if directed else split or lanes//2,travel<0))
            groups[p.get('name',p.get('ref','')),p['highway'],directed,lanes,split,connector_speed(p)][way]=points
        if proc.wait():raise RuntimeError('traffic route export failed')
    with sqlite3.connect(database) as db:
        db.execute('BEGIN IMMEDIATE')
        for table in ('traffic_paths','traffic_cells'):db.execute('DROP TABLE IF EXISTS '+table)
        db.execute('CREATE TABLE traffic_paths(way INTEGER PRIMARY KEY,directions INTEGER,points BLOB)')
        db.execute('CREATE TABLE traffic_cells(tx INTEGER,tz INTEGER,way INTEGER)')
        db.execute('DROP TABLE IF EXISTS passages')
        db.execute('CREATE TABLE passages(way INTEGER PRIMARY KEY,kind TEXT,lanes INTEGER,depth INTEGER,points TEXT,clearance REAL)')
        db.executemany('INSERT INTO passages VALUES(?,?,?,?,?,?)',passages)
        db.execute('DROP TABLE IF EXISTS bridge_styles')
        db.execute('CREATE TABLE bridge_styles(way INTEGER PRIMARY KEY,lanes INTEGER,backward INTEGER,reversed INTEGER)')
        db.executemany('INSERT INTO bridge_styles VALUES(?,?,?,?)',bridge_styles)
        for (_,kind,directed,lanes,split,speed),ways in groups.items():
            for way,line in chains(ways,directed or bool(split)):
                points=[tuple(round(v,1) for v in location('sound',lat,lon)) for lon,lat in line]
                if len(set(points))<2:continue
                blob=zlib.compress(json.dumps(points,separators=(',',':')).encode())
                # Keep the old low bits readable. Zero in the high bits
                # means an unknown connector speed in km/h.
                flags=256 if kind=='motorway' else 512 if kind=='residential' else 0
                directions=(speed<<14)|(split<<10)|flags|(lanes<<2)|(1 if directed else 2)
                db.execute('INSERT INTO traffic_paths VALUES(?,?,?)',(way,directions,blob))
                cells=set()
                for (x,z),(u,v) in zip(points,points[1:]):
                    n=max(1,math.ceil(math.hypot(u-x,v-z)/32))
                    cells.update((math.floor((x+(u-x)*i/n)/512),math.floor((z+(v-z)*i/n)/512)) for i in range(n+1))
                db.executemany('INSERT INTO traffic_cells VALUES(?,?,?)',((i,j,way) for i,j in cells))
        db.execute('CREATE INDEX traffic_tile ON traffic_cells(tx,tz)')
        db.execute('PRAGMA user_version=20')
