"""Bake facility positions and small-craft berths from two osmium GeoJSONSeq exports."""
import json
import math
from pathlib import Path
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.terrain import location


def features(path):
    with open(path) as rows:
        for row in rows:
            feature=json.loads(row.lstrip('\x1e'))
            yield feature['properties'],feature['geometry']


def inside(x,y,ring):
    crossings=0
    for (a,b),(c,d) in zip(ring,ring[1:]):
        if (b>y)!=(d>y) and x<a+(c-a)*(y-b)/(d-b):crossings+=1
    return crossings%2


def bake(sites,piers,mask):
    berths=[]
    for tags,geometry in features(piers):
        if tags.get('man_made')!='pier' or geometry['type']!='LineString':continue
        coords=geometry['coordinates']
        a,b=coords[0],coords[-1]
        dx,dz=(b[0]-a[0])*75000,(b[1]-a[1])*111100
        length=math.hypot(dx,dz)
        if not 6<length<70:continue
        lon=(b[0]+a[0])/2+3.5*dz/length/75000
        lat=(b[1]+a[1])/2-3.5*dx/length/111100
        x,z=location('sound',lat,lon)
        col,row=math.floor((x+65536)/32),math.floor((z+49152)/32)
        if 0<=col<4096 and 0<=row<4096 and mask[row*4096+col]:
            berths.append((lon,lat,round(math.degrees(math.atan2(dx,dz)))))
    output=[]
    for tags,geometry in features(sites):
        kind=next((k for k in ('marina','hospital','police','helipad') if k in
                   (tags.get('leisure'),tags.get('amenity'),tags.get('aeroway'))),None)
        if not kind or tags.get('disused')=='yes' or 'fixme' in tags:continue
        name=tags.get('name') or tags.get('ref') or ('Helipad' if kind=='helipad' else '')
        if not name:continue
        shape=geometry['type']
        coords=geometry['coordinates']
        if shape=='Point':lon,lat=coords
        elif shape=='MultiPolygon':
            ring=max((polygon[0] for polygon in coords),key=len)
            lon,lat=(sum(p[i] for p in ring[:-1])/(len(ring)-1) for i in (0,1))
        else:continue
        x,z=location('sound',lat,lon)
        if abs(x)>49000 or abs(z)>59500:continue
        slips=[]
        if kind=='marina' and shape=='MultiPolygon':
            for u,v,yaw in sorted(berths):
                if abs(u-lon)>.02 or abs(v-lat)>.02:continue
                if not any(inside(u,v,r[0]) and not any(inside(u,v,h) for h in r[1:]) for r in coords):continue
                if all(math.hypot((u-a)*75000,(v-b)*111100)>17 for a,b,_ in slips):
                    slips.append((round(u,6),round(v,6),yaw))
                if len(slips)==12:break
        output.append([kind,name,round(lat,6),round(lon,6),slips])
    return sorted(output)


if __name__=='__main__':
    mask=zlib.decompress(Path(sys.argv[3]).read_bytes())
    print(json.dumps(bake(sys.argv[1],sys.argv[2],mask),separators=(',',':'),ensure_ascii=False))
