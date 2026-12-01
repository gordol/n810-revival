"""Pack public Seattle amenities and Stacy Yard geometry from osmium geojsonseq."""
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from pnw.terrain import location


def bake(rows,target):
    cells=defaultdict(list)
    def store(kind,coords):
        x,z=coords[:2]
        cells[f'{int(x//256)},{int(z//256)}'].append([kind,*coords])
    for raw in rows:
        f=json.loads(raw.lstrip('\x1e'))
        p=f['properties'];g=f['geometry']
        if p.get('access') in ('no','private') and g['type']=='Point':continue
        if g['type']=='Point':
            kind=p.get('amenity')
            lon,lat=g['coordinates']
            if kind not in ('bicycle_parking','bicycle_rental','scooter_rental','drinking_water','fountain'):
                if not (-122.346<lon<-122.331 and 47.569<lat<47.589):continue
                kind=next((tag for key,tag in (('power','pole'),('highway','street_lamp'),('railway','switch'),
                                               ('barrier','bollard')) if p.get(key)==tag),None)
                if kind is None:continue
            coords=[round(v,1) for v in location('sound',lat,lon)]
            store(kind,coords)
        elif g['type']=='MultiPolygon' and p.get('landuse')=='railway':
            for rings in g['coordinates']:
                if len(rings)!=1:continue
                ring=[tuple(round(v,1) for v in location('sound',lat,lon)) for lon,lat in rings[0][:-1]]
                if ring:cells['yard_outlines'].append(ring)
        elif g['type']=='LineString':
            line=g['coordinates']
            if not all(-122.346<lon<-122.331 and 47.569<lat<47.589 for lon,lat in line):continue
            if p.get('barrier')=='fence':kind='fence'
            elif p.get('railway')=='rail' and p.get('service') in ('yard','siding'):kind='siding'
            else:continue
            coords=[round(v,1) for lon,lat in line for v in location('sound',lat,lon)]
            store(kind,coords)
    for key,items in cells.items():
        if key!='yard_outlines':cells[key]=list(dict.fromkeys(tuple(item) for item in items))
    target.write_bytes(gzip.compress(json.dumps(cells,separators=(',',':')).encode(),mtime=0))


if __name__=='__main__':bake(sys.stdin,Path(sys.argv[1]))
