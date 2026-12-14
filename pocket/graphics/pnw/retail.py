"""Street-facing retail architecture, in metres along and out from the shop wall."""
import math

from pnw import carriageways
from pnw.market_visit import lettering
from pnw.storefronts import fascia

METAL=(.13,.17,.17)
STONE=(.74,.69,.58)
LIGHT=(.98,.94,.82)


def approach(x,z,nx,nz,w,ground,face,path):
    """Continuous concrete across the doors, clipped at mapped carriageways."""
    count=math.ceil(w)
    for i in range(count):
        a=-w+2*w*i/count
        b=a+2*w/count
        for start,end,color in ((0.,2.95,(.60,.59,.54)),(2.95,3.10,(.76,.74,.65))):
            ring=[(x-nz*u+nx*d,z+nx*u+nz*d) for u,d in ((a,start),(b,start),(b,end),(a,end))]
            for piece in carriageways.sidewalk(ring,path):
                vertices=[(u,ground(u,v)+.095,v) for u,v in piece]
                for j in range(1,len(vertices)-1):
                    face((vertices[0],vertices[j],vertices[j+1]),color,.260)


def storefront(form,name,brand,w,panel,detail,opened,height):
    """Keep the exterior trim and canopy when the room streams in."""
    grocery=form=='grocery'
    garden=form in ('garden','flowers')
    tone=fascia('garden' if garden else 'market',brand or name)
    def front(l,r,b,t,d,c,mat=0.):
        panel(((l,b,d),(r,b,d),(r,t,d),(l,t,d)),c,mat)
    def slab(l,r,h,d,c,mat=0.):
        panel(((l,h,.05),(r,h,.05),(r,h,d),(l,h,d)),c,mat)
    def project(l,r,b,t,d,c,mat=0.):
        front(l,r,b,t,d,c,mat)
        slab(l,r,t,d,c)
        slab(l,r,b,d,METAL)
        for u in (l,r):
            panel(((u,b,.05),(u,b,d),(u,t,d),(u,t,.05)),c,mat)

    door=1.45 if grocery else .80
    if not opened:
        front(-w,w,-.18,2.62,.06,METAL)
        front(-w+.12,w-.12,.38,2.48,.10,(.23,.36,.38),.295)
        for side in (-1,1):
            l,r=sorted((side*.04,side*(door-.06)))
            front(l,r,.13,2.24,.15,(.17,.29,.33),.295)
            front(l,r,.17,.31,.17,METAL)
            front(l,r,1.08,1.14,.17,STONE)
        front(-.035,.035,.12,2.28,.18,METAL)
    for side in (-1,1):
        l,r=sorted((side*door,side*w))
        if not opened:front(l,r,-.15,.43,.14,(.33,.29,.25),.322)
        if detail:
            panes=math.ceil((r-l)/1.55)
            for j in range(panes+1):
                u=l+(r-l)*j/panes
                front(u-.032,u+.032,.34,2.53,.18,METAL)
            front(l,r,2.01,2.07,.19,METAL)
            front(l,r,.37,.48,.20,STONE)
    front(-door,door,2.24,2.52,.20,METAL)
    front(-w,w,2.50,3.28,.16,tone)
    if grocery:
        # Deep flat rain shelter with end piers and a raised central sign.
        top=min(height-.25,5.65) if height>=4.4 else 3.28
        span=min(w-.18,4.95)
        project(-span,span,2.86,top,.49,(.34,.30,.25),.322)
        project(-w,w,2.52,2.91,2.7,METAL)
        front(-w,w,2.57,2.68,2.72,tone)
        for u in (-w+.22,w-.22):
            project(u-.19,u+.19,-.18,2.52,.55,STONE,.323)
        size=min(.85,(top-2.91)*.66)
        board=span-.1
        bottom=(top+2.91-size)/2
        depth=.55
        if detail:
            for u in (-w*.61,0.,w*.61):slab(u-.28,u+.28,2.49,2.36,LIGHT,.247)
    elif garden:
        for i in range(10):
            a=-w+w*i/5
            b=a+w/5
            c=tone if i%2 else STONE
            panel(((a,2.72,.18),(b,2.72,.18),(b,2.32,1.23),(a,2.32,1.23)),c)
            front(a,b,2.18,2.32,1.23,c)
        board,bottom,size,depth=w-.1,2.79,.38,.23
        if detail:
            for i in range(6):
                u=(1 if i%2 else -1)*(1.04+(w-1.35)*(i//2)/2)
                project(u-.17,u+.17,.07,.48,.54,(.56,.27,.16))
                for j in range(3):
                    tip=u+(j-1)*.23
                    h=.96+.17*((i+j)%3)
                    panel(((u-.06,.46,.42),(u+.06,.46,.42),(tip+.09,h,.37),(tip-.09,h,.37)),(.18,.42,.19))
                    if form=='flowers':front(tip-.07,tip+.07,h-.08,h+.06,.46,(.94,.48,.55))
    else:
        # Continuous illuminated ribbon, slim rain hood and window promotions.
        project(-w,w,2.46,3.32,.86,tone)
        front(-w,w,2.51,2.61,.89,LIGHT,.247)
        front(-w,w,2.63,2.69,.89,(.94,.48,.12))
        board,bottom,size,depth=w-.14,2.78,.42,.90
        if detail:
            for i,c in enumerate((tone,(.71,.25,.11))):
                u=-w+.57+.77*i
                if u> -door-.37:break
                front(u-.31,u+.31,.92,1.79,.22,LIGHT)
                front(u-.27,u+.27,.97,1.74,.25,c)
                for y in (1.12,1.52):front(u-.2,u+.20,y,y+.07,.28,LIGHT)
    if detail:
        def lit(quad,color):panel(quad,color,.247)
        lettering(name.upper()[:28],-board,bottom,depth,size,lit,LIGHT,board_width=2*board)


def apron(center,normal,across,deep,ground,face,path,occupied,wet,parking,*,fuel=False):
    """Fill missing commercial paving in short strips, stopping at other parcels."""
    x,z=center
    nx,nz=normal
    def point(u,d):
        return x-nz*u+nx*d,z+nx*u+nz*d
    def shape(l,r,b,t):
        return [point(l,b),point(l,t),point(r,t),point(r,b)]
    def paint(poly,color,y):
        vs=[(u,ground(u,v)+y,v) for u,v in poly]
        for j in range(1,len(vs)-1):
            face((vs[0],vs[j],vs[j+1]),color,.249)
    def clear(p):
        return not occupied(*p) and (math.floor(p[0]/4),math.floor(p[1]/4)) not in wet
    asphalt=(.225,.236,.245)
    stripe=(.86,.83,.73)
    # Reuse the road polygons for all strips on this frontage.
    roads=carriageways.footprints(shape(-across,across,0,deep),path)
    # Parking aisles are mapped as narrow service roads. Continue paving on
    # both sides of those lanes. Stop at the first full-width through street.
    bounds=[]
    for road in roads:
        us,ds=zip(*[((v-z)*nx-(u-x)*nz,(u-x)*nx+(v-z)*nz) for u,v in road])
        bounds.append((min(us),max(us),min(ds),max(ds),road))
    service={road for road in roads if abs(math.dist(road[0],road[1])-4.8)<.01}
    large=deep>24
    if large and not service:deep=24
    corners=[]
    cells=set()
    for i in range(-int(across/3),int(across/3)):
        l,r=i*3,i*3+3
        start=0 if fuel else 3
        for d in range(start,deep,3):
            poly=shape(l,r,d,d+3)
            probes=poly[1:3]+[point(l+1.5,d+1.5)]
            if not all(clear(p) for p in probes):break
            heights=[ground(*p) for p in poly]
            if max(heights)-min(heights)>.67:break
            # Road pavement takes precedence at an access aisle. Never
            # continue inferred paving across the far side of a street.
            cuts=[road for a,b,c,e,road in bounds if a<r and b>l and c<d+3 and e>d and carriageways.overlaps(poly,road)]
            pieces=[poly]
            for road in cuts:
                pieces=[q for p in pieces for q in carriageways.subtract(p,road)]
            for piece in pieces:paint(piece,asphalt,.044)
            if cuts:
                if any(road not in service for road in cuts):break
                continue
            if large:
                cells.add((i,d))
                continue
            if fuel:
                if abs(l+1.5)>across-3 and d>=6:
                    site=point(l+1.5,d+1.5)
                    # Prefer a clear outside corner close to the street.
                    distance=min((math.dist(site,p) for road in roads for p in road),default=deep-d)
                    corners.append((distance,site,normal))
                continue
            if abs(l+1.5)<3 and d<9:
                for j in range(3):paint(shape(l,r,d+j+.12,d+j+.48),stripe,.062)
            elif d==6:
                for u in (l,r-.095):paint(shape(u,u+.095,3.4,8.6),stripe,.066)
                paint(shape(l,r,3.4,3.5),stripe,.066)
                a,b=point(l+1.5,6)
                key=round(a*10),round(b*10)
                if (key[0]*37+key[1]*71)%5<2 and not any(
                        abs(a-p[0])<5 and abs(b-p[1])<5 for p in parking.values()):
                    parking['surface',*key]=(a,b,math.atan2(nx,nz),'lot')
    if large:
        # Back-to-back rows with a six metre drive lane between pairs.
        # Keep a central crossing and a clear cross aisle at each end.
        for i,d in sorted(cells):
            if d<9 or d>=deep-6:continue
            l=i*3
            if -3<=l<3:
                if d<15:paint(shape(l,l+3,d+.2,d+.65),stripe,.069)
                continue
            if i%6 not in (1,3) or (i+1,d) not in cells:continue
            paint(shape(l+.4,l+5.6,d+.05,d+.15),stripe,.069)
            end=l+(.4 if i%6==3 else 5.5)
            paint(shape(end,end+.10,d+.05,d+3),stripe,.069)
            a,b=point(l+3,d+1.5)
            key=round(a*10),round(b*10)
            if (41*key[0]+key[1]*17)%13<6 and not any(
                    abs(a-p[0])<2.8 and abs(b-p[1])<2.8 for p in parking.values()):
                parking['surface',*key]=(a,b,math.atan2(-nz,nx)+(math.pi if i%6==3 else 0.),'lot')
    return min(corners,default=None)
