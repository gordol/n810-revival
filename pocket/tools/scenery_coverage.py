"""Aggregate coverage of baked packs. No addresses or individual sites are exported."""
import argparse
from collections import Counter,defaultdict
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.opening_hours import week
from pnw.service_grid import DROP,distance
from pnw.storefronts import style


def coverage(path,source=None):
    result=Counter()
    centers=[]
    networks=[defaultdict(list),defaultdict(list)]
    def index(grid,a,b):
        def span(x,y):
            return range(math.floor((min(x,y)-DROP)/64),math.floor((max(x,y)+DROP)/64)+1)
        for i in span(a[0],b[0]):
            for j in span(a[1],b[1]):
                grid[i,j].append((a,b))
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        result['version']=db.execute('PRAGMA user_version').fetchone()[0]
        for model,blob in db.execute("""SELECT model,data FROM features WHERE model IN
                ('building','garage','house','utilities','service_links','place')"""):
            row=json.loads(zlib.decompress(blob))
            if model=='service_links':
                for (a,b),(c,d) in row:index(networks[1],(a/10,b/10),(c/10,d/10))
            elif model=='utilities':
                for asset in row:
                    if asset[0]=='wire':index(networks[0],asset[1:3],asset[4:6])
            elif model=='place':
                result['places']+=1
                supported=len(row)>3 and bool(style(row[3]))
                result['supported_places']+=supported
                if len(row)>7 and row[7]:
                    result['hours']+=1
                    result['usable_hours']+=supported and week(row[7]) is not None
            else:
                centers.append((row[2]/10,row[3]/10))
                tags=row[5] if len(row)>5 else {}
                result['parts']+=len(tags.get('parts',()))
                result['standalone_parts']+=bool(tags.get('standalone_part'))
                result['indoor']+=len(tags.get('indoor',()))
                result['surveyed_height']+=bool(tags.get('survey_height'))
                result['material_or_colour']+=bool(tags.get('wall_material') or tags.get('wall_color'))
    finally:db.close()
    result['shells']=len(centers)
    for x,z in centers:
        for label,grid in zip(('surveyed_drop','inferred_drop'),networks):
            if any(distance((x,z),e)<=DROP for e in grid.get((x//64,z//64),())):
                result[label]+=1
                break
        else:result['unserved']+=1
    if source:
        from osm_inventory import inventory
        with subprocess.Popen(['osmium','cat',source,'-f','opl'],stdout=subprocess.PIPE,text=True) as proc:
            totals=inventory(proc.stdout)[2]
            if proc.wait():raise RuntimeError('Could not read OSM source')
        for key in ('building','building:part','indoor','opening_hours'):
            result['raw_'+key]=totals[key]
    result['unsupported_hours']=result['hours']-result['usable_hours']
    result['unclassified_places']=result['places']-result['supported_places']
    return dict(result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packs',type=Path,nargs='+')
    parser.add_argument('--source',type=Path,help='Also count raw OSM tags for a single pack')
    args=parser.parse_args()
    if args.source and len(args.packs)!=1:parser.error('--source requires one pack')
    for path in args.packs:print(json.dumps(dict(pack=path.name,**coverage(path,args.source)),sort_keys=True),flush=True)
