"""Summarize OSM GeoJSON sequences into offline town settings and public destinations."""
import argparse
from collections import Counter,defaultdict
import json
import math
from pathlib import Path
import re

from bake_region import interior_point
from geojson_sequence import geojson_features
from pnw.terrain import location


def office(tags):
    name=tags.get('name','').lower()
    if tags.get('shop')=='car':return 'dealer'
    if tags.get('shop')=='car_repair':return 'garage'
    if tags.get('amenity')=='driving_school' or 'testing' in name:return
    if 'licens' in name and ('driver' in name or 'department of licensing' in name):return 'driver'
    if (tags.get('office')=='license_agency' or tags.get('government')=='vehicle_registration'
            or re.search(r'(auto|vehicle|vessel|boat) (licens|registr)|licen[sc]e (agency|& title)',name)):
        return 'dmv'


def features(files):
    for path in files:
        with path.open('rb') as stream:
            for feature in geojson_features(stream):
                if not feature.get('geometry'):continue
                g=feature['geometry']
                points=g['coordinates']
                if g['type']=='Point':point=points
                elif g['type'] in ('Polygon','MultiPolygon'):
                    point=interior_point([points] if g['type']=='Polygon' else points)
                else:continue
                if point:yield feature['properties'],round(point[1],6),round(point[0],6)


def traits(tags):
    kind=tags.get('building')
    if kind:
        yield 'buildings'
        if kind in ('house','detached','bungalow','semidetached_house'):yield 'houses'
        if kind in ('residential','apartments','terrace','dormitory'):yield 'flats'
        if kind in ('warehouse','industrial','manufacture'):yield 'industry'
        if kind in ('office','commercial','retail'):yield 'business'
        if tags.get('building:material')=='brick':yield 'brick'
        if tags.get('building:material') in ('wood','timber'):yield 'wood'
        if tags.get('roof:shape') in ('hipped','gabled','skillion','gambrel'):yield tags['roof:shape']
        if tags.get('building:levels')=='1':yield 'low'
        try:
            if float(tags.get('building:levels',0))>=8 or float(tags.get('height',0))>=26:yield 'towers'
        except ValueError:pass
        year=tags.get('start_date','')[:4]
        if year.isdecimal():yield 'historic' if int(year)<1945 else 'new' if int(year)>1990 else 'mid'
    if tags.get('shop'):yield 'shops'
    if tags.get('amenity') in ('cafe','bar','pub','nightclub','theatre','restaurant'):yield 'nightlife'
    if tags.get('natural')=='tree':yield 'trees'
    if tags.get('leisure')=='park' or tags.get('landuse')=='forest':yield 'parks'


def build(places,context,bounds):
    sites=set()
    centers=set()
    for tags,lat,lon in places:
        name=tags.get('name','').strip()
        if not name:continue
        kind=office(tags)
        if kind:sites.add((kind,name,lat,lon))
        if bounds and not (bounds[0]<=lon<=bounds[2] and bounds[1]<=lat<=bounds[3]):continue
        if tags.get('place') in ('neighbourhood','suburb','quarter','town','village','city'):
            centers.add((name,lat,lon))
    counts=defaultdict(Counter)
    def cell(lat,lon):return tuple(math.floor(v/512) for v in location('sound',lat,lon))
    for tags,lat,lon in context:
        if tags.get('place') in ('neighbourhood','suburb','quarter','town','village','city') and tags.get('name'):
            centers.add((tags['name'].strip(),lat,lon))
        counts[cell(lat,lon)].update(traits(tags))
    districts=[]
    for name,lat,lon in sorted(centers):
        i,j=cell(lat,lon)
        local=Counter()
        for u in range(i-1,i+2):
            for v in range(j-1,j+2):local.update(counts.get((u,v),{}))
        districts.append((name,lat,lon,dict(sorted(local.items()))))
    # Preserve local contrasts even when a settlement has no named subdivisions.
    cells=[(i,j,dict(sorted(count.items()))) for (i,j),count in sorted(counts.items()) if count]
    return dict(cells=cells,source='© OpenStreetMap contributors, ODbL 1.0',sites=sorted(sites),districts=districts)


def relief(lat,lon,dem):
    """Sample the same 4 km walking grid as a bundled town, in local metres."""
    from pnw.stream_ground import raster_samples,window_raster
    from pnw.terrain import PATCH_STEP
    key=tuple(v/PATCH_STEP for v in location('sound',lat,lon))
    values=raster_samples(window_raster([str(dem)],key,4096,size=129),129)
    if any(not -500<v<8500 for v in values):raise ValueError('DEM does not cover the whole visit')
    return [round(v) for v in values]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--places',type=Path,nargs='+',required=True)
    p.add_argument('--context',nargs='+',type=Path,required=True)
    p.add_argument('--bounds',nargs=4,type=float)
    p.add_argument('--dem',type=Path,help='Elevation raster for local visits (requires gdalwarp)')
    p.add_argument('--details',type=Path,help='Optional local visits and decorations JSON')
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    data=build(features(args.places),features(args.context),args.bounds)
    if args.details:
        details=json.loads(args.details.read_text())
        for key in ('visits','decorations','features'):
            if key in details:data[key]=details[key]
        if args.dem:
            centers={'local-'+key:(lat,lon) for key,(_,lat,lon) in details.get('visits',{}).items()}
            centers.update(details.get('relief_centers',{}))
            data['relief']={k:relief(*point,args.dem) for k,point in centers.items()}
    args.output.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('],[','],\n[')+'\n')
    print(len(data['districts']),Counter(row[0] for row in data['sites']))
