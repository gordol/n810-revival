"""Ground-level road footprints shared by paving and vegetation placement."""
from collections import defaultdict
from functools import lru_cache
import math


def cells(points):
    xs,zs=zip(*points)
    for i in range(math.floor(min(xs)/32),math.floor(max(xs)/32)+1):
        for j in range(math.floor(min(zs)/32),math.floor(max(zs)/32)+1):
            yield i,j


def rectangle(x,z,dx,dz,width):
    scale=width/math.hypot(dx,dz)
    nx,nz=dz*scale,-dx*scale
    return ((x-nx,z-nz),(x+nx,z+nz),(x+dx+nx,z+dz+nz),(x+dx-nx,z+dz-nz))


@lru_cache(maxsize=1)
def streets():
    from pnw.seattle_places import road_lines,overpasses
    decks={frozenset((a,b)) for _,_,_,points,before,after in overpasses()
           for path in (tuple(reversed(before))+tuple(points)+tuple(after),)
           for a,b in zip(path,path[1:])}
    result=defaultdict(list)
    for _,_,points,width,_ in road_lines():
        for a,b in zip(points,points[1:]):
            if a==b or frozenset((a,b)) in decks:continue
            poly=rectangle(*a,b[0]-a[0],b[1]-a[1],width)
            for cell in cells(poly):result[cell].append(poly)
    for cell,rows in result.items():result[cell]=tuple(rows)
    return result


@lru_cache(maxsize=48)
def regional(path,tx,tz):
    from pnw.regional_roads import tile
    result=defaultdict(list)
    for x,z,dx,dz,_,w in tile(path,tx,tz):
        poly=rectangle(x,z,dx,dz,w)
        for cell in cells(poly):result[cell].append(poly)
    return result


def footprints(points,path):
    seen=set()
    for i,j in cells(points):
        seen.update(streets().get((i,j),()))
        # Packed segments are at most 48 m long and stored by midpoint.
        for tx in range((i-1)//16,(i+1)//16+1):
            for tz in range((j-1)//16,(j+1)//16+1):
                seen.update(regional(path,tx,tz).get((i,j),()))
    return sorted(seen)


def side(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def overlaps(first,second):
    """Two CCW convex road or vehicle footprints overlap unless an edge separates them."""
    for polygon,other in ((first,second),(second,first)):
        for a,b in zip(polygon,polygon[1:]+polygon[:1]):
            if all(side(a,b,p)<=0 for p in other):return False
    return True


def contains(x,z,path):
    p=(x,z)
    return any(all(side(a,b,p)>=0 for a,b in zip(poly,poly[1:]+poly[:1]))
               for poly in footprints([p],path))


def canopy_over_road(x,z,radius,height,path,ground,bridges):
    """Reserve the crown footprint over pavement, including elevated road decks."""
    square=((x-radius,z-radius),(x+radius,z-radius),(x+radius,z+radius),(x-radius,z+radius))
    if any(overlaps(square,poly) for poly in footprints(square,path)):return True
    if bridges:
        for cell in cells(square):
            for span in bridges.cells.get(cell,()):
                deck,kind,half,a,b,run,_,_=span
                dx,dz=(b[0]-a[0])/run,(b[1]-a[1])/run
                along=(x-a[0])*dx+(z-a[1])*dz
                if not -radius<=along<=run+radius or abs((x-a[0])*dz-(z-a[1])*dx)>half+radius:continue
                y,slope=bridges.fitted_span(span,ground)[-2:]
                road=y+slope*max(0.,min(run,along))
                base=ground(x,z)
                if kind=='tunnel':
                    # Leave the hillside above a buried bore forested. At
                    # shallow portals a surface trunk can pierce the lining.
                    from pnw.seattle_places import DEFAULT_TUNNEL_ROOF
                    if base>road+bridges.tunnel_roofs.get(deck,DEFAULT_TUNNEL_ROOF)+.45:continue
                if road<=base+height:return True
    return False


def subtract(points,road):
    """Partition a convex face into the pieces outside a CCW carriageway."""
    remainder=points
    pieces=[]
    for a,b in zip(road,road[1:]+road[:1]):
        distances=[side(a,b,p) for p in remainder]
        if max(distances)<=1e-8:return [points]
        if min(distances)>=-1e-8:continue
        inner=[];outer=[]
        for i,p in enumerate(remainder):
            q=remainder[i-1]
            d,e=distances[i],distances[i-1]
            if d*e<0:
                t=e/(e-d)
                meet=(q[0]+t*(p[0]-q[0]),q[1]+t*(p[1]-q[1]))
                inner.append(meet);outer.append(meet)
            if d>=0:inner.append(p)
            if d<=0:outer.append(p)
        pieces.append(outer)
        remainder=inner
    return pieces


def sidewalk(points,path):
    pieces=[points]
    for road in footprints(points,path):
        pieces=[fragment for piece in pieces for fragment in subtract(piece,road)]
        if not pieces:break
    return pieces


def frontage_pavement(a,b,path):
    """Join a commercial building to a nearby parallel road at its curb."""
    dx,dz=b[0]-a[0],b[1]-a[1]
    length=math.hypot(dx,dz)
    if length<2:return
    count=math.ceil(length/6)
    for i in range(count):
        ends=[(a[0]+dx*k/count,a[1]+dz*k/count) for k in (i,i+1)]
        x,z=(ends[0][0]+ends[1][0])/2,(ends[0][1]+ends[1][1])/2
        chosen=None
        for road in footprints([(x-12,z-12),(x+12,z+12)],path):
            # rectangle() puts the two longitudinal curb edges on sides 1 and 3.
            for j in (1,3):
                (rx,rz),(sx,sz)=road[j],road[(j+1)%4]
                ex,ez=sx-rx,sz-rz
                l2=ex*ex+ez*ez
                if l2<1 or abs(dx*ex+dz*ez)<.94*length*math.sqrt(l2):continue
                t=((x-rx)*ex+(z-rz)*ez)/l2
                if not -.02<=t<=1.02:continue
                gap=math.hypot(rx+t*ex-x,rz+t*ez-z)
                if not .04<gap<10 or chosen and chosen[0]<=gap:continue
                curb=[]
                for px,pz in ends:
                    along=((px-rx)*ex+(pz-rz)*ez)/l2
                    curb.append((rx+along*ex,rz+along*ez))
                chosen=gap,curb
        if chosen:
            yield from sidewalk(ends+chosen[1][::-1],path)


def lot_strips(rings):
    """Trapezoids between consecutive survey rows. Even/odd cuts leave islands empty."""
    edges=[(a,b) for ring in rings for a,b in zip(ring,ring[1:]) if a[1]!=b[1]]
    levels=sorted({p[1] for edge in edges for p in edge})
    for low,high in zip(levels,levels[1:]):
        crossings=[]
        for (x,z),(u,v) in edges:
            if min(z,v)>low or max(z,v)<high:continue
            slope=(u-x)/(v-z)
            left=x+(low-z)*slope
            right=x+(high-z)*slope
            crossings.append((left+right,left/10,right/10))
        crossings.sort()
        for (_,a,b),(_,c,d) in zip(crossings[::2],crossings[1::2]):
            yield [(a,low/10),(c,low/10),(d,high/10),(b,high/10)]
