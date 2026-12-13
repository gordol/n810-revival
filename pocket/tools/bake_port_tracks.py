"""Build game alignments from osmium export of regional w/railway=rail."""
import heapq
import json
import math
import sys

# Public terminal approaches and mainline waypoints, in longitude/latitude.
CORRIDORS={
    'Seattle': [(-122.3407,47.585),(-122.322,47.542)],
    'Tacoma': [(-122.410,47.267),
               (-122.516,47.298),(-122.593,47.177)],
}


def distance(a,b):
    return math.hypot((a[0]-b[0])*75400,(a[1]-b[1])*111100)


def bake(lines):
    graph={}
    for line in lines:
        feature=json.loads(line.strip().lstrip('\x1e'))
        g=feature['geometry']
        if g['type']!='LineString' or feature['properties'].get('railway')!='rail':continue
        tags=feature['properties']
        structure=1 if tags.get('tunnel','no')!='no' else 2 if tags.get('bridge','no')!='no' else 0
        points=list(map(tuple,g['coordinates']))
        for a,b in zip(points,points[1:]):
            cost=distance(a,b)*(1.4 if tags.get('service') else 1.)
            graph.setdefault(a,{})[b]=(cost,structure)
            graph.setdefault(b,{})[a]=(cost,structure)
    def connect(src,dst):
        best={src:0};via={};queue=[(0,src)]
        while queue:
            cost,a=heapq.heappop(queue)
            if a==dst:break
            if cost!=best[a]:continue
            for b,(weight,_) in graph[a].items():
                if cost+weight<best.get(b,math.inf):
                    best[b]=cost+weight;via[b]=a
                    heapq.heappush(queue,(best[b],b))
        if dst not in via:raise ValueError(f'No connected rail path between {src} and {dst}')
        result=[dst]
        while result[-1]!=src:result.append(via[result[-1]])
        return result[::-1]
    result={}
    for name,anchors in CORRIDORS.items():
        nodes=[min(graph,key=lambda p:distance(p,q)) for q in anchors]
        path=[nodes[0]]
        for node in nodes[1:]:path.extend(connect(path[-1],node)[1:])
        result[name]=[[round(p[0]*1e6),round(p[1]*1e6),int(graph[p][q][1])]
                      for p,q in zip(path,path[1:])]+[[round(path[-1][0]*1e6),round(path[-1][1]*1e6),0]]
    return result


if __name__=='__main__':
    json.dump(bake(sys.stdin),sys.stdout,separators=(',',':'))
