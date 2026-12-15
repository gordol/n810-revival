"""Attach secondary OSM geometry to one owning shell, independent of export order."""
import json
import math
import zlib
from collections import defaultdict

from pnw.building_profile import dimensions,metres


def contains(ring,x,z):
    return sum((b>z)!=(d>z) and x<a+(c-a)*(z-b)/(d-b)
               for (a,b),(c,d) in zip(ring,ring[1:]+ring[:1]))%2


def area(ring):
    return abs(sum(x*v-z*u for (x,z),(u,v) in zip(ring,ring[1:]+ring[:1])))/200


class Details:
    def __init__(self):
        self.rows=defaultdict(list)
        self.services=defaultdict(set)
        self.seen=set()
        self.spans=0

    def street(self,pts):
        # Virtual service corridors. Keep shared street nodes and use short
        # spans even when a long straight way crosses several tile boundaries.
        for a,b in zip(pts,pts[1:]):
            if a==b:continue
            count=math.ceil(math.dist(a,b)/400)
            p=a
            for i in range(1,count+1):
                q=tuple(round(u+(v-u)*i/count) for u,v in zip(a,b))
                edge=tuple(sorted((p,q)))
                self.services[(p[0]+q[0])//10240,(p[1]+q[1])//10240].add(edge)
                self.spans+=1
                p=q

    def flush(self,store):
        for (tx,tz),edges in self.services.items():
            store(tx*5120,tz*5120,'service_links',sorted(edges))
        self.services.clear()
        self.spans=0

    def observe(self,props,kind,coords,project,source):
        part=props.get('building:part') not in (None,'no')
        indoor=props.get('indoor')
        if props.get('highway') in ('steps','elevator'):indoor=props['highway']
        if props.get('stairs')=='yes':indoor='steps'
        if not part and indoor not in ('room','corridor','level','steps','elevator','area'):return
        if not part and props.get('access') in ('no','private'):return
        # osmium can emit a closed way as both a line and a polygon.
        # Keep the ring once, even if only the line is exported.
        if kind=='LineString' and coords and coords[0]==coords[-1]:
            kind,coords='Polygon',[coords]
        if kind in ('Polygon','MultiPolygon') and source:
            if source in self.seen:return
            self.seen.add(source)
        if part and kind not in ('Polygon','MultiPolygon'):return
        if kind=='Point':rings=[[coords]]
        elif kind=='LineString':rings=[coords]
        elif kind=='Polygon':rings=[coords[0][:-1]]
        elif kind=='MultiPolygon':rings=[p[0][:-1] for p in coords if p]
        else:return
        for points in rings:
            ring=[project(*p[:2]) for p in points]
            if not ring or len(ring)>512:continue
            x,z=(round(sum(axis)/len(ring)) for axis in zip(*ring))
            if part:
                if len(ring)<3 or area(ring)<2:continue
                tags={k:props[t] for k,t in (('wall_color','building:colour'),('wall_material','building:material'),
                      ('roof','roof:shape'),('roof_color','roof:colour'),('roof_material','roof:material'),
                      ('roof_direction','roof:direction'),('roof_orientation','roof:orientation'),
                      ('roof_levels','roof:levels')) if props.get(t)}
                h,known=dimensions(props,ring,tags,props.get('building',''))
                base=metres(props.get('min_height'))
                if base is None:
                    try:base=float(props.get('building:min_level',0))*3.15
                    except (TypeError,ValueError):base=0
                if not 0<=base<500:base=0
                data=[h if known else 0,round(base,2),ring,tags,source]
            else:
                data=[indoor,str(props.get('level','0'))[:32],ring,source]
            self.rows[x//1280,z//1280].append((x,z,part,data))

    def finish(self,db,store):
        self.flush(store)
        if not self.rows:return
        # One sequential pass. Index only shells near a surveyed component.
        bins=defaultdict(list)
        attached=defaultdict(list)
        for key,blob in db.execute("SELECT rowid,data FROM features WHERE model IN ('building','garage','house')"):
            _,ring,x,z,*_=json.loads(zlib.decompress(blob))
            xs,zs=zip(*ring)
            entry=None
            for i in range((x+min(xs))//1280,(x+max(xs))//1280+1):
                for j in range((z+min(zs))//1280,(z+max(zs))//1280+1):
                    if (i,j) in self.rows:
                        if entry is None:entry=(area(ring),key,x,z,ring)
                        bins[i,j].append(entry)
        for cell,items in self.rows.items():
            candidates=sorted(bins.pop(cell,()))
            for x,z,part,data in items:
                size=area(data[2]) if part else 0
                for footprint,key,u,v,outline in candidates:
                    if size>footprint*1.08 or not contains(outline,x-u,z-v):continue
                    data[2]=[[a-u,b-v] for a,b in data[2]]
                    attached[key].append((part,data))
                    break
                else:
                    if part and data[0] and data[1]<data[0]:
                        h,base,ring,tags,source=data
                        if source:tags['osm']=source
                        if base:tags['clearance']=base
                        tags.update(survey_height=True,standalone_part=True)
                        store(x,z,'building',[h,[[a-x,b-z] for a,b in ring],x,z,True,tags])
        for key,items in attached.items():
            blob,=db.execute('SELECT data FROM features WHERE rowid=?',(key,)).fetchone()
            row=json.loads(zlib.decompress(blob))
            if len(row)==5:row.append({})
            tags=row[5]
            for part,data in items:
                tags.setdefault('parts' if part else 'indoor',[]).append(data)
            if 'parts' in tags:
                row[0]=max(row[0],max(p[0] for p in tags['parts']))
            db.execute('UPDATE features SET data=? WHERE rowid=?',(zlib.compress(json.dumps(row,separators=(',',':')).encode(),1),key))
