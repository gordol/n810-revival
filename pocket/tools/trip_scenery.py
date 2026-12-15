"""Prepare reusable OSM scenery along road trips outside the installed region."""
from collections import defaultdict
import fcntl
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

from pnw.street_map import coordinates


def corridor(points, padding=1):
    """Cover the route with padded 4 km strips, including long sparse legs."""
    width = 4000
    strips = defaultdict(set)
    for a, b in zip(points, points[1:]):
        steps = max(1, math.ceil(math.dist(a, b) / width))
        for n in range(steps + 1):
            x, z = (math.floor((u + (v-u)*n/steps)/width) for u, v in zip(a, b))
            for i in range(x-padding, x+padding+1):
                strips[i].update((z-padding, z+padding))
    bottom, top = [], []
    for i, rows in sorted(strips.items()):
        low, high = min(rows), max(rows)+1
        bottom.extend(((i, low), (i+1, low)))
        top.extend(((i, high), (i+1, high)))
    outline = bottom + top[::-1] + bottom[:1]
    ring = []
    for x, z in outline:
        lat, lon = coordinates(x*width, z*width)
        point = [round(lon, 6), round(lat, 6)]
        if not ring or point != ring[-1]:
            ring.append(point)
    return {'type':'Polygon', 'coordinates':[ring]}


def for_trip(points, graph, source=None, *, alternates=()):
    from prepare_region import BOUNDS, SCENERY_VERSION, install, prepare
    from pnw.regional_scenery import database_path
    from washington_source import cached_state

    west, south, east, north = map(float, BOUNDS.split(','))
    routes = [points, *alternates]
    positions = (coordinates(x, z) for route in routes for x, z in route)
    if all(west <= lon <= east and south <= lat <= north for lat, lon in positions):
        prepare()
        return database_path().resolve()

    # Read the same dated extract as the routing graph whenever possible.
    receipt = graph/'source.json'
    if source is None and receipt.is_file():
        info = json.loads(receipt.read_text())
        source = Path(info['path'])
        size, modified = info['size'], info['mtime_ns']
    else:
        source = (source or cached_state()).resolve()
        stat = source.stat()
        size, modified = stat.st_size, stat.st_mtime_ns
    shape = corridor(points)
    # A missed freeway exit can take the driver several kilometres away before
    # a legal turnaround. Keep roads, bridges and traffic for nearby detours
    # and the offered alternatives without baking every surrounding building.
    road_shapes = [corridor(route, padding=3) for route in routes]
    identity = [SCENERY_VERSION, str(source), size, modified, shape, road_shapes]
    key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20]
    cache = graph.parent/'trip-scenery'
    cache.mkdir(exist_ok=True)
    if not source.is_file():
        if not (cache/(key+'.sqlite')).is_file():
            for version in range(SCENERY_VERSION-1,3,-1):
                previous = hashlib.sha256(json.dumps([version,*identity[1:]]).encode()).hexdigest()[:20]
                if (cache/(previous+'.sqlite')).is_file():
                    return cache/(previous+'.sqlite')
            for version in (3, 2, 1):
                legacy_key = hashlib.sha256(json.dumps([version, str(source), size, modified, shape]).encode()).hexdigest()[:20]
                legacy = cache/(legacy_key+'.sqlite')
                if legacy.is_file():
                    return legacy
    target = cache/(key+'.sqlite')
    with (cache/(key+'.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not target.is_file():
            if not source.is_file():
                raise ValueError(f'Preparing new road scenery requires the routing source at {source}')
            stat = source.stat()
            if (stat.st_size, stat.st_mtime_ns) != (size, modified):
                raise ValueError('Routing source changed. Rebuild with make road-trip-index and the current OSM_PBF.')
            print('Preparing mapped scenery along the route. Repeat trips reuse this pack.', flush=True)
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                work = Path(temp)
                polygon = work/'corridor.geojson'
                extracts = []
                for i, road_shape in enumerate(road_shapes):
                    polygon.write_text(json.dumps(road_shape))
                    road_extract = work/f'roads-{i}.pbf'
                    subprocess.run(['osmium','extract','-p',polygon,source,'-o',road_extract], check=True)
                    extracts.append(road_extract)
                # The detailed corridor is a subset of the selected road extract.
                polygon.write_text(json.dumps(shape))
                region = work/'corridor.pbf'
                subprocess.run(['osmium','extract','-p',polygon,extracts[0],'-o',region], check=True)
                roads = extracts[0]
                if len(extracts) > 1:
                    roads = work/'roads.pbf'
                    subprocess.run(['osmium','merge',*extracts,'-o',roads], check=True)
                install(target, region=region, road_region=roads)
    return target
