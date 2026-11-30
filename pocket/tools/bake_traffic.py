"""Join OSM way fragments into continuous traffic routes before streaming."""
from collections import defaultdict
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import zlib

from pnw.terrain import location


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
    subprocess.run(['osmium','tags-filter',region,'w/highway=primary,secondary,tertiary,trunk,residential,motorway','-o',source],check=True)
    assets=Path(__file__).resolve().parents[1]/'graphics/assets/seattle'
    freeway={row[0] for row in json.loads((assets/'freeway.json').read_text())['roads'] if row[1]=='motorway'}
    groups=defaultdict(dict)
    with subprocess.Popen(['osmium','export',source,'-f','geojsonseq','--add-unique-id=type_id'],stdout=subprocess.PIPE) as proc:
        for line in proc.stdout:
            row=json.loads(line.lstrip(b'\x1e'))
            p=row['properties']
            if row['geometry']['type']!='LineString' or p.get('area')=='yes':continue
            if p.get('motor_vehicle',p.get('vehicle',p.get('access'))) in ('private','no','delivery','destination'):continue
            if p.get('tunnel','no')!='no':continue
            way=int(row['id'][1:])
            if way in freeway:continue
            points=[tuple(v) for v in row['geometry']['coordinates']]
            one=p.get('oneway')
            if one=='-1':points.reverse()
            directed=one in ('yes','true','1','-1') or (not one and (p['highway']=='motorway' or p.get('junction')=='roundabout'))
            try:lanes=max(1,min(12,int(p.get('lanes',1 if directed else 2))))
            except ValueError:lanes=1 if directed else 2
            groups[p.get('name',p.get('ref','')),p['highway'],directed,lanes][way]=points
        if proc.wait():raise RuntimeError('traffic route export failed')
    with sqlite3.connect(database) as db:
        db.execute('BEGIN IMMEDIATE')
        for table in ('traffic_paths','traffic_cells'):db.execute('DROP TABLE IF EXISTS '+table)
        db.execute('CREATE TABLE traffic_paths(way INTEGER PRIMARY KEY,directions INTEGER,points BLOB)')
        db.execute('CREATE TABLE traffic_cells(tx INTEGER,tz INTEGER,way INTEGER)')
        for (_,_,directed,lanes),ways in groups.items():
            for way,line in chains(ways,directed):
                points=[tuple(round(v,1) for v in location('sound',lat,lon)) for lon,lat in line]
                if sum(math.dist(a,b) for a,b in zip(points,points[1:]))<100:continue
                blob=zlib.compress(json.dumps(points,separators=(',',':')).encode())
                db.execute('INSERT INTO traffic_paths VALUES(?,?,?)',(way,(lanes<<2)+(1 if directed else 2),blob))
                cells=set()
                for (x,z),(u,v) in zip(points,points[1:]):
                    n=max(1,math.ceil(math.hypot(u-x,v-z)/32))
                    cells.update((math.floor((x+(u-x)*i/n)/512),math.floor((z+(v-z)*i/n)/512)) for i in range(n+1))
                db.executemany('INSERT INTO traffic_cells VALUES(?,?,?)',((i,j,way) for i,j in cells))
        db.execute('CREATE INDEX traffic_tile ON traffic_cells(tx,tz)')
        db.execute('PRAGMA user_version=14')
