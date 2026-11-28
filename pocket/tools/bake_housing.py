"""Assign small unclassified footprints to mapped residential areas at build time."""
from collections import defaultdict
import math


class ResidentialAreas:
    def __init__(self,db):
        self.cells=defaultdict(int)
        db.execute('CREATE TEMP TABLE possible_homes(id INTEGER,x INTEGER,z INTEGER)')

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

    def finish(self,db):
        for rowid,x,z in db.execute('SELECT id,x,z FROM possible_homes'):
            i,j=x//160,z//160
            if self.cells.get((i//32,j//32),0) & (1<<((j%32)*32+i%32)):
                db.execute("UPDATE features SET model='house' WHERE rowid=?",(rowid,))
