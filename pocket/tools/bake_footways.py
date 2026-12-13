"""Index walkable OSM paths in tiles, preserving connected way vertices."""
import json
import math
import sqlite3
import subprocess
import zlib
from geojson_sequence import geojson_features
from pnw.terrain import location


def add_footways(region,folder,database):
    source=folder/'footpaths.pbf'
    subprocess.run(['osmium','tags-filter',region,'w/highway=footway,pedestrian,path,steps,cycleway','w/railway=rail','-o',source],check=True)
    with sqlite3.connect(database) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DROP TABLE IF EXISTS foot_cells')
        db.execute('DROP TABLE IF EXISTS footways')
        db.execute('CREATE TABLE footways(way INTEGER PRIMARY KEY,kind TEXT,points BLOB)')
        db.execute('CREATE TABLE IF NOT EXISTS foot_cells(tx INTEGER,tz INTEGER,way INTEGER,PRIMARY KEY(tx,tz,way)) WITHOUT ROWID')
        with subprocess.Popen(['osmium','export',source,'-f','geojsonseq','--add-unique-id=type_id'],stdout=subprocess.PIPE) as proc:
            for row in geojson_features(proc.stdout):
                g=row['geometry'];p=row['properties']
                if g['type']!='LineString':continue
                rail=p.get('railway')=='rail'
                if not rail and (p.get('access') in ('private','no') or (p.get('foot')=='no' and p.get('highway')!='cycleway')):continue
                if p.get('indoor')=='yes' or p.get('tunnel','no')!='no' or (not rail and p.get('bridge','no')!='no'):continue
                points=[tuple(round(v,1) for v in location('sound',lat,lon)) for lon,lat in g['coordinates']]
                way=int(row['id'][1:])
                kind='rail' if rail else p.get('footway',p['highway'])
                if rail and p.get('bridge','no')!='no':kind='rail_bridge'
                db.execute('INSERT INTO footways VALUES(?,?,?)',(way,kind,zlib.compress(json.dumps(points,separators=(',',':')).encode())))
                cells=set()
                for (a,b),(c,d) in zip(points,points[1:]):
                    count=max(1,math.ceil(math.hypot(c-a,d-b)/48))
                    cells.update((math.floor((a+(c-a)*i/count)/512),math.floor((b+(d-b)*i/count)/512)) for i in range(count+1))
                db.executemany('INSERT INTO foot_cells VALUES(?,?,?)',((u,v,way) for u,v in cells))
            if proc.wait():raise RuntimeError('OSM footway export failed')
        db.execute('PRAGMA user_version=12')
