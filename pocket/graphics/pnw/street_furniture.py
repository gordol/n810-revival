"""Stream mapped bicycle facilities, fountains, and yard furniture by city block."""
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path


@lru_cache(maxsize=1)
def inventory():
    path=Path(__file__).resolve().parents[1]/'assets/seattle/street-furniture.json.gz'
    return json.loads(gzip.decompress(path.read_bytes()))


def nearby(x,z,radius):
    cells=inventory()
    for i in range(math.floor((x-radius)/256),math.floor((x+radius)/256)+1):
        for j in range(math.floor((z-radius)/256),math.floor((z+radius)/256)+1):
            yield from cells.get(f'{i},{j}',())


def hire_points(x,z,radius):
    from pnw.pike_market import offset
    from pnw.seattle_places import arcade_origin
    for i in range(4):
        u,v=offset(arcade_origin(),3.15+i*.57,-36.9+i*.16)
        if math.hypot(u-x,v-z)<radius:yield ('bicycle' if i<2 else 'scooter'),u,v
    for kind,u,v,*_ in nearby(x,z,radius):
        if kind not in ('bicycle_parking','bicycle_rental','scooter_rental'):continue
        # Only some public racks carry the game's shared fleet.
        if kind=='bicycle_parking' and (round(10*u)^round(10*v))%11:continue
        vehicle='scooter' if kind=='scooter_rental' or kind=='bicycle_parking' and round(u)%2 else 'bicycle'
        if math.hypot(x-u,z-v)<radius:yield vehicle,u,v


@lru_cache(maxsize=1)
def yard_paving():
    from pnw.regional_scenery import roof_faces
    return [tri for ring in inventory().get('yard_outlines',()) for tri in roof_faces(list(map(tuple,ring)))]


def mesh(x,z,ground,face,field=None):
    from pnw.seattle_places import pavement_faces
    for tri in yard_paving():
        xs,zs=zip(*tri)
        if max(xs)<x-760 or min(xs)>x+760 or max(zs)<z-760 or min(zs)>z+760:continue
        for poly in pavement_faces(tri,field):
            vs=[(u,ground(u,v)+.018,v) for u,v in poly]
            for i in range(1,len(vs)-1):face((vs[0],vs[i],vs[i+1]),(.46,.45,.42),.249)

    def panel(points,color):
        face(points[:3],color,0.)
        face((points[0],points[2],points[3]),color,0.)
    def box(u,v,width,depth,y,height,color):
        base=ground(u,v)+y
        ring=[(u+a*width/2,base,v+b*depth/2) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
        top=[(a,h+height,b) for a,h,b in ring]
        panel(top,color)
        for i in range(4):panel((ring[i-1],ring[i],top[i],top[i-1]),tuple(c*.82 for c in color))
    steel=(.38,.44,.44)
    for kind,u,v,*tail in nearby(x,z,550):
        if kind=='siding':
            line=list(zip([u,*tail[::2]],[v,*tail[1::2]]))
            # Store cars only on straight yard sidings. Main lines stay clear.
            fill=(round(u*10)^round(v*10))%4==0
            for a,b in zip(line,line[1:]):
                dx,dz=b[0]-a[0],b[1]-a[1]
                length=math.hypot(dx,dz)
                if length<1:continue
                nx,nz=dz/length,-dx/length
                def vertex(at,side,rise):
                    px,pz=a[0]+dx*at/length+nx*side,a[1]+dz*at/length+nz*side
                    return px,ground(px,pz)+rise,pz
                for start in range(0,math.ceil(length),12):
                    end=min(length,start+12)
                    for left,right,h,tone in ((-1.7,1.7,.09,(.38,.36,.33)),(-.77,-.66,.18,steel),(.66,.77,.18,steel)):
                        panel([vertex(at,side,h) for at,side in ((start,left),(end,left),(end,right),(start,right))],tone)
                if fill:
                    for start in range(4,int(length)-18,20):
                        tone=((.52,.24,.16),(.18,.32,.38),(.41,.43,.33))[(start//20)%3]
                        for left,right,low,high,offset,end,color in ((-1.48,1.48,.45,.92,start,start+18,steel),
                                (-1.22,1.22,.92,3.48,start+.3,start+17.7,tone)):
                            ring=[(offset,left),(end,left),(end,right),(offset,right)]
                            top=[vertex(at,w,high) for at,w in ring]
                            base=[vertex(at,w,low) for at,w in ring]
                            panel(top,color)
                            for i in range(4):panel((base[i-1],base[i],top[i],top[i-1]),tuple(c*.82 for c in color))
        elif kind=='fence':
            for a,b in zip(zip([u,*tail[::2]],[v,*tail[1::2]]),zip(tail[::2],tail[1::2])):
                length=math.dist(a,b)
                n=max(1,math.ceil(length/3.))
                for i in range(n):
                    ax,az=a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n
                    bx,bz=ax+(b[0]-a[0])/n,az+(b[1]-a[1])/n
                    box(ax,az,.10,.10,0,2.,steel)
                    for h in (.32,1.78):
                        panel(((ax,ground(ax,az)+h,az),(bx,ground(bx,bz)+h,bz),
                               (bx,ground(bx,bz)+h+.12,bz),(ax,ground(ax,az)+h+.12,az)),steel)
        elif kind in ('drinking_water','fountain'):
            size=.42 if kind=='drinking_water' else 2.6
            box(u,v,size,size,0,.64,steel)
            box(u,v,size*1.15,size*1.15,.64,.12,(.52,.60,.61))
            box(u,v,size*.9,size*.9,.76,.025,(.29,.58,.65))
        elif kind.startswith('bicycle') or kind=='scooter_rental':
            for dx in (-.38,.38):box(u+dx,v+.32,.06,.06,0,.73,steel)
            box(u,v+.32,.82,.065,.71,.07,steel)


def fence_colliders(x,z,ground,obstacles):
    for kind,u,v,*tail in nearby(x,z,550):
        if kind!='fence':continue
        line=list(zip([u,*tail[::2]],[v,*tail[1::2]]))
        for a,b in zip(line,line[1:]):
            n=max(1,math.ceil(math.dist(a,b)/3.))
            for i in range(n):
                start=tuple(a[k]+(b[k]-a[k])*i/n for k in (0,1))
                end=tuple(a[k]+(b[k]-a[k])*(i+1)/n for k in (0,1))
                lo,hi=sorted((ground(*start),ground(*end)))
                obstacles.add_wall(*start,*end,lo,hi+2.)
