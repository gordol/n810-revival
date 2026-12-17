"""Recognize short, straight road bridges with separately mapped sidewalks."""
from collections import defaultdict, deque
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Crossing:
    start:tuple
    end:tuple
    width:float
    walk:float
    roads:tuple
    paths:tuple

    def fraction(self,p):
        dx,dz=self.end[0]-self.start[0],self.end[1]-self.start[1]
        return max(0.,min(1.,((p[0]-self.start[0])*dx+(p[1]-self.start[1])*dz)/(dx*dx+dz*dz)))

    def level(self,point,ground):
        # Interior way splits sample the road below, not the deck.
        a,b=ground(*self.start),ground(*self.end)
        return a+(b-a)*self.fraction(point)+.055

    def stripe_shift(self,owner,lane,styles,rows,station,length):
        """Close an extra inside lane into the divider at a two-way join."""
        lanes,back,_=styles.get(owner,(0,0,False))
        if not back or lanes<3:return 0.
        shift=0.
        for tip,distance in ((0,station),(-1,length-station)):
            if distance>=32:continue
            point=rows[owner][tip][3 if tip==0 else 4]
            for other in self.roads:
                if other==owner:continue
                count,opposing,_=styles.get(other,(0,0,False))
                if not opposing or lanes!=count+1:continue
                if rows[other][tip][3 if tip==0 else 4]==point:opposing=count-opposing
                elif rows[other][-1 if tip==0 else 0][4 if tip==0 else 3]!=point:continue
                if back-opposing not in (0,1):continue
                target=lane-int(lane>back or (lane==back and opposing<back))
                weight=max(0.,1.-distance/min(32.,length*.5))
                shift+=(2*self.width-1.1)*(target/count-lane/lanes)*weight
        return shift


def crossings(ways,layers):
    """Pair opposite, full-length walks with an unbranched chain on one layer.

    Do not join parallel roads, detached paths, ramps or grade-separated ways.
    A lane-count change alone doesn't move either outer edge of the deck.
    """
    links=defaultdict(list)
    walks=defaultdict(list)
    for i,(_,kind,w,points,before,after) in enumerate(ways):
        if kind in ('cut','tunnel') or i not in layers or len(points)<2:continue
        for p in (points[0],points[-1]):
            if kind=='footway':walks[math.floor(p[0]/32),math.floor(p[1]/32)].append(i)
            else:links[p].append(i)
    seen=set()
    for start,owners in links.items():
        if len(owners)!=1 or owners[0] in seen:continue
        i=owners[0]
        kind=ways[i][1]
        if kind.endswith('_link') or kind in ('motorway','trunk'):continue
        level=layers[i]
        if level!=1:continue
        chain=[]
        nodes=[start]
        while i not in seen:
            _,road,w,line,before,after=ways[i]
            if road!=kind or before or after or layers[i]!=level:break
            seen.add(i)
            chain.append(i)
            nodes.extend(line[1:] if nodes[-1]==line[0] else line[-2::-1])
            end=nodes[-1]
            if len(links[end])!=2:break
            i=next((j for j in links[end] if j!=i),i)
        if not chain or len(links[end])!=1:continue
        length=math.dist(start,end)
        if not 12<=length<=240:continue
        dx,dz=(end[0]-start[0])/length,(end[1]-start[1])/length
        def offset(p):
            x,z=p[0]-start[0],p[1]-start[1]
            return x*dx+z*dz,x*dz-z*dx
        if any(abs(offset(p)[1])>1. for p in nodes):continue
        width=max(ways[j][2] for j in chain)
        sides={}
        tx,tz=math.floor(start[0]/32),math.floor(start[1]/32)
        for ix in range(tx-1,tx+2):
            for iz in range(tz-1,tz+2):
                for j in walks.get((ix,iz),()):
                    if j in seen or layers[j]!=level:continue
                    path=ways[j][3]
                    (u,h),(v,k)=sorted((offset(path[0]),offset(path[-1])))
                    if abs(u)>3 or abs(v-length)>3 or abs(h-k)>1.5:continue
                    if not width-1<=abs(h)<=width+3.5:continue
                    if any(abs(offset(p)[1]-h)>1.5 for p in path):continue
                    side=h>0
                    score=abs(u)+abs(v-length)+abs(h-k)
                    sides[side]=min(sides.get(side,(math.inf,)),(score,j,abs(h+k)*.5))
        if len(sides)!=2:continue
        paths=tuple(row[1] for row in sides.values())
        seen.update(paths)
        walk=max(1.5,min(3.3,sum(row[2] for row in sides.values())-2*width+2.))
        yield Crossing(start,end,width,walk,tuple(chain),paths)


