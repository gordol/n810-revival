"""Offline destination lookup for the driving map."""
import math
import os
from pathlib import Path
import re
import sqlite3
import unicodedata

from data_paths import rainier_cache
from pnw.terrain import location


def index_path():
    return Path(os.environ.get('POCKET_PLACES_INDEX') or rainier_cache()/'places.sqlite')


def routing_pack():
    return Path(os.environ.get('POCKET_ROUTING_PACK') or index_path().parent/'road-routing/current').resolve()


def search_index():
    standalone = index_path()
    regional = routing_pack()/'places.sqlite'
    if regional.is_file() and (os.environ.get('POCKET_ROUTING_PACK') or not standalone.is_file()
                               or not os.environ.get('POCKET_PLACES_INDEX')):
        return regional
    return standalone


def words(text):
    folded = unicodedata.normalize('NFKD', text.casefold())
    return re.findall(r'[^\W_]+', ''.join(c for c in folded if not unicodedata.combining(c)))


STREET_WORDS = dict(st='street', ave='avenue', blvd='boulevard', rd='road',
                    dr='drive', ln='lane', ct='court', pl='place', hwy='highway',
                    n='north', e='east', s='south', w='west', ne='northeast',
                    nw='northwest', se='southeast', sw='southwest')


def index_words(label):
    return ' '.join(STREET_WORDS.get(w, w) for w in words(label))


def search(query, origin, nearby, *, pack_index=None):
    from pnw.seattle_places import places
    from pnw.street_map import localities

    tokens = index_words(query).split()
    if not tokens:
        return []
    local = list(nearby)
    if pack_index is None:
        local.extend((x,z,name) for name,(x,z) in places().items())
        local.extend((x,z,name) for name,kind,(x,z) in localities())
    hits = []
    for x,z,name in local:
        terms = index_words(name).split()
        if all(any(t == q if q.isdigit() else t.startswith(q) for t in terms) for q in tokens):
            hits.append((x,z,name))

    path = pack_index or search_index()
    if path.is_file():
        # MATCH syntax is built only from alphanumeric tokens. House numbers
        # must match exactly, so looking for 12 never lands on number 120.
        expression = ' AND '.join('"'+t+'"' + ('' if t.isdigit() else '*') for t in tokens)
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True) as db:
            for label,lat,lon in db.execute(
                    'SELECT label,lat,lon FROM destinations WHERE destinations MATCH ? '
                    'ORDER BY rank LIMIT 80', (expression,)):
                x,z = location('sound',float(lat),float(lon))
                hits.append((x,z,label))

    def priority(hit):
        x,z,name = hit
        terms = index_words(name).split()
        return (terms != tokens, terms[:len(tokens)] != tokens, math.dist(origin,(x,z)), name)
    seen = set()
    results = []
    for x,z,label in sorted(hits,key=priority):
        key = label.casefold(), round(x/10), round(z/10)
        if key not in seen:
            seen.add(key)
            results.append((x,z,label))
            if len(results) == 7:
                break
    return results


def router_available():
    return (routing_pack()/'tiles').is_dir() and router_python().is_file()


def router_python():
    return Path(__file__).resolve().parents[2]/'build/road-router/bin/python'


def route_choices(origin, destination, heading):
    import json
    import subprocess
    from pnw.street_map import coordinates
    script = Path(__file__).resolve().parents[2]/'tools/plan_road_trip.py'
    coords = (*coordinates(*origin),*coordinates(*destination))
    result = subprocess.run([router_python(),script,'choices','--coords',*map(str,coords),
                             '--heading',str(math.degrees(heading))], capture_output=True,text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip())
    return json.loads(result.stdout)
