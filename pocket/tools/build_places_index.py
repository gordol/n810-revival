"""Index mapped addresses, settlements and places from a local OSM region."""
import argparse
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

from bake_region import interior_point, place_type

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'shell'))
from pnw.destination_search import index_path, index_words


def entries(feature):
    tags = feature['properties']
    address = tags.get('addr:full')
    if not address and tags.get('addr:housenumber'):
        street = tags.get('addr:street') or tags.get('addr:place')
        if street:
            address = ' '.join((tags['addr:housenumber'], street))
    city = tags.get('addr:city')
    labels = []
    if address:
        labels.append(f'{address}, {city}' if city else address)
    if tags.get('name') and (place_type(tags) or tags.get('place') or
                             tags.get('mountain_pass')=='yes' or tags.get('natural')=='saddle'):
        labels.append(tags['name'])
    geometry = feature.get('geometry')
    if not labels or not geometry:
        return
    kind,coords = geometry['type'],geometry['coordinates']
    if kind == 'Point':
        lon,lat = coords[:2]
    elif kind in ('Polygon','MultiPolygon'):
        point = interior_point([coords] if kind == 'Polygon' else coords)
        if not point:
            return
        lon,lat = point
    else:
        return
    for label in labels:
        yield index_words(label), label, lat, lon


def build(source, target):
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        folder = Path(work)
        features = folder/'destinations.osm.pbf'
        tags = ['addr:housenumber','addr:full','place','amenity','shop','tourism',
                'office','craft','leisure','public_transport','mountain_pass=yes','natural=saddle']
        subprocess.run(['osmium','tags-filter',source,*('nwr/'+tag for tag in tags),
                        '-o',features],check=True)
        temp = folder/'index.sqlite'
        with sqlite3.connect(temp) as db:
            db.execute('CREATE VIRTUAL TABLE destinations USING fts5('
                       'terms,label UNINDEXED,lat UNINDEXED,lon UNINDEXED)')
            with subprocess.Popen(['osmium','export',features,'-f','geojsonseq'],
                                  stdout=subprocess.PIPE) as export:
                with export.stdout:
                    db.executemany('INSERT INTO destinations VALUES(?,?,?,?)',
                                   (row for line in export.stdout
                                    for row in entries(json.loads(line.lstrip(b'\x1e')))))
                if export.wait():
                    raise RuntimeError('OSM destination export failed')
            db.execute("INSERT INTO destinations(destinations) VALUES('optimize')")
            count = db.execute('SELECT count(*) FROM destinations').fetchone()[0]
        db.close()
        temp.replace(target)
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,help='regional OSM PBF (default: Sound scenery extract)')
    args = parser.parse_args()
    if not shutil.which('osmium'):
        parser.exit(1,'Install osmium-tool to build the offline places index.\n')
    from prepare_region import cached_region
    target = index_path()
    print(f'Indexed {build(args.source or cached_region(),target)} destinations in {target}')
