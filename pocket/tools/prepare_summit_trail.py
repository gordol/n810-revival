"""Build a game trail from the Washington OSM extract (ODbL)."""
from collections import defaultdict
import heapq
import math
import os
from pathlib import Path
import subprocess
import tempfile

from geojson_sequence import geojson_features


def route(lines,start,finish):
    """Shortest continuous chain. Only shared nodes join intersecting trails."""
    def distance(p,q):
        return math.hypot((p[0]-q[0])*76000,(p[1]-q[1])*111200)
    graph=defaultdict(dict)
    for line in lines:
        for a,b in zip(line,line[1:]):
            graph[tuple(a)][tuple(b)]=graph[tuple(b)][tuple(a)]=distance(a,b)
    if not graph:raise ValueError('No trail geometry')
    def snap(p):
        node=min(graph,key=lambda q:distance(p,q))
        if distance(node,p)>100:raise ValueError('Trail endpoint missing')
        return node
    a,b=snap(start),snap(finish)
    best={a:0}
    parent={}
    queue=[(0,a)]
    while queue:
        cost,p=heapq.heappop(queue)
        if cost!=best[p]:continue
        if p==b:
            points=[b]
            while points[-1]!=a:points.append(parent[points[-1]])
            kept=[a]
            for q in reversed(points[1:-1]):
                if distance(kept[-1],q)>=12:kept.append(q)
            if distance(kept[-1],b)<10:kept.pop()
            return [*kept,b]
        for q,step in graph[p].items():
            if cost+step<best.get(q,math.inf):
                best[q]=cost+step
                parent[q]=p
                heapq.heappush(queue,(cost+step,q))
    raise ValueError('Trail disconnected')


def extract(lines):
    names={'Skyline Trail','Pebble Creek Trail','Camp Muir Route','Disappointment Cleaver Route'}
    paths=(f['geometry']['coordinates'] for f in geojson_features(lines)
           if f['geometry']['type']=='LineString' and f['properties'].get('name') in names)
    return route(paths,(-121.7373,46.7901),(-121.7605,46.8529))


def main():
    from prepare_region import cached_region
    folder=Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'pocket/rainier-walk'
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        clip=Path(tmp)/'mountain.osm.pbf'
        subprocess.run(['osmium','extract','-b','-121.78,46.78,-121.71,46.86',
                        str(cached_region()),'-o',str(clip)],check=True)
        features=Path(tmp)/'trails.geojsonseq'
        subprocess.run(['osmium','export',str(clip),'-o',str(features)],check=True)
        with features.open('rb') as f:points=extract(f)
        path=Path(tmp)/'cleaver.tsv'
        path.write_text(''.join(f'{y:.6f}\t{x:.6f}\n' for x,y in points))
        path.replace(folder/path.name)
        print(f'Prepared {len(points)} trail points · © OpenStreetMap contributors · ODbL')


if __name__=='__main__':main()
