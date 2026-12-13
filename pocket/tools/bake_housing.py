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
        row[5]['use']=uses[0]
        db.execute('UPDATE features SET data=? WHERE rowid=?',
                   (zlib.compress(json.dumps(row,separators=(',',':')).encode(),1),rowid))