def assemble(ways,spans,underpasses):
    """Retain the original traffic and pedestrian IDs for the shared slab."""
    profiles={}
    for deck in {p.deck for p in underpasses.values()}:
        for owner in deck.roads+deck.paths:
            path=owner in deck.paths
            points=ways[owner][3]
            on_deck=False
            for span in spans[owner]:
                if span[3]==points[0]:on_deck=True
                profiles[owner,span[3]]=(deck,path,on_deck)
                if span[4]==points[-1]:on_deck=False
    return profiles


class Underpass(list):
    """A chain of existing ground edges with a common overhead constraint."""
    def __init__(self,points,deck):
        super().__init__(points)
        self.deck=deck

    def floor(self,point,ground):
        deck=self.deck
        dx,dz=deck.end[0]-deck.start[0],deck.end[1]-deck.start[1]
        offset=abs((point[0]-deck.start[0])*dz-(point[1]-deck.start[1])*dx)/math.hypot(dx,dz)
        y=ground(*point)+.055
        # Leave the full clearance through the outside parapets. Where the
        # survey already resolves a trench, never dig a second one.
        run=max(0.,offset-deck.width-deck.walk-8.)
        if run>=100:return y
        top=deck.level(point,ground)
        # Ease onto and off the grade over eight metres at each end. The
        # two half-ramps leave 92 m of effective run even for a full-depth
        # cut, keeping the added slope below 7% on level terrain.
        depth=max(0.,min(6.4,y-top+6.25))
        rise=run*run/16 if run<8 else 92-(100-run)**2/16 if run>92 else run-4
        return y-depth*(1.-rise/92.)


def lower_roads(deck,segments):
    """Trace transverse roads, including joining ramps, out to grade.

    Require an unbroken, roughly perpendicular corridor and pavement on
    both sides. Refuse partial data rather than dropping an intersection.
    """
    dx,dz=deck.end[0]-deck.start[0],deck.end[1]-deck.start[1]
    length=math.hypot(dx,dz)
    dx,dz=dx/length,dz/length
    def distance(p):
        return (p[0]-deck.start[0])*dz-(p[1]-deck.start[1])*dx
    links=defaultdict(list)
    pending=deque()
    for x,z,u,v,l2,width in segments:
        a,b=(round(x,1),round(z,1)),(round(x+u,1),round(z+v,1))
        if a==b:continue
        edge=a,b,width
        links[a].append(edge)
        links[b].append(edge)
        h,k=distance(a),distance(b)
        if h*k>0 or abs(k-h)<.3*math.sqrt(l2):continue
        along=(x-deck.start[0])*dx+(z-deck.start[1])*dz-h*(u*dx+v*dz)/(k-h)
        if .25<along<length-.25:pending.append(edge)
    chosen={}
    banks=set()
    while pending:
        edge=pending.popleft()
        if edge in chosen:continue
        a,b,width=edge
        if abs(distance(a)-distance(b))<.8*math.dist(a,b):return []
        chosen[edge]=True
        for p in (a,b):
            if abs(distance(p))>=deck.width+deck.walk+108.:
                banks.add(distance(p)>0)
                continue
            if len(links[p])<2:return []
            pending.extend(links[p])
    if len(banks)!=2:return []
    # Keep contiguous pieces together for lane matching, split at forks.
    result=[]
    for edge in list(chosen):
        if edge not in chosen:continue
        del chosen[edge]
        a,b,width=edge
        points=deque((a,b))
        for end in (0,-1):
            while len(links[points[end]])==2:
                other=next((e for e in links[points[end]] if e in chosen and e[2]==width),None)
                if not other:break
                u,v,_=other
                if end==0 and v==points[0]:points.appendleft(u)
                elif end==-1 and u==points[-1]:points.append(v)
                else:break
                del chosen[other]
        result.append(('', 'cut', width, Underpass(points,deck), [], []))
    return result
