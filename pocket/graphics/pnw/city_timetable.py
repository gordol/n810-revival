"""Disposable city timetable. Only the compiler process sees the entire map."""
from collections import defaultdict
from contextlib import closing
import hashlib
from heapq import heappush, heappop
import json
from math import dist, floor
import os
from pathlib import Path
import sqlite3
import sys
import zlib

if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    sys.path[:0]=[str(root/p) for p in ('graphics','shell','shell/apps/landscape-lab','shell/apps/surface-renderer')]

DAY=720  # real seconds in the advancing clock
BLOCK=6  # core tiles per side, plus a halo for connections


def cache(path):
    stat=path.stat()
    key=f'2:{path}:{stat.st_size}:{stat.st_mtime_ns}'
    root=Path(os.getenv('XDG_CACHE_HOME') or Path.home()/'.cache')/'pocket/rainier-walk'
    return root/('shifts-'+hashlib.blake2s(key.encode(),digest_size=10).hexdigest()+'.sqlite')


def destinations(graph,places):
    """One multi-source shortest path tree for all homes in a district."""
    from pnw.district_drives import vertex,tip
    from pnw.local_drives import frontages
    queue=[]
    for pos,name in places:
        best=min(frontages(graph,pos,both=True),default=None)
        if not best:continue
        _,k,at=best
        road=graph.network[k]
        for s,end in zip(*road[:2]):
            if s[4]<=at<=end:
                for p in (vertex(*s[:2]),tip(s,end)):
                    if dist(p,pos)<=95:
                        heappush(queue,(dist(p,pos),p,name,p))
                break
    tree={}
    while queue:
        cost,p,name,parent=heappop(queue)
        if p in tree or cost>2750:continue
        tree[p]=cost,parent,name
        # Only undivided two-way streets are included in this graph.
        for length,q in graph.edges.get(p,()):
            if q not in tree:heappush(queue,(cost+length,q,name,p))
    return tree


def district(src,path,i,j):
    from pnw.district_drives import Streets,section,tip,vertex
    from pnw.traffic import traffic_tile,point
    from pnw.street_memory import identity
    from pnw.storefronts import style
    from pnw.local_drives import frontages
    tiles=[(a,b) for a in range(i-2,i+BLOCK+2) for b in range(j-2,j+BLOCK+2)]
    graph=Streets(dict(item for tile in tiles for item in traffic_tile(path,*tile)))
    if not graph.edges:return
    places=[]
    homes={}
    for a,b in tiles:
        core=i<=a<i+BLOCK and j<=b<j+BLOCK
        def rows(model):
            for blob, in src.execute('SELECT data FROM features WHERE tx=? AND tz=? AND model=?',(a,b,model)):
                yield json.loads(zlib.decompress(blob))
        for x,z,name,*tags in rows('place'):
            if name and tags and style(tags[0]):places.append(((x/10,z/10),name))
        if core:
            for row in rows('house'):
                x,z=row[2:4]
                if i<=x//5120<i+BLOCK and j<=z//5120<j+BLOCK:
                    homes[x,z]=row[5] if len(row)>5 else {}
    tree=destinations(graph,places)
    curbs=defaultdict(list)
    for (x,z),tags in sorted(homes.items()):
        pos=x/10,z/10
        best=min(frontages(graph,pos),default=None)
        if not best:continue
        _,k,at=best
        road=graph.network[k]
        number,street=tags.get('number'),tags.get('street')
        if number and street:curbs[k].append((at,f'{number} {street}',pos))
        if not tree:continue
        start=point(road,at,0.)[:2]
        for span,end in zip(*road[:2]):
            if span[4]<=at<=end:break
        exits=[(dist(p,start)+tree[p][0],p) for p in (vertex(*span[:2]),tip(span,end)) if p in tree]
        if not exits:continue
        cost,node=min(exits)
        if not 240<cost<2700:continue
        line=[start,node]
        while tree[node][1]!=node:
            node=tree[node][1]
            line.append(node)
        if len(line)<3 or dist(start,node)<175:continue
        who=identity(0,-100,(x,z))
        seed=int(who[:8],16)
        # Stagger shifts across the day. Noon is simulation epoch zero.
        arrival=(seed%120+180+(seed%5==0)*225-360)%DAY
        yield who,0,arrival,line,tree[node][2]
    for k,group in curbs.items():
        road=graph.network[k]
        stops=[]
        for row in sorted(group)+[None]:
            if stops and (not row or row[0]-stops[-1][0]>70 or len(stops)>=8):
                if len(stops)>=2:
                    start=stops[0][0]-10
                    finish=stops[-1][0]
                    if not any(s[5] or s[6] not in (None,-1) for s,b in zip(*road[:2])
                               if b>=start and s[4]<=finish):
                        key=identity(0,-101,stops[0][2])
                        seed=int(key[:8],16)
                        line=section(road,start,finish)
                        details=[(d-start,label,pos) for d,label,pos in stops]
                        # Both sides of a mapped street share a service day.
                        # Stagger runs within the day and sweep every other week.
                        pickup=(k//2%7)*DAY+seed%DAY
                        yield key,4,pickup,line,details
                        yield key,5,pickup+180+(k//14%2)*7*DAY,line,details
                stops=[]
            if row and (not stops or row[0]-stops[-1][0]>=10):stops.append(row)


def build(path,target,center):
    """Commit one district at a time. Resume after shutdown, nearest districts first."""
    target.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(target)) as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS done(i,j,PRIMARY KEY(i,j)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY,who,kind,phase,length,data);
        CREATE TABLE IF NOT EXISTS cells(x,z,id,PRIMARY KEY(x,z,id)) WITHOUT ROWID;
        ''')
        if not src.execute("SELECT 1 FROM sqlite_master WHERE name='traffic_cells'").fetchone():
            db.execute('PRAGMA user_version=1')
            return
        blocks={(a//BLOCK*BLOCK,b//BLOCK*BLOCK) for a,b in src.execute('SELECT DISTINCT tx,tz FROM traffic_cells')}
        blocks.difference_update(db.execute('SELECT i,j FROM done'))
        def distance(b):return dist(center,[(a+BLOCK/2)*512 for a in b])
        for i,j in sorted(blocks,key=distance):
            batch=[]
            for who,kind,phase,line,extra in district(src,path,i,j):
                length=sum(map(dist,line,line[1:]))
                cells={(floor(x/512),floor(z/512)) for x,z in line}
                data=zlib.compress(json.dumps([line,extra],separators=(',',':')).encode(),1)
                batch.append(((who,kind,phase,length,data),cells))
            with db:
                if not db.execute('INSERT OR IGNORE INTO done VALUES(?,?)',(i,j)).rowcount:continue
                for trip,cells in batch:
                    key=db.execute('INSERT INTO trips VALUES(NULL,?,?,?,?,?)',trip).lastrowid
                    db.executemany('INSERT INTO cells VALUES(?,?,?)',((a,b,key) for a,b in cells))

        db.execute('PRAGMA user_version=1')  # all districts committed


if __name__=='__main__':
    if hasattr(os,'nice'):os.nice(8)
    build(Path(sys.argv[1]),Path(sys.argv[2]),tuple(map(float,sys.argv[3:5])))
