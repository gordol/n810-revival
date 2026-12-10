"""Find mapped approaches for isolated spans crossing a ground-level road."""
from collections import Counter
from functools import lru_cache
import json
import math
import sqlite3
import zlib

from pnw import regional_roads
from pnw.seattle_places import freeway_data,freeway_lines


def bake_approaches(database):
    ground={}
    for road,line in zip(freeway_data()['roads'],freeway_lines()):
        if road[2].get('bridge','no')!='no' or road[2].get('tunnel','no')!='no':continue
        for a,b in zip(line[2],line[2][1:]):
            dx,dz=b[0]-a[0],b[1]-a[1]
            if not dx and not dz:continue
            for i in range(math.floor((min(a[0],b[0])-line[3])/512),math.floor((max(a[0],b[0])+line[3])/512)+1):
                for j in range(math.floor((min(a[1],b[1])-line[3])/512),math.floor((max(a[1],b[1])+line[3])/512)+1):
                    ground.setdefault((i,j),[]).append((*a,dx,dz,dx*dx+dz*dz,line[3]))
    with sqlite3.connect(database) as db:
        rows=[(way,kind,json.loads(blob)) for way,kind,blob in db.execute('SELECT way,kind,points FROM regional_bridges')]
        ends=Counter((tuple(p),kind=='footway') for _,kind,pts in rows for p in (pts[0],pts[-1]))
        @lru_cache(maxsize=64)
        def roads(i,j):
            return tuple(seg for tx in range(i-1,i+2) for tz in range(j-1,j+2)
                         for seg in (*regional_roads.tile(database,tx,tz),*ground.get((tx,tz),())))
        @lru_cache(maxsize=48)
        def branches(i,j,foot):
            main,cells=('footways','foot_cells') if foot else ('traffic_paths','traffic_cells')
            graph={}
            for blob, in db.execute(f'SELECT points FROM {main} JOIN {cells} USING(way) WHERE tx BETWEEN ? AND ? AND tz BETWEEN ? AND ?',(i-1,i+1,j-1,j+1)):
                pts=list(map(tuple,json.loads(zlib.decompress(blob))))
                for a,b in zip(pts,pts[1:]):
                    if a==b:continue
                    graph.setdefault(a,set()).add(b)
                    graph.setdefault(b,set()).add(a)
            return graph
        def approach(p,q,foot):
            p,q=(tuple(round(v,1) for v in pt) for pt in (p,q))
            result=[];used={q,p};length=0.
            while length<105:
                options=branches(math.floor(p[0]/512),math.floor(p[1]/512),foot).get(p,())
                if not foot and len(options)>2:break
                choices=[((p[0]-q[0])*(b[0]-p[0])+(p[1]-q[1])*(b[1]-p[1]),b) for b in options if b not in used]
                choices=[(dot/(math.dist(q,p)*math.dist(p,b)),b) for dot,b in choices]
                if not choices:break
                alignment,b=max(choices)
                if alignment<.72:break
                if not foot and len(branches(math.floor(b[0]/512),math.floor(b[1]/512),foot).get(b,()))>2:break
                result.append(b);used.add(b);length+=math.dist(p,b);q,p=p,b
            return result
        def crosses(a,b):
            dx,dz=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dz)
            for ax,az,u,v,l2,w in roads(math.floor((a[0]+b[0])/1024),math.floor((a[1]+b[1])/1024)):
                det=dx*v-dz*u
                if abs(det)<.35*length*math.sqrt(l2):continue
                x,z=ax-a[0],az-a[1]
                t=(x*v-z*u)/det;s=(x*dz-z*dx)/det
                if .015<t<.985 and 0<=s<=1:return True
            return False
        db.execute('DROP TABLE IF EXISTS bridge_approaches')
        db.execute('CREATE TABLE bridge_approaches(way INTEGER PRIMARY KEY,before TEXT,after TEXT)')
        for way,kind,pts in sorted(rows,key=lambda r:tuple(math.floor(v/512) for v in r[2][0])):
            foot=kind=='footway'
            if any(ends[tuple(p),foot]!=1 for p in (pts[0],pts[-1])):continue
            if not any(crosses(a,b) for a,b in zip(pts,pts[1:])):continue
            before,after=approach(pts[0],pts[1],foot),approach(pts[-1],pts[-2],foot)
            if before or after:db.execute('INSERT INTO bridge_approaches VALUES(?,?,?)',(way,json.dumps(before),json.dumps(after)))
