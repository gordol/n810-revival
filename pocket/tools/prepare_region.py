"""Prepare the locally installed Puget Sound scenery database."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zlib

from geojson_sequence import geojson_features
from bake_region import build
from bake_utilities import bake_utilities
from bake_woodland import add_woodland,add_berry_fields,add_ground_cover
from bake_footways import add_footways
from bake_traffic import bake_traffic

from washington_source import cached_state,SOURCE
from seattle_curbs import cached_inventory
SCENERY_VERSION = 34
BOUNDS = '-123.30,46.70,-121.50,48.15'


AIRPORTS = ((47.1039, -122.2871), (47.268, -122.578), (47.451, -122.310))
STREETS = ('primary', 'secondary', 'tertiary', 'residential', 'unclassified', 'service')


def add_airport_roads(state, folder, database):
    with sqlite3.connect(database) as db:
        db.execute('CREATE TABLE airport_roads (way INTEGER PRIMARY KEY, name TEXT, kind TEXT, points TEXT)')
        for index, (lat, lon) in enumerate(AIRPORTS):
            delta = .032
            west = delta / math.cos(math.radians(lat))
            bbox = f'{lon-west},{lat-delta},{lon+west},{lat+delta}'
            crop = folder / f'airport-{index}.osm.pbf'
            streets = folder / f'streets-{index}.osm.pbf'
            subprocess.run(['osmium', 'extract', '-b', bbox, state, '-o', crop], check=True)
            subprocess.run(['osmium', 'tags-filter', crop, 'w/highway='+','.join(STREETS),
                            '-o', streets], check=True)
            with subprocess.Popen(['osmium', 'export', streets, '-f', 'geojsonseq',
                                   '--add-unique-id=type_id'], stdout=subprocess.PIPE) as export:
                for row in geojson_features(export.stdout):
                    tags=row['properties']
                    if row['geometry']['type']!='LineString' or tags.get('bridge') or tags.get('tunnel'):
                        continue
                    coords=[[round(x*1e7),round(y*1e7)] for x,y in row['geometry']['coordinates']]
                    db.execute('INSERT OR IGNORE INTO airport_roads VALUES (?,?,?,?)',
                               (int(row['id'][1:]),tags.get('name',''),tags['highway'],json.dumps(coords)))
                if export.wait():raise SystemExit('Airport road export failed.')
        db.execute('PRAGMA user_version=3')


def add_regional_roads(region,folder,database):
    from pnw.regional_roads import SEGMENT,WIDTHS
    from pnw.district_lighting import road_code
    from pnw.terrain import location
    from collections import defaultdict
    assets=Path(__file__).resolve().parents[1]/'graphics/assets/seattle'
    known=set()
    for name in ('streets','tacoma-streets','overpasses'):
        known.update(map(int,json.loads((assets/(name+'.json')).read_text())))
    freeway=json.loads((assets/'freeway.json').read_text())['roads']
    known.update(row[0] for row in freeway if int(row[2].get('layer',0))>=0)
    known.update(row[0] for row in json.loads((assets/'eastside-highways.json').read_text()))
    kinds=list(WIDTHS)+[k+'_link' for k in ('motorway','trunk','primary','secondary','tertiary')]
    streets=folder/'regional-roads.pbf'
    subprocess.run(['osmium','tags-filter',region,'w/highway='+','.join(kinds+['cycleway','footway']),'-o',streets],check=True)
    with sqlite3.connect(database) as db:
        # Replace only the road index when upgrading an installed pack.
        db.execute('BEGIN IMMEDIATE')
        for table in ('traffic_paths','traffic_cells','road_tiles','road_styles','road_lighting','regional_bridges','bridge_layers'):
            db.execute('DROP TABLE IF EXISTS '+table)
        db.execute('CREATE TABLE bridge_layers(ax INTEGER,az INTEGER,bx INTEGER,bz INTEGER,layer INTEGER,PRIMARY KEY(ax,az,bx,bz)) WITHOUT ROWID')
        db.execute('CREATE TABLE regional_bridges(way INTEGER PRIMARY KEY,name TEXT,kind TEXT,width REAL,points TEXT)')
        db.execute('CREATE TABLE road_styles(tx INTEGER,tz INTEGER,data BLOB,PRIMARY KEY(tx,tz)) WITHOUT ROWID')
        db.execute('CREATE TABLE road_lighting(tx INTEGER,tz INTEGER,data BLOB,PRIMARY KEY(tx,tz)) WITHOUT ROWID')
        lighting=defaultdict(bytearray)
        styles=defaultdict(bytearray)
        known.update(r[0] for r in db.execute('SELECT way FROM airport_roads'))
        tiles=defaultdict(bytearray)
        ways=0
        with subprocess.Popen(['osmium','export',streets,'-f','geojsonseq','--add-unique-id=type_id'],stdout=subprocess.PIPE) as export:
            for row in geojson_features(export.stdout):
                props=row['properties']
                if row['geometry']['type']!='LineString' or not row['id'].startswith('w'):continue
                if props.get('bridge','no')!='no':
                    try:layer=int(props.get('layer',1))
                    except ValueError:layer=1
                    if layer>1:
                        coords=row['geometry']['coordinates']
                        a,b=sorted(tuple(round(v) for v in location('sound',lat,lon)) for lon,lat in (coords[0],coords[-1]))
                        db.execute('INSERT OR REPLACE INTO bridge_layers VALUES(?,?,?,?,?)',(*a,*b,min(6,layer)))
                if int(row['id'][1:]) in known or props.get('area')=='yes':continue
                kind=props.get('highway')
                if kind in ('cycleway','footway'):
                    if props.get('bridge','no')!='no' and props.get('access') not in ('no','private'):
                        points=[location('sound',lat,lon) for lon,lat in row['geometry']['coordinates']]
                        db.execute('INSERT INTO regional_bridges VALUES(?,?,?,?,?)',
                                   (int(row['id'][1:]),props.get('name',''),'footway',1.65,json.dumps(points)))
                    continue
                if kind not in kinds:continue
                width=2.9 if kind.endswith('_link') else WIDTHS[kind]
                points=[location('sound',lat,lon) for lon,lat in row['geometry']['coordinates']]
                from pnw.road_access import motor_direction,passage_kind
                if passage_kind(props):continue
                direction=motor_direction(props)
                reversed_way=direction==-1
                directed=bool(direction)
                try:lanes=max(1,min(12,int(props.get('lanes',1 if directed else 2))))
                except ValueError:lanes=1 if directed else 2
                from pnw.regional_roads import lane_split
                split=0 if directed else lane_split(props,lanes)
                major=kind in ('primary','secondary','tertiary','trunk','motorway')
                if major and props.get('lanes'):width=min(24.,lanes*1.8+.55)
                if kind.endswith('_link') and lanes>1:width=max(width,lanes*1.8+.55)
                bridge=props.get('bridge','no')!='no'
                if bridge:
                    db.execute('INSERT INTO regional_bridges VALUES(?,?,?,?,?)',
                               (int(row['id'][1:]),props.get('name',''),kind,width,json.dumps(points)))
                ways+=1
                if bridge:continue
                light=road_code(kind,props.get('lit'))
                for (x,z),(u,v) in zip(points,points[1:]):
                    steps=max(1,math.ceil(math.hypot(u-x,v-z)/48))
                    ax,az=round(10*x),round(10*z)
                    for i in range(1,steps+1):
                        bx,bz=round(10*(x+(u-x)*i/steps)),round(10*(z+(v-z)*i/steps))
                        if (ax,az)!=(bx,bz):
                            cell=(ax+bx)//10240,(az+bz)//10240
                            lighting[cell].append(light)
                            styles[cell].append(((lanes | (split<<5)) if major else 0) | (16 if directed else 0))
                            tiles[cell].extend(SEGMENT.pack(ax,az,bx,bz,round(width*10)))
                        ax,az=bx,bz
            if export.wait():raise SystemExit('Regional road export failed.')
        if not ways:raise SystemExit('No regional roads exported.')
        db.execute('CREATE TABLE road_tiles(tx INTEGER,tz INTEGER,data BLOB,PRIMARY KEY(tx,tz)) WITHOUT ROWID')
        db.executemany('INSERT INTO road_tiles VALUES (?,?,?)',((x,z,zlib.compress(data,3)) for (x,z),data in tiles.items()))
        db.executemany('INSERT INTO road_styles VALUES (?,?,?)',((x,z,zlib.compress(data,3)) for (x,z),data in styles.items()))
        db.executemany('INSERT INTO road_lighting VALUES (?,?,?)',((x,z,zlib.compress(data,3)) for (x,z),data in lighting.items()))
        db.execute('PRAGMA user_version=10')
        print(f'Indexed {ways:,} additional mapped road ways in {len(tiles):,} tiles',flush=True)


def cached_region():
    source = os.environ.get('POCKET_WASHINGTON_PBF_URL') or SOURCE
    cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    cache = cache / 'pocket/rainier-walk'
    cache.mkdir(parents=True, exist_ok=True)
    if os.environ.get('WASHINGTON_PBF'):
        supplied = cached_state()
        stat = supplied.stat()
        source = f'{supplied} {stat.st_size} {stat.st_mtime_ns}'
    key = hashlib.sha256(f'{source} {BOUNDS}'.encode()).hexdigest()[:16]
    region = cache / f'puget-sound-{key}.osm.pbf'
    with (cache / f'{key}.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if region.is_file():
            print(f'Reusing cached OpenStreetMap extract from {region}', flush=True)
            return region
        with tempfile.TemporaryDirectory(dir=cache) as work:
            state = cached_state()
            clipped = Path(work) / 'region.osm.pbf'
            subprocess.run(['osmium', 'extract', '-b', BOUNDS, state, '-o', clipped], check=True)
            os.replace(clipped, region)
    return region


def prepare(launch=False):
    data = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
    target = Path(os.environ.get('POCKET_REGION_SCENERY') or
                  data / 'pocket/rainier-walk/puget-sound-scenery.sqlite')
    target.parent.mkdir(parents=True, exist_ok=True)
    def ready():
        if not target.is_file():
            return False
        with sqlite3.connect(f'{target.resolve().as_uri()}?mode=ro', uri=True) as db:
            db.execute('SELECT tx,tz,model,data FROM features LIMIT 1').fetchone()
            version = db.execute('PRAGMA user_version').fetchone()[0]
            road_table=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='road_tiles'").fetchone()
            has_roads=road_table and db.execute('SELECT 1 FROM road_tiles LIMIT 1').fetchone()
        # Preserve installed packs on launch. Explicit rebuilds retain
        # workplace subtypes and telecom, health and utility facilities.
        minimum=28 if launch else SCENERY_VERSION
        if os.environ.get('POCKET_REGION_SCENERY') or (has_roads and version >= minimum):
            if version<SCENERY_VERSION:
                action=('Rebuild the custom pack with --region and --output' if os.environ.get('POCKET_REGION_SCENERY')
                        else 'Run make regional-scenery once')
                print(f'Scenery v{version} · {action} for building parts, hours, utilities, lighting and postal codes.')
            print(f'Using installed regional scenery from {target}')
            return True
        return False

    if ready():
        return
    with (target.parent / (target.name + '.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if ready():
            return
        # Older inventories lost venue categories, cuisines, or sidewalk tags.
        # Regenerate from the cached extract and atomically replace the pack.
        install(target)


def install(target, region=None, *, road_region=None):
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        folder = Path(work)
        database = folder / 'region.sqlite'
        osmium = shutil.which('osmium')
        if not osmium and sys.platform == 'darwin':
            subprocess.run(['brew', 'install', 'osmium-tool'], check=True)
        elif not osmium and 'com.termux' in os.environ.get('PREFIX', ''):
            subprocess.run(['pkg', 'install', '-y', 'osmium-tool'], check=True)
        if not shutil.which('osmium'):
            raise SystemExit('Install osmium-tool and retry make regional-scenery.')
        trip_region = region is not None
        region = region or cached_region()
        features = folder / 'features.osm.pbf'
        subprocess.run(['osmium', 'tags-filter', region, 'w/waterway=river,stream,canal', 'wr/building', 'wr/building:part', 'nwr/indoor', 'nw/highway=steps,elevator', 'n/addr:housenumber', 'n/entrance', 'nwr/shop', 'nwr/amenity',
                        'nwr/telecom', 'nwr/industrial=data_center,data_centre,datacenter,datacentre',
                        'nwr/building:use=data_center,data_centre,datacenter,datacentre', 'nwr/power=plant', 'nwr/healthcare',
                        'nwr/tourism', 'nwr/office', 'nwr/craft', 'nwr/leisure', 'wr/landuse=residential,retail,commercial,industrial,flowerbed','wr/animal_keeping','wr/animal','wr/garden:type=flower_garden', 'n/natural=tree', 'w/natural=tree_row',
                        'w/footway=sidewalk', 'w/sidewalk', 'w/sidewalk:left', 'w/sidewalk:right', 'w/sidewalk:both', 'n/highway=traffic_signals,street_lamp', 'nwr/highway=services', 'w/parking=multi-storey',
                        'w/highway=residential,living_street,primary,secondary,tertiary,unclassified','w/parking:left','w/parking:right','w/parking:both','w/parking:lane:left','w/parking:lane:right',
                        'w/parking:lane:both','w/highway=service','w/footway=crossing','n/highway=bus_stop,crossing',
                        'n/emergency=fire_hydrant','nwr/public_transport=station,platform','nwr/railway=station',
                        'nwr/aeroway=terminal','wr/landuse=port,railway','wr/industrial=port,terminal',
                        'wr/harbour','wr/man_made=pier','-o',features], check=True)
        curbs = None if trip_region else cached_inventory()
        with subprocess.Popen(['osmium', 'export', features, '-a', 'type,id', '-f', 'geojsonseq'],
                              stdout=subprocess.PIPE) as export:
            try:
                counts = build([export.stdout], database, municipal_curbs=curbs)
            finally:
                export.stdout.close()
            if export.wait():
                raise SystemExit('Regional feature export failed.')
        if not trip_region and not all(counts[k] for k in ('building', 'place', 'tree')):
            raise SystemExit(f'Incomplete regional extract: {counts}')
        road_region = road_region or region
        add_airport_roads(road_region, folder, database)
        add_regional_roads(road_region,folder,database)
        add_woodland(region,folder,database)
        add_berry_fields(region,folder,database)
        add_ground_cover(region,folder,database)
        bake_utilities(region,folder,database)
        add_footways(road_region,folder,database)
        bake_traffic(road_region,folder,database)
        from bake_bridge_approaches import bake_approaches
        bake_approaches(database)
        with sqlite3.connect(database) as db:
            db.execute(f'PRAGMA user_version={SCENERY_VERSION}')
        os.replace(database, target)
        print(f'Installed {target} ({dict(counts)})')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--launch', action='store_true', help='reuse an installed pack containing regional roads and woodland')
    parser.add_argument('--scenic',action='store_true',help='also prepare Olympic and mountain highways')
    parser.add_argument('--scenic-only',action='store_true',help='prepare highways with the bundled city pack')
    parser.add_argument('--region',type=Path,help='Build a standalone scenery pack from a local OSM PBF')
    parser.add_argument('--output',type=Path,help='New SQLite file for --region')
    args=parser.parse_args()
    if args.region or args.output:
        if not (args.region and args.output) or args.launch or args.scenic or args.scenic_only:
            parser.error('Use --region and --output together without launch or scenic options')
        if args.output.exists():parser.error('Choose a new scenery filename')
        install(args.output,args.region)
        sys.exit(0)
    if not args.scenic_only:prepare(args.launch)
    if args.scenic or args.scenic_only:
        from prepare_scenic_highways import prepare_highways
        prepare_highways()
