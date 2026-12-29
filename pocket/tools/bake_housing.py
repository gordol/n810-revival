"""Assign small unclassified footprints to mapped residential areas at build time."""
from collections import defaultdict
import math
import json
import zlib


class AreaMask:
    def __init__(self):
        self.cells=defaultdict(int)

    def add(self,polygon,project):
        # Sample at 16 m, enough to distinguish neighborhood blocks. Use the
        # original ring parity to exclude gaps in multipolygon land use.
        cuts=defaultdict(list)
        for ring in polygon:
            pts=[project(*p[:2]) for p in ring]
            for (x,z),(u,v) in zip(pts,pts[1:]):
                for j in range(math.ceil((min(z,v)-80)/160),math.ceil((max(z,v)-80)/160)):
                    cuts[j].append(x+(u-x)*(j*160+80-z)/(v-z))
        for j,values in cuts.items():
            values.sort()
            for l,r in zip(values[::2],values[1::2]):
                for i in range(math.ceil((l-80)/160),math.ceil((r-80)/160)):
                    self.cells[i//32,j//32]|=1<<((j%32)*32+i%32)

    def contains(self,x,z):
        i,j=x//160,z//160
        return bool(self.cells.get((i//32,j//32),0) & (1<<((j%32)*32+i%32)))


class ResidentialAreas(AreaMask):
    def __init__(self,db):
        super().__init__()
        self.frontage=set()
        db.execute('CREATE TEMP TABLE possible_homes(id INTEGER,x INTEGER,z INTEGER)')

    def street(self,points):
        # Sparse eight-meter cells along mapped residential streets.
        for a,b in zip(points,points[1:]):
            steps=max(1,math.ceil(math.dist(a,b)/60))
            for i in range(steps+1):
                x,z=(round(u+(v-u)*i/steps) for u,v in zip(a,b))
                self.frontage.add((x//80,z//80))

    def finish(self,db,workplaces=None):
        for rowid,x,z in db.execute('SELECT id,x,z FROM possible_homes'):
            if workplaces and any(mask.contains(x,z) for mask in workplaces.values()):continue
            if self.contains(x,z) or (self.frontage and any(
                    (x//80+i,z//80+j) in self.frontage for i in range(-4,5) for j in range(-4,5)
                    if i*i+j*j<=16)):
                db.execute("UPDATE features SET model='house' WHERE rowid=?",(rowid,))


def classify_workplaces(db,masks):
    """Only infer a use on anonymous footprints inside unambiguous mapped land use."""
    if not any(mask.cells for mask in masks.values()):return
    for rowid,x,z,area in db.execute('SELECT id,x,z,area FROM possible_workplaces'):
        uses=[use for use,mask in masks.items() if mask.contains(x,z)]
        if len(uses)!=1 or (uses[0]=='industrial' and area<320):continue
        feature=db.execute("SELECT data FROM features WHERE rowid=? AND model='building'",(rowid,)).fetchone()
        if feature is None:continue
        row=json.loads(zlib.decompress(feature[0]))
        if len(row)==5:row.append({})
        row[5].update(use=uses[0],inferred='landuse')
        db.execute('UPDATE features SET data=? WHERE rowid=?',
                   (zlib.compress(json.dumps(row,separators=(',',':')).encode(),1),rowid))


def postal_tags(props):
    number=' '.join(str(props.get('addr:housenumber') or '').split())
    street=' '.join(str(props.get('addr:street') or props.get('addr:place') or '').split())
    postcode=' '.join(str(props.get('addr:postcode') or props.get('postal_code') or '').split())
    return {key:value for key,value in (('number',number[:24]),('street',street[:64]),
                                        ('postcode',postcode[:16])) if value}


def attach_numbers(db):
    """A separate address node must be inside or on this building, never just nearby."""
    if not db.execute('SELECT 1 FROM postal LIMIT 1').fetchone():return
    db.execute('CREATE INDEX postal_cell ON postal(i,j)')
    def inside(x,z,ring):
        odd=False
        for (a,b),(c,d) in zip(ring,ring[1:]+ring[:1]):
            if min(a,c)<=x<=max(a,c) and min(b,d)<=z<=max(b,d) and (x-a)*(d-b)==(z-b)*(c-a):
                return True
            if (b>z)!=(d>z) and x<a+(c-a)*(z-b)/(d-b):odd=not odd
        return odd
    for rowid,blob in db.execute("SELECT rowid,data FROM features WHERE model IN ('building','house')"):
        row=json.loads(zlib.decompress(blob))
        _,ring,x,z,solid,*meta=row
        if not solid or (meta and meta[0].get('number') and meta[0].get('postcode')):continue
        xs,zs=zip(*ring)
        if max(max(xs)-min(xs),max(zs)-min(zs))>1500:continue
        matches=set()
        for i in range((x+min(xs))//320,(x+max(xs))//320+1):
            for j in range((z+min(zs))//320,(z+max(zs))//320+1):
                for u,v,n,s,code in db.execute('SELECT x,z,num,street,postcode FROM postal WHERE i=? AND j=?',(i,j)):
                    if inside(u-x,v-z,ring):matches.add((n,s,code))
        if len(matches)!=1:continue
        n,s,code=matches.pop()
        if not meta:row.append({})
        if s and row[5].get('street',s)!=s:continue
        if row[5].get('number',n)!=n:continue
        if code:row[5].setdefault('postcode',code)
        row[5]['number']=n
        if s:row[5]['street']=s
        db.execute('UPDATE features SET data=? WHERE rowid=?',
                   (zlib.compress(json.dumps(row,separators=(',',':')).encode(),1),rowid))
