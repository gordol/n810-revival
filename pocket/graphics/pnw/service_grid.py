"""A local game circuit built once per incident from the streamed scenery."""
from collections import defaultdict
import heapq
import math

# Simulated service drops and section lengths. Scenery contains conductor
# geometry, not substations, switching diagrams or individual subscriptions.
DROP=45.
SECTION=180.
SIZE=256
CELL=2.


def distance(p,edge):
    (x,z),(u,v)=edge
    dx,dz=u-x,v-z
    t=max(0.,min(1.,((p[0]-x)*dx+(p[1]-z)*dz)/max(.001,dx*dx+dz*dz)))
    return math.hypot(p[0]-x-t*dx,p[1]-z-t*dz)


def section(edges,source):
    # Crossings aren't junctions. Only join spans sharing a surveyed endpoint.
    if not edges:return set()
    first=min(edges,key=lambda e:(distance(source,e),source not in e))
    if distance(source,first)>DROP:return set()
    graph=defaultdict(list)
    for a,b in edges:
        graph[a].append(b)
        graph[b].append(a)
    pending=[(math.dist(source,p),p) for p in first]
    heapq.heapify(pending)
    reached=set()
    cut={first}
    while pending:
        d,p=heapq.heappop(pending)
        if d>SECTION:break
        if p in reached:continue
        reached.add(p)
        for q in graph[p]:
            if q in reached:continue
            length=math.dist(p,q)
            if d+length*.5<=SECTION:cut.add(tuple(sorted((p,q))))
            if d+length<=SECTION:heapq.heappush(pending,(d+length,q))
    return cut


class Circuit:
    """Freeze affected premises for gameplay and the GPU through tile changes."""
    def __init__(self,hood,source):
        self.source=source
        self.assigned=False
        self.buildings=0
        edges=sorted(set(tuple(sorted(edge)) for edge in getattr(hood,'wires',())))
        self.cut=section(edges,source)
        self.inferred=False
        surveyed=set(edges)
        if not self.cut:
            links=sorted(set(getattr(hood,'service_links',())))
            self.cut=section(links,source)
            self.inferred=bool(self.cut)
            if self.inferred:edges.extend(links)
        mask=bytearray(SIZE*SIZE)
        # Capture fitted venues with the grid. A streamed-out room must not
        # lose its generator or reconnect the district's fictional services.
        generators=[]
        self.exchanges=set()
        self.generators=set()
        for room in getattr(hood,'doors',()):
            category=getattr(room,'category','')
            network=category.startswith('telecom=') or category.partition('=')[2] in (
                'data_center','data_centre','datacenter','datacentre')
            if network or getattr(room,'form','')=='hospital':
                generators.append((room.point(0,1.),network))
        protected=[]
        def fill(left,right,bottom,top,target=mask,value=255):
            a,b=self.cell(left,bottom)
            c,d=self.cell(right,top)
            a,c=max(0,a),min(SIZE,c+1)
            if c<=a:return
            row=bytes([value])*(c-a)
            for j in range(max(0,b),min(SIZE,d+1)):
                target[j*SIZE+a:j*SIZE+c]=row
        # Index span bounds once. Nearest service wins even when a second
        # street is only a few metres away, on an independent wire.
        index=defaultdict(list)
        def cells(lo,hi,center):
            base=math.floor(center/64)
            return range(max(base-5,math.floor((lo-DROP)/64)),min(base+5,math.floor((hi+DROP)/64))+1)
        for edge in edges:
            (x,z),(u,v)=edge
            for i in cells(x,u,source[0]):
                for j in cells(min(z,v),max(z,v),source[1]):
                    index[i,j].append(edge)
        def served(x,z):
            near=index.get((x//64,z//64))
            if not near or not self.cut:return False
            if self.inferred and any(e in surveyed and distance((x,z),e)<=DROP for e in near):
                return False
            edge=min(near,key=lambda e:distance((x,z),e))
            return edge in self.cut and distance((x,z),edge)<=DROP
        x,z=source
        fill(x-1,x+1,z-1,z+1)
        for cx,cz,ring in getattr(hood,'premises',()):
            if max(abs(cx/10-x),abs(cz/10-z))>SIZE*CELL/2:continue
            points=[((cx+a)/10,(cz+b)/10) for a,b in ring]
            def inside(u,v):
                return sum(a+(c-a)*(v-b)/(d-b)>u for (a,b),(c,d) in zip(points,points[1:]+points[:1])
                           if (b>v)!=(d>v))%2
            if not served(cx/10,cz/10):
                # An isolated fault can still affect its own premises.
                if not inside(x,z):continue
            backup=False
            for point,network in generators:
                if inside(*point):
                    backup=True
                    self.generators.add((cx,cz))
                    if network:self.exchanges.add((cx,cz))
            self.buildings+=1
            # Scan-convert the footprint, with a small apron for porch lights.
            zs=[p[1] for p in points]
            for j in range(max(-SIZE//2,math.floor((min(zs)-z)/CELL)),min(SIZE//2,math.ceil((max(zs)-z)/CELL))):
                y=z+(j+.5)*CELL
                hits=sorted(a+(c-a)*(y-b)/(d-b) for (a,b),(c,d) in zip(points,points[1:]+points[:1]) if (b>y)!=(d>y))
                for a,b in zip(hits[::2],hits[1::2]):
                    if backup:protected.append((a-2,b+2,y-2,y+2))
                    fill(a-2,b+2,y-2,y+2)
        self.backup=bool(protected)
        emergency=bytearray(mask) if protected else mask
        for rect in protected:fill(*rect,emergency,0)
        for a,_,b,_ in getattr(hood,'lamps',()):
            if (a,b) not in getattr(hood,'solar_lamps',()) and served(a,b):
                fill(a-.6,a+.6,b-.6,b+.6)
                if protected:fill(a-.6,a+.6,b-.6,b+.6,emergency)
        self.mask=bytes(mask)
        self.emergency=bytes(emergency) if protected else self.mask

    def cell(self,x,z):
        return math.floor((x-self.source[0])/CELL)+SIZE//2,math.floor((z-self.source[1])/CELL)+SIZE//2

    def dark(self,x,z,backup=False):
        i,j=self.cell(x,z)
        return 0<=i<SIZE and 0<=j<SIZE and bool((self.emergency if backup else self.mask)[j*SIZE+i])
