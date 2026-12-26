"""Build a local Valhalla graph or plan a timed driving itinerary from it."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from build_places_index import build, index_path
from pnw.destination_search import routing_pack, search
from trip_regions import split_stop
from pnw.street_map import coordinates
from pnw.terrain import location


def version_key(source, info):
    return hashlib.sha256(f'{source}:{info.st_size}:{info.st_mtime_ns}'.encode()).hexdigest()[:24]


def prepare(source, root):
    from valhalla import PYVALHALLA_DIR, get_config
    from washington_source import cached_state
    source = (source or cached_state()).resolve()
    info = source.stat()
    key = version_key(source, info)
    root.mkdir(parents=True,exist_ok=True)
    with (root/'build.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        version = root/key
        if not version.exists():
            with tempfile.TemporaryDirectory(dir=root) as staging:
                pack = Path(staging)/'pack'
                tiles = pack/'tiles'
                tiles.mkdir(parents=True)
                config = get_config(tile_dir=tiles,tile_extract='')
                config['mjolnir']['concurrency'] = min(4,os.cpu_count() or 1)
                config_file = Path(staging)/'config.json'
                config_file.write_text(json.dumps(config))
                subprocess.run([PYVALHALLA_DIR/'bin/valhalla_build_tiles','-c',config_file,source],
                               check=True,cwd=staging)
                build(source,pack/'places.sqlite')
                pack.rename(version)
        receipt = version/'source.json'
        if not receipt.is_file():
            with tempfile.TemporaryDirectory(dir=root) as staging:
                staged = Path(staging)/receipt.name
                staged.write_text(json.dumps(dict(path=str(source),size=info.st_size,mtime_ns=info.st_mtime_ns)))
                staged.replace(receipt)
        with tempfile.TemporaryDirectory(dir=root) as staging:
            link = Path(staging)/'current'
            link.symlink_to(key,target_is_directory=True)
            link.replace(root/'current')
    print(f'Prepared offline driving data in {version}')
    return version


def point(query, origin, pack):
    result = search(query,origin,(),pack_index=pack/'places.sqlite')
    if not result:
        raise ValueError(f'No mapped place or address matches {query!r}')
    x,z,name = result[0]
    lat,lon = coordinates(x,z)
    return {'lat':lat,'lon':lon},(x,z),name


def sections(leg):
    """Yield each maneuver with its edge speeds in m/s, excluding turn delays."""
    from valhalla._valhalla import decode_polyline
    if 'steps' not in leg:
        # Older Valhalla responses only provide whole-maneuver estimates.
        shape = decode_polyline(leg['shape'])
        for turn in leg['maneuvers']:
            yield (shape[turn['begin_shape_index']:turn['end_shape_index']+1],
                   turn['time'], turn.get('ferry'), ())
        return
    steps = [(step, decode_polyline(step['geometry'])) for step in leg['steps']
             if step['maneuver']['type'] != 'arrive']
    speeds = leg.get('annotation', {}).get('speed', ())
    if len(speeds) != sum(len(shape)-1 for _, shape in steps):
        speeds = ()
    start = 0
    for step, shape in steps:
        end = start + len(shape)-1
        yield shape, step['duration'], step['mode']=='ferry', speeds[start:end]
        start = end


def itinerary(trip, crossings=None):
    points = []
    elapsed = 0.
    for leg in trip['legs']:
        for section, duration, ferry, speeds in sections(leg):
            world = [location('sound',lat,lon) for lon,lat in section]
            lengths = [math.dist(a,b) for a,b in zip(world,world[1:])]
            total = sum(lengths)
            if not total:
                continue
            if not points:
                points.append([0.,*world[0]])
            first = len(points)-1
            for i,(length,(x,z)) in enumerate(zip(lengths,world[1:])):
                if not length:
                    continue
                # Autopilot already stops at signals and brakes for corners.
                # Including those delays in cruise speed penalizes them twice.
                speed = speeds[i] if speeds and not ferry else None
                if speed and math.isfinite(speed) and speed>0:
                    elapsed += length/speed
                else:
                    elapsed += duration*length/total
                points.append([elapsed,x,z])
            if crossings is not None and ferry and duration>0:
                crossings.append((first,len(points)-1))
    if len(points)<2 or elapsed<=0:
        raise ValueError('The route is too short to drive')
    return points


def route_data(trip):
    crossings=[]
    points=itinerary(trip,crossings)
    return dict(points=points,crossings=crossings)


def routes(pack,request):
    from valhalla import Actor, get_config
    # The local router exposes per-segment speeds in its OSRM response.
    options = dict(request, format='osrm', shape_format='polyline6',
                   filters=dict(action='include', attributes=['shape_attributes.speed']))
    return Actor(get_config(tile_dir=pack/'tiles',tile_extract='')).route(options)['routes']


def route_label(trip):
    names = [(step['distance'], name) for leg in trip['legs'] for step in leg['steps']
             if (name := step.get('name') or step.get('ref'))]
    via = max(names)[1] if names else ''
    return f'{trip["distance"]/1000:.1f} km · {trip["duration"]/60:.0f} min · {via}'.rstrip(' ·')


def trip_pack(root, states, source):
    from washington_source import cached_state

    if len(states) > 1 and source is None:
        raise ValueError('For a trip across states, set OSM_PBF to an extract covering the whole route.')
    if source is None:
        region = next(iter(states), 'Washington').lower().replace(' ', '-')
        directory = root/'regions'/region if states else root
        candidates = [directory] if states else [root, root/'regions'/region]
        for candidate in candidates:
            current = (candidate/'current').resolve()
            if (current/'tiles').is_dir() and (current/'places.sqlite').is_file():
                return current
        print(f'Preparing offline driving data for {region}.', flush=True)
        source = cached_state(region=region)
    else:
        directory = root/'imports'

    # road-trip-index may already have built this exact extract as the default.
    source = source.resolve()
    installed = root/version_key(source, source.stat())
    if (installed/'tiles').is_dir() and (installed/'places.sqlite').is_file():
        return installed
    return prepare(source, directory)


def plan(args,root):
    queries = [args.start, *args.via, args.end]
    parsed = [split_stop(query) for query in queries]
    pack = trip_pack(root, {state for _, state in parsed if state}, args.source)
    here = (0.,0.)
    stops = []
    for query, (place, _) in zip(queries, parsed):
        stop,here,name = point(place,here,pack)
        stops.append(stop)
        print(f'{query} → {name}',flush=True)
    request = dict(locations=stops,costing='auto',alternates=2)
    if args.depart:
        request['date_time'] = {'type':1,'value':args.depart}
    trips = routes(pack,request)
    for i,trip in enumerate(trips,1):
        print(f'Route {i}: {route_label(trip)}')
    if not 1<=args.route<=len(trips):
        raise ValueError('Choose one of the route numbers listed above')
    trip = trips[args.route-1]
    data = route_data(trip)
    if getattr(args, 'scenery_output', None):
        from trip_scenery import for_trip
        from trip_canopy import prepare_canopy
        points = [p[1:] for p in data['points']]
        alternates = [[p[1:] for p in itinerary(other)] for other in trips if other is not trip]
        scenery = for_trip(points, pack, args.source, alternates=alternates)
        from prepare_ecoregions import prepare as prepare_ecoregions
        prepare_ecoregions()
        prepare_canopy(points)
        args.scenery_output.write_text(str(scenery))
    if args.routing_output:
        args.routing_output.write_text(str(pack))
    args.output.write_text(json.dumps(dict(destination=name,**data),
                                      separators=(',',':')))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    setup = sub.add_parser('build')
    setup.add_argument('--source',type=Path)
    drive = sub.add_parser('plan')
    drive.add_argument('--from',dest='start',required=True)
    drive.add_argument('--to',dest='end',required=True)
    drive.add_argument('--via',action='append',default=[])
    drive.add_argument('--route',type=int,default=1)
    drive.add_argument('--scenery-output',type=Path,help='prepare and record the scenery pack for this drive')
    drive.add_argument('--routing-output',type=Path,help='record the selected routing pack')
    drive.add_argument('--source',type=Path,help='OSM extract for routing and scenery')
    drive.add_argument('--depart',help='Local departure date and time, e.g. 2026-12-15T09:00')
    drive.add_argument('--output',type=Path,required=True)
    choices = sub.add_parser('choices')
    choices.add_argument('--coords',nargs=4,type=float,required=True)
    choices.add_argument('--heading',type=float,required=True)
    args = parser.parse_args()
    root = index_path().parent/'road-routing'
    try:
        if args.command=='build':
            prepare(args.source,root)
        elif args.command=='choices':
            a,b,c,d = args.coords
            stops = [dict(lat=a,lon=b,heading=round(args.heading)%360),dict(lat=c,lon=d)]
            trips = routes(routing_pack(),dict(locations=stops,costing='auto',alternates=2))
            print(json.dumps([dict(label=route_label(t),**route_data(t)) for t in trips]))
        else:
            plan(args,root)
    except (OSError,ValueError,RuntimeError) as error:
        parser.exit(1,f'{error}\n')
